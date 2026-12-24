"""Runtime routing contracts; no provider calls, credentials or production DB."""
import importlib
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

POOLS = {
    "yalin": {("groq", "qwen/qwen3.8-27b"), ("gemini", "gemini-3.5-flash-lite")},
    "alaz": {
        ("gemini", "gemini-3-flash-preview"),
        ("groq", "openai/gpt-oss-120b"),
        ("cloudflare", "@cf/meta/llama-3.3-70b-instruct-fp8-fast"),
    },
    "kun": {
        ("nvidia", "nvidia/nemotron-3-ultra-550b-a55b"),
        ("openrouter", "nvidia/nemotron-3.5-super-vl:free"),
    },
}
MESSAGES = [{"role": "user", "content": "Sentetik soru"}]


@pytest.fixture
def router(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "gokboru"))
    p = importlib.import_module("app.providers")
    monkeypatch.setattr(p, "load_all_env_keys", Mock(side_effect=AssertionError("real keys")))
    monkeypatch.setattr(p.urllib.request, "urlopen", Mock(side_effect=AssertionError("network")))
    keys = {name + "_API_KEY": "synthetic" for name in ("GROQ", "GEMINI", "NVIDIA", "OPENROUTER", "CEREBRAS")}
    keys.update(
        CLOUDFLARE_ACCOUNT_ID="synthetic", CLOUDFLARE_API_TOKEN="synthetic",
        BILGE_API_BASE_URL="https://example.invalid", BILGE_PRIMARY="1",
        BILGE_MODEL="unregistered", GROQ_MODEL="unregistered",
        GEMINI_MODEL="gemini-3-flash-preview", OPENROUTER_MODEL="openrouter/free",
    )
    return p, p.ModelRouter(keys)


@pytest.mark.parametrize("tier", POOLS)
@pytest.mark.parametrize("task", ["general", "code", "econ", "vision", "pdf"])
def test_task_routes_stay_in_selected_pool(router, tier, task):
    p, rt = router
    attachments = {
        "vision": [p.AttachmentPart("image/png", b"synthetic")],
        "pdf": [p.AttachmentPart("application/pdf", b"synthetic")],
    }.get(task)
    chain = rt.plan_candidate_chain(MESSAGES, tier=tier, task_type=task, attachments=attachments)
    if (tier, task) == ("kun", "pdf"):
        assert chain == []
    else:
        assert chain
        assert set(chain) <= POOLS[tier]
    if task == "pdf":
        assert all(rt.providers[pid].supports_pdf for pid, _ in chain)
    if task == "vision":
        assert all(rt.providers[pid].supports_vision for pid, _ in chain)


@pytest.mark.parametrize("tier,override", [
    ("kun", "groq/openai/gpt-oss-120b"),
    ("alaz", "gemini/gemini-3.5-flash-lite"),
    ("yalin", "gemini/gemini-3-flash-preview"),
    ("kun", "openrouter/openrouter/free"),
    ("kun", "bilge/unregistered"),
    ("kun", "groq"),
    ("kun", "unknown"),
])
def test_cross_pool_or_unknown_override_rejected(router, tier, override):
    _, rt = router
    with pytest.raises(ValueError, match="model"):
        rt.plan_candidate_chain(MESSAGES, tier=tier, model_override=override)


@pytest.mark.parametrize("override,expected", [
    ("openrouter/nvidia/nemotron-3.5-super-vl:free", ("openrouter", "nvidia/nemotron-3.5-super-vl:free")),
    ("nvidia/nvidia/nemotron-3-ultra-550b-a55b", ("nvidia", "nvidia/nemotron-3-ultra-550b-a55b")),
])
def test_valid_override_first(router, override, expected):
    _, rt = router
    chain = rt.plan_candidate_chain(MESSAGES, tier="kun", model_override=override)
    assert chain[0] == expected
    assert set(chain) <= POOLS["kun"]


def test_attachment_override_cannot_bypass_task_capability(router):
    p, rt = router
    with pytest.raises(ValueError, match="model"):
        rt.plan_candidate_chain(MESSAGES, tier="yalin", model_override="groq",
                                attachments=[p.AttachmentPart("application/pdf", b"synthetic")])


def test_explicit_unknown_tier_rejected(router):
    _, rt = router
    with pytest.raises(ValueError, match="katman"):
        rt.plan_candidate_chain(MESSAGES, tier="typo")


def test_only_lower_tier_available_returns_no_candidate(router):
    _, rt = router
    rt.providers = {"gemini": rt.gemini, "groq": rt.groq}
    assert rt.plan_candidate_chain(MESSAGES, tier="kun") == []
    with pytest.raises(RuntimeError, match="kun"):
        list(rt.stream_smart(MESSAGES, tier="kun"))


