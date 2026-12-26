"""Faz 2 — Dinamik Matematiksel Kota Motoru (gokboru/app/dynamic_quota.py).

Onaylanan matematiksel kota modeli:
  - Katman bazlı günlük etkin kapasite: C_m = sum_{p in P_m} floor(L_p / c_{p,m})
  - Yönetici rezervi: alpha = 0.45 (yunusemrekusdil06@gmail.com sınırsız)
  - Paylaşımlı havuz: C_m^pay = (1 - alpha) * C_m
  - Öncelik ağırlıkları: w_yakin = 3.0, w_standart = 1.0, w_misafir = 0.35
  - Yoğunluk çarpanı: beta(rho) = 1 / (1 + max(0, rho - 0.7)^2)
  - Dinamik kota: Q_{u,m}(t) = floor((w_u / sum_{j in A(t)} w_j) * R_m(t) * beta(rho(t)))
  - Yumuşak düşüş (soft fallback): Kün/Alaz kotası biterse hata yerine Yalın'a geçer.
"""

from __future__ import annotations

import math
import os
import threading
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

ADMIN_RESERVE_ALPHA = 0.45

PRIORITY_WEIGHTS: Dict[str, float] = {
    "yakin": 3.0,
    "standart": 1.0,
    "misafir": 0.35,
}

# Katman başına ortalama istek maliyet katsayısı (c_{p,m})
TIER_COST_FACTOR: Dict[str, float] = {
    "yalin": 1.0,
    "alaz": 1.8,
    "kun": 3.2,
}

# Sağlayıcı başına günlük tahmini istek kapasitesi (L_p) — Aralık 2026
PROVIDER_DAILY_CAPACITY: Dict[str, int] = {
    "gemini": 1500,       # Flash-Lite 500 + Gemma 3 + çift anahtar ölçeği
    "groq": 1200,         # Llama 8B/70B/Scout + gpt-oss-120b
    "nvidia": 1000,       # ~40 RPM katalog havuzu
    "cloudflare": 500,    # 10.000 Neurons/gün
    "mistral": 800,       # Free Mode + Codestral
    "sambanova": 240,     # Free tier + $5 deneme
    "openrouter": 50,     # :free 50 RPD (kredi varsa 1000)
    "cohere": 35,         # 1.000/ay (~35/gün)
    "zai": 300,           # 3 ücretsiz GLM Flash
    "upstage": 400,       # $10 deneme havuzu
    "novita": 150,        # Kredi havuzu
    "inference": 200,     # Kredi havuzu
    "clod": 50,           # 50 ücretsiz metin isteği/gün
    "kilo": 200,          # Ücretsiz gateway
    "pollinations": 300,  # Acil yedek gateway
}

TIER_PROVIDER_MEMBERSHIP: Dict[str, Tuple[str, ...]] = {
    "yalin": ("groq", "gemini", "cloudflare", "zai", "mistral", "upstage", "cohere", "clod", "kilo", "pollinations"),
    "alaz": ("gemini", "groq", "mistral", "sambanova", "nvidia", "upstage", "openrouter", "clod", "inference", "novita"),
    "kun": ("nvidia", "groq", "sambanova", "gemini", "openrouter", "mistral", "upstage", "novita"),
}

ACTIVE_WINDOW_SEC = 1800.0  # Son 30 dakikada aktif kullanıcı kümesi A(t)


@dataclass(frozen=True)
class QuotaDecision:
    allowed: bool
    requested_tier: str
    effective_tier: str
    downgraded: bool
    is_admin: bool
    user_class: str
    used_today: int
    dynamic_limit: int
    remaining: int
    congestion_rho: float
    beta_factor: float
    reason: str


def congestion_beta(rho: float) -> float:
    r = max(0.0, min(1.0, float(rho)))
    excess = max(0.0, r - 0.7)
    return 1.0 / (1.0 + excess * excess)


def classify_user_priority(
    profile_id: str,
    email: str = "",
    is_admin: bool = False,
) -> Tuple[str, float]:
    if is_admin:
        return "admin", 10.0
    admin_emails = {
        e.strip().lower()
        for e in (os.getenv("GOKBORU_ADMIN_EMAILS") or "yunusemrekusdil06@gmail.com").split(",")
        if e.strip()
    }
    if email and email.strip().lower() in admin_emails:
        return "admin", 10.0

    close_ids = {
        x.strip().lower()
        for x in (os.getenv("GOKBORU_CLOSE_USERS") or "samet,samet_temizer").split(",")
        if x.strip()
    }
    pid_low = (profile_id or "").strip().lower()
    if pid_low in close_ids or (email and email.strip().lower() in close_ids):
        return "yakin", PRIORITY_WEIGHTS["yakin"]
    if not pid_low or pid_low in ("guest", "misafir", "anon"):
        return "misafir", PRIORITY_WEIGHTS["misafir"]
    return "standart", PRIORITY_WEIGHTS["standart"]


