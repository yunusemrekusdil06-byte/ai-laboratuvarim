"""Real agent/router/SSE/SQLite integration with a synthetic upstream HTTP stream."""
import importlib
import io
import json
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest


@pytest.mark.parametrize("tier,model", [
    ("yalin", "qwen/qwen3.8-27b"),
    ("alaz", "openai/gpt-oss-120b"),
    ("kun", "nvidia/nemotron-3-ultra-550b-a55b"),
])
@pytest.mark.parametrize("answer,valid", [
    ("İki artı iki dört eder.", True),
    ("   ", False),
    ("日本語", False),
    ("\x60\x60\x60python\nimport numpy\n\x60\x60\x60", False),
])
def test_answer_must_survive_cleanup_and_persist(monkeypatch, tier, model, answer, valid):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "gokboru"))
    main = importlib.import_module("app.main")
    core = importlib.import_module("app.agent_core")
    providers = importlib.import_module("app.providers")
    monkeypatch.setattr(providers, "load_all_env_keys", Mock(side_effect=AssertionError("real credentials")))
    monkeypatch.setattr(core, "_register_or_reject_duplicate", lambda *a: True)
    monkeypatch.setattr(core, "collect_google_academic_context", lambda **kw: ("", [], []))
    with patch.object(main.DatabaseManager, "_seed_default_users"), patch.object(
        main.DatabaseManager, "_seed_yunus_isolated_profile"
    ):
        db = main.DatabaseManager(":memory:")
    try:
        db.create_user("Synthetic User", user_id="synthetic")
        chat_id = db.create_chat(title="Synthetic fixed title", profile_id="synthetic")
        router = providers.ModelRouter({"GROQ_API_KEY": "test-key", "NVIDIA_API_KEY": "test-key"})
        gate = Mock(enabled=False)
        agent = core.GokboruAgent(db=db, router=router, decision_gate=gate)
        calls = []

        def upstream(request, timeout):
            payload = json.loads(request.data)
            calls.append(payload["model"])
            chunk = {"choices": [{"delta": {"content": answer}, "finish_reason": "stop"}]}
            return io.BytesIO(("data: " + json.dumps(chunk) + "\n").encode())

        monkeypatch.setattr(providers.urllib.request, "urlopen", upstream)
        api = FastAPI()
        body = main.ChatMessageRequest(message="Merhaba", tier=tier, auto_extract_memory=False)
        @api.get("/synthetic-chat")
        def stream():
            return main._sse_response(main._chat_stream_events(
                gokboru=agent, database=db, body=body, chat_id=chat_id, pid="synthetic",
                clean_msg=body.message, mode="fast", tier=tier, model_override=None,
            ))
        with patch("socket.socket.connect", side_effect=AssertionError("external network")), TestClient(api) as client:
            response = client.get("/synthetic-chat")
        assert response.status_code == 200
        assert calls == [model]
        frames = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        saved = db.get_messages(chat_id)
        metrics = db.list_telemetry_events()
        if valid:
            assert frames[-1]["type"] == "done"
            assert frames[-1]["payload"]["final_content"] == answer
            assert frames[-1]["payload"]["tier"] == tier
            assert [m["role"] for m in saved] == ["user", "assistant"]
            assert saved[-1]["content"] == answer
            assert any(m["event_type"] == "turn_ok" for m in metrics)
        else:
            assert frames[-1]["type"] == "error"
            assert not any(f["type"] == "done" for f in frames)
            assert [m["role"] for m in saved] == ["user"]
            assert any(m["event_type"] == "stream_error" for m in metrics)
            assert not any(m["event_type"] == "turn_ok" for m in metrics)
    finally:
        db.close()
