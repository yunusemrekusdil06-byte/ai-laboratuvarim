"""Faz 79 — Canlı Kanarya Sağlık & Ölçüm Probu (gokboru/app/canary_probe.py).

Render Free Tier (512 MB RAM, tek worker) + Turso SQLite canlı ortamı için
deterministik sağlık, gecikme (TTFT), SSE tamponlama önleme başlıkları ve
RSS bellek tavanı (<= 420 MB uyarı / <= 480 MB durdurma) denetleyicisi.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Tuple

RSS_WARN_MB = 420.0
RSS_FAIL_MB = 480.0

TIER_TTFT_BUDGET_SEC: Dict[str, float] = {
    "yalin": 3.0,
    "alaz": 6.0,
    "kun": 10.0,
}


@dataclass(frozen=True)
class CanarySnapshot:
    http_status: int
    ttft_sec: float
    rss_mb: float
    tier: str = "alaz"
    sse_headers: Mapping[str, str] = ()  # type: ignore[assignment]
    db_ok: bool = True


@dataclass(frozen=True)
class CanaryEvaluation:
    passed: bool
    warnings: Tuple[str, ...]
    failures: Tuple[str, ...]


def check_sse_anti_buffering_headers(headers: Mapping[str, str]) -> Tuple[bool, Tuple[str, ...]]:
    lower = {str(k).lower(): str(v).lower() for k, v in (headers or {}).items()}
    missing: List[str] = []
    cc = lower.get("cache-control", "")
    if "no-cache" not in cc or "no-transform" not in cc:
        missing.append("cache-control: no-cache, no-transform")
    if lower.get("x-accel-buffering", "").strip() != "no":
        missing.append("x-accel-buffering: no")
    return (len(missing) == 0), tuple(missing)


def evaluate_canary_snapshot(
    snapshot: CanarySnapshot,
    *,
    require_sse_headers: bool = False,
) -> CanaryEvaluation:
    warnings: List[str] = []
    failures: List[str] = []

    if snapshot.http_status < 200 or snapshot.http_status >= 400:
        failures.append(f"http_status_unhealthy:{snapshot.http_status}")

    if not snapshot.db_ok:
        failures.append("turso_db_unreachable")

    tier_key = (snapshot.tier or "alaz").strip().lower()
    budget = TIER_TTFT_BUDGET_SEC.get(tier_key, 6.0)
    if snapshot.ttft_sec > budget:
        failures.append(f"ttft_budget_exceeded:{snapshot.ttft_sec:.2f}s>{budget:.2f}s")
    elif snapshot.ttft_sec > budget * 0.8:
        warnings.append(f"ttft_near_budget:{snapshot.ttft_sec:.2f}s/{budget:.2f}s")

    if snapshot.rss_mb > RSS_FAIL_MB:
        failures.append(f"rss_oom_danger:{snapshot.rss_mb:.1f}MB>{RSS_FAIL_MB:.0f}MB")
    elif snapshot.rss_mb > RSS_WARN_MB:
        warnings.append(f"rss_high:{snapshot.rss_mb:.1f}MB>{RSS_WARN_MB:.0f}MB")

    if require_sse_headers:
        ok_hdr, missing = check_sse_anti_buffering_headers(snapshot.sse_headers)
        if not ok_hdr:
            failures.append("sse_headers_missing:" + ";".join(missing))

    return CanaryEvaluation(
        passed=(len(failures) == 0),
        warnings=tuple(warnings),
        failures=tuple(failures),
    )


def get_current_process_rss_mb() -> float:
    """Linux /proc/self/status VmRSS değerini MB cinsinden döndürür (bağımlılıksız)."""
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    kb = float(line.split()[1])
                    return round(kb / 1024.0, 2)
    except OSError:
        pass
    return 0.0


def probe_live_health_url(base_url: str, timeout_sec: float = 5.0) -> CanaryEvaluation:
    """Canlı Render/yerel sunucu `/health` ucunu pooled httpx ile doğrular."""
    import time
    import httpx

    url = base_url.rstrip("/") + "/health"
    t0 = time.monotonic()
    try:
        with httpx.Client(timeout=timeout_sec) as client:
            resp = client.get(url)
        dt = time.monotonic() - t0
        db_ok = True
        try:
            body = resp.json()
            if isinstance(body, dict) and body.get("db_ok") is False:
                db_ok = False
        except ValueError:
            pass
        snap = CanarySnapshot(
            http_status=resp.status_code,
            ttft_sec=round(dt, 3),
            rss_mb=get_current_process_rss_mb(),
            tier="yalin",
            sse_headers=dict(resp.headers),
            db_ok=db_ok,
        )
        return evaluate_canary_snapshot(snap, require_sse_headers=False)
    except Exception as exc:
        return CanaryEvaluation(passed=False, warnings=(), failures=(f"probe_error:{type(exc).__name__}",))