def test_actual_dispatch_retries_only_within_kun(router, monkeypatch):
    p, rt = router
    calls = []

    def fail(**kw):
        calls.append(("openrouter", kw["model"]))
        raise p.ProviderError("synthetic quota", 429)

    def succeed(**kw):
        calls.append(("nvidia", kw["model"]))
        yield "token", "Sentetik cevap"

    for prov in rt.providers.values():
        monkeypatch.setattr(prov, "stream_chat", Mock(side_effect=AssertionError("foreign provider")))
    monkeypatch.setattr(rt.openrouter, "stream_chat", fail)
    monkeypatch.setattr(rt.nvidia, "stream_chat", succeed)
    events = list(rt.stream_smart(MESSAGES, tier="kun"))
    assert calls == [("openrouter", "nvidia/nemotron-3.5-super-vl:free"),
                     ("nvidia", "nvidia/nemotron-3-ultra-550b-a55b")]
    meta = dict(events)["route_meta"]
    assert meta["tier"] == "kun" and meta["fallback_used"] is True
    assert meta["provider"] == "nvidia"


def test_all_kun_models_fail_without_lower_tier_dispatch(router, monkeypatch):
    p, rt = router
    calls = []
    for pid, prov in rt.providers.items():
        def fail(*, model, provider=pid, **kw):
            calls.append((provider, model))
            raise p.ProviderError("synthetic quota", 429)
        monkeypatch.setattr(prov, "stream_chat", fail)
    with pytest.raises(RuntimeError):
        list(rt.stream_smart(MESSAGES, tier="kun"))
    assert set(calls) == POOLS["kun"]


def test_provider_pool_never_adds_custom_or_other_tier(router):
    _, rt = router
    for tier, expected in POOLS.items():
        actual = {(pid, model) for pid, prov in rt.providers.items()
                  for model in prov.get_models_for_tier(tier)}
        assert actual == expected
    assert rt.groq.get_models_for_tier("kun") == []
    assert rt.gemini.get_models_for_tier("unknown") == []


@pytest.mark.parametrize("fault", ["missing", "invalid_json", "missing_tier", "overlap", "alias_overlap",
                                   "outside_pool", "dynamic_selector", "missing_task"])
def test_invalid_config_cannot_revive_legacy_routing(router, tmp_path, monkeypatch, fault):
    p, rt = router
    path = tmp_path / "models.json"
    monkeypatch.setattr(p, "_CONFIG_PATH", path)
    cfg = json.loads(json.dumps(rt.config))
    if fault == "invalid_json":
        path.write_text("{", encoding="utf-8")
    elif fault != "missing":
        if fault == "missing_tier":
            del cfg["tiers"]["kun"]
        elif fault == "overlap":
            cfg["tiers"]["kun"]["model_pool"].append(["groq", "qwen/qwen3.8-27b"])
        elif fault == "alias_overlap":
            cfg["tiers"]["kun"]["model_pool"].append(["openrouter", "qwen/qwen3.8-27b:free"])
        elif fault == "outside_pool":
            cfg["tiers"]["kun"]["task_chains"]["general"].append(["gemini", "gemini-3.5-flash-lite"])
        elif fault == "dynamic_selector":
            cfg["tiers"]["kun"]["model_pool"].append(["openrouter", "openrouter/free"])
        elif fault == "missing_task":
            del cfg["tiers"]["kun"]["task_chains"]["pdf"]
        path.write_text(json.dumps(cfg), encoding="utf-8")
    with pytest.raises(ValueError):
        p.load_models_config()


def test_internal_code_expert_does_not_fall_back_to_yalin(router, monkeypatch):
    _, rt = router
    seen = []
    for pid, prov in rt.providers.items():
        def empty(*, model, provider=pid, **kw):
            seen.append((provider, model))
            return ""
        monkeypatch.setattr(prov, "complete_chat", empty)
    assert rt.complete_code_expert(MESSAGES) == ""
    assert seen and set(seen) <= POOLS["alaz"]


def test_empty_primary_response_uses_same_tier_backup(router, monkeypatch):
    _, rt = router
    monkeypatch.setattr(rt.openrouter, "stream_chat", Mock(return_value=iter([])))
    monkeypatch.setattr(rt.nvidia, "stream_chat", Mock(return_value=iter([("token", "Sentetik")])))
    events = list(rt.stream_smart(MESSAGES, tier="kun"))
    assert dict(events)["route_meta"]["tier"] == "kun"
    assert dict(events)["route_meta"]["failed_candidates"] == [
        "openrouter/nvidia/nemotron-3.5-super-vl:free: boş model yanıtı"
    ]


