"""Blok I (Faz 51–53) Sözleşme Testleri: Aralık 2026 Havuzu, Devre Kesici & U(m,k) Yönlendirici.

Kapsam:
- Faz 51: Rastgele `openrouter/free` temizliği, sabit :free kimlikleri, Groq 5.500 token sınırı
- Faz 52: Çift eksenli RPM+TPM+RPD kota bekçisi & 2× hata / TTFT > 8s → 60s OPEN → HALF_OPEN devre kesici
- Faz 53: Gölge-fiyatlı U(m,k) + Q_det (<1 ms, sıfır LLM) & dürüst requested_tier/resolved_tier rozeti
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "gokboru"))

from app.providers import DEFAULT_MODEL_CHAINS  # noqa: E402
from app.quota_guard import (  # noqa: E402
    DualAxisQuotaGuard,
    GROQ_MAX_TOTAL_TOKENS,
    ProviderCircuitBreaker,
    QuotaLimits,
)
from app.router_welfare import (  # noqa: E402
    rank_candidates_by_welfare,
    resolve_effective_tier,
    shadow_price_lambda,
)


def test_faz51_no_random_openrouter_free_and_groq_token_cap() -> None:
    cfg = json.loads((REPO_ROOT / "gokboru" / "config" / "models.json").read_text(encoding="utf-8"))
    raw = json.dumps(cfg)
    assert "openrouter/free" not in raw
    for tier, tier_models in DEFAULT_MODEL_CHAINS["openrouter"].items():
        assert "openrouter/free" not in tier_models
        assert len(tier_models) >= 1
        assert all(m.endswith(":free") and m != "openrouter/free" for m in tier_models)

    qg = DualAxisQuotaGuard()
    ok_small, _ = qg.can_consume("groq", est_tokens=3000)
    ok_big, reason = qg.can_consume("groq", est_tokens=GROQ_MAX_TOTAL_TOKENS + 200)
    assert ok_small is True
    assert ok_big is False
    assert "groq_token_cap_exceeded" in reason


def test_faz52_dual_axis_quota_and_circuit_breaker_lifecycle() -> None:
    qg = DualAxisQuotaGuard(limits={"groq": QuotaLimits(rpm=2, tpm=4000, rpd=5)})
    t0 = 1000.0
    assert qg.can_consume("groq", 1500, now=t0)[0] is True
    qg.record_usage("groq", 1500, now=t0)
    assert qg.can_consume("groq", 1500, now=t0 + 1)[0] is True
    qg.record_usage("groq", 1500, now=t0 + 1)
    # 3. istek RPM sınırına takılmalı
    ok_rpm, r_rpm = qg.can_consume("groq", 500, now=t0 + 2)
    assert ok_rpm is False
    assert "rpm_limit" in r_rpm

    cb = ProviderCircuitBreaker(failure_threshold=2, open_sec=60.0, ttft_limit_sec=8.0)
    key = "openrouter/z-ai/glm-5.3:free"
    assert cb.allow_request(key, now=t0)[0] is True
    assert cb.record_failure(key, "HTTP 429", now=t0) == "CLOSED"
    assert cb.record_failure(key, "HTTP 429", now=t0 + 1) == "OPEN"
    ok_open, reason_open = cb.allow_request(key, now=t0 + 10)
    assert ok_open is False
    assert "OPEN" in reason_open
    # 61 sn sonra HALF_OPEN geçişi
    ok_half, state_half = cb.allow_request(key, now=t0 + 62)
    assert ok_half is True
    assert state_half == "HALF_OPEN"
    # Başarı ile CLOSED'a dönüş
    cb.record_success(key, ttft_sec=1.5, now=t0 + 63)
    assert cb.allow_request(key, now=t0 + 64) == (True, "CLOSED")


def test_faz53_welfare_router_speed_shadow_price_and_honest_tier() -> None:
    qg = DualAxisQuotaGuard(limits={"groq": QuotaLimits(rpm=10, tpm=8000, rpd=100)})
    cb = ProviderCircuitBreaker()
    t0 = 2000.0
    # Groq kotasını %90 doldurarak gölge fiyatını yükselt
    for i in range(9):
        qg.record_usage("groq", 500, now=t0 + i)
    assert shadow_price_lambda(qg.scarcity_ratio("groq", now=t0 + 10)) > 0.75

    candidates = [
        ("groq", "qwen/qwen3.8-27b"),
        ("openrouter", "z-ai/glm-5.3:free"),
        ("gemini", "gemini-3-flash-preview"),
    ]
    t_perf = time.perf_counter()
    ranked, skipped = rank_candidates_by_welfare(
        candidates,
        requested_tier="alaz",
        task_type="general",
        est_tokens=1200,
        quota_guard=qg,
        circuit_breaker=cb,
        now=t0 + 10,
    )
    elapsed_ms = (time.perf_counter() - t_perf) * 1000.0
    assert elapsed_ms < 20.0
    assert len(ranked) == 3
    assert skipped == []
    # Kota daraldığı için Groq ilk sırada değil, refah puanı yüksek bol kotalı sağlayıcı öne geçmeli
    assert ranked[0].provider in ("gemini", "openrouter")

    # Dürüst katman rozeti: Kün istendiğinde Flash-Lite kullanılırsa tier_downgraded=True
    eff, downgraded = resolve_effective_tier("kun", "gemini-3.5-flash-lite")
    assert eff == "yalin"
    assert downgraded is True
    eff_ok, downgraded_ok = resolve_effective_tier("kun", "z-ai/glm-5.3:free")
    assert eff_ok == "kun"
    assert downgraded_ok is False
