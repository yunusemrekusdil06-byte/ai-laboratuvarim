"""Faz 95–96 — Sınırlı Bellekli Gözlemlenebilirlik, P95 Gecikme & SLO Telemetrisi (gokboru/app/telemetry_budget.py).

512 MB Render tek-worker ortamında harici APM/Prometheus bağımlılığı olmadan
sabit boyutlu halka tamponla (`maxlen=512`) katman bazlı P50/P95 gecikme,
hata oranı ve dürüst katman düşürme oranını ölçer.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from typing import Deque, Dict, List, Tuple


@dataclass(frozen=True)
class TurnMetric:
    tier: str
    latency_sec: float
    ok: bool
    downgraded: bool = False
    tokens_used: int = 0


@dataclass(frozen=True)
class TelemetrySummary:
    total_turns: int
    error_rate: float
    downgrade_rate: float
    p50_latency_sec: float
    p95_latency_sec: float
    total_tokens: int


def _percentile(sorted_vals: List[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 4)
    idx = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(sorted_vals[lo], 4)
    frac = idx - lo
    return round(sorted_vals[lo] + frac * (sorted_vals[hi] - sorted_vals[lo]), 4)


class LightweightTelemetry:
    def __init__(self, max_events: int = 512) -> None:
        self._events: Deque[TurnMetric] = deque(maxlen=max(16, int(max_events)))

    def record(self, metric: TurnMetric) -> None:
        self._events.append(metric)

    def summarize(self, tier: str = "") -> TelemetrySummary:
        items = [e for e in self._events if not tier or e.tier == tier]
        n = len(items)
        if n == 0:
            return TelemetrySummary(0, 0.0, 0.0, 0.0, 0.0, 0)
        latencies = sorted(max(0.0, float(e.latency_sec)) for e in items)
        errors = sum(1 for e in items if not e.ok)
        downgrades = sum(1 for e in items if e.downgraded)
        tokens = sum(max(0, int(e.tokens_used)) for e in items)
        return TelemetrySummary(
            total_turns=n,
            error_rate=round(errors / n, 4),
            downgrade_rate=round(downgrades / n, 4),
            p50_latency_sec=_percentile(latencies, 50.0),
            p95_latency_sec=_percentile(latencies, 95.0),
            total_tokens=tokens,
        )


def evaluate_slo_health(
    summary: TelemetrySummary,
    *,
    max_p95_sec: float = 6.0,
    max_error_rate: float = 0.05,
) -> Tuple[bool, Tuple[str, ...]]:
    breaches: List[str] = []
    if summary.total_turns > 0:
        if summary.p95_latency_sec > max_p95_sec:
            breaches.append(f"p95_breach:{summary.p95_latency_sec:.2f}s>{max_p95_sec:.2f}s")
        if summary.error_rate > max_error_rate:
            breaches.append(f"error_rate_breach:{summary.error_rate:.3f}>{max_error_rate:.3f}")
    return (len(breaches) == 0), tuple(breaches)
