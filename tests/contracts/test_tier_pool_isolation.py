from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
GOKBORU_DIR = REPO_ROOT / "gokboru"
if str(GOKBORU_DIR) not in sys.path:
    sys.path.insert(0, str(GOKBORU_DIR))

from app.providers import ModelRouter, ProviderError  # noqa: E402


def _make_router() -> ModelRouter:
    return ModelRouter(
        {
            "GEMINI_API_KEY": "fake-gemini-key",
            "GROQ_API_KEY": "fake-groq-key",
            "OPENROUTER_API_KEY": "fake-or-key",
        }
    )


def test_tier_resolution_and_primary_selection_per_tier():
    router = _make_router()
    assert router.resolve_tier(mode="fast") == "alaz"
    assert router.resolve_tier(mode="deep") == "kun"
    assert router.resolve_tier(mode="fast", tier="yalin") == "yalin"

    msg = [{"role": "user", "content": "Kısa enflasyon özeti ver."}]
    c_yalin = router.plan_candidate_chain(msg, tier="yalin", task_type="general")
    c_alaz = router.plan_candidate_chain(msg, tier="alaz", task_type="econ")
    c_kun = router.plan_candidate_chain(msg, tier="kun", task_type="econ")

    assert len(c_yalin) >= 1 and len(c_alaz) >= 1 and len(c_kun) >= 1
    assert c_yalin[0] != c_kun[0] or router.get_tier_cfg("yalin")["enable_thinking"] is False
    assert router.get_tier_cfg("kun")["enable_thinking"] is True


def test_groq_skip_tpm_guard_activates_on_large_prompts():
    router = _make_router()
    huge_msg = [{"role": "user", "content": "ekonomi " * 3000}]  # > 15,000 chars -> > 5,000 est tokens
    chain = router.plan_candidate_chain(huge_msg, tier="alaz", task_type="econ")

    assert all(pid != "groq" for pid, _ in chain)
    assert any(
        item.get("provider") == "groq" and item.get("reason") == "SKIP_TPM_GUARD"
        for item in router.last_skipped_candidates
    )


def test_fallback_is_never_silent_and_records_route_metadata(monkeypatch):
    from app import providers
    from app.quota_guard import DualAxisQuotaGuard, ProviderCircuitBreaker
    monkeypatch.setattr(providers, "GLOBAL_QUOTA_GUARD", DualAxisQuotaGuard())
    monkeypatch.setattr(providers, "GLOBAL_CIRCUIT_BREAKER", ProviderCircuitBreaker())
    router = _make_router()
    msg = [{"role": "user", "content": "IS-LM analizi yap."}]
    chain = router.plan_candidate_chain(msg, tier="alaz", task_type="econ")
    assert len(chain) >= 2

    # The welfare ranker may reorder the plan. Stub every eligible transport
    # and exercise fallback in actual dispatch order, without external I/O.
    calls = []

    def offline_stream(pid):
        def stream(**kwargs):
            calls.append((pid, kwargs["model"]))
            if len(calls) == 1:
                raise ProviderError("Birincil kota dolu (429)", status_code=429)
            yield ("token", "Yedek motor yanıtı.")
        return stream

    for pid, adapter in router.providers.items():
        monkeypatch.setattr(adapter, "stream_chat", offline_stream(pid))

    events = list(router.stream_smart(msg, tier="alaz", task_type="econ"))
    ev_types = [e[0] for e in events]
    assert "fallback" in ev_types
    assert "route_meta" in ev_types

    meta = dict(router.last_route_meta)
    assert meta["fallback_used"] is True
    assert len(calls) == 2 and calls[0] != calls[1]
    assert all(pair in chain for pair in calls)
    assert (meta["provider"], meta["model"]) == calls[1]
    assert meta["tier"] == "alaz"
    assert len(meta["failed_candidates"]) >= 1