class DynamicQuotaEngine:
    """Thread-safe matematiksel dinamik kota motoru."""

    def __init__(self, alpha: float = ADMIN_RESERVE_ALPHA) -> None:
        self.alpha = max(0.1, min(0.8, float(alpha)))
        self._lock = threading.Lock()
        self._day_key: str = time.strftime("%Y-%m-%d", time.gmtime())
        self._tier_used_total: Dict[str, int] = {"yalin": 0, "alaz": 0, "kun": 0}
        self._user_tier_used: Dict[Tuple[str, str], int] = {}
        self._active_users: Dict[str, Tuple[float, float]] = {}  # uid -> (last_seen, weight)

    def _maybe_rollover(self) -> None:
        today = time.strftime("%Y-%m-%d", time.gmtime())
        if today != self._day_key:
            self._day_key = today
            self._tier_used_total = {"yalin": 0, "alaz": 0, "kun": 0}
            self._user_tier_used.clear()

    def _prune_active(self, now: float) -> None:
        stale = [uid for uid, (ts, _) in self._active_users.items() if now - ts > ACTIVE_WINDOW_SEC]
        for uid in stale:
            self._active_users.pop(uid, None)

    def compute_tier_capacity(
        self,
        tier: str,
        provider_key_counts: Optional[Dict[str, int]] = None,
    ) -> int:
        t = tier if tier in TIER_PROVIDER_MEMBERSHIP else "yalin"
        cost = TIER_COST_FACTOR.get(t, 1.0)
        or_paid = (os.getenv("OPENROUTER_PAID_CREDIT") or "0").strip().lower() in ("1", "true", "yes")
        total = 0
        for pid in TIER_PROVIDER_MEMBERSHIP[t]:
            base_cap = PROVIDER_DAILY_CAPACITY.get(pid, 100)
            if pid == "openrouter" and or_paid:
                base_cap = 1000
            if provider_key_counts is not None:
                kcnt = int(provider_key_counts.get(pid, 0))
                if kcnt <= 0:
                    continue
                eff_cap = base_cap * min(kcnt, 4)
            else:
                eff_cap = base_cap
            total += int(math.floor(eff_cap / cost))
        return max(30, total)

    def evaluate(
        self,
        profile_id: str,
        tier: str,
        email: str = "",
        is_admin: bool = False,
        provider_key_counts: Optional[Dict[str, int]] = None,
        now: Optional[float] = None,
    ) -> QuotaDecision:
        req_tier = (tier or "alaz").strip().lower()
        if req_tier not in ("yalin", "alaz", "kun"):
            req_tier = "alaz"
        ts = time.monotonic() if now is None else float(now)
        uid = (profile_id or "guest").strip().lower() or "guest"
        uclass, weight = classify_user_priority(uid, email=email, is_admin=is_admin)

        with self._lock:
            self._maybe_rollover()
            self._prune_active(ts)
            if uclass != "admin":
                self._active_users[uid] = (ts, weight)

            c_total = self.compute_tier_capacity(req_tier, provider_key_counts)
            c_shared = max(10, int(math.floor((1.0 - self.alpha) * c_total)))
            used_total = self._tier_used_total.get(req_tier, 0)
            used_user = self._user_tier_used.get((uid, req_tier), 0)
            rho = min(1.0, used_total / max(1, c_shared))
            beta = congestion_beta(rho)

            if uclass == "admin":
                return QuotaDecision(
                    allowed=True,
                    requested_tier=req_tier,
                    effective_tier=req_tier,
                    downgraded=False,
                    is_admin=True,
                    user_class="admin",
                    used_today=used_user,
                    dynamic_limit=999999,
                    remaining=999999,
                    congestion_rho=round(rho, 4),
                    beta_factor=round(beta, 4),
                    reason="admin_reserve_unlimited",
                )

            # Aktif kullanıcı ağırlık toplamı (tek kullanıcı varken yumuşak taban payı = max(weight, 4.0))
            sum_w = sum(w for _, w in self._active_users.values())
            denom = max(sum_w, weight + 1.0)
            rem_pool = max(0, c_shared - used_total)
            raw_share = (weight / denom) * rem_pool * beta
            # Dinamik kullanıcı tavanı (mevcut kullanım + kalan hak)
            dyn_remaining = max(0, int(math.floor(raw_share)))
            dyn_limit = used_user + dyn_remaining

            # Minimum taban güvencesi (havuzda yer varsa yakın kullanıcıya en az 15 Kün / 40 Alaz)
            if rem_pool > 0 and req_tier == "yalin":
                dyn_remaining = max(dyn_remaining, min(rem_pool, 25))
                dyn_limit = used_user + dyn_remaining

            if dyn_remaining > 0:
                return QuotaDecision(
                    allowed=True,
                    requested_tier=req_tier,
                    effective_tier=req_tier,
                    downgraded=False,
                    is_admin=False,
                    user_class=uclass,
                    used_today=used_user,
                    dynamic_limit=dyn_limit,
                    remaining=dyn_remaining,
                    congestion_rho=round(rho, 4),
                    beta_factor=round(beta, 4),
                    reason="ok",
                )

            # Yumuşak düşüş (soft fallback): Kün/Alaz biterse Yalın'a geç
            if req_tier in ("kun", "alaz"):
                return QuotaDecision(
                    allowed=True,
                    requested_tier=req_tier,
                    effective_tier="yalin",
                    downgraded=True,
                    is_admin=False,
                    user_class=uclass,
                    used_today=used_user,
                    dynamic_limit=dyn_limit,
                    remaining=0,
                    congestion_rho=round(rho, 4),
                    beta_factor=round(beta, 4),
                    reason=f"soft_fallback_{req_tier}_to_yalin",
                )

            return QuotaDecision(
                allowed=False,
                requested_tier=req_tier,
                effective_tier="yalin",
                downgraded=False,
                is_admin=False,
                user_class=uclass,
                used_today=used_user,
                dynamic_limit=dyn_limit,
                remaining=0,
                congestion_rho=round(rho, 4),
                beta_factor=round(beta, 4),
                reason="daily_pool_exhausted",
            )

    def record_turn(
        self,
        profile_id: str,
        tier: str,
        email: str = "",
        is_admin: bool = False,
        now: Optional[float] = None,
    ) -> None:
        t = (tier or "alaz").strip().lower()
        if t not in ("yalin", "alaz", "kun"):
            t = "alaz"
        uid = (profile_id or "guest").strip().lower() or "guest"
        ts = time.monotonic() if now is None else float(now)
        uclass, weight = classify_user_priority(uid, email=email, is_admin=is_admin)
        with self._lock:
            self._maybe_rollover()
            self._prune_active(ts)
            if uclass != "admin":
                self._active_users[uid] = (ts, weight)
            self._tier_used_total[t] = self._tier_used_total.get(t, 0) + 1
            self._user_tier_used[(uid, t)] = self._user_tier_used.get((uid, t), 0) + 1

    def user_status_payload(
        self,
        profile_id: str,
        email: str = "",
        is_admin: bool = False,
        provider_key_counts: Optional[Dict[str, int]] = None,
    ) -> Dict[str, Any]:
        tiers_out: Dict[str, Any] = {}
        for t in ("yalin", "alaz", "kun"):
            dec = self.evaluate(
                profile_id=profile_id,
                tier=t,
                email=email,
                is_admin=is_admin,
                provider_key_counts=provider_key_counts,
            )
            tiers_out[t] = {
                "used": dec.used_today,
                "limit": dec.dynamic_limit,
                "remaining": dec.remaining,
                "unlimited": dec.is_admin,
                "congestion_rho": dec.congestion_rho,
                "beta_factor": dec.beta_factor,
                "soft_fallback": dec.downgraded,
            }
        uclass, weight = classify_user_priority(profile_id, email=email, is_admin=is_admin)
        active_providers = sum(1 for v in (provider_key_counts or {}).values() if int(v) > 0)
        return {
            "day_utc": self._day_key,
            "user_class": uclass,
            "priority_weight": weight,
            "admin_reserve_alpha": self.alpha,
            "active_provider_count": active_providers,
            "active_users_30m": len(self._active_users),
            "tiers": tiers_out,
        }

    def admin_overview_payload(
        self,
        provider_key_counts: Dict[str, int],
    ) -> Dict[str, Any]:
        tier_caps = {
            t: {
                "total_capacity": self.compute_tier_capacity(t, provider_key_counts),
                "shared_pool": int(math.floor((1.0 - self.alpha) * self.compute_tier_capacity(t, provider_key_counts))),
                "admin_reserve": int(math.ceil(self.alpha * self.compute_tier_capacity(t, provider_key_counts))),
                "used_today": self._tier_used_total.get(t, 0),
            }
            for t in ("yalin", "alaz", "kun")
        }
        return {
            "day_utc": self._day_key,
            "alpha": self.alpha,
            "active_users_30m": len(self._active_users),
            "provider_key_counts": dict(provider_key_counts),
            "tiers": tier_caps,
        }


GLOBAL_DYNAMIC_QUOTA = DynamicQuotaEngine()
