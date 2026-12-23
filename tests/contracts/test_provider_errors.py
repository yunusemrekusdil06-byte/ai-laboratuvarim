"""HTTP fault contracts for the real text providers and router, without live HTTP."""
import importlib
import io
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

SECRET = "synthetic-private-key-do-not-log"
KEY2 = "synthetic-second-key"
MESSAGES = [{"role": "user", "content": "Sentetik soru"}]
CATEGORIES = {401: "authentication", 403: "permission", 429: "rate_limit",
              503: "unavailable", 402: "billing"}


@pytest.fixture
def runtime(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "gokboru"))
    p = importlib.import_module("app.providers")
    monkeypatch.setattr(p, "load_all_env_keys", Mock(side_effect=AssertionError("real keys")))
    monkeypatch.setattr(p.urllib.request, "urlopen", Mock(side_effect=AssertionError("live HTTP")))
    rt = p.ModelRouter({"GEMINI_API_KEY": SECRET + "," + KEY2,
                        "GROQ_API_KEY": SECRET + "," + KEY2})
    return p, rt


def error(p, request, status):
    # Upstream errors can echo secrets, prompts or even claim a wrong error type.
    return p.urllib.error.HTTPError(request.full_url, status, SECRET,
                                    {"Retry-After": "120"},
                                    io.BytesIO((SECRET + " RESOURCE_EXHAUSTED").encode()))


def success(pid):
    data = ({"candidates": [{"content": {"parts": [{"text": "Sentetik"}]}, "finishReason": "STOP"}]}
            if pid == "gemini" else {"choices": [{"delta": {"content": "Sentetik"}, "finish_reason": "stop"}]})
    return io.BytesIO(("data: " + json.dumps(data) + "\n").encode())


@pytest.mark.parametrize("pid,model", [("gemini", "gemini-3.5-flash-lite"), ("groq", "qwen/qwen3.8-27b")])
@pytest.mark.parametrize("status", CATEGORIES)
def test_http_classification_preserves_code_and_hides_raw_body(runtime, monkeypatch, pid, model, status):
    p, rt = runtime
    prov = rt.providers[pid]
    requests = []

    def fail(request, **kwargs):
        requests.append(request)
        raise error(p, request, status)

    monkeypatch.setattr(p.urllib.request, "urlopen", fail)
    with pytest.raises(p.ProviderError) as caught:
        list(prov.stream_chat(MESSAGES, model=model))
    exc = caught.value
    assert exc.status_code == status
    assert exc.category == CATEGORIES[status]
    assert SECRET not in str(exc) and "RESOURCE_EXHAUSTED" not in str(exc)
    assert str(status) in str(exc)
    assert len(requests) == (2 if status == 401 else 1)
    if status in (401, 429):
        assert prov.key_pool.healthy_count() == 0
    else:
        assert prov.key_pool.healthy_count() == 2


def test_gemini_uses_header_not_url(runtime, monkeypatch):
    p, rt = runtime
    reqs = []
    def reply(request, **kw):
        reqs.append(request)
        return success("gemini")
    monkeypatch.setattr(p.urllib.request, "urlopen", reply)
    assert ("token", "Sentetik") in list(rt.gemini.stream_chat(MESSAGES, model="gemini-3.5-flash-lite"))
    assert len(reqs) == 1
    assert SECRET not in reqs[0].full_url and "key=" not in reqs[0].full_url
    assert {k.lower(): v for k, v in reqs[0].header_items()}["x-goog-api-key"] == SECRET


@pytest.mark.parametrize("pid,model", [("gemini", "gemini-3.5-flash-lite"), ("groq", "qwen/qwen3.8-27b")])
def test_only_auth_failed_key_excluded_and_other_key_can_work(runtime, monkeypatch, pid, model):
    p, rt = runtime
    prov = rt.providers[pid]
    calls = []
    def reply(request, **kw):
        headers = {k.lower(): v for k, v in request.header_items()}
        key = headers.get("x-goog-api-key") or headers.get("authorization", "").removeprefix("Bearer ")
        calls.append(key)
        if key == SECRET:
            raise error(p, request, 401)
        return success(pid)
    monkeypatch.setattr(p.urllib.request, "urlopen", reply)
    assert ("token", "Sentetik") in list(prov.stream_chat(MESSAGES, model=model))
    assert calls == [SECRET, KEY2]
    assert prov.key_pool.iter_keys() == [KEY2]


