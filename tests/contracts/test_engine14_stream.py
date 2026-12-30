"""Exercise the actual request, router, SSE and SQLite paths with isolated upstreams."""
from contextlib import contextmanager
from pathlib import Path
import json
import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "gokboru"))
from app import agent_core, main, providers as P
from app.dynamic_quota import DynamicQuotaEngine
from app.quota_guard import DualAxisQuotaGuard, ProviderCircuitBreaker


@pytest.fixture
def harness(monkeypatch, tmp_path):
    monkeypatch.setattr(agent_core, "_RECENT_SUBMISSIONS", {})
    monkeypatch.setattr(main, "GLOBAL_DYNAMIC_QUOTA", DynamicQuotaEngine())
    monkeypatch.setattr(P, "GLOBAL_QUOTA_GUARD", DualAxisQuotaGuard())
    monkeypatch.setattr(P, "GLOBAL_CIRCUIT_BREAKER", ProviderCircuitBreaker())
    db = main.DatabaseManager(":memory:")
    cid = db.create_chat(title="Dersler")
    router = P.ModelRouter({"GEMINI_API_KEY": "fixture"})
    router.providers = {"gemini": router.gemini}
    agent = agent_core.GokboruAgent(db, router)
    agent.decision_gate = type("LocalGate", (), {"enabled": False})()
    monkeypatch.setattr(agent, "_plan_tools_with_llm", lambda **kw: agent_core.ToolPlan(task_type="econ"))
    monkeypatch.setattr(agent_core, "refine_with_bilge_translate", lambda text, keys: (text, False))
    session = {"profile_id": main.DEFAULT_PROFILE_ID, "is_admin": True}
    monkeypatch.setattr(main, "get_session_from_request", lambda req: session)
    calls = []
    control = {"fault": None}

    @contextmanager
    def fake(url, **kwargs):
        calls.append(json.loads(kwargs["data"]))

        def frames():
            if control["fault"] == "empty":
                return
            for part in [{"thought": True, "text": "PRIVATE"}, {"text": "Bütçe için seçenekleri karşılaştıralım. " * 6}]:
                yield ("data: " + json.dumps({"candidates": [{"content": {"parts": [part]}}]})).encode()
            if control["fault"] == "disconnect":
                raise TimeoutError("simulated")
            yield b'data: {"candidates":[{"finishReason":"STOP"}],"usageMetadata":{"promptTokenCount":12,"candidatesTokenCount":30,"totalTokenCount":42}}'
        yield frames()

    monkeypatch.setattr(P, "open_pooled_stream", fake)
    app = main.create_app(db=db, agent=agent, uploads_dir=tmp_path)
    client = TestClient(app)

    def send(tier):
        response = client.post(f"/api/chats/{cid}/stream", json={
            "message": "Burs ve bütçe planımı değerlendir. KişiselKod4321",
            "tier": tier, "auto_extract_memory": False,
        })
        if response.status_code != 200:
            return response.status_code, []
        events = [json.loads(x[6:]) for x in response.text.splitlines() if x.startswith("data: ")]
        assert "PRIVATE" not in response.text
        return response.status_code, events

    yield send, calls, control, session, lambda: db.get_messages(cid)
    client.close()


@pytest.mark.parametrize("tier", ["yalin", "alaz", "kun"])
def test_stream_saved_model_matches_requested_tier(harness, tier):
    send, calls, control, session, rows = harness
    status, events = send(tier)
    assert status == 200 and events[-1]["type"] == "done", events[-2:]
    assert len(calls) == 1
    meta = rows()[-1]["meta"]
    assert meta["status"] == "completed" and meta["tier"] == tier
    assert meta["route_meta"]["usage"]["total_tokens"] == 42
    assert meta["route_meta"]["resolved_tier"] == tier
    assert meta["raw_model"] == events[-1]["payload"]["raw_model"]
    assert "PRIVATE" not in repr(rows())
    labels = [e["payload"]["label"] for e in events if e["type"] in ("step", "status")]
    assert sum("burs ve bütçe" in x.lower() for x in labels) >= 3
    assert "KişiselKod" not in repr(labels)
    assert len({x for x in labels}) >= 5
    prompt = calls[0]["system_instruction"]["parts"][0]["text"]
    assert {"yalin": "doğrudan sonucu", "alaz": "alternatifi", "kun": "karşı örneği"}[tier] in prompt


@pytest.mark.parametrize("fault", ["disconnect", "empty"])
def test_partial_or_empty_then_immediate_retry(harness, fault):
    send, calls, control, session, rows = harness
    control["fault"] = fault
    _, events = send("alaz")
    assert events[-1]["type"] == "error"
    assert rows()[-1]["meta"]["status"] == ("failed" if fault == "empty" else "interrupted")
    if fault == "disconnect":
        assert "Bütçe" in rows()[-1]["content"]
    control["fault"] = None
    assert send("alaz")[1][-1]["type"] == "done"
    assert rows()[-1]["meta"]["status"] == "completed"


def test_guest_and_invalid_tier_never_reach_model(harness):
    send, calls, control, session, rows = harness
    session.clear()
    assert send("kun")[0] == 401
    assert send("invalid")[0] == 422
    assert calls == [] and rows() == []


def test_successful_request_still_blocks_double_send(harness):
    send, calls, control, session, rows = harness
    assert send("alaz")[1][-1]["type"] == "done"
    assert send("alaz")[1][-1]["type"] == "error"
    assert len(calls) == 1 and len(rows()) == 2


def test_empty_answer_returns_guest_slot(harness):
    send, calls, control, session, rows = harness
    session.clear()
    control["fault"] = "empty"
    assert send("alaz")[1][-1]["type"] == "error"
    quota = main.GLOBAL_DYNAMIC_QUOTA
    assert quota.evaluate("guest", "alaz").remaining == 2
    control["fault"] = None
    assert send("alaz")[1][-1]["type"] == "done"
    assert quota.evaluate("guest", "alaz").remaining == 1
