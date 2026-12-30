"""Faz 52 & Faz 2 — Çift Eksenli Token Bucket (RPM+TPM+RPD) & Devre Kesici (gokboru/app/quota_guard.py).

Aralık 2026 güncel 15-sağlayıcılı ücretsiz API havuzunun gerçek sınırlarını yerel
bellekte (<1 ms, sıfır LLM maliyeti) izler. Ardışık 2× 429/5xx veya TTFT > 8.0 sn
durumunda sağlayıcıyı 60 saniye OPEN durumuna alarak sıralı devir (sequential failover) yapar.
"""

from __future__ import annotations

import os
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Deque, Dict, Optional, Tuple

GROQ_MAX_TOTAL_TOKENS = 5500
CIRCUIT_FAILURE_THRESHOLD = 2
CIRCUIT_OPEN_SEC = 60.0
CIRCUIT_TTFT_LIMIT_SEC = 8.0


@dataclass(frozen=True)
class QuotaLimits:
    rpm: int
    tpm: int
    rpd: int


def default_provider_limits() -> Dict[str, QuotaLimits]:
    or_rpd = 1000 if (os.getenv("OPENROUTER_PAID_CREDIT") or "0").strip() in ("1", "true", "yes") else 50
    return {
        "groq": QuotaLimits(rpm=30, tpm=12000, rpd=1200),
        "openrouter": QuotaLimits(rpm=20, tpm=200000, rpd=or_rpd),
        "gemini": QuotaLimits(rpm=15, tpm=250000, rpd=1500),
        "cloudflare": QuotaLimits(rpm=30, tpm=100000, rpd=500),
        "nvidia": QuotaLimits(rpm=40, tpm=200000, rpd=1000),
        "mistral": QuotaLimits(rpm=30, tpm=150000, rpd=800),
        "sambanova": QuotaLimits(rpm=20, tpm=200000, rpd=240),
        "cohere": QuotaLimits(rpm=20, tpm=100000, rpd=35),
        "zai": QuotaLimits(rpm=20, tpm=120000, rpd=300),
        "upstage": QuotaLimits(rpm=25, tpm=150000, rpd=400),
        "novita": QuotaLimits(rpm=20, tpm=120000, rpd=150),
        "inference": QuotaLimits(rpm=20, tpm=120000, rpd=200),
        "clod": QuotaLimits(rpm=15, tpm=200000, rpd=50),
        "kilo": QuotaLimits(rpm=20, tpm=100000, rpd=200),
        "pollinations": QuotaLimits(rpm=20, tpm=100000, rpd=300),
        "cerebras": QuotaLimits(rpm=20, tpm=60000, rpd=500),
        "bilge": QuotaLimits(rpm=20, tpm=100000, rpd=500),
    }


class DualAxisQuotaGuard:
    """RPM + TPM + RPD izleyen iş parçacığı güvenli yerel kota bekçisi."""

    def __init__(self, limits: Optional[Dict[str, QuotaLimits]] = None) -> None:
        self._limits = dict(limits or default_provider_limits())
        self._lock = threading.RLock()
        self._minute_events: Dict[str, Deque[Tuple[float, int]]] = {}
        self._day_events: Dict[str, Deque[float]] = {}

    def _prune(self, provider: str, now: float) -> None:
        me = self._minute_events.setdefault(provider, deque())
        while me and now - me[0][0] >= 60.0:
            me.popleft()
        de = self._day_events.setdefault(provider, deque())
        while de and now - de[0] >= 86400.0:
            de.popleft()

    def get_limits(self, provider: str) -> QuotaLimits:
        return self._limits.get(provider, QuotaLimits(rpm=20, tpm=100000, rpd=500))

    def can_consume(self, provider: str, est_tokens: int, now: Optional[float] = None) -> Tuple[bool, str]:
        ts = time.monotonic() if now is None else float(now)
        if provider == "groq" and est_tokens > GROQ_MAX_TOTAL_TOKENS:
            return False, f"groq_token_cap_exceeded ({est_tokens}>{GROQ_MAX_TOTAL_TOKENS})"
        lim = self.get_limits(provider)
        with self._lock:
            self._prune(provider, ts)
            me = self._minute_events[provider]
            de = self._day_events[provider]
            used_rpm = len(me)
            used_tpm = sum(tok for _, tok in me)
            used_rpd = len(de)
            if used_rpm >= lim.rpm:
                return False, f"rpm_limit ({used_rpm}/{lim.rpm})"
            if used_tpm + max(1, est_tokens) > lim.tpm:
                return False, f"tpm_limit ({used_tpm}+{est_tokens}>{lim.tpm})"
            if used_rpd >= lim.rpd:
                return False, f"rpd_limit ({used_rpd}/{lim.rpd})"
            return True, "ok"

    def reserve(self, provider: str, tokens: int, now: Optional[float] = None):
        """Admit and account for one provider call in a single critical section."""
        with self._lock:
            ts = time.monotonic() if now is None else float(now)
            if not self.can_consume(provider, tokens, ts)[0]:
                return None
            self.record_usage(provider, tokens, ts)
            return self._minute_events[provider][-1]

    def reconcile(self, provider: str, reservation, total: int) -> None:
        """Adjust TPM only while the original reservation is in the rolling window."""
        if type(total) is not int or total <= 0:
            return
        with self._lock:
            events = self._minute_events.get(provider, ())
            for index, event in enumerate(events):
                if event is reservation:
                    events[index] = (event[0], total)
                    return

    def record_usage(self, provider: str, tokens: int, now: Optional[float] = None) -> None:
        ts = time.monotonic() if now is None else float(now)
        tok = max(1, int(tokens))
        with self._lock:
            self._prune(provider, ts)
            self._minute_events[provider].append((ts, tok))
            self._day_events[provider].append(ts)

    def scarcity_ratio(self, provider: str, now: Optional[float] = None) -> float:
        """0.0 (bol kota) ile 1.0 (tükenmiş kota) arası boyutsuz kıtlık oranı."""
        ts = time.monotonic() if now is None else float(now)
        lim = self.get_limits(provider)
        with self._lock:
            self._prune(provider, ts)
            me = self._minute_events[provider]
            de = self._day_events[provider]
            r_rpm = len(me) / max(1, lim.rpm)
            r_tpm = sum(tok for _, tok in me) / max(1, lim.tpm)
            r_rpd = len(de) / max(1, lim.rpd)
            return min(1.0, max(r_rpm, r_tpm, r_rpd))


