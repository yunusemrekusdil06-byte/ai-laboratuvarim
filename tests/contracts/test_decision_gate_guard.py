"""Decision API contracts: synthetic credentials and in-memory HTTP only."""
import importlib
import io
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

KEY1 = "synthetic-private-key-1"
KEY2 = "synthetic-private-key-2"
QUESTIONS = {"need_web": "web?", "need_chart": "chart?"}


@pytest.fixture
def runtime(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "gokboru"))
    p = importlib.import_module("app.providers")
    dg = importlib.import_module("app.decision_gate")
    core = importlib.import_module("app.agent_core")
    monkeypatch.setattr(dg, "load_all_env_keys", Mock(side_effect=AssertionError("real keys")))
    monkeypatch.setattr(p, "load_all_env_keys", Mock(side_effect=AssertionError("real keys")))
    monkeypatch.setattr(p.urllib.request, "urlopen", Mock(side_effect=AssertionError("network")))
    return p, dg, core


def response(scores=None):
    scores = {"need_web": 0.9, "need_chart": 0.1} if scores is None else scores
    return io.BytesIO(json.dumps({"answers": {key: {"noul": val} for key, val in scores.items()},
                                  "usage": {"total_input_tokens": 19}}).encode())


def failure(p, req, status):
    return p.urllib.error.HTTPError(req.full_url, status, KEY1, {"Retry-After": "120"},
                                    io.BytesIO(KEY1.encode()))


@pytest.mark.parametrize("status", [402, 403, 429, 503])
def test_http_failure_is_sanitized_and_not_retried(runtime, monkeypatch, status):
    p, dg, _ = runtime
    gate = dg.GeminiDecisionGate(raw_api_keys=KEY1 + "," + KEY2)
    calls = []
    def reply(req, **kw):
        calls.append(req)
        raise failure(p, req, status)
    monkeypatch.setattr(p.urllib.request, "urlopen", reply)
    result = gate.evaluate("Sentetik", QUESTIONS)
    assert not result.ok
    assert KEY1 not in result.error and KEY2 not in result.error
    assert str(status) in result.error
    assert len(calls) == 1


def test_transport_failure_is_sanitized_and_not_retried(runtime, monkeypatch):
    p, dg, _ = runtime
    gate = dg.GeminiDecisionGate(raw_api_keys=KEY1 + "," + KEY2)
    opener = Mock(side_effect=OSError(KEY1))
    monkeypatch.setattr(p.urllib.request, "urlopen", opener)
    result = gate.evaluate("Sentetik", QUESTIONS)
    assert not result.ok and KEY1 not in result.error
    assert opener.call_count == 1


def test_auth_failure_rotates_only_rejected_credential(runtime, monkeypatch):
    p, dg, _ = runtime
    gate = dg.GeminiDecisionGate(raw_api_keys=KEY1 + "," + KEY2)
    calls = []
    def reply(req, **kw):
        key = dict((k.lower(), v) for k, v in req.header_items())["x-goog-api-key"]
        calls.append(key)
        assert key not in req.full_url
        if key == KEY1:
            raise failure(p, req, 401)
        return response()
    monkeypatch.setattr(p.urllib.request, "urlopen", reply)
    for _ in range(2):
        result = gate.evaluate("Sentetik", QUESTIONS)
        assert result.ok and result.yes("need_web") and result.input_tokens == 19
    assert calls == [KEY1, KEY2, KEY2]


