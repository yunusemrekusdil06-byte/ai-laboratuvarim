#!/usr/bin/env python3
"""Faz 79 — Canlı Kanarya Sağlık Probu CLI (scripts/canary_check.py)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from gokboru.app.canary_probe import (  # noqa: E402
    CanarySnapshot,
    evaluate_canary_snapshot,
    get_current_process_rss_mb,
    probe_live_health_url,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Gökbörü AI Faz 79 Canlı Kanarya Probu")
    parser.add_argument("--url", default="", help="Canlı sunucu kök URL'si (ör. https://gokboru.onrender.com)")
    args = parser.parse_args()

    if args.url:
        ev = probe_live_health_url(args.url)
    else:
        snap = CanarySnapshot(
            http_status=200,
            ttft_sec=0.15,
            rss_mb=get_current_process_rss_mb(),
            tier="yalin",
            sse_headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
            db_ok=True,
        )
        ev = evaluate_canary_snapshot(snap, require_sse_headers=True)

    for w in ev.warnings:
        print(f"[WARN] {w}")
    for f in ev.failures:
        print(f"[FAIL] {f}", file=sys.stderr)
    if ev.passed:
        print("CANARY_PROBE_OK")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
