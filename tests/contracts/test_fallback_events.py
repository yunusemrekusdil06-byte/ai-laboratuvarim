"""Same-tier fallback notices from the real agent/router to the SSE helper."""
import importlib
import json
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

CATEGORIES = {401: "authentication", 403: "permission", 429: "rate_limit", 503: "unavailable"}
PRIMARY = "openrouter/nvidia/nemotron-3.5-super-vl:free"
BACKUP = "nvidia/nvidia/nemotron-3-ultra-550b-a55b"
PRIVATE = "synthetic-sensitive-data-not-for-display"


@pytest.fixture
def runtime(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "gokboru"))
    with patch("sqlite3.connect", side_effect=AssertionError("no database")), patch(
        "socket.socket.connect", side_effect=AssertionError("no network")
    ):
        core = importlib.import_module("app.agent_core")
        p = importlib.import_module("app.providers")
        main = importlib.import_module("app.main")
        monkeypatch.setattr(p, "load_all_env_keys", Mock(side_effect=AssertionError("real keys")))
        monkeypatch.setattr(p.urllib.request, "urlopen", Mock(side_effect=AssertionError("network")))
        rt = p.ModelRouter({"NVIDIA_API_KEY": "synthetic", "OPENROUTER_API_KEY": "synthetic",
                            "GROQ_API_KEY": "synthetic", "GEMINI_API_KEY": "synthetic",
                            "CLOUDFLARE_ACCOUNT_ID": "synthetic", "CLOUDFLARE_API_TOKEN": "synthetic"})
        db = Mock()
        db.get_chat.return_value = {"title": "Sentetik sohbet"}
        db.get_profile_meta.return_value = {}
        db.get_messages.return_value = [{"role": "user", "content": "Önceki örnek"}]
        db.list_documents.return_value = []
        db.get_core_profile.return_value = {}
        db.list_memories.return_value = []
        db.list_lessons.return_value = []
        db.add_message.side_effect = [11, 12]
        agent = core.GokboruAgent(db=db, router=rt, decision_gate=Mock())
        monkeypatch.setattr(core, "_register_or_reject_duplicate", Mock(return_value=True))
        monkeypatch.setattr(core, "collect_google_academic_context", Mock(return_value=("", [], [])))
        monkeypatch.setattr(agent, "_plan_tools_with_llm", Mock(return_value=core.ToolPlan()))
        monkeypatch.setattr(rt, "complete_second_opinion", Mock(return_value=("critic", "Eleştiri")))
        yield core, p, main, rt, agent, db


@pytest.mark.parametrize("status", CATEGORIES)
@pytest.mark.parametrize("mode,stages", [("deep", ["reply"]), ("council", ["council_draft", "council_synthesis"])])
def test_fallback_has_reason_and_actual_models(runtime, monkeypatch, status, mode, stages):
    _, p, _, rt, agent, db = runtime
    requests = []
    def fail(**kw):
        requests.append(PRIMARY)
        raise p.ProviderError(PRIVATE, status)
    def succeed(**kw):
        requests.append(BACKUP)
        yield "token", "Sentetik yanıt."
    monkeypatch.setattr(rt.openrouter, "stream_chat", fail)
    monkeypatch.setattr(rt.nvidia, "stream_chat", succeed)
    events = list(agent.stream_reply(chat_id=1, user_message="Örnek açıklama",
                                     tier="kun", mode=mode, auto_extract_memory=False))
    assert not any(kind == "fallback_silent" for kind, _ in events)
    notices = [(i, value) for i, (kind, value) in enumerate(events)
               if kind == "status" and isinstance(value, dict) and value.get("tool") == "fallback"]
    assert [v["stage"] for _, v in notices] == stages
    for index, value in notices:
        assert value["status_code"] == status
        assert value["category"] == CATEGORIES[status]
        assert value["tier"] == "kun"
        assert value["from_model"] == PRIMARY and value["to_model"] == BACKUP
        assert str(status) in value["label"] and "deneniyor" in value["label"]
        assert PRIVATE not in repr(value)
        # Notice must arrive before the response token.
        assert any(kind == "token" for kind, _ in events[index + 1:])
    final = dict(events)["done"]
    assert final["fallback_events"] == [v for _, v in notices]
    assert final["route_meta"]["failure_details"][0]["status_code"] == status
    assert db.add_message.call_args.kwargs["meta"]["fallback_events"] == final["fallback_events"]
    assert requests == [PRIMARY, BACKUP] * len(stages)