@dataclass
class _CircuitState:
    state: str = "CLOSED"  # CLOSED | OPEN | HALF_OPEN
    consecutive_failures: int = 0
    opened_at: float = 0.0
    last_reason: str = ""


class ProviderCircuitBreaker:
    """Ardışık 2 hata (429/5xx veya TTFT > 8s) sonrası 60s OPEN devre kesici."""

    def __init__(
        self,
        failure_threshold: int = CIRCUIT_FAILURE_THRESHOLD,
        open_sec: float = CIRCUIT_OPEN_SEC,
        ttft_limit_sec: float = CIRCUIT_TTFT_LIMIT_SEC,
    ) -> None:
        self.failure_threshold = max(1, int(failure_threshold))
        self.open_sec = float(open_sec)
        self.ttft_limit_sec = float(ttft_limit_sec)
        self._lock = threading.Lock()
        self._states: Dict[str, _CircuitState] = {}

    def _entry(self, key: str) -> _CircuitState:
        st = self._states.get(key)
        if st is None:
            st = _CircuitState()
            self._states[key] = st
        return st

    def allow_request(self, key: str, now: Optional[float] = None) -> Tuple[bool, str]:
        ts = time.monotonic() if now is None else float(now)
        with self._lock:
            st = self._entry(key)
            if st.state == "CLOSED":
                return True, "CLOSED"
            if st.state == "OPEN":
                if ts - st.opened_at >= self.open_sec:
                    st.state = "HALF_OPEN"
                    return True, "HALF_OPEN"
                rem = int(max(1.0, self.open_sec - (ts - st.opened_at)))
                return False, f"OPEN ({rem}s kaldı: {st.last_reason})"
            return True, "HALF_OPEN"

    def record_success(self, key: str, ttft_sec: Optional[float] = None, now: Optional[float] = None) -> None:
        if ttft_sec is not None and float(ttft_sec) > self.ttft_limit_sec:
            self.record_failure(key, f"slow_ttft ({ttft_sec:.1f}s>{self.ttft_limit_sec:.1f}s)", now=now)
            return
        with self._lock:
            st = self._entry(key)
            st.state = "CLOSED"
            st.consecutive_failures = 0
            st.last_reason = ""

    def record_failure(self, key: str, reason: str = "", now: Optional[float] = None) -> str:
        ts = time.monotonic() if now is None else float(now)
        with self._lock:
            st = self._entry(key)
            st.consecutive_failures += 1
            st.last_reason = str(reason or "error")[:80]
            if st.state == "HALF_OPEN" or st.consecutive_failures >= self.failure_threshold:
                st.state = "OPEN"
                st.opened_at = ts
            return st.state

    def failure_probability(self, key: str, now: Optional[float] = None) -> float:
        ok, state_label = self.allow_request(key, now=now)
        if not ok:
            return 1.0
        with self._lock:
            st = self._entry(key)
            if state_label == "HALF_OPEN":
                return 0.5
            return min(0.85, st.consecutive_failures * 0.35)

    def snapshot(self) -> Dict[str, Dict[str, object]]:
        with self._lock:
            return {
                k: {
                    "state": v.state,
                    "consecutive_failures": v.consecutive_failures,
                    "last_reason": v.last_reason,
                }
                for k, v in self._states.items()
            }


GLOBAL_QUOTA_GUARD = DualAxisQuotaGuard()
GLOBAL_CIRCUIT_BREAKER = ProviderCircuitBreaker()
