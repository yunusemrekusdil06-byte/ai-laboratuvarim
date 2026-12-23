"""Offline transport contract; does not invoke the chat model or DB."""
import importlib
import json
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest


@pytest.fixture
def sse_app(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "gokboru"))
    main = importlib.import_module("app.main")
    app = FastAPI()

    def events():
        yield main._sse_pack("token", "Arz ve talep")
        yield main._sse_pack("status", "İşlem tamamlandı")

    @app.get("/synthetic-sse")
    def stream():
        return main._sse_response(events())

    return app


def test_sse_response_controls(sse_app):
    with patch("socket.socket.connect", side_effect=AssertionError("external network")):
        with TestClient(sse_app) as client:
            with client.stream("GET", "/synthetic-sse") as response:
                assert response.status_code == 200
                assert response.headers["content-type"].startswith("text/event-stream")
                controls = {part.strip().lower() for part in response.headers["cache-control"].split(",")}
                assert {"no-cache", "no-transform"} <= controls
                assert response.headers["x-accel-buffering"] == "no"
                assert "content-length" not in response.headers
                body = response.read()
    assert body.endswith(b"\n\n")


def test_sse_event_framing_and_turkish_utf8(sse_app):
    with TestClient(sse_app) as client:
        response = client.get("/synthetic-sse")
    frames = response.content.decode("utf-8").split("\n\n")
    assert frames[-1] == ""
    assert all(frame.startswith("data: ") for frame in frames[:-1])
    decoded = [json.loads(frame.removeprefix("data: ")) for frame in frames[:-1]]
    assert decoded == [
        {"type": "token", "payload": "Arz ve talep"},
        {"type": "status", "payload": "İşlem tamamlandı"},
    ]


@pytest.fixture
def chat_transport(monkeypatch):
    """Real production transport helper, synthetic dependencies only."""
    from unittest.mock import Mock

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "gokboru"))
    with patch("sqlite3.connect", side_effect=AssertionError("no real database")), patch(
        "socket.socket.connect", side_effect=AssertionError("no live network")
    ):
        main = importlib.import_module("app.main")
        db = Mock()
        db.get_messages.return_value = [{"role": "user", "id": 1}]
        agent = Mock()
        metrics = Mock()
        friction = Mock()
        monkeypatch.setattr(main, "record_turn_metrics", metrics)
        monkeypatch.setattr(main, "record_friction_signal", friction)
        body = main.ChatMessageRequest(message="Sentetik", tier="kun")
        def stream():
            return main._chat_stream_events(
                gokboru=agent, database=db, body=body, chat_id=7, pid="synthetic",
                clean_msg="Sentetik", mode="deep", tier="kun", model_override=None,
            )
        yield main, agent, db, metrics, friction, stream


DONE = {"message_id": 2, "user_message_id": 1, "final_content": "Sentetik cevap",
        "model": "Kün • Sentetik", "raw_model": "provider/model"}
TOKEN = ("token", "Sentetik")
ERROR = ("error", "Sentetik hata")


@pytest.mark.parametrize("scenario", [
    "valid", "final_only", "missing_user_id", "no_events", "partial",
    "explicit_error", "worker_exception", "null_done", "boolean_id", "zero_id",
    "unsafe_id", "empty_content", "duplicate_done", "token_after_done", "error_after_done",
    "exception_after_done", "unserializable_done",
])
def test_chat_terminal_and_metrics(chat_transport, scenario):
    main, agent, db, metrics, friction, stream = chat_transport
    cases = {
        "valid": [("model", "provider/model"), TOKEN, ("done", DONE)],
        "final_only": [("done", DONE)],
        "missing_user_id": [TOKEN, ("done", {**DONE, "user_message_id": None})],
        "no_events": [], "partial": [TOKEN], "explicit_error": [TOKEN, ERROR],
        "worker_exception": [TOKEN],
        "null_done": [("done", None)],
        "boolean_id": [("done", {**DONE, "message_id": True})],
        "zero_id": [("done", {**DONE, "message_id": 0})],
        "unsafe_id": [("done", {**DONE, "message_id": 2**53})],
        "empty_content": [("done", {**DONE, "final_content": " "})],
        "duplicate_done": [("done", DONE), ("done", DONE)],
        "token_after_done": [("done", DONE), TOKEN],
        "error_after_done": [("done", DONE), ERROR],
        "exception_after_done": [("done", DONE)],
        "unserializable_done": [("done", {**DONE, "bad": object()})],
    }
    def reply(**kwargs):
        yield from cases[scenario]
        if scenario in ("worker_exception", "exception_after_done"):
            raise RuntimeError("Sentetik hata sk-" + "x" * 32)
    agent.stream_reply.side_effect = reply
    app = FastAPI()
    @app.get("/synthetic-chat")
    def synthetic_chat():
        return main._sse_response(stream())
    with TestClient(app) as client:
        response = client.get("/synthetic-chat")
    frames = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    metrics.assert_called_once()
    recorded = metrics.call_args.kwargs
    assert response.status_code == 200
    if scenario in ("valid", "final_only", "missing_user_id"):
        assert frames[-1] == {"type": "done", "payload": DONE}
        assert recorded["ok"] is True and recorded["error_summary"] == ""
        assert recorded["model_used"] == DONE["model"]
        assert recorded["details"]["token_chars"] == (0 if scenario == "final_only" else len(TOKEN[1]))
        if scenario == "final_only":
            assert friction.call_args.kwargs["signal_type"] == "empty_reply"
    else:
        assert frames[-1]["type"] == "error"
        assert not any(frame["type"] == "done" for frame in frames)
        assert recorded["ok"] is False and recorded["error_summary"]
        assert "sk-xxx" not in response.text and "sk-xxx" not in repr(recorded)
    assert recorded["details"]["chat_id"] == 7


