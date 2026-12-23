import importlib.util
import io
import json
from pathlib import Path
import urllib.error
import urllib.request

import pytest

PATH = Path(__file__).resolve().parents[2] / "scripts" / "provider_acceptance.py"
SPEC = importlib.util.spec_from_file_location("provider_acceptance", PATH)
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)
SECRET = "fake-secret-for-tests"


def router():
    return probe.ModelRouter({"GROQ_API_KEY": SECRET + ",other-key", "NVIDIA_API_KEY": SECRET})


def finish(answer="4", complete=True):
    choice = {"delta": {"content": answer}}
    if complete:
        choice["finish_reason"] = "stop"
    return io.BytesIO(("data: " + json.dumps({"choices": [choice]}) + "\n").encode())


def test_dry_run_never_sends():
    out = probe.run(router(), transport=lambda *a, **k: pytest.fail("network"))
    assert out["requests"] == 0
    assert [r["status"] for r in out["tiers"]] == ["configured_not_tested"] * 3


def test_live_exact_caps_and_real_selection():
    calls = []
    def transport(req, timeout):
        data = json.loads(req.data)
        assert data["messages"] == probe.MESSAGES
        assert data["max_tokens"] == 128
        assert timeout <= 15
        calls.append(data["model"])
        return finish()
    out = probe.run(router(), live=True, transport=transport)
    assert calls == [r["model"] for r in out["tiers"]]
    assert len(set(calls)) == out["requests"] == 3
    assert all(r["status"] == "pass" for r in out["tiers"])
    assert SECRET not in json.dumps(out)


@pytest.mark.parametrize("answer,complete,status", [
    ("5", True, "unexpected_answer"), ("4", False, "provider_error"),
    (SECRET, True, "unexpected_answer"),
])
def test_response_requires_correct_completed_answer(answer, complete, status):
    out = probe.run(router(), live=True, transport=lambda *a, **k: finish(answer, complete))
    assert all(r["status"] == status for r in out["tiers"])
    assert SECRET not in json.dumps(out)


@pytest.mark.parametrize("code", [400, 401, 429])
def test_retries_cannot_send_another_request(code):
    calls = []
    def transport(req, timeout):
        calls.append(req)
        raise urllib.error.HTTPError(req.full_url, code, SECRET, {}, io.BytesIO(SECRET.encode()))
    out = probe.run(router(), live=True, transport=transport)
    assert len(calls) == out["requests"] <= 3
    assert all(r["status"] == "provider_error" and r["http_status"] == code for r in out["tiers"])
    assert SECRET not in json.dumps(out)


def test_gemini_uses_small_token_limit():
    rt = probe.ModelRouter({"GEMINI_API_KEY": SECRET})
    def transport(req, timeout):
        assert json.loads(req.data)["generationConfig"]["maxOutputTokens"] == 128
        chunk = {"candidates": [{"content": {"parts": [{"text": "4"}]}, "finishReason": "STOP"}]}
        return io.BytesIO(("data: " + json.dumps(chunk) + "\n").encode())
    out = probe.run(rt, live=True, transport=transport)
    assert [r["status"] for r in out["tiers"]] == ["pass", "pass", "not_configured"]
    assert out["requests"] == 2


def test_no_keys_no_requests():
    out = probe.run(probe.ModelRouter({}), live=True, transport=lambda *a, **k: pytest.fail("network"))
    assert out["requests"] == 0
    assert all(r["status"] == "not_configured" for r in out["tiers"])


@pytest.mark.parametrize("url", ["http://api.groq.com", "https://other.example", "https://user@api.groq.com",
                                 "https://api.groq.com:444"])
def test_no_credential_forwarding(url):
    guard = probe.OneRequest("groq", lambda *a, **k: pytest.fail("network"))
    with pytest.raises(probe.ProviderError):
        guard(urllib.request.Request(url, data=b'{"max_tokens":128}'), 15)
    assert guard.calls == 0


def test_no_redirect():
    assert probe.NoRedirect().redirect_request(None, None, 302, "", {}, "https://other.example") is None


def test_refuses_excess_output_budget():
    guard = probe.OneRequest("groq", lambda *a, **k: pytest.fail("network"))
    with pytest.raises(probe.ProviderError):
        guard(urllib.request.Request("https://api.groq.com", data=b'{"max_tokens":4096}'), 15)
    assert guard.calls == 0
