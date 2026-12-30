"""Faz 53 — Gölge-Fiyatlı Refah Yönlendiricisi U(m,k) + Q_det (gokboru/app/router_welfare.py).

<1 ms içinde, sıfır LLM maliyetiyle çalışan deterministik refah maksimizasyonu:
    U(m, k) = Q_det(m, k) - alpha * L_hat(m) - beta * P_fail(m) - gamma * lambda_r(t)

Özellikler:
- Boyutsuz gölge fiyat lambda_r(t), DualAxisQuotaGuard kıtlık oranından konveks
  olarak hesaplanır: kota daraldıkça ücretsiz havuz otomatik korunur.
- Devre kesicisi OPEN veya kota dışı adayları eler, eleme nedenlerini şeffaf
  biçimde `skipped` listesine kaydeder.
- requested_tier ile resolved_tier ayrımını dürüst biçimde raporlar (sessiz
  kalite düşürme yasağı).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

try:
    from app.quota_guard import (
        DualAxisQuotaGuard,
        GLOBAL_CIRCUIT_BREAKER,
        GLOBAL_QUOTA_GUARD,
        ProviderCircuitBreaker,
    )
except ImportError:
    from quota_guard import (  # type: ignore
        DualAxisQuotaGuard,
        GLOBAL_CIRCUIT_BREAKER,
        GLOBAL_QUOTA_GUARD,
        ProviderCircuitBreaker,
    )


# Deterministik kalite katsayıları Q_det in [0.0, 1.0]
_BASE_QUALITY: Dict[str, float] = {
    "nvidia/nemotron-3-ultra-550b-a55b": 0.96,
    "nvidia/nemotron-3-ultra-550b-a55b:free": 0.95,
    "z-ai/glm-5.3:free": 0.91,
    "gemini-3-flash-preview": 0.90,
    "gemini-3.8-flash": 0.92,
    "gemini-helium": 0.95,
    "gemini-4-helium": 0.95,
    "particle-ai/particle-1:free": 0.92,
    "gemma-4-31b-it": 0.88,
    "openai/gpt-oss-20b": 0.83,
    "qwen/qwen4-35b-a3b": 0.89,
    "openai/gpt-oss-120b": 0.88,
    "nvidia/nemotron-3.5-super-vl:free": 0.87,
    "qwen/qwen3.8-27b": 0.85,
    "gemini-3.5-flash-lite": 0.80,
    "@cf/meta/llama-3.3-70b-instruct-fp8-fast": 0.78,
    "bilge-gemma3-27b-it": 0.82,
    "bilge-27b": 0.82,
}

# Normalize edilmiş beklenen gecikme cezası L_hat in [0.0, 1.0]
_LATENCY_PENALTY: Dict[str, float] = {
    "groq": 0.10,
    "cerebras": 0.12,
    "cloudflare": 0.22,
    "gemini": 0.26,
    "nvidia": 0.32,
    "openrouter": 0.42,
    "bilge": 0.35,
}

_TIER_RANK: Dict[str, int] = {"yalin": 1, "alaz": 2, "kun": 3}

# Modelin doğal olarak karşıladığı en yüksek katman
_MODEL_MAX_TIER: Dict[str, str] = {
    "nvidia/nemotron-3-ultra-550b-a55b": "kun",
    "nvidia/nemotron-3-ultra-550b-a55b:free": "kun",
    "z-ai/glm-5.3:free": "kun",
    "gemini-3-flash-preview": "kun",
    "gemini-3.8-flash": "kun",
    "gemini-helium": "kun",
    "qwen/qwen4-35b-a3b": "kun",
    "openai/gpt-oss-120b": "alaz",
    "gemini-4-helium": "kun",
    "particle-ai/particle-1:free": "kun",
    "GLM-5.3": "kun",
    "deepseek/deepseek-v4-pro": "kun",
    # This adapter cannot request a thinking level for Gemma.
    "gemma-4-31b-it": "alaz",
    "openai/gpt-oss-20b": "yalin",
    "nvidia/nemotron-3.5-super-vl:free": "kun",
    "qwen/qwen3.8-27b": "alaz",
    "gemini-3.5-flash-lite": "yalin",
    "@cf/meta/llama-3.3-70b-instruct-fp8-fast": "alaz",
}


@dataclass
class WelfareCandidate:
    provider: str
    model: str
    q_det: float
    shadow_price: float
    p_fail: float
    welfare_u: float
    effective_tier: str


def estimate_prompt_tokens(messages: Sequence[Dict[str, str]], max_output_tokens: int = 1024) -> int:
    total_chars = sum(len(str(m.get("content") or "")) for m in messages)
    return max(128, (total_chars // 3) + min(int(max_output_tokens), 2048))


def shadow_price_lambda(scarcity_ratio: float) -> float:
    """Kota kullanımı arttıkça konveks artan boyutsuz gölge fiyat lambda_r(t)."""
    r = max(0.0, min(1.0, float(scarcity_ratio)))
    return round(0.15 * r + 0.85 * (r * r), 4)


def compute_q_det(provider: str, model: str, tier: str = "alaz", task_type: str = "general") -> float:
    base = _BASE_QUALITY.get(model, 0.76)
    if tier == "yalin" and provider in ("groq", "cloudflare"):
        base = min(1.0, base + 0.05)
    if task_type == "code" and ("glm-5.3" in model or "gpt-oss" in model or "qwen4" in model):
        base = min(1.0, base + 0.04)
    if task_type == "vision" and ("gemini" in model or "-vl" in model):
        base = min(1.0, base + 0.06)
    return round(base, 4)


def resolve_effective_tier(requested_tier: str, model: str) -> Tuple[str, bool]:
    """İstenen katman ile seçilen modelin karşılayabildiği gerçek katmanı dürüstçe döndürür."""
    req = requested_tier if requested_tier in _TIER_RANK else "alaz"
    # Kün requires explicit capability approval, including for future aliases.
    cap = _MODEL_MAX_TIER.get(model, "alaz")
    if _TIER_RANK[cap] < _TIER_RANK[req]:
        return cap, True
    return req, False


def rank_candidates_by_welfare(
    candidates: Sequence[Tuple[str, str]],
    *,
    requested_tier: str = "alaz",
    task_type: str = "general",
    est_tokens: int = 1024,
    quota_guard: Optional[DualAxisQuotaGuard] = None,
    circuit_breaker: Optional[ProviderCircuitBreaker] = None,
    now: Optional[float] = None,
) -> Tuple[List[WelfareCandidate], List[str]]:
    """Adayları U(m,k) refah puanına göre sıralar; kota/devre dışı olanları skipped listesine ayırır."""
    qg = quota_guard or GLOBAL_QUOTA_GUARD
    cb = circuit_breaker or GLOBAL_CIRCUIT_BREAKER

    alpha = 0.28 if requested_tier == "yalin" else (0.14 if requested_tier == "alaz" else 0.06)
    beta = 0.45
    gamma = 0.25

    ranked: List[WelfareCandidate] = []
    skipped: List[str] = []

    for idx, (pid, model) in enumerate(candidates):
        cb_key = f"{pid}/{model}"
        cb_ok, cb_reason = cb.allow_request(cb_key, now=now)
        if not cb_ok:
            skipped.append(f"{cb_key}: circuit_{cb_reason}")
            continue

        q_ok, q_reason = qg.can_consume(pid, est_tokens=est_tokens, now=now)
        if not q_ok:
            skipped.append(f"{cb_key}: quota_{q_reason}")
            continue

        q_det = compute_q_det(pid, model, tier=requested_tier, task_type=task_type)
        l_hat = _LATENCY_PENALTY.get(pid, 0.30)
        # Prefer the low-latency Gemini option for short text, without
        # changing the quality score or overriding quota and circuit checks.
        prefer_fast = (requested_tier == "yalin" and model == "gemini-3.5-flash-lite"
                       and task_type in ("general", "econ"))
        p_fail = cb.failure_probability(cb_key, now=now)
        lam = shadow_price_lambda(qg.scarcity_ratio(pid, now=now))
        # Küçük deterministik sıra koruma bonusu (eşit puanlarda yapılandırılmış sırayı korur)
        order_tie = max(0.0, 0.015 - idx * 0.002)
        speed_bonus = 0.10 if prefer_fast else 0.0
        u_score = round(q_det - alpha * l_hat - beta * p_fail - gamma * lam + order_tie + speed_bonus, 4)
        eff_tier, _ = resolve_effective_tier(requested_tier, model)
        ranked.append(
            WelfareCandidate(
                provider=pid,
                model=model,
                q_det=q_det,
                shadow_price=lam,
                p_fail=p_fail,
                welfare_u=u_score,
                effective_tier=eff_tier,
            )
        )

    ranked.sort(key=lambda c: c.welfare_u, reverse=True)
    return ranked, skipped
