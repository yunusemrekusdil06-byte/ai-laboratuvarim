#!/usr/bin/env python3
"""Faz 77 — Antigravity Blue Team Kapı CLI Çalıştırıcısı (scripts/blue_team_gate_v2.py)."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from gokboru.app.blue_team_gates import run_blue_team_gates  # noqa: E402


def main() -> int:
    report = run_blue_team_gates(REPO_ROOT)
    for chk in report.checks:
        status = "PASS" if chk.passed else "FAIL"
        print(f"[{status}] {chk.name}: {chk.detail}")
    if report.all_passed:
        print(f"BLUE_TEAM_GATE_V2_OK ({len(report.checks)}/{len(report.checks)})")
        return 0
    print("BLUE_TEAM_GATE_V2_FAILED", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