def test_no_fallback_does_not_invent_a_notice(runtime, monkeypatch):
    _, _, _, rt, agent, _ = runtime
    monkeypatch.setattr(rt.openrouter, "stream_chat", Mock(return_value=iter([("token", "Sentetik")])))
    events = list(agent.stream_reply(chat_id=1, user_message="Örnek açıklama",
                                     tier="kun", mode="deep", auto_extract_memory=False))
    assert not any(kind == "status" and isinstance(value, dict) and value.get("tool") == "fallback"
                   for kind, value in events)
    assert dict(events)["done"]["fallback_events"] == []


@pytest.mark.parametrize("case", ["legacy", "wrong_tier", "wrong_origin", "wrong_destination",
                                  "missing_model", "missing_transition", "interrupted"])
def test_invalid_fallback_event_fails_closed_without_raw_data(runtime, case):
    core, p, _, _, _, _ = runtime
    value = PRIVATE + " HTTP 429" if case == "legacy" else p.FallbackTransition(
        tier="alaz" if case == "wrong_tier" else "kun",
        from_model="wrong" if case == "wrong_origin" else PRIMARY,
        to_model="wrong" if case == "wrong_destination" else BACKUP,
        status_code=429,
    )
    events = [("model", PRIMARY)]
    if case != "missing_transition":
        events += [("fallback", value)]
    if case == "interrupted":
        events += [("token", PRIVATE)]
    elif case != "missing_model":
        events += [("model", BACKUP), ("token", "Sentetik")]
    emitted = []
    with pytest.raises(RuntimeError, match="Yedek model geçişi") as caught:
        for event in core._with_fallback_status(iter(events), "kun", "reply"):
            emitted.append(event)
    assert PRIVATE not in str(caught.value)
    assert not any(kind in ("fallback_status", "token") for kind, _ in emitted)


@pytest.mark.parametrize("status", [0, 204, 401, 403, 429, 499, 503])
def test_router_emits_typed_transition_matching_failure_details(runtime, monkeypatch, status):
    _, p, _, rt, _, _ = runtime
    if status == 204:
        monkeypatch.setattr(rt.openrouter, "stream_chat", Mock(return_value=iter([])))
    else:
        monkeypatch.setattr(rt.openrouter, "stream_chat", Mock(side_effect=p.ProviderError(PRIVATE, status)))
    monkeypatch.setattr(rt.nvidia, "stream_chat", Mock(return_value=iter([("token", "Sentetik")])))
    events = list(rt.stream_smart([{"role": "user", "content": "örnek"}], tier="kun"))
    i, transition = next((i, v) for i, (k, v) in enumerate(events) if k == "fallback")
    assert type(transition) is p.FallbackTransition
    assert transition.tier == "kun"
    assert transition.from_model == PRIMARY and transition.to_model == BACKUP
    assert transition.status_code == status
    assert transition.category == dict(events)["route_meta"]["failure_details"][0]["category"]
    assert events[i + 1] == ("model", BACKUP)
    assert PRIVATE not in repr(events)


def test_long_model_identity_preserves_status_without_message_parsing(runtime, monkeypatch):
    core, p, _, rt, _, _ = runtime
    long_model = "synthetic/" + "x" * 180
    monkeypatch.setattr(rt, "plan_candidate_chain", Mock(return_value=[
        ("openrouter", long_model), ("nvidia", BACKUP.split("/", 1)[1])]))
    monkeypatch.setattr(rt.openrouter, "stream_chat", Mock(side_effect=p.ProviderError(PRIVATE, 429)))
    monkeypatch.setattr(rt.nvidia, "stream_chat", Mock(return_value=iter([("token", "Sentetik")])))
    events = list(core._with_fallback_status(
        rt.stream_smart([{"role": "user", "content": "örnek"}], tier="kun"), "kun", "reply"))
    notice = dict(events)["fallback_status"]
    assert notice["from_model"] == "openrouter/" + long_model
    assert notice["status_code"] == 429 and notice["category"] == "rate_limit"
    assert PRIVATE not in repr(notice)


