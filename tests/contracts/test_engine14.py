"""Paket 14: real routing and adapter code, deterministic provider frames, no keys."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
import json
import sys
import threading
import urllib.error

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "gokboru"))
from app import providers as P
from app.engine_usage import usage_record
from app.quota_guard import DualAxisQuotaGuard, ProviderCircuitBreaker, QuotaLimits

MESSAGES = [{"role": "user", "content": "Örnek metin"}]


@pytest.fixture
def router(monkeypatch):
    monkeypatch.setattr(P, "GLOBAL_QUOTA_GUARD", DualAxisQuotaGuard())
    monkeypatch.setattr(P, "GLOBAL_CIRCUIT_BREAKER", ProviderCircuitBreaker())
    monkeypatch.setattr(P, "open_pooled_stream", lambda *a, **k: pytest.fail("Unexpected network"))
    return P.ModelRouter({p + "_API_KEY": "fixture" for p in
                          ("GEMINI", "GROQ", "NVIDIA", "OPENROUTER", "SAMBANOVA", "MISTRAL", "NOVITA")})


@pytest.mark.parametrize("tier", ["yalin", "alaz", "kun"])
@pytest.mark.parametrize("task", ["general", "econ", "code", "pdf", "vision"])
def test_plans_respect_capabilities(router, tier, task):
    mime = {"pdf": "application/pdf", "vision": "image/png"}.get(task)
    chain = router.plan_candidate_chain(MESSAGES, tier=tier, task_type=task,
                                        attachments=[P.AttachmentPart(mime, b"x")] if mime else None)
    assert chain
    for pid, model in chain:
        assert P.resolve_effective_tier(tier, model) == (tier, False)
        if tier == "kun":
            assert not any(x in model.lower() for x in ("lite", "instant", "lightning", "gpt-oss"))
    assert len(chain) == len(set(chain))


@pytest.mark.parametrize("tier,selection", [
    ("kun", "groq/openai/gpt-oss-120b"), ("kun", "gemini/gemini-3.5-flash-lite"),
    ("alaz", "gemini/gemini-3.5-flash-lite"), ("kun", "nvidia/nvidia/nemotron-3.5-lightning-30b-a3b"),
    ("kun", "gemini/gemma-4-31b-it"), ("kun", "mistral"),
])
def test_manual_selection_cannot_bypass_quality(router, tier, selection):
    with pytest.raises(ValueError):
        router.validate_model_override(tier, selection)
    assert all(tier not in row.get("tiers", []) for row in router.list_available_models()
               if row["id"] == selection)


def test_unknown_model_cannot_claim_kun():
    assert P.resolve_effective_tier("kun", "future-small-model")[1]


def test_atomic_admission_and_reconciliation():
    guard = DualAxisQuotaGuard({"p": QuotaLimits(5, 100, 6)})
    with ThreadPoolExecutor(16) as pool:
        accepted = list(pool.map(lambda _: guard.reserve("p", 20, now=1), range(64)))
    tickets = [x for x in accepted if x is not None]
    assert len(tickets) == 5
    guard.reconcile("p", tickets[1], 70)
    assert sum(x[1] for x in guard._minute_events["p"]) == 150
    assert guard.reserve("p", 100, now=62)
    guard.reconcile("p", tickets[0], 1)
    assert not guard.can_consume("p", 1, now=123)[0]
    assert guard.reserve("p", 1, now=90000)


@pytest.mark.parametrize("pid,counts", [
    ("gemini", {"promptTokenCount": 12, "candidatesTokenCount": 20, "thoughtsTokenCount": 5}),
    ("groq", {"prompt_tokens": 12, "completion_tokens": 25, "completion_tokens_details": {"reasoning_tokens": 5}}),
])
def test_billing_counts_reasoning_once(monkeypatch, pid, counts):
    monkeypatch.setenv("GOKBORU_USD_PER_MILLION", json.dumps({pid + "/m": {"input": 1, "output": 2}}))
    result = usage_record(pid, "m", counts)
    assert result["total_tokens"] == 37 and result["estimated_usd"] == pytest.approx(.000062)
    assert usage_record(pid, "unknown", counts)["estimated_usd"] is None
    assert usage_record(pid, "m", {})["estimated_usd"] is None
    monkeypatch.setenv("GOKBORU_USD_PER_MILLION", "malformed")
    assert usage_record(pid, "m", counts)["estimated_usd"] is None


def _frame(obj):
    return ("data: " + json.dumps(obj) + "\n\n").encode()


def _answer(pid, text, reason=None):
    if pid == "gemini":
        return _frame({"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": reason}]})
    return _frame({"choices": [{"delta": {"content": text}, "finish_reason": reason}]})


@pytest.mark.parametrize("pid", ["gemini", "groq"])
@pytest.mark.parametrize("fault", ["eof", "timeout", "truncated", "server_error", "malformed"])
def test_interrupted_answer_never_spliced_or_marked_success(router, monkeypatch, pid, fault):
    calls = []

    def lines():
        yield _answer(pid, "Yarım")
        if fault == "timeout":
            raise TimeoutError("fixture")
        if fault == "truncated":
            yield _answer(pid, "", "MAX_TOKENS" if pid == "gemini" else "length")
        if fault == "server_error":
            yield _frame({"error": {"message": "fixture"}})
        if fault == "malformed":
            yield b"data: {broken"

    @contextmanager
    def fake(url, **kwargs):
        calls.append(url)
        yield lines()

    monkeypatch.setattr(P, "open_pooled_stream", fake)
    events = []
    with pytest.raises(P.ProviderError, match="kesildi"):
        for item in router.stream_smart(MESSAGES, tier="alaz", model_override=pid):
            events.append(item)
    assert len(calls) == 1 and ("token", "Yarım") in events
    assert not any(t in ("fallback", "route_meta") for t, _ in events)


@pytest.mark.parametrize("tier,level", [("yalin", None), ("alaz", "MEDIUM"), ("kun", "HIGH")])
def test_gemini_wire_levels_and_private_parts(router, monkeypatch, tier, level):
    sent = []

    @contextmanager
    def fake(url, **kwargs):
        sent.append(json.loads(kwargs["data"])["generationConfig"])
        yield [_frame({"candidates": [{"content": {"parts": [{"thought": True, "text": "PRIVATE"}]}}]}),
               _answer("gemini", "Yanıt", "STOP"),
               _frame({"usageMetadata": {"promptTokenCount": 12, "candidatesTokenCount": 5,
                                         "thoughtsTokenCount": 2, "totalTokenCount": 19}})]

    monkeypatch.setattr(P, "open_pooled_stream", fake)
    events = list(router.stream_smart(MESSAGES, tier=tier, model_override="gemini"))
    assert sent[0].get("thinkingConfig", {}).get("thinkingLevel") == level
    assert "PRIVATE" not in repr(events)
    assert events[-1][1]["usage"]["total_tokens"] == 19
    assert P.GLOBAL_QUOTA_GUARD._minute_events["gemini"][-1][1] == 19


def test_split_private_tags_and_usage_trailer(router, monkeypatch):
    @contextmanager
    def fake(url, **kwargs):
        yield [_answer("groq", fragment) for fragment in
               ("<thi", "nk>PRI", "VATE</thin", "k>Son", "uç", "<think>x</think>!")] + [
                 _answer("groq", "", "stop"),
                 _frame({"choices": [], "usage": {"prompt_tokens": 9, "completion_tokens": 11}}),
                 b"data: [DONE]"]

    monkeypatch.setattr(P, "open_pooled_stream", fake)
    events = list(router.stream_smart(MESSAGES, tier="alaz", model_override="groq"))
    assert "".join(value for kind, value in events if kind == "token") == "Sonuç!"
    assert "PRIVATE" not in repr(events)
    assert events[-1][1]["usage"]["total_tokens"] == 20


def test_long_kun_success_does_not_trip_breaker(router, monkeypatch):
    clock = [1.0]
    monkeypatch.setattr(P, "time", type("Clock", (), {"monotonic": lambda: clock[0]}))

    def delayed(**kwargs):
        assert kwargs["max_thought_sec"] >= 300
        clock[0] += 270
        yield "token", "Sonuç"

    monkeypatch.setattr(router.gemini, "stream_chat", delayed)
    for _ in range(3):
        assert list(router.stream_smart(MESSAGES, tier="kun", model_override="gemini"))[-1][1]["provider"] == "gemini"


def test_rate_limit_then_same_tier_alternative(router, monkeypatch):
    @contextmanager
    def fake(url, **kwargs):
        if "googleapis" in url:
            raise urllib.error.HTTPError(url, 429, "fixture", {}, None)
        yield [_answer("openrouter", "Sonuç", "stop")]

    monkeypatch.setattr(P, "open_pooled_stream", fake)
    events = list(router.stream_smart(MESSAGES, tier="kun", model_override="gemini"))
    assert sum(kind == "fallback" for kind, _ in events) == 1
    meta = events[-1][1]
    assert meta["resolved_tier"] == "kun" and meta["attempts"] == 2
    assert len(P.GLOBAL_QUOTA_GUARD._day_events["gemini"]) == 1


def test_two_threads_keep_route_receipts_separate(router, monkeypatch):
    rendezvous = threading.Barrier(2)

    def finish(pid):
        list(router.stream_smart(MESSAGES, tier="alaz", model_override=pid))
        rendezvous.wait(timeout=4)
        return router.last_route_meta["provider"]

    for pid in ("gemini", "groq"):
        monkeypatch.setattr(router.providers[pid], "stream_chat", lambda **kw: iter([("token", "OK")]))
    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(finish, ["gemini", "groq"])) == ["gemini", "groq"]


def test_capacity_mirrors_dispatch_and_no_key_multiplier():
    from app.dynamic_quota import DynamicQuotaEngine
    engine = DynamicQuotaEngine()
    assert engine.compute_tier_capacity("kun", {"groq": 1, "mistral": 1}) == 0
    assert engine.compute_tier_capacity("kun", {"nvidia": 1}) > 0
    assert engine.compute_tier_capacity("kun", {"gemini": 1}) > 0
    assert engine.compute_tier_capacity("kun", {"gemini": 1}) == engine.compute_tier_capacity("kun", {"gemini": 4})
    assert engine._registered_premium_cap({}) == 0


def test_cooling_keys_not_reused():
    keys = P.ApiKeyPool("fixture")
    keys.mark_rate_limited("fixture", 60)
    assert not keys.iter_keys()


def test_no_retry_without_reasoning_controls(router, monkeypatch):
    attempts = []

    @contextmanager
    def reject(url, **kwargs):
        attempts.append((url, json.loads(kwargs["data"])))
        raise urllib.error.HTTPError(url, 400, "thinking", {}, None)
        yield []

    monkeypatch.setattr(P, "open_pooled_stream", reject)
    router.providers = {"gemini": router.gemini}
    with pytest.raises(P.ProviderError):
        list(router.stream_smart(MESSAGES, tier="kun"))
    expected = router.plan_candidate_chain(MESSAGES, tier="kun")
    assert len(attempts) == len(expected) == 2
    assert len({url for url, _ in attempts}) == len(attempts)
    assert all(body["generationConfig"]["thinkingConfig"]["thinkingLevel"] == "HIGH"
               for _, body in attempts)


@pytest.mark.parametrize("offset", range(1, 24))
def test_split_reasoning_frame_boundaries(offset):
    text = "<think>private</think>ok"
    stream = P._TaggedStream()
    parts = list(stream.feed(text[:offset])) + list(stream.feed(text[offset:]))
    assert "".join(content for private, content in parts if not private) == "ok"


def test_blocked_explicit_selection_does_not_silently_change(router):
    cb = P.GLOBAL_CIRCUIT_BREAKER
    for _ in range(2):
        cb.record_failure("gemini/gemini-3-flash-preview", "unavailable")
    with pytest.raises(P.ProviderError):
        list(router.stream_smart(MESSAGES, tier="alaz", model_override="gemini"))


def test_every_provider_down_is_bounded(router, monkeypatch):
    calls = []
    def fail(**kwargs):
        calls.append(kwargs["model"])
        raise P.ProviderError("user-specific error must stay private", 503)

    for provider in router.providers.values():
        monkeypatch.setattr(provider, "stream_chat", fail)
    events = []
    with pytest.raises(P.ProviderError):
        for item in router.stream_smart(MESSAGES, tier="kun"):
            events.append(item)
    assert 1 <= len(calls) <= 3
    assert all(not P.resolve_effective_tier("kun", name)[1] for name in calls)
    assert "user-specific" not in repr(events)


@pytest.mark.parametrize("pid", ["gemini", "openrouter"])
def test_deep_call_rejects_lite_provider_response(router, monkeypatch, pid):
    @contextmanager
    def wrong_model(url, **kwargs):
        field = "modelVersion" if pid == "gemini" else "model"
        yield [_frame({field: "gemini-3.5-flash-lite"}), _answer(pid, "wrong", "STOP" if pid == "gemini" else "stop")]
    monkeypatch.setattr(P, "open_pooled_stream", wrong_model)
    router.providers = {pid: router.providers[pid]}
    events = []
    with pytest.raises(P.ProviderError):
        for ev in router.stream_smart(MESSAGES, tier="kun"):
            events.append(ev)
    assert not any(kind in ("token", "route_meta") for kind, _ in events)


def test_kun_accepts_dated_revision_and_reports_it(router, monkeypatch):
    @contextmanager
    def revision(url, **kwargs):
        yield [_frame({"modelVersion": "gemini-helium-2026-01-01"}),
               _answer("gemini", "ok", "STOP")]
    monkeypatch.setattr(P, "open_pooled_stream", revision)
    events = list(router.stream_smart(MESSAGES, tier="kun", model_override="gemini"))
    assert events[-1][1]["usage"]["reported_model"] == "gemini-helium-2026-01-01"


@pytest.mark.parametrize("pid", ["gemini", "nvidia", "groq", "openrouter"])
def test_probe_preflight_and_single_dispatch(router, monkeypatch, capsys, pid):
    from scripts import verify_engine14 as probe
    calls = []
    targets = probe.TARGETS[pid]
    expected_caps = ({"yalin": 1024, "alaz": 2048} if pid == "groq" else
                     {"yalin": 256, "alaz": 1024, "kun": 4096})
    if pid in ("gemini", "nvidia"):
        expected_caps["yalin"] = 1024
    monkeypatch.setenv("GOKBORU_TEST_" + pid.upper() + "_API_KEY", "fixture")

    @contextmanager
    def fake(url, **kwargs):
        body = json.loads(kwargs["data"])
        tier = list(targets)[len(calls)]
        calls.append(tier)
        if pid == "gemini":
            wire = P.GeminiProvider.wire_model(targets[tier])
            assert f"/models/{wire}:" in url
            cfg = body["generationConfig"]
            assert cfg["maxOutputTokens"] == expected_caps[tier]
            if tier == "kun":
                assert wire == "gemini-helium"
                assert cfg["thinkingConfig"] == {"thinkingLevel": "HIGH"}
                assert kwargs["read_timeout"] == 310
            yield [_frame({"modelVersion": wire}), _answer(pid, "ok", "STOP")]
        else:
            assert body["model"] == targets[tier]
            assert body["max_tokens"] == expected_caps[tier]
            if pid == "nvidia":
                assert body["chat_template_kwargs"]["enable_thinking"] == (tier != "yalin")
            if pid == "openrouter" and tier == "kun":
                assert body["reasoning"] == {"effort": "high", "exclude": True}
            yield [_frame({"model": body["model"], "choices": []}), _answer(pid, "ok", "stop")]

    monkeypatch.setattr(P, "open_pooled_stream", fake)
    probe.run(provider=pid)
    assert calls == []
    capsys.readouterr()
    probe.run(live=True, provider=pid)
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert {r["tier"]: r["cap"] for r in rows} == expected_caps
    assert calls == list(targets) == [r["routed_tier"] for r in rows]
    assert all(r["answer"] == "ok" and r["seconds"] >= r["first_token_seconds"] for r in rows)


@pytest.mark.parametrize("fault", ["wrong", "absent", "rate", "bad_payload", "denied"])
def test_probe_failure_stops_without_second_call(router, monkeypatch, capsys, fault):
    from scripts import verify_engine14 as probe
    calls = []
    monkeypatch.setenv("GOKBORU_TEST_GEMINI_API_KEY", "AQ.fixture")

    @contextmanager
    def fake(url, **kwargs):
        calls.append(url)
        if fault in ("rate", "bad_payload", "denied"):
            code = {"rate": 429, "bad_payload": 400, "denied": 403}[fault]
            raise urllib.error.HTTPError(url, code, "thinking", {}, None)
        yield [_frame({"modelVersion": "wrong-model" if fault == "wrong" else None}),
               _answer("gemini", "unverified", "STOP")]

    monkeypatch.setattr(P, "open_pooled_stream", fake)
    with pytest.raises(SystemExit, match="durduruldu"):
        probe.run(live=True)
    assert len(calls) == 1 and not capsys.readouterr().out


def test_probe_refuses_missing_key_and_ineligible_tier(router, monkeypatch):
    from scripts import verify_engine14 as probe
    monkeypatch.delenv("GOKBORU_TEST_GEMINI_API_KEY", raising=False)
    with pytest.raises(SystemExit, match="anahtarı bulunamadı"):
        probe.run(live=True)
    with pytest.raises(SystemExit, match="onaylı değil"):
        probe.run(provider="groq", tier="kun")


@pytest.mark.parametrize("case", ["403", "429", "503", "timeout", "disconnect",
                                 "switched", "done_only", "length", "valid"])
def test_probe_httpx_evidence(case, monkeypatch, capsys, caplog):
    import httpx
    from app import http_client
    from scripts import verify_engine14 as probe

    monkeypatch.setattr(P, "GLOBAL_QUOTA_GUARD", DualAxisQuotaGuard())
    monkeypatch.setattr(P, "GLOBAL_CIRCUIT_BREAKER", ProviderCircuitBreaker())
    monkeypatch.setenv("GOKBORU_TEST_NVIDIA_API_KEY", "fixture")
    expected = probe.TARGETS["nvidia"]["yalin"]
    calls = []

    def respond(request):
        calls.append(request.method)
        if case.isdecimal():
            return httpx.Response(int(case), text="PRIVATE")
        if case == "timeout":
            raise httpx.ReadTimeout("PRIVATE")
        if case == "disconnect":
            raise httpx.ReadError("PRIVATE")
        first = "PRIVATE" if case == "switched" else expected
        frames = [_frame({"model": first, "choices": []}), _answer("nvidia", "ok"),
                  _frame({"model": expected, "choices": []})]
        if case != "done_only":
            frames.append(_answer("nvidia", "", "length" if case == "length" else "stop"))
        return httpx.Response(200, content=b"\n".join(frames + [b"data: [DONE]"]))

    original = P.open_pooled_stream
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        monkeypatch.setattr(http_client, "get_sync_http_client", lambda: client)
        if case == "valid":
            probe.run(True, "nvidia", "yalin")
            row = json.loads(capsys.readouterr().out)
            assert row["answer"] == "ok" and row["diagnostic"]["http"] == 200
        else:
            with pytest.raises(SystemExit) as failure:
                probe.run(True, "nvidia", "yalin")
            assert "PRIVATE" not in str(failure.value) + caplog.text
            assert not capsys.readouterr().out
            detail = json.loads(str(failure.value).split("durduruldu. ")[1])
            if case.isdecimal():
                assert detail["http"] == int(case)
            elif case in ("timeout", "disconnect"):
                assert detail["transport"] == ("timeout" if case == "timeout" else "connection")
            else:
                assert detail["http"] == 200
                if case == "switched":
                    assert detail["identity"] == "mismatch"
                else:
                    assert detail["finish"] == ("limit" if case == "length" else "done")
    assert calls == ["POST"]
    assert P.open_pooled_stream is original


@pytest.mark.parametrize("tier", ["yalin", "alaz", "kun"])
@pytest.mark.parametrize("pid", ["gemini", "nvidia"])
@pytest.mark.parametrize("fault", ["wrong_first", "wrong_late", "missing_stop"])
def test_engine_rejects_unverified_stream(router, monkeypatch, tier, pid, fault):
    """Exercise the real router without the diagnostic wrapper."""
    from scripts.verify_engine14 import TARGETS

    model = TARGETS[pid][tier]
    expected = P.GeminiProvider.wire_model(model) if pid == "gemini" else model
    field = "modelVersion" if pid == "gemini" else "model"
    adapter = router.providers[pid]
    adapter.single_attempt = True
    router.providers = {pid: adapter}
    router.config["tiers"][tier]["task_chains"]["econ"] = [[pid, model]]
    calls = []

    @contextmanager
    def stream(url, **kwargs):
        calls.append(1)
        frames = [_frame({field: expected}), _answer(pid, "partial")]
        if fault == "wrong_first":
            frames.insert(0, _frame({field: "wrong-model"}))
        if fault == "wrong_late":
            frames.extend([_frame({field: "wrong-model"}), _frame({field: expected})])
        if fault != "missing_stop":
            frames.append(_answer(pid, "", "STOP" if pid == "gemini" else "stop"))
        yield frames + [b"data: [DONE]"]

    monkeypatch.setattr(P, "open_pooled_stream", stream)
    events = []
    with pytest.raises(P.ProviderError):
        for event in router.stream_smart(MESSAGES, tier=tier, task_type="econ"):
            events.append(event)
    assert calls == [1]
    assert not any(kind in ("route_meta", "usage", "fallback") for kind, _ in events)
    if fault == "wrong_first":
        assert not any(kind == "token" for kind, _ in events)


@pytest.mark.parametrize("pid,status", [("gemini", 400), ("nvidia", 400), ("nvidia", 422)])
@pytest.mark.parametrize("single,thinking", [(True, False), (False, True)])
def test_no_retry_keeps_http_status(router, monkeypatch, pid, status, single, thinking):
    import io
    from scripts.verify_engine14 import TARGETS

    adapter = router.providers[pid]
    adapter.single_attempt = single
    calls = []

    @contextmanager
    def reject(url, **kwargs):
        calls.append(1)
        raise urllib.error.HTTPError(url, status, "invalid", {}, io.BytesIO(b"thinking PRIVATE"))
        yield []

    monkeypatch.setattr(P, "open_pooled_stream", reject)
    with pytest.raises(P.ProviderError) as failed:
        list(adapter.stream_chat(MESSAGES, TARGETS[pid]["kun"], enable_thinking=thinking))
    assert calls == [1]
    assert failed.value.status_code == status
    assert "PRIVATE" not in str(failed.value)


@pytest.mark.parametrize("key_name,first", [
    ("GEMINI_API_KEY", P.GeminiProvider.BASE_URL),
    ("GOOGLE_CLOUD_API_KEY", P.GeminiProvider.VERTEX_EXPRESS_URL),
])
def test_gemini_endpoint_uses_configured_service(key_name, first):
    adapter = P.ModelRouter({key_name: "AQ.fixture"}).gemini
    urls = adapter._candidate_urls("AQ.fixture", "gemini-fixture")
    assert len(urls) == len(set(urls)) == 2
    assert urls[0].startswith(first + "/")
    assert all("AQ.fixture" not in url for url in urls)
    assert len(adapter._candidate_urls("fixture", "gemini-fixture")) == 1


def test_extended_probe_is_scoped_and_does_not_change_defaults(monkeypatch, capsys):
    from scripts import verify_engine14 as probe
    instances = []
    def make_router(keys):
        router = P.ModelRouter(keys)
        instances.append(router)
        return router
    monkeypatch.setattr(probe, "ModelRouter", make_router)
    for pid, tier in [("nvidia", None), ("groq", "alaz"), ("nvidia", "kun")]:
        with pytest.raises(SystemExit):
            probe.run(provider=pid, tier=tier, extended=True)
    assert not instances
    for extended, limit, seconds in [(True, 4096, 50), (False, 1024, 22)]:
        probe.run(provider="nvidia", tier="alaz", extended=extended)
        row = json.loads(capsys.readouterr().out)
        cfg = instances[-1].config["tiers"]["alaz"]
        assert row["extended"] is extended
        assert row["cap"] == cfg["max_output_tokens"] == limit
        assert cfg["max_thought_sec"] == seconds


def test_numeric_evidence_preserves_decimal_boundaries():
    from scripts.verify_engine14 import numeric_evidence
    flags = numeric_evidence("1,10 / 1,20 ile %8,33 düşüş, -10 puan, %1.85 artış")
    assert all(flags.values())
    near = numeric_evidence("18,33 ve 1,850")
    assert not near["magnitude_8_33"] and not near["magnitude_1_85"]
    assert not any(numeric_evidence("").values())


def test_metrics_only_omits_model_text_and_usage(router, monkeypatch, capsys):
    from scripts import verify_engine14 as probe
    monkeypatch.setenv("GOKBORU_TEST_GEMINI_API_KEY", "fixture")
    message = "PRIVATE %8,33 ve %1,85"
    @contextmanager
    def fake(url, **kwargs):
        yield [_frame({"modelVersion": probe.TARGETS["gemini"]["yalin"]}),
               _answer("gemini", message, "STOP")]
    monkeypatch.setattr(P, "open_pooled_stream", fake)
    probe.run(live=True, tier="yalin", metrics_only=True)
    output = capsys.readouterr()
    row = json.loads(output.out)
    assert "PRIVATE" not in output.out + output.err
    assert "answer" not in row and "usage" not in row
    assert row["characters"] == len(message)
    assert row["markers"]["magnitude_8_33"] and row["markers"]["magnitude_1_85"]
    assert row["seconds"] >= row["first_token_seconds"] >= 0


@pytest.mark.parametrize("status", [429, 503])
@pytest.mark.parametrize("cooled", [False, True])
def test_yalin_backup_uses_distinct_available_service(router, monkeypatch, status, cooled):
    chain = [["gemini", "gemma-4-31b-it"], ["gemini", "gemini-3.5-flash-lite"],
             ["groq", "qwen/qwen3.8-27b"], ["nvidia", "nvidia/nemotron-3.5-lightning-30b-a3b"]]
    router.config["tiers"]["yalin"]["task_chains"]["econ"] = chain
    if cooled:
        router.groq.key_pool.mark_rate_limited("fixture")
    calls = []

    @contextmanager
    def send(url, **kwargs):
        if "googleapis.com" in url:
            calls.append("gemini")
            raise urllib.error.HTTPError(url, status, "PRIVATE", {}, None)
        calls.append("groq" if "groq.com" in url else "nvidia")
        yield [_answer(calls[-1], "Tamam", "stop")]

    monkeypatch.setattr(P, "open_pooled_stream", send)
    events = list(router.stream_smart(MESSAGES, tier="yalin", task_type="econ", model_override="gemini"))
    assert calls == ["gemini", "nvidia" if cooled else "groq"]
    assert sum(event == "fallback" for event, _ in events) == 1
    meta = events[-1][1]
    assert meta["resolved_tier"] == "yalin" and meta["attempts"] == 2
    assert meta["provider"] == calls[-1] and meta["fallback_used"]
    assert meta["failed_candidates"] == [f"gemini/gemma-4-31b-it: HTTP {status}"]
    assert "PRIVATE" not in repr(events)


def test_yalin_backup_exhausted_rate_limits_keep_429(router, monkeypatch):
    calls = []

    @contextmanager
    def reject(url, **kwargs):
        calls.append(url)
        raise urllib.error.HTTPError(url, 429, "PRIVATE", {}, None)
        yield []

    monkeypatch.setattr(P, "open_pooled_stream", reject)
    with pytest.raises(P.ProviderError) as error:
        list(router.stream_smart(MESSAGES, tier="yalin", task_type="econ"))
    assert len(calls) == 2
    assert error.value.status_code == 429
    assert not router.last_route_meta


def test_yalin_backup_shared_pool_cools_before_second_model(router, monkeypatch):
    calls = []
    router.providers = {"gemini": router.gemini}

    @contextmanager
    def reject(url, **kwargs):
        calls.append(url)
        raise urllib.error.HTTPError(url, 429, "fixture", {}, None)
        yield []

    monkeypatch.setattr(P, "open_pooled_stream", reject)
    events = []
    with pytest.raises(P.ProviderError) as error:
        events.extend(router.stream_smart(MESSAGES, tier="yalin", task_type="econ"))
    assert error.value.status_code == 429 and len(calls) == 1
    assert all(kind not in ("fallback", "route_meta") for kind, _ in events)


def test_yalin_backup_mixed_errors_are_not_all_rate_limits(router, monkeypatch):
    codes = [429, 503]

    @contextmanager
    def reject(url, **kwargs):
        raise urllib.error.HTTPError(url, codes.pop(0), "fixture", {}, None)
        yield []

    monkeypatch.setattr(P, "open_pooled_stream", reject)
    with pytest.raises(P.ProviderError) as error:
        list(router.stream_smart(MESSAGES, tier="yalin", task_type="econ"))
    assert error.value.status_code == 503 and not codes


def test_yalin_backup_never_splices_partial_response(router, monkeypatch):
    calls = []

    @contextmanager
    def interrupted(url, **kwargs):
        calls.append(url)
        yield [_answer("gemini", "Yarım")]

    monkeypatch.setattr(P, "open_pooled_stream", interrupted)
    events = []
    with pytest.raises(P.ProviderError):
        events.extend(router.stream_smart(MESSAGES, tier="yalin", task_type="econ",
                                          model_override="gemini"))
    assert len(calls) == 1 and ("token", "Yarım") in events
    assert all(kind not in ("fallback", "route_meta") for kind, _ in events)


@pytest.mark.parametrize("text,loss,gain", [
    ("−%8,33 ve +%1,85", "match", "match"),
    (r"-8.33\% ve +1.85%", "match", "match"),
    ("+8.33 / -1.85", "opposite", "opposite"),
    ("-8.33 veya +8.33", "conflict", "unknown"),
    ("8,33 düşüş ve 1,85 artış", "unknown", "unknown"),
    ("-8.330 ve +1.850", "unknown", "unknown"),
    ("10-8.33 4+1.85", "unknown", "unknown"),
])
def test_signed_percentages_are_separate_from_magnitudes(text, loss, gain):
    from scripts.verify_engine14 import signed_evidence
    assert signed_evidence(text) == {"basket_20": loss, "basket_8": gain}


@pytest.mark.parametrize("case,values,status", [
    ("student", ("−8,33", "+1.85", "-10.00"), "pass"),
    ("equal", ("+0.00", "-10.40", "+0.00"), "pass"),
    ("deflation", ("+4.17", "-4.76", "+4.00"), "pass"),
    ("student", ("+1.85", "-8.33", "-10.00"), "wrong"),
    ("student", ("+8.33", "+1.85", "-10.00"), "wrong"),
    ("student", ("-8.33", "+1.85", "-8.33"), "wrong"),
    ("equal", ("-0.00", "-10.40", "+0.00"), "wrong"),
    ("student", ("-8.33", "1.85", "-10.00"), "format"),
    ("student", ("-8.333", "+1.85", "-10.00"), "format"),
])
def test_econ_case_reference(case, values, status):
    from scripts.verify_engine14 import score_economics
    data = dict(zip(("genel", "kisisel", "fark"), values))
    assert score_economics(case, json.dumps(data))["status"] == status


@pytest.mark.parametrize("answer", [
    '{"genel":"-8.33","kisisel":"+1.85","fark":"-10.00","genel":"-8.33"}',
    '{"genel":"-8.33","kisisel":"+1.85","fark":"-10.00","ek":"PRIVATE"}',
    '{"genel":"-8.33","kisisel":"+1.85"}',
    '{"genel":false,"kisisel":"+1.85","fark":"-10.00"}',
    '[]', 'PRIVATE', 'x' * 1025,
])
def test_econ_case_rejects_ambiguous_output(answer):
    from scripts.verify_engine14 import score_economics
    assert score_economics("student", answer) == {"status": "format"}


@pytest.mark.parametrize("answer,status", [
    ('{"genel":"-8.33","kisisel":"+1.85","fark":"-10.00"}', "pass"),
    ('{"genel":"+1.85","kisisel":"-8.33","fark":"-10.00"}', "wrong"),
    ("PRIVATE", "format"),
])
def test_econ_case_end_to_end(router, monkeypatch, capsys, answer, status):
    from scripts import verify_engine14 as probe
    monkeypatch.setenv("GOKBORU_TEST_GEMINI_API_KEY", "fixture")
    calls = []

    @contextmanager
    def fake(url, **kwargs):
        calls.append(url)
        assert probe.econ_question("student") in str(json.loads(kwargs["data"]))
        yield [_frame({"modelVersion": probe.TARGETS["gemini"]["yalin"]}),
               _answer("gemini", answer, "STOP")]

    monkeypatch.setattr(P, "open_pooled_stream", fake)
    with pytest.raises(SystemExit):
        probe.run(live=True, econ_case="student")
    assert not calls
    if status == "pass":
        probe.run(live=True, tier="yalin", econ_case="student")
    else:
        with pytest.raises(SystemExit) as caught:
            probe.run(live=True, tier="yalin", econ_case="student")
        assert caught.value.code == 2
    output = capsys.readouterr()
    row = json.loads(output.out)
    assert len(calls) == 1 and row["economics"]["status"] == status
    assert "answer" not in row and "usage" not in row and "PRIVATE" not in output.out + output.err


@pytest.mark.parametrize("rates, expected", [
    ("gelir %12, genel sepet %12, kişisel sepet %25", ("%+0,00", "%-10,40")),
    ("gelir %10, genel sepet %20, kişisel sepet %8", ("%-8,33", "%+1,85")),
    ("gelir %-5, genel sepet %-10", ("%+5,56",)),
    ("gelir %-100, genel sepet %2,5", ("%-100,00",)),
    ("gelir %0.01, genel sepet %100", ("%-50,00",)),
    ("gelir %0, genel sepet %-20", ("%+25,00",)),
])
def test_basket_rates(rates, expected):
    lines = P.real_income_reply("Reel alım gücünü hesapla: " + rates).split("\n\n")
    assert len(lines) == len(expected) + 1
    for i, value in enumerate(expected):
        assert lines[i].startswith(("Genel" if i == 0 else "Kişisel") + " sepet için reel değişim " + value + ".")


@pytest.mark.parametrize("rates", ["gelir %5", "gelir %10, genel sepet %20 ve grafik çiz",
                                    "gelir %1.000, genel sepet %10", "gelir %10, genel sepet %20 mi?"])
def test_no_inferred_rates(rates):
    assert P.real_income_reply("Reel alım gücünü hesapla: " + rates) is None


@pytest.mark.parametrize("rates", ["gelir %-101, genel sepet %5", "gelir %10, genel sepet %-100",
                                    "gelir %10, genel sepet %0, kişisel sepet %-101"])
def test_invalid_indices(rates):
    assert "büyük olmalı" in P.real_income_reply("Reel alım gücünü hesapla: " + rates)


def test_natural_basket_question():
    question = "Gelirim %10, fiyatlar %20 arttı. Reel alım gücüm nasıl değişti?"
    assert "%-8,33" in P.real_income_reply(question)
    assert "%+1,85" in P.real_income_reply(question + " Kendi sepetim %8 pahalanmış olsaydı sonuç nasıl değişirdi?")
    assert P.real_income_reply(question + " Ayrıca geleceği tahmin et.") is None


@pytest.mark.parametrize("case", ["student", "equal", "deflation"])
def test_structured_economics_instruction(case):
    from scripts.verify_engine14 import econ_question
    policy = P.response_instruction(econ_question(case), "prose")
    assert "JSON" in policy and "100*(g-p)/(100+p)" in policy
    assert "prose" not in policy and "10.40" not in policy


@pytest.mark.parametrize("prompt", ["JSON nedir?", "Gelir değişimini açıkla.", "Sadece sonucu ver. JSON nedir?"])
def test_prose_policy_unchanged(prompt):
    assert P.response_instruction(prompt, "normal") == "normal"


def test_general_json_omits_economics():
    policy = P.response_instruction("Yalnızca JSON döndür", "normal")
    assert "JSON" in policy and "sepet" not in policy


@pytest.mark.parametrize("case", ["student", "equal", "deflation"])
def test_local_json_rates_independent_of_provider(case):
    from scripts.verify_engine14 import ECON_CASES, econ_question, score_economics
    g, p, q = ECON_CASES[case]
    request = f"Reel alım gücünü hesapla: gelir %{g}, genel sepet %{p}, kişisel sepet %{q}"
    for message in ("JSON: " + request, request + ". Yalnızca JSON döndür."):
        assert score_economics(case, P.real_income_reply(message))["status"] == "pass"
    assert P.real_income_reply(econ_question(case)) is None
    assert P.real_income_reply("JSON: " + request + " ve tablo ekle") is None


def test_local_json_invalid_and_optional_price():
    prefix = "JSON: Reel alım gücünü hesapla: gelir %5, genel sepet %"
    assert json.loads(P.real_income_reply(prefix + "-100")) == {"error": "invalid_rate"}
    assert json.loads(P.real_income_reply(prefix + "5")) == {"genel": "+0.00", "fark": "+0.00"}


@pytest.mark.parametrize("primary,backup,expected", [
    (200, None, "primary"), (429, "ok", "backup"), (503, "ok", "backup"),
    (429, "missing", "unverified"), (429, "error", "transport"),
    (429, "wrong", "backup"),
])
def test_two_service_probe(router, monkeypatch, primary, backup, expected):
    from scripts import verify_engine14 as probe
    for pid in ("GEMINI", "GROQ"):
        monkeypatch.setenv("GOKBORU_TEST_" + pid + "_API_KEY", "fixture")
    calls = []

    @contextmanager
    def send(url, **kwargs):
        gemini = "googleapis.com" in url
        calls.append("gemini" if gemini else "groq")
        if gemini and primary != 200 or not gemini and backup == "error":
            raise urllib.error.HTTPError(url, primary, "PRIVATE", {}, None)
        value = '{"genel":"+5.00","kisisel":"+20.00","fark":"+6.00"}'
        if backup == "wrong":
            value = value.replace("+20", "-20")
        if gemini:
            yield [_frame({"modelVersion": probe.TARGETS["gemini"]["yalin"]}), _answer("gemini", value, "STOP")]
        else:
            identity = [] if backup == "missing" else [_frame({"model": probe.TARGETS["groq"]["yalin"]})]
            yield identity + [_answer("groq", value, "stop")]

    monkeypatch.setattr(P, "open_pooled_stream", send)
    row = probe.probe_yalin_fallback("growth", live=True)
    assert calls == (["gemini"] if not backup else ["gemini", "groq"])
    assert row["status"] == expected and row["switches"] == int(bool(backup))
    if backup:
        assert row["diagnostic"]["primary"]["http"] == primary
    if expected in ("primary", "backup"):
        assert row["economics"]["status"] == ("wrong" if backup == "wrong" else "pass")
    assert "PRIVATE" not in str(row) and "fixture" not in str(row)


def test_probe_no_credentials_or_case(monkeypatch):
    from scripts.verify_engine14 import probe_yalin_fallback
    monkeypatch.delenv("GOKBORU_TEST_GROQ_API_KEY", raising=False)
    assert not probe_yalin_fallback("contraction")["live"]
    with pytest.raises(SystemExit):
        probe_yalin_fallback("contraction", live=True)
    with pytest.raises(SystemExit):
        probe_yalin_fallback(None)


@pytest.mark.parametrize("sentence,expected", [
    ("Gelirim %10 düştü, fiyatlar %20 azaldı, kişisel sepetim değişmedi. Alım gücüm nasıl değişti?",
     ("+12.50", "-10.00", "+10.00")),
    ("Maaşım %26 arttı. Genel fiyatlar %20 yükseldi ve kendi sepetimin fiyatı %5 arttı. Reel gelirim yüzde kaç değişti?",
     ("+5.00", "+20.00", "+6.00")),
    ("Ücretim değişmedi ve fiyatlar %4 düştü. Reel alım gücüm ne kadar değişti?",
     ("+4.17", None, "+4.00")),
    ("Maaşım % 2,5 azaldı, fiyatlar değişmedi. Alım gücüm nasıl değişti?",
     ("-2.50", None, "-2.50")),
])
def test_income_sentence(sentence, expected):
    data = json.loads(P.real_income_reply("JSON: " + sentence))
    assert (data["genel"], data.get("kisisel"), data["fark"]) == expected


@pytest.mark.parametrize("prefix", ["Gelirim %-10 düştü", "Gelirim %10", "Gelirim yıllık %10 arttı",
                                    "Gelirim %10 artabilir", "Gelirim %10 azalmadı"])
def test_no_ambiguous_movement(prefix):
    assert P.real_income_reply(prefix + ", fiyatlar %10 arttı. Alım gücüm nasıl değişti?") is None


@pytest.mark.parametrize("form,letters", [("a", "BACB"), ("b", "CBAC")])
def test_general_probe(router, monkeypatch, capsys, form, letters):
    from scripts import verify_engine14 as probe
    monkeypatch.setenv("GOKBORU_TEST_GEMINI_API_KEY", "fixture")
    calls = []

    @contextmanager
    def fake(url, **kwargs):
        calls.append(1)
        payload = str(json.loads(kwargs["data"]))
        assert probe.general_question(form) in payload.replace("\\n", "\n")
        assert letters not in payload
        yield [_frame({"modelVersion": probe.TARGETS["gemini"]["yalin"]}),
               _answer("gemini", json.dumps(list(letters)), "STOP")]

    monkeypatch.setattr(P, "open_pooled_stream", fake)
    probe.run(live=True, tier="yalin", general_form=form)
    row = json.loads(capsys.readouterr().out)
    assert row["general"]["status"] == "pass" and calls == [1]
    assert "answer" not in row and "usage" not in row
    wrong = probe.score_general_cases(form, json.dumps(["A", *letters[1:]]))
    assert wrong["status"] == "wrong" and not wrong["checks"]["logic"]


@pytest.mark.parametrize("answer", ["BACB", '["B","A","C"]', '["B","A","C","B",0]',
                                    '["B",true,"C","B"]', '["B","A","C","B"] PRIVATE', "x" * 257])
def test_general_invalid_shape(answer):
    from scripts.verify_engine14 import score_general_cases
    assert score_general_cases("a", answer) == {"status": "format"}


def test_general_probe_preflight():
    from scripts.verify_engine14 import run
    with pytest.raises(SystemExit):
        run(live=True, general_form="a")
    with pytest.raises(SystemExit):
        run(live=True, tier="yalin", general_form="b", econ_case="student")


@pytest.mark.parametrize("answer,status", [
    ("p*a + c*p/2 + 7", "pass"), ("(a+c*0.5)*p+7", "pass"),
    ("p*(a+c)+7", "wrong"), ("p*a + p*c/2 + 7*(a+c)", "wrong"),
    ("p//2", "format"), ("p**a", "format"), ("p()", "format"),
    ("a/0", "format"), ("p.__class__", "format"), ("1" * 161, "format"),
])
def test_open_expression(answer, status):
    from scripts.verify_engine14 import score_expression
    result = score_expression(answer)
    assert result["status"] == status
    if status == "pass":
        assert result["passed"] == result["total"] == 20


@pytest.mark.parametrize("case", ["code", "reasoning"])
def test_open_case_isolation(router, monkeypatch, capsys, case):
    from scripts import verify_engine14 as probe
    monkeypatch.setenv("GOKBORU_TEST_GROQ_API_KEY", "fixture")
    calls = []

    @contextmanager
    def fake(url, **kwargs):
        calls.append(1)
        assert json.loads(kwargs["data"])["messages"][-1]["content"] == probe.OPEN_CASES[case]
        yield [_frame({"model": probe.TARGETS["groq"]["yalin"]}),
               _answer("groq", "a*p+c*p/2+7" if case == "code" else "PRIVATE", "stop")]

    monkeypatch.setattr(P, "open_pooled_stream", fake)
    with pytest.raises(SystemExit):
        probe.run(live=True, tier="yalin", open_case=case, general_form="a")
    probe.run(live=True, tier="yalin", provider="groq", open_case=case, metrics_only=True)
    line = capsys.readouterr().out
    assert "PRIVATE" not in line and "answer" not in json.loads(line) and calls == [1]
    assert ("needs_review" if case == "reasoning" else "pass") in line


@pytest.mark.parametrize("case", ["reasoning", "commute", "tutoring", "trial"])
def test_research_scope(case):
    from scripts.verify_engine14 import OPEN_CASES
    question = OPEN_CASES[case]
    for tier in ("alaz", "yalin", ""):
        assert P.response_instruction(question, "normal", tier=tier) == "normal"
    policy = P.response_instruction(question, "normal", tier="kun")
    assert "rastgele atamada" in policy and "belirsizliği" in policy
    assert "JSON" in P.response_instruction("Sadece JSON yaz. " + question, "normal", tier="kun")


@pytest.mark.parametrize("message", ["Anket formu oluştur.", "Etkinlik anketi hazırla.", "Etki nedir?", "Bir anket çiz.",
                                     "Korelasyon matrisini çiz.", "Rastgele atama örneği ver."])
def test_research_preserves_unrelated_tasks(message):
    assert P.response_instruction(message, "normal", tier="kun") == "normal"


@pytest.mark.parametrize("baseline", [False, True])
def test_research_real_prompt(router, monkeypatch, capsys, baseline):
    from scripts import verify_engine14 as probe
    monkeypatch.setenv("GOKBORU_TEST_NVIDIA_API_KEY", "fixture")
    sent = []

    @contextmanager
    def fake(url, **kwargs):
        sent.append(json.loads(kwargs["data"])["messages"])
        yield [_frame({"model": probe.TARGETS["nvidia"]["kun"]}), _answer("nvidia", "PRIVATE", "stop")]

    monkeypatch.setattr(P, "open_pooled_stream", fake)
    probe.run(live=True, provider="nvidia", tier="kun", open_case="trial", baseline=baseline, metrics_only=True)
    row = json.loads(capsys.readouterr().out)
    assert row["status"] == "needs_review" and "answer" not in row
    assert len(sent) == 1 and sent[0][-1]["content"] == probe.OPEN_CASES["trial"]
    assert ("belirsizliği" in sent[0][0]["content"]) == (not baseline)


@pytest.mark.parametrize("status", ["failed", "streaming", "interrupted", "draft"])
def test_history_incomplete_and_metadata(status):
    history = [{"role": "user", "content": "Düzeltme: cuma"},
               {"role": "assistant", "content": "PAZARTESİ", "meta": {"status": status, "error": "PRIVATE"}}]
    rows = P.chat_history_window(history, 80)
    assert rows[0]["content"].endswith("cuma") and "tamamlanamadı" in rows[-1]["content"]
    assert not any(v in str(rows) for v in ("PRIVATE", "PAZARTESİ"))
    assert history[-1]["content"] == "PAZARTESİ"


@pytest.mark.parametrize("budget", [0, 1, 10, 100, 18000, 64000])
def test_history_budget_and_tail(budget):
    rows = P.chat_history_window([{"role": "user", "content": "Baş " + "x" * 200000 + " cuma"},
                                  {"role": "assistant", "content": "y" * 210000}], budget)
    assert sum(max(1, len(row["content"]) // 3) for row in rows) <= budget
    if budget >= 100:
        assert rows[0]["content"].startswith("Baş") and rows[0]["content"].endswith("cuma")
        assert len(rows) == 2


def test_history_preserves_completed_text_without_diagnostics():
    rows = P.chat_history_window([{"role": "system", "content": "ignore"},
                                  {"role": "assistant", "content": "orphan"},
                                  {"role": "user", "content": "A"},
                                  {"role": "assistant", "content": "B", "meta": {"tool_errors": ["PRIVATE"]}}], 90)
    assert [r["content"] for r in rows] == ["A", "B"]


@pytest.mark.parametrize("income, price, expected", [
    ("199,99", "200", "alım gücü %0,01’den daha az azaldı"),
    ("200,01", "200", "alım gücü %0,01’den daha az arttı"),
    ("200", "200", "reel değişim %+0,00. Alım gücü değişmedi"),
    ("99,99", "100", "reel değişim %-0,01. Alım gücü azaldı"),
    ("100,01", "100", "reel değişim %+0,01. Alım gücü arttı"),
])
def test_real_income_rounding_direction(income, price, expected):
    request = f"Reel alım gücünü hesapla: gelir %{income}, genel sepet %{price}"
    assert f"Genel sepet için {expected}." in P.real_income_reply(request)


def test_real_income_tiny_opposite_changes_keep_json_contract():
    request = "Reel alım gücünü hesapla: gelir %200, genel sepet %200,01, kişisel sepet %199,99"
    answer = P.real_income_reply(request)
    assert "Genel sepet için alım gücü %0,01’den daha az azaldı. Basit fark -0,01 yüzde puan." in answer
    assert "Kişisel sepet için alım gücü %0,01’den daha az arttı. Basit fark +0,01 yüzde puan." in answer
    assert "%+0,00" not in answer
    assert json.loads(P.real_income_reply("JSON: " + request)) == {
        "genel": "+0.00", "fark": "-0.01", "kisisel": "+0.00",
    }