def test_agent_gate_and_gemini_share_rate_limit_in_both_directions(runtime, monkeypatch):
    p, _, core = runtime
    router = p.ModelRouter({"GEMINI_API_KEY": KEY1 + "," + KEY2})
    gate = core.GokboruAgent(db=Mock(), router=router).decision_gate
    clock = [100.0]
    monkeypatch.setattr(p.time, "monotonic", lambda: clock[0])
    calls = []
    def reply(req, **kw):
        calls.append(req)
        raise failure(p, req, 429)
    monkeypatch.setattr(p.urllib.request, "urlopen", reply)
    assert not gate.evaluate("Sentetik", QUESTIONS).ok
    with pytest.raises(p.ProviderError) as exc:
        list(router.gemini.stream_chat([{"role": "user", "content": "Sentetik"}], model="gemini-3.5-flash-lite"))
    assert exc.value.status_code == 429
    clock[0] = 219.0
    assert not gate.evaluate("Sentetik", QUESTIONS).ok
    assert len(calls) == 1
    clock[0] = 220.0
    with pytest.raises(p.ProviderError):
        list(router.gemini.stream_chat([{"role": "user", "content": "Sentetik"}], model="gemini-3.5-flash-lite"))
    assert not gate.evaluate("Sentetik", QUESTIONS).ok
    assert len(calls) == 2


@pytest.mark.parametrize("scores", [
    {"need_web": 2, "need_chart": 0.1},
    {"need_web": float("nan"), "need_chart": 0.1},
    {"need_web": True, "need_chart": 0.1},
    {"need_web": 0.9},
    {"need_web": 0.9, "need_chart": "bad"},
])
def test_invalid_or_incomplete_scores_fail_closed(runtime, monkeypatch, scores):
    p, dg, _ = runtime
    gate = dg.GeminiDecisionGate(raw_api_keys=KEY1 + "," + KEY2)
    opener = Mock(side_effect=lambda *a, **kw: response(scores))
    monkeypatch.setattr(p.urllib.request, "urlopen", opener)
    res = gate.evaluate("Sentetik", QUESTIONS)
    assert not res.ok and res.scores == {}
    assert opener.call_count == 1


def test_valid_scores_only_return_requested_questions(runtime, monkeypatch):
    p, dg, _ = runtime
    gate = dg.GeminiDecisionGate(raw_api_keys=KEY1)
    monkeypatch.setattr(p.urllib.request, "urlopen", lambda *a, **kw:
                        response({"need_web": 0.9, "need_chart": 0.1, "need_market": 1}))
    res = gate.evaluate("Sentetik", QUESTIONS)
    assert res.ok and res.scores == {"need_web": 0.9, "need_chart": 0.1}
    assert not res.yes("need_market")


def test_zero_scores_valid_and_disabled_gate_never_calls_api(runtime, monkeypatch):
    p, dg, _ = runtime
    opener = Mock(side_effect=lambda *a, **kw: response({"need_web": 0, "need_chart": 0}))
    monkeypatch.setattr(p.urllib.request, "urlopen", opener)
    off = dg.GeminiDecisionGate(raw_api_keys="test,dummy,none")
    assert not off.enabled and not off.evaluate("Sentetik", QUESTIONS).ok
    opener.assert_not_called()
    gate = dg.GeminiDecisionGate(raw_api_keys=KEY1)
    result = gate.evaluate("Sentetik", QUESTIONS)
    assert result.ok and not result.yes("need_web")
    assert opener.call_count == 1


def test_malformed_json_returns_safe_failure_once(runtime, monkeypatch):
    p, dg, _ = runtime
    gate = dg.GeminiDecisionGate(raw_api_keys=KEY1 + "," + KEY2)
    opener = Mock(side_effect=lambda *a, **kw: io.BytesIO((KEY1 + " broken").encode()))
    monkeypatch.setattr(p.urllib.request, "urlopen", opener)
    res = gate.evaluate("Sentetik", QUESTIONS)
    assert not res.ok and KEY1 not in res.error
    assert opener.call_count == 1


def test_incomplete_memory_decision_preserves_local_fallback(runtime, monkeypatch):
    p, dg, _ = runtime
    gate = dg.GeminiDecisionGate(raw_api_keys=KEY1)
    memories = [{"topic": "Sentetik A", "content": "A"}, {"topic": "Sentetik B", "content": "B"}]
    monkeypatch.setattr(p.urllib.request, "urlopen", lambda *a, **kw: response({"mem_0": 0.9}))
    kept, res = gate.filter_memories("Sentetik", memories)
    assert not res.ok
    assert kept == memories
    assert all("_decision_score" not in item for item in kept)