@pytest.mark.parametrize("pid,model", [("gemini", "gemini-3.5-flash-lite"), ("groq", "qwen/qwen3.8-27b")])
def test_rate_limit_honors_retry_after_without_key_rotation(runtime, monkeypatch, pid, model):
    p, rt = runtime
    prov = rt.providers[pid]
    clock = [100.0]
    monkeypatch.setattr(p.time, "monotonic", lambda: clock[0])
    calls = []
    def fail(request, **kw):
        calls.append(request)
        raise error(p, request, 429)
    monkeypatch.setattr(p.urllib.request, "urlopen", fail)
    for now in (100.0, 219.0):
        clock[0] = now
        with pytest.raises(p.ProviderError) as caught:
            list(prov.stream_chat(MESSAGES, model=model))
        assert caught.value.status_code == 429
    assert len(calls) == 1
    assert prov.key_pool.iter_keys() == []
    clock[0] = 220.0
    assert len(prov.key_pool.iter_keys()) == 2


def test_router_metadata_and_final_error_are_sanitized(runtime, monkeypatch):
    p, rt = runtime
    def reply(request, **kw):
        if "groq.com" in request.full_url:
            raise error(p, request, 403)
        return success("gemini")
    monkeypatch.setattr(p.urllib.request, "urlopen", reply)
    events = list(rt.stream_smart(MESSAGES, tier="yalin"))
    details = dict(events)["route_meta"]["failure_details"]
    assert details == [{"provider": "groq", "model": "qwen/qwen3.8-27b",
                        "status_code": 403, "category": "permission"}]
    assert SECRET not in repr(events) and "RESOURCE_EXHAUSTED" not in repr(events)

    def fail(request, **kw):
        raise error(p, request, 503 if "groq.com" in request.full_url else 401)
    monkeypatch.setattr(p.urllib.request, "urlopen", fail)
    with pytest.raises(p.ProviderRoutingError) as caught:
        list(rt.stream_smart(MESSAGES, tier="yalin"))
    assert [item["status_code"] for item in caught.value.failures] == [503, 401]
    assert SECRET not in str(caught.value)


def test_transport_exception_cannot_leak_raw_data(runtime, monkeypatch):
    p, rt = runtime
    monkeypatch.setattr(p.urllib.request, "urlopen", Mock(side_effect=OSError(SECRET)))
    with pytest.raises(p.ProviderError) as caught:
        list(rt.gemini.stream_chat(MESSAGES, model="gemini-3.5-flash-lite"))
    assert caught.value.category == "transport"
    assert SECRET not in str(caught.value)


@pytest.mark.parametrize("pid,model", [("gemini", "gemini-3.5-flash-lite"), ("groq", "openai/gpt-oss-120b")])
def test_request_parameter_compatibility_retry_is_preserved(runtime, monkeypatch, pid, model):
    p, rt = runtime
    reqs = []
    def reply(request, **kw):
        reqs.append(request)
        if len(reqs) == 1:
            raise p.urllib.error.HTTPError(request.full_url, 400, "synthetic", {},
                                           io.BytesIO(b"thinking configuration rejected"))
        return success(pid)
    monkeypatch.setattr(p.urllib.request, "urlopen", reply)
    assert ("token", "Sentetik") in list(rt.providers[pid].stream_chat(
        MESSAGES, model=model, enable_thinking=True, thinking_budget=100))
    assert len(reqs) == 2
    assert rt.providers[pid].key_pool.healthy_count() == 2


