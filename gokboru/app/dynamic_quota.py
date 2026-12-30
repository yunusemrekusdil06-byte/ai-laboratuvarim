"""UTC daily application budgets (D5 policy — 28 Aralık 2026).

- Founder / admin: up to 100% of total capacity (never blocked by %35 cap or guest limit).
- Guest (unauthenticated): 10 Yalın, 2 Alaz, 0 Kün (Kün always locked).
- Registered users (authenticated, non-admin): shared Alaz + Kün pool capped at 35% of
  total capacity; once exhausted, Alaz and Kün lock with exact Turkish busy messages and
  only Yalın remains open.
"""
from __future__ import annotations

import math
import os
import threading
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

ADMIN_RESERVE_ALPHA = 0.65
REGISTERED_SHARED_CAP_RATIO = 0.35

GUEST_DAILY_LIMITS: Dict[str, int] = {
    "yalin": 10,
    "alaz": 2,
    "kun": 0,
}

LOCK_MSG_GUEST_KUN = "Kün modunu kullanmak için hesap oluşturun"
LOCK_MSG_GUEST_ALAZ = "Misafir Alaz sınırına ulaştınız. Devam etmek için hesap oluşturun."
LOCK_MSG_GUEST_YALIN = "Misafir Yalın sınırına ulaştınız. Devam etmek için hesap oluşturun."
LOCK_MSG_BUSY_ALAZ = "Şu an Gökbörü'ye çok ilgi olduğundan geçici olarak Alaz modu kullanılamıyor"
LOCK_MSG_BUSY_KUN = "Şu an Gökbörü'ye çok ilgi olduğundan geçici olarak Kün modu kullanılamıyor"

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

def _tier_membership() -> Dict[str, Tuple[str, ...]]:
    # Capacity follows eligible primary/fallback routes, not a stale provider list.
    from .providers import TIER_DEFINITIONS
    from .router_welfare import resolve_effective_tier
    return {
        tier: tuple(dict.fromkeys(
            pid for pid, model in cfg["task_chains"]["general"]
            if not resolve_effective_tier(tier, model)[1]
        ))
        for tier, cfg in TIER_DEFINITIONS.items()
    }


TIER_PROVIDER_MEMBERSHIP = _tier_membership()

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
    locked: bool = False
    lock_message: str = ""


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
        for x in (os.getenv("GOKBORU_CLOSE_USERS") or "").split(",")
        if x.strip()
    }
    pid_low = (profile_id or "").strip().lower()
    if pid_low in close_ids or (email and email.strip().lower() in close_ids):
        return "yakin", PRIORITY_WEIGHTS["yakin"]
    if not pid_low or pid_low in ("guest", "misafir", "anon"):
        return "misafir", PRIORITY_WEIGHTS["misafir"]
    return "standart", PRIORITY_WEIGHTS["standart"]


def _guest_lock_message(tier: str) -> str:
    if tier == "kun":
        return LOCK_MSG_GUEST_KUN
    if tier == "alaz":
        return LOCK_MSG_GUEST_ALAZ
    return LOCK_MSG_GUEST_YALIN


def _busy_lock_message(tier: str) -> str:
    if tier == "kun":
        return LOCK_MSG_BUSY_KUN
    if tier == "alaz":
        return LOCK_MSG_BUSY_ALAZ
    return ""