@pytest.mark.parametrize("close_after", ["token", "done"])
def test_unconsumed_stream_is_not_success(chat_transport, close_after):
    _, agent, _, metrics, _, stream = chat_transport
    agent.stream_reply.return_value = iter([TOKEN, ("done", DONE)])
    events = stream()
    try:
        assert json.loads(next(events)[6:])["type"] == "token"
        if close_after == "done":
            assert json.loads(next(events)[6:])["type"] == "done"
    finally:
        events.close()
    metrics.assert_called_once()
    assert metrics.call_args.kwargs["ok"] is False
    assert metrics.call_args.kwargs["error_summary"]


def test_metrics_failure_does_not_rewrite_successful_stream(chat_transport):
    _, agent, _, metrics, _, stream = chat_transport
    agent.stream_reply.return_value = iter([TOKEN, ("done", DONE)])
    metrics.side_effect = RuntimeError("synthetic metrics failure")
    frames = [json.loads(event[6:]) for event in stream()]
    assert [frame["type"] for frame in frames] == ["token", "done"]
    metrics.assert_called_once()
    assert metrics.call_args.kwargs["ok"] is True


@pytest.mark.parametrize("completed", [False, True])
def test_real_transport_keeps_fallback_notice_and_outcome_separate(chat_transport, completed):
    _, agent, _, metrics, friction, stream = chat_transport
    fallback = {"tool": "fallback", "label": "HTTP 429; yedek motor deneniyor.",
                "tier": "kun", "stage": "reply", "status_code": 429, "category": "rate_limit",
                "from_model": "provider/primary", "to_model": "provider/model"}
    events = [("status", fallback), TOKEN]
    if completed:
        events.append(("done", DONE))
    agent.stream_reply.return_value = iter(events)
    frames = [json.loads(event[6:]) for event in stream()]
    assert frames[0] == {"type": "status", "payload": fallback}
    assert frames[-1]["type"] == ("done" if completed else "error")
    assert metrics.call_args.kwargs["ok"] is completed
    friction.assert_called_once()
    assert friction.call_args.kwargs["signal_type"] == "provider_fallback"


def test_disconnected_consumer_closes_upstream_and_bounds_backlog(chat_transport):
    import threading

    _, agent, _, metrics, _, stream = chat_transport
    saturated = threading.Event()
    too_far = threading.Event()
    closed = threading.Event()

    def upstream():
        try:
            for i in range(1000):
                if i == 17:
                    saturated.set()
                if i == 32:
                    too_far.set()
                yield TOKEN
        finally:
            closed.set()

    agent.stream_reply.return_value = upstream()
    events = stream()
    try:
        assert json.loads(next(events)[6:])["type"] == "token"
        assert saturated.wait(2), "producer never reached queue capacity"
        assert not too_far.wait(0.15), "producer ran ahead of the consumer"
    finally:
        events.close()
    assert closed.wait(2), "upstream generator was not closed"
    assert metrics.call_args.kwargs["ok"] is False


def test_error_event_stops_upstream_before_further_work(chat_transport):
    import threading

    _, agent, _, metrics, _, stream = chat_transport
    continued = threading.Event()
    closed = threading.Event()

    def upstream():
        try:
            yield TOKEN
            yield ERROR
            continued.set()
            yield TOKEN
        finally:
            closed.set()

    agent.stream_reply.return_value = upstream()
    frames = [json.loads(event[6:]) for event in stream()]
    assert [frame["type"] for frame in frames] == ["token", "error"]
    assert closed.wait(2)
    assert not continued.is_set()
    assert metrics.call_args.kwargs["ok"] is False