def test_retry_after_http_date(runtime, monkeypatch):
    p, rt = runtime
    clock = [100.0]
    monkeypatch.setattr(p.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(p.time, "time", lambda: 1000.0)
    def fail(request, **kw):
        raise p.urllib.error.HTTPError(request.full_url, 429, "synthetic",
                                        {"Retry-After": "Thu, 01 Jan 1970 00:18:40 GMT"}, io.BytesIO())
    monkeypatch.setattr(p.urllib.request, "urlopen", fail)
    with pytest.raises(p.ProviderError):
        list(rt.groq.stream_chat(MESSAGES, model="qwen/qwen3.8-27b"))
    clock[0] = 219.0
    assert rt.groq.key_pool.get_key() == ""
    clock[0] = 220.0
    assert rt.groq.key_pool.healthy_count() == 2


def test_partial_response_is_not_success_and_other_model_not_called(runtime, monkeypatch):
    p, rt = runtime
    requests = []
    class Interrupted(io.BytesIO):
        def __iter__(self):
            yield b'data: {"choices": [{"delta": {"content": "Sentetik parcali"}}]}\n'
            raise OSError(SECRET)
    def reply(request, **kw):
        requests.append(request)
        return Interrupted()
    monkeypatch.setattr(p.urllib.request, "urlopen", reply)
    got = []
    with pytest.raises(p.ProviderRoutingError) as caught:
        for event in rt.stream_smart(MESSAGES, tier="yalin"):
            got.append(event)
    assert ("token", "Sentetik parcali") in got
    assert len(requests) == 1
    assert not any(kind == "route_meta" for kind, _ in got)
    assert rt.last_route_meta == {}
    assert SECRET not in str(caught.value)


def test_router_sanitizes_arbitrary_provider_exception(runtime, monkeypatch):
    p, rt = runtime
    monkeypatch.setattr(rt.groq, "stream_chat", Mock(side_effect=p.ProviderError(SECRET, 403)))
    monkeypatch.setattr(rt.gemini, "stream_chat", Mock(return_value=iter([("token", "Sentetik")])))
    events = list(rt.stream_smart(MESSAGES, tier="yalin"))
    assert SECRET not in repr(events)
    assert dict(events)["route_meta"]["failure_details"][0]["category"] == "permission"


def response_frames(*chunks):
    return io.BytesIO(b"".join(
        b"data: " + (chunk if isinstance(chunk, bytes) else json.dumps(chunk).encode()) + b"\n\n"
        for chunk in chunks
    ))


def token_chunk(pid, text="Yarım"):
    return ({"candidates": [{"content": {"parts": [{"text": text}]}}]}
            if pid == "gemini" else {"choices": [{"delta": {"content": text}}]})


def finish_chunk(pid, reason):
    return ({"candidates": [{"finishReason": reason}]}
            if pid == "gemini" else {"choices": [{"finish_reason": reason, "delta": {}}]})


@pytest.mark.parametrize("pid,model,stop", [
    ("gemini", "gemini-3.5-flash-lite", "STOP"),
    ("groq", "qwen/qwen3.8-27b", "stop")])
def test_provider_explicit_completion_and_usage(runtime, monkeypatch, pid, model, stop):
    p, rt = runtime
    usage = ({"usageMetadata": {"candidatesTokenCount": 7}} if pid == "gemini"
             else {"usage": {"completion_tokens": 7}, "choices": []})
    monkeypatch.setattr(p.urllib.request, "urlopen", lambda *a, **k:
                        response_frames(token_chunk(pid), finish_chunk(pid, stop), usage))
    assert list(rt.providers[pid].stream_chat(MESSAGES, model=model)) == [
        ("token", "Yarım"), ("usage", {"thought_tokens": 0, "output_tokens": 7})]


@pytest.mark.parametrize("pid,model", [
    ("gemini", "gemini-3.5-flash-lite"), ("groq", "qwen/qwen3.8-27b")])
@pytest.mark.parametrize("failure", ["eof", "malformed", "embedded_error", "limit", "post_stop"])
def test_provider_never_accepts_partial_stream(runtime, monkeypatch, pid, model, failure):
    p, rt = runtime
    tail = {
        "eof": [],
        "malformed": [b'{"broken":'],
        "embedded_error": [{"error": {"message": SECRET}}],
        "limit": [finish_chunk(pid, "MAX_TOKENS" if pid == "gemini" else "length")],
        "post_stop": [finish_chunk(pid, "STOP" if pid == "gemini" else "stop"), token_chunk(pid)],
    }[failure]
    monkeypatch.setattr(p.urllib.request, "urlopen", lambda *a, **k:
                        response_frames(token_chunk(pid), *tail))
    stream = rt.providers[pid].stream_chat(MESSAGES, model=model)
    assert next(stream) == ("token", "Yarım")
    with pytest.raises(p.ProviderError) as caught:
        list(stream)
    assert caught.value.status_code == 0
    assert SECRET not in str(caught.value)


def test_done_marker_compatible_but_not_gemini_stop(runtime, monkeypatch):
    p, rt = runtime
    monkeypatch.setattr(p.urllib.request, "urlopen", lambda *a, **k:
                        response_frames(token_chunk("groq"), b"[DONE]"))
    assert list(rt.groq.stream_chat(MESSAGES, model="qwen/qwen3.8-27b")) == [("token", "Yarım")]
    monkeypatch.setattr(p.urllib.request, "urlopen", lambda *a, **k:
                        response_frames(token_chunk("gemini"), b"[DONE]"))
    with pytest.raises(p.ProviderError):
        list(rt.gemini.stream_chat(MESSAGES, model="gemini-3.5-flash-lite"))


def test_real_adapter_truncated_reply_never_falls_back(runtime, monkeypatch):
    p, rt = runtime
    calls = []
    def reply(request, **kwargs):
        calls.append(request)
        return response_frames(token_chunk("groq"))
    monkeypatch.setattr(p.urllib.request, "urlopen", reply)
    events = []
    with pytest.raises(p.ProviderRoutingError):
        for event in rt.stream_smart(MESSAGES, tier="yalin"):
            events.append(event)
    assert len(calls) == 1
    assert ("token", "Yarım") in events
    assert not any(kind in ("route_meta", "fallback") for kind, _ in events)


@pytest.mark.parametrize("pid,model", [
    ("gemini", "gemini-3.5-flash-lite"), ("groq", "qwen/qwen3.8-27b")])
@pytest.mark.parametrize("failure,status", [("transport", 0), ("malformed", 0), ("empty", 204)])
def test_non_auth_failure_does_not_repeat_generation_with_another_key(runtime, monkeypatch, pid, model, failure, status):
    p, rt = runtime
    calls = []

    def reply(request, **kw):
        calls.append(request)
        if failure == "transport":
            raise OSError(SECRET)
        if failure == "malformed":
            return response_frames(b'{"broken":')
        return response_frames(finish_chunk(pid, "STOP" if pid == "gemini" else "stop"))

    monkeypatch.setattr(p.urllib.request, "urlopen", reply)
    with pytest.raises(p.ProviderError) as caught:
        list(rt.providers[pid].stream_chat(MESSAGES, model=model))
    assert caught.value.status_code == status
    assert len(calls) == 1
    assert rt.providers[pid].key_pool.healthy_count() == 2
    assert SECRET not in str(caught.value)


@pytest.mark.parametrize("format,pid,model", [
    ("gemini", "gemini", "gemini-3.5-flash-lite"),
    ("reasoning", "groq", "qwen/qwen3.8-27b"),
    ("inline_split", "groq", "qwen/qwen3.8-27b"),
    ("inline_closed", "groq", "qwen/qwen3.8-27b"),
])
@pytest.mark.parametrize("over_limit", [False, True])
def test_thought_char_limit_all_supported_formats(runtime, monkeypatch, format, pid, model, over_limit):
    p, rt = runtime
    calls = []
    first, second = "abc", "defg" if over_limit else "def"
    if format == "gemini":
        chunks = [{"candidates": [{"content": {"parts": [{"thought": True, "text": text}]}}]}
                  for text in (first, second)]
    elif format == "reasoning":
        chunks = [{"choices": [{"delta": {"reasoning_content": text}}]} for text in (first, second)]
    elif format == "inline_split":
        chunks = [token_chunk(pid, "<think>" + first), token_chunk(pid, second), token_chunk(pid, "</think>")]
    else:
        chunks = [token_chunk(pid, "<think>" + first), token_chunk(pid, second + "</think>")]
    chunks += [token_chunk(pid, "Sonuç"), finish_chunk(pid, "STOP" if pid == "gemini" else "stop")]

    def reply(request, **kw):
        calls.append(request)
        return response_frames(*chunks)

    monkeypatch.setattr(p.urllib.request, "urlopen", reply)
    stream = rt.providers[pid].stream_chat(MESSAGES, model=model,
                  enable_thinking=True, max_thought_chars=6, max_thought_sec=0)
    if over_limit:
        with pytest.raises(p.ProviderError) as caught:
            list(stream)
        assert caught.value.status_code == 499
    else:
        assert ("token", "Sonuç") in list(stream)
    assert len(calls) == 1
    assert rt.providers[pid].key_pool.healthy_count() == 2