class DynamicQuotaEngine:
    """Thread-safe D5 dinamik kota motoru."""

    def __init__(self, alpha: float = ADMIN_RESERVE_ALPHA) -> None:
        self.alpha = max(0.1, min(0.8, float(alpha)))
        self._lock = threading.Lock()
        self._day_key: str = time.strftime("%Y-%m-%d", time.gmtime())
        self._tier_used_total: Dict[str, int] = {"yalin": 0, "alaz": 0, "kun": 0}
        self._admin_used: Dict[str, int] = {"yalin": 0, "alaz": 0, "kun": 0}
        self._registered_used: Dict[str, int] = {"yalin": 0, "alaz": 0, "kun": 0}
        self._user_tier_used: Dict[Tuple[str, str], int] = {}
        self._active_users: Dict[str, Tuple[float, float]] = {}  # uid -> (last_seen, weight)

    def _maybe_rollover(self) -> None:
        today = time.strftime("%Y-%m-%d", time.gmtime())
        if today != self._day_key:
            self._day_key = today
            self._tier_used_total = {"yalin": 0, "alaz": 0, "kun": 0}
            self._admin_used = {"yalin": 0, "alaz": 0, "kun": 0}
            self._registered_used = {"yalin": 0, "alaz": 0, "kun": 0}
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
            if provider_key_counts is not None and int(provider_key_counts.get(pid, 0)) <= 0:
                continue
            # All keys share the same local requests-per-day counter.
            total += int(math.floor(base_cap / cost))
        return total

    def _premium_capacity(self, provider_key_counts: Optional[Dict[str, int]] = None) -> int:
        return max(
            self.compute_tier_capacity("alaz", provider_key_counts),
            self.compute_tier_capacity("kun", provider_key_counts),
        )

    def _registered_premium_cap(self, provider_key_counts: Optional[Dict[str, int]] = None) -> int:
        cap = self._premium_capacity(provider_key_counts)
        return int(math.floor(cap * REGISTERED_SHARED_CAP_RATIO))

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

            # 1) Kurucu / Admin: toplam kotanın %100'üne kadar sınırsız erişim
            if uclass == "admin":
                cap = (
                    self.compute_tier_capacity("yalin", provider_key_counts)
                    if req_tier == "yalin"
                    else self._premium_capacity(provider_key_counts)
                )
                used_owner = (
                    self._admin_used["yalin"]
                    if req_tier == "yalin"
                    else self._admin_used["alaz"] + self._admin_used["kun"]
                )
                left = max(0, cap - used_owner)
                rho = min(1.0, used_owner / max(1, cap))
                return QuotaDecision(
                    allowed=left > 0,
                    requested_tier=req_tier,
                    effective_tier=req_tier,
                    downgraded=False,
                    is_admin=True,
                    user_class="admin",
                    used_today=used_owner,
                    dynamic_limit=cap,
                    remaining=left,
                    congestion_rho=round(rho, 4),
                    beta_factor=round(congestion_beta(rho), 4),
                    reason="ok" if left > 0 else "daily_pool_exhausted",
                    locked=False,
                    lock_message="",
                )

            self._active_users[uid] = (ts, weight)

            # 2) Misafir: 10 Yalın / 2 Alaz / 0 Kün (Kün her zaman kilitli)
            if uclass == "misafir":
                limit = GUEST_DAILY_LIMITS.get(req_tier, 0)
                used_guest = self._user_tier_used.get((uid, req_tier), 0)
                if req_tier == "kun":
                    return QuotaDecision(
                        allowed=False,
                        requested_tier="kun",
                        effective_tier="yalin",
                        downgraded=True,
                        is_admin=False,
                        user_class="misafir",
                        used_today=used_guest,
                        dynamic_limit=0,
                        remaining=0,
                        congestion_rho=1.0,
                        beta_factor=1.0,
                        reason="login_required",
                        locked=True,
                        lock_message=LOCK_MSG_GUEST_KUN,
                    )
                left = max(0, limit - used_guest)
                rho = min(1.0, used_guest / max(1, limit))
                eff = req_tier if left > 0 else "yalin"
                return QuotaDecision(
                    allowed=left > 0,
                    requested_tier=req_tier,
                    effective_tier=eff,
                    downgraded=(req_tier == "alaz" and left == 0),
                    is_admin=False,
                    user_class="misafir",
                    used_today=used_guest,
                    dynamic_limit=limit,
                    remaining=left,
                    congestion_rho=round(rho, 4),
                    beta_factor=round(congestion_beta(rho), 4),
                    reason="ok" if left > 0 else "guest_limit_reached",
                    locked=(left == 0),
                    lock_message="" if left > 0 else _guest_lock_message(req_tier),
                )

            # 3) Kayıtlı kullanıcılar: Yalın açık kalır; Alaz+Kün toplamı %35 tavanıyla sınırlı
            used_user = self._user_tier_used.get((uid, req_tier), 0)
            if req_tier == "yalin":
                cap_y = self.compute_tier_capacity("yalin", provider_key_counts)
                reg_y = self._registered_used["yalin"]
                left_y = max(1, cap_y - reg_y)
                rho_y = min(1.0, reg_y / max(1, cap_y))
                return QuotaDecision(
                    allowed=True,
                    requested_tier="yalin",
                    effective_tier="yalin",
                    downgraded=False,
                    is_admin=False,
                    user_class=uclass,
                    used_today=used_user,
                    dynamic_limit=used_user + left_y,
                    remaining=left_y,
                    congestion_rho=round(rho_y, 4),
                    beta_factor=round(congestion_beta(rho_y), 4),
                    reason="ok",
                    locked=False,
                    lock_message="",
                )

            reg_cap = self._registered_premium_cap(provider_key_counts)
            reg_used_premium = self._registered_used["alaz"] + self._registered_used["kun"]
            left = max(0, reg_cap - reg_used_premium)
            rho = min(1.0, reg_used_premium / max(1, reg_cap))
            if left == 0:
                return QuotaDecision(
                    allowed=False,
                    requested_tier=req_tier,
                    effective_tier="yalin",
                    downgraded=True,
                    is_admin=False,
                    user_class=uclass,
                    used_today=self._user_tier_used.get((uid, "alaz"), 0) + self._user_tier_used.get((uid, "kun"), 0),
                    dynamic_limit=reg_cap,
                    remaining=0,
                    congestion_rho=1.0,
                    beta_factor=round(congestion_beta(1.0), 4),
                    reason="registered_cap_exceeded",
                    locked=True,
                    lock_message=_busy_lock_message(req_tier),
                )
            return QuotaDecision(
                allowed=True,
                requested_tier=req_tier,
                effective_tier=req_tier,
                downgraded=False,
                is_admin=False,
                user_class=uclass,
                used_today=used_user,
                dynamic_limit=reg_cap,
                remaining=left,
                congestion_rho=round(rho, 4),
                beta_factor=round(congestion_beta(rho), 4),
                reason="ok",
                locked=False,
                lock_message="",
            )

    def record_turn(
        self,
        profile_id: str,
        tier: str,
        email: str = "",
        is_admin: bool = False,
        now: Optional[float] = None,
    ) -> str:
        t = (tier or "alaz").strip().lower()
        if t not in ("yalin", "alaz", "kun"):
            t = "alaz"
        uid = (profile_id or "guest").strip().lower() or "guest"
        ts = time.monotonic() if now is None else float(now)
        uclass, weight = classify_user_priority(uid, email=email, is_admin=is_admin)
        with self._lock:
            self._maybe_rollover()
            self._prune_active(ts)
            if uclass == "admin":
                self._admin_used[t] += 1
            else:
                self._active_users[uid] = (ts, weight)
                if uclass != "misafir":
                    self._registered_used[t] += 1
            self._tier_used_total[t] = self._tier_used_total.get(t, 0) + 1
            self._user_tier_used[(uid, t)] = self._user_tier_used.get((uid, t), 0) + 1
            return self._day_key

    def release_turn(
        self,
        profile_id: str,
        tier: str,
        day: str,
        is_admin: bool = False,
        email: str = "",
    ) -> None:
        uid = (profile_id or "guest").strip().lower() or "guest"
        key = (uid, tier)
        uclass, _ = classify_user_priority(uid, email=email, is_admin=is_admin)
        with self._lock:
            if self._day_key != day or self._user_tier_used.get(key, 0) < 1:
                return
            if uclass == "admin":
                self._admin_used[tier] = max(0, self._admin_used.get(tier, 0) - 1)
            elif uclass != "misafir":
                self._registered_used[tier] = max(0, self._registered_used.get(tier, 0) - 1)
            self._tier_used_total[tier] = max(0, self._tier_used_total.get(tier, 0) - 1)
            self._user_tier_used[key] -= 1
            if not self._user_tier_used[key]:
                del self._user_tier_used[key]

    def user_status_payload(
        self,
        profile_id: str,
        email: str = "",
        is_admin: bool = False,
        provider_key_counts: Optional[Dict[str, int]] = None,
    ) -> Dict[str, Any]:
        tiers_out: Dict[str, Any] = {}
        locked_tiers: List[str] = []
        lock_messages: Dict[str, str] = {}
        for t in ("yalin", "alaz", "kun"):
            dec = self.evaluate(
                profile_id=profile_id,
                tier=t,
                email=email,
                is_admin=is_admin,
                provider_key_counts=provider_key_counts,
            )
            if dec.locked:
                locked_tiers.append(t)
                if dec.lock_message:
                    lock_messages[t] = dec.lock_message
            tiers_out[t] = {
                "used": dec.used_today,
                "limit": dec.dynamic_limit,
                "remaining": dec.remaining,
                "unlimited": bool(dec.is_admin),
                "locked": bool(dec.locked),
                "lock_message": dec.lock_message,
                "reason": dec.reason,
                "effective_tier": dec.effective_tier,
                "downgraded": bool(dec.downgraded),
                "pool": "yalin" if t == "yalin" else "alaz_kun",
                "congestion_rho": dec.congestion_rho,
                "beta_factor": dec.beta_factor,
                "soft_fallback": bool(dec.downgraded),
            }
        uclass, weight = classify_user_priority(profile_id, email=email, is_admin=is_admin)
        active_providers = sum(1 for v in (provider_key_counts or {}).values() if int(v) > 0)
        with self._lock:
            self._maybe_rollover()
            reg_used_prem = self._registered_used["alaz"] + self._registered_used["kun"]
        prem_cap = self._premium_capacity(provider_key_counts)
        reg_cap = self._registered_premium_cap(provider_key_counts)
        reg_used_pct = round(min(100.0, (reg_used_prem / max(1, prem_cap)) * 100.0), 2)
        return {
            "policy": "d5",
            "day_utc": self._day_key,
            "user_class": uclass,
            "authenticated": uclass != "misafir",
            "is_admin": uclass == "admin",
            "priority_weight": weight,
            "admin_reserve_alpha": self.alpha,
            "registered_cap_ratio": REGISTERED_SHARED_CAP_RATIO,
            "registered_cap_reached": reg_used_prem >= reg_cap,
            "registered_used_pct": reg_used_pct,
            "active_provider_count": active_providers,
            "active_providers": active_providers,
            "active_users_30m": len(self._active_users),
            "locked_tiers": locked_tiers,
            "lock_messages": lock_messages,
            "yalin_remaining": tiers_out["yalin"]["remaining"],
            "yalin_limit": tiers_out["yalin"]["limit"],
            "alaz_remaining": tiers_out["alaz"]["remaining"],
            "alaz_limit": tiers_out["alaz"]["limit"],
            "kun_remaining": tiers_out["kun"]["remaining"],
            "kun_limit": tiers_out["kun"]["limit"],
            "tiers": tiers_out,
        }

    def admin_overview_payload(
        self,
        provider_key_counts: Dict[str, int],
    ) -> Dict[str, Any]:
        with self._lock:
            self._maybe_rollover()
            self._prune_active(time.monotonic())
            usage = self._tier_used_total.copy()
            owner_used = self._admin_used.copy()
            reg_used = self._registered_used.copy()
            active_users = len(self._active_users)
        tier_caps = {
            t: {
                "total_capacity": self.compute_tier_capacity(t, provider_key_counts),
                "shared_pool": int(math.floor(self.compute_tier_capacity(t, provider_key_counts) * REGISTERED_SHARED_CAP_RATIO)),
                "admin_reserve": self.compute_tier_capacity(t, provider_key_counts),
                "used_today": usage[t],
                "registered_used_today": reg_used[t],
                "owner_used_today": owner_used[t],
            }
            for t in ("yalin", "alaz", "kun")
        }
        combined = self._premium_capacity(provider_key_counts)
        reg_cap = self._registered_premium_cap(provider_key_counts)
        reg_spent = reg_used["alaz"] + reg_used["kun"]
        owner_spent = owner_used["alaz"] + owner_used["kun"]
        return {
            "policy": "d5",
            "day_utc": self._day_key,
            "alpha": self.alpha,
            "registered_cap_ratio": REGISTERED_SHARED_CAP_RATIO,
            "active_users_30m": active_users,
            "estimated_alaz_kun": {
                "total_capacity": combined,
                "owner_remaining": max(0, combined - owner_spent),
                "registered_cap": reg_cap,
                "registered_remaining": max(0, reg_cap - reg_spent),
                "others_remaining": max(0, reg_cap - reg_spent),
            },
            "provider_key_counts": dict(provider_key_counts),
            "tiers": tier_caps,
        }


GLOBAL_DYNAMIC_QUOTA = DynamicQuotaEngine()