@pytest.mark.parametrize("tier", POOLS)
def test_large_context_guard_keeps_tier(router, tier):
    _, rt = router
    chain = rt.plan_candidate_chain([{"role": "user", "content": "x" * 20000}], tier=tier)
    assert chain and set(chain) <= POOLS[tier]
    assert all(pid != "groq" for pid, _ in chain)


def test_failed_route_clears_old_metadata(router):
    _, rt = router
    rt.last_route_meta = {"tier": "alaz"}
    rt.providers = {}
    with pytest.raises(RuntimeError, match="kun"):
        list(rt.stream_smart(MESSAGES, tier="kun"))
    assert rt.last_route_meta == {}


@pytest.mark.parametrize("tier", POOLS)
def test_critic_calls_only_independent_provider_in_selected_tier(router, monkeypatch, tier):
    _, rt = router
    primary, _ = rt.plan_candidate_chain(MESSAGES, tier=tier)[0]
    calls = []
    for pid, provider in rt.providers.items():
        def reply(*, model, _pid=pid, **kwargs):
            calls.append((_pid, model, kwargs["max_tokens"]))
            return "Sentetik eleştiri"
        monkeypatch.setattr(provider, "complete_chat", reply)
    model, text = rt.complete_second_opinion(MESSAGES, primary_provider=primary, tier=tier)
    assert text == "Sentetik eleştiri"
    assert calls and len(calls) == 1
    assert calls[0][:2] in POOLS[tier]
    assert calls[0][0] != primary
    assert model == "/".join(calls[0][:2])
    assert calls[0][2] <= 2048


def test_critic_does_not_use_primary_or_lower_tier_when_independent_unavailable(router, monkeypatch):
    _, rt = router
    rt.providers.pop("openrouter")
    calls = []
    for pid, provider in rt.providers.items():
        def reply(*, model, _pid=pid, **kwargs):
            calls.append((_pid, model))
            return "Unwanted"
        monkeypatch.setattr(provider, "complete_chat", reply)
    assert rt.complete_second_opinion(MESSAGES, primary_provider="nvidia", tier="kun") == ("", "")
    assert calls == []


def test_background_uses_configured_context_guard_and_yalin_budget(router, monkeypatch):
    _, rt = router
    calls = []
    for pid, provider in rt.providers.items():
        def reply(*, model, _pid=pid, **kwargs):
            calls.append((_pid, model, kwargs["max_tokens"]))
            return "Sentetik"
        monkeypatch.setattr(provider, "complete_chat", reply)
    assert rt.complete_background([{"role": "user", "content": "x" * 20000}], max_tokens=99999) == "Sentetik"
    assert calls == [("gemini", "gemini-3.5-flash-lite", 4096)]


def test_code_expert_respects_configured_output_cap(router, monkeypatch):
    _, rt = router
    calls = []
    for pid, provider in rt.providers.items():
        def reply(*, model, _pid=pid, **kwargs):
            calls.append((_pid, model, kwargs["max_tokens"]))
            return "Sentetik"
        monkeypatch.setattr(provider, "complete_chat", reply)
    assert rt.complete_code_expert(MESSAGES, max_tokens=99999) == "Sentetik"
    assert calls == [("groq", "openai/gpt-oss-120b", 16384)]


def test_auxiliary_routes_preserve_answer_diagnostics(router, monkeypatch):
    _, rt = router
    rt.last_skipped_candidates = [{"provider": "synthetic", "reason": "prior"}]
    rt.last_route_meta = {"tier": "kun", "model": "synthetic"}
    for provider in rt.providers.values():
        monkeypatch.setattr(provider, "complete_chat", Mock(return_value="Sentetik"))
    rt.complete_background(MESSAGES)
    rt.complete_code_expert(MESSAGES)
    rt.complete_second_opinion(MESSAGES, tier="alaz", primary_provider="groq")
    assert rt.last_skipped_candidates == [{"provider": "synthetic", "reason": "prior"}]
    assert rt.last_route_meta == {"tier": "kun", "model": "synthetic"}


@pytest.mark.parametrize("task", ["general", "code", "econ"])
def test_kun_live_verified_primary_first(router, task):
    _, rt = router
    assert rt.plan_candidate_chain(MESSAGES, tier="kun", task_type=task) == [
        ("openrouter", "nvidia/nemotron-3.5-super-vl:free"),
        ("nvidia", "nvidia/nemotron-3-ultra-550b-a55b"),
    ]
