"""Dalga 2 (Faz 79–80) Sözleşme Testleri — Canlı Kanarya Probu & 12–14 Ocak Sürüm/Vitrin Hazırlığı."""

from __future__ import annotations

import subprocess
import sys
from datetime import date
from pathlib import Path

from gokboru.app.canary_probe import (
    CanarySnapshot,
    check_sse_anti_buffering_headers,
    evaluate_canary_snapshot,
    get_current_process_rss_mb,
)
from gokboru.app.release_freeze import (
    CODE_FREEZE_DATE,
    TURKCELL_EARLY_DELIVERY_DATE,
    build_showcase_manifest,
    evaluate_release_readiness,
)

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def test_faz79_canary_probe_budgets_and_cli():
    ok_headers = {"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"}
    hdr_ok, missing = check_sse_anti_buffering_headers(ok_headers)
    assert hdr_ok is True and missing == ()

    bad_ok, bad_missing = check_sse_anti_buffering_headers({"Cache-Control": "public"})
    assert bad_ok is False and len(bad_missing) == 2

    healthy = evaluate_canary_snapshot(
        CanarySnapshot(http_status=200, ttft_sec=1.2, rss_mb=185.0, tier="yalin", sse_headers=ok_headers, db_ok=True),
        require_sse_headers=True,
    )
    assert healthy.passed is True
    assert healthy.failures == ()

    # 512 MB Render OOM tehlikesi + TTFT aşımı + DB hatası yakalanmalı
    unhealthy = evaluate_canary_snapshot(
        CanarySnapshot(http_status=503, ttft_sec=4.5, rss_mb=495.0, tier="yalin", sse_headers={}, db_ok=False),
        require_sse_headers=True,
    )
    assert unhealthy.passed is False
    joined = " ".join(unhealthy.failures)
    assert "http_status_unhealthy" in joined
    assert "turso_db_unreachable" in joined
    assert "ttft_budget_exceeded" in joined
    assert "rss_oom_danger" in joined
    assert "sse_headers_missing" in joined

    # Gerçek süreç RSS ölçümü + CLI çalıştırması
    assert get_current_process_rss_mb() > 0.0
    cli = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "canary_check.py")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert cli.returncode == 0, cli.stderr
    assert "CANARY_PROBE_OK" in cli.stdout


def test_faz80_release_freeze_and_turkcell_showcase_isolation():
    rep_pre = evaluate_release_readiness(REPO_ROOT, today=date(2026, 12, 25))
    assert rep_pre.missing_files == (), f"Eksik dosyalar: {rep_pre.missing_files}"
    assert rep_pre.blue_team_passed is True
    assert rep_pre.showcase_isolated is True
    assert rep_pre.ready is True
    assert rep_pre.freeze_status == "pre_freeze_active_dev"
    assert rep_pre.days_to_early_delivery == 20

    rep_freeze = evaluate_release_readiness(REPO_ROOT, today=CODE_FREEZE_DATE)
    assert rep_freeze.freeze_status == "code_freeze_window"
    assert rep_freeze.days_to_early_delivery == 2

    rep_delivery = evaluate_release_readiness(REPO_ROOT, today=TURKCELL_EARLY_DELIVERY_DATE)
    assert rep_delivery.freeze_status == "code_freeze_window"
    assert rep_delivery.days_to_early_delivery == 0

    manifest = build_showcase_manifest()
    assert manifest["showcase_repo"] == "gokboru-ai-architecture"
    assert ".env*" in manifest["excluded_globs"]
    assert "*.sqlite*" in manifest["excluded_globs"]