@pytest.mark.parametrize("record_error", [False, True])
def test_real_sse_helper_records_effective_tier_and_sends_notice_even_if_logging_fails(runtime, monkeypatch, record_error):
    _, _, main, _, _, db = runtime
    record = Mock(side_effect=RuntimeError("synthetic logger failure") if record_error else None)
    monkeypatch.setattr(main, "record_friction_signal", record)
    payload = {"tool": "fallback", "label": "Kün: HTTP 429, yedek model deneniyor.",
               "tier": "kun", "stage": "council_synthesis", "status_code": 429,
               "category": "rate_limit", "from_model": PRIMARY, "to_model": BACKUP}
    app = FastAPI()
    @app.get("/synthetic")
    def synthetic():
        def events():
            yield main._fallback_sse_frame(payload, db=db, profile_id="synthetic",
                                           chat_id=1, mode="council")
        return main._sse_response(events())
    with TestClient(app) as client:
        response = client.get("/synthetic")
    assert response.status_code == 200
    assert json.loads(response.text.removeprefix("data: ").strip()) == {
        "type": "status", "payload": payload}
    record.assert_called_once()
    assert record.call_args.kwargs["model_used"] == PRIMARY
    assert record.call_args.kwargs["details"] == {
        "chat_id": 1, "tier": "kun", "stage": "council_synthesis",
        "status_code": 429, "category": "rate_limit", "from_model": PRIMARY, "to_model": BACKUP}


@pytest.mark.parametrize("status,category", [(0, "transport"), (204, "empty_response"), (499, "reasoning_limit")])
def test_non_http_failure_notices_are_distinct(runtime, monkeypatch, status, category):
    _, p, _, rt, agent, _ = runtime
    monkeypatch.setattr(rt.openrouter, "stream_chat", Mock(side_effect=p.ProviderError(PRIVATE, status)))
    monkeypatch.setattr(rt.nvidia, "stream_chat", Mock(return_value=iter([("token", "Sentetik")])))
    events = list(agent.stream_reply(chat_id=1, user_message="Örnek açıklama",
                                     tier="kun", mode="deep", auto_extract_memory=False))
    notice = dict(events)["done"]["fallback_events"][0]
    assert notice["status_code"] == status
    assert notice["category"] == category
    assert PRIVATE not in str(notice)


def test_multiple_fallbacks_identify_previous_failure_not_initial_one(runtime, monkeypatch):
    _, p, _, rt, agent, _ = runtime
    monkeypatch.setattr(rt.groq, "stream_chat", Mock(side_effect=p.ProviderError(PRIVATE, 401)))
    monkeypatch.setattr(rt.cloudflare, "stream_chat", Mock(side_effect=p.ProviderError(PRIVATE, 503)))
    monkeypatch.setattr(rt.gemini, "stream_chat", Mock(return_value=iter([("token", "Sentetik")])))
    events = list(agent.stream_reply(chat_id=1, user_message="Örnek açıklama",
                                     tier="alaz", mode="fast", auto_extract_memory=False))
    notices = dict(events)["done"]["fallback_events"]
    assert [item["status_code"] for item in notices] == [401, 503]
    assert notices[0]["from_model"] == "groq/openai/gpt-oss-120b"
    assert notices[0]["to_model"] == notices[1]["from_model"] == "cloudflare/@cf/meta/llama-3.3-70b-instruct-fp8-fast"
    assert notices[1]["to_model"] == "gemini/gemini-3-flash-preview"


def test_exhausted_pool_emits_attempt_not_false_success(runtime, monkeypatch):
    _, p, _, rt, agent, db = runtime
    monkeypatch.setattr(rt.openrouter, "stream_chat", Mock(side_effect=p.ProviderError(PRIVATE, 429)))
    monkeypatch.setattr(rt.nvidia, "stream_chat", Mock(side_effect=p.ProviderError(PRIVATE, 503)))
    events = []
    with pytest.raises(p.ProviderRoutingError):
        for event in agent.stream_reply(chat_id=1, user_message="Örnek açıklama",
                                         tier="kun", mode="deep", auto_extract_memory=False):
            events.append(event)
    assert not any(kind in ("done", "token") for kind, _ in events)
    notices = [value for kind, value in events if kind == "status" and value.get("tool") == "fallback"]
    assert len(notices) == 1 and "deneniyor" in notices[0]["label"]
    assert db.add_message.call_count == 1
