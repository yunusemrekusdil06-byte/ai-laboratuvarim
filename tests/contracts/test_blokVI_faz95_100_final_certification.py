"""Blok VI (Faz 95–100) — Telemetri, Yedekleme/Kurtarma & 100. Faz Büyük Kapanış Sözleşme Testleri."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from gokboru.app.backup_recovery_v2 import (
    build_rollback_plan,
    create_backup_manifest,
    verify_backup_manifest,
)
from gokboru.app.master_certification_v100 import (
    TOTAL_MASTER_PLAN_PHASES,
    certify_faz100_master_plan,
)
from gokboru.app.telemetry_budget import (
    LightweightTelemetry,
    TurnMetric,
    evaluate_slo_health,
)

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def test_faz95_96_lightweight_telemetry_and_slo():
    tel = LightweightTelemetry(max_events=20)
    for idx in range(25):
        tel.record(TurnMetric(tier="alaz", latency_sec=1.0 + (idx % 5) * 0.5, ok=True, downgraded=(idx == 0), tokens_used=300))

    summary = tel.summarize("alaz")
    assert summary.total_turns == 20  # Halka tampon taşmayı engeller
    assert summary.error_rate == 0.0
    assert summary.p95_latency_sec <= 3.0
    ok, breaches = evaluate_slo_health(summary, max_p95_sec=6.0, max_error_rate=0.05)
    assert ok is True and breaches == ()

    bad_tel = LightweightTelemetry(max_events=16)
    bad_tel.record(TurnMetric(tier="yalin", latency_sec=9.5, ok=False))
    bad_ok, bad_breaches = evaluate_slo_health(bad_tel.summarize("yalin"), max_p95_sec=3.0, max_error_rate=0.05)
    assert bad_ok is False
    assert len(bad_breaches) == 2


def test_faz97_98_backup_manifest_and_rollback(tmp_path: Path):
    snap = tmp_path / "gokboru_20261225.sqlite"
    snap.write_bytes(b"SQLite format 3\x00test-backup-payload")

    manifest = create_backup_manifest(snap, created_utc="2026-12-25T15:00:00Z", schema_version="v100")
    assert verify_backup_manifest(snap, manifest) == (True, "ok")

    # Değiştirilmiş yedek yakalanmalı
    snap.write_bytes(b"SQLite format 3\x00TAMPERED-payload-!!")
    ok_tamp, reason = verify_backup_manifest(snap, manifest)
    assert ok_tamp is False
    assert "SHA-256" in reason or "boyut" in reason

    steps = build_rollback_plan("3645f3d", manifest.snapshot_name)
    assert len(steps) == 4
    with pytest.raises(ValueError):
        build_rollback_plan("", "snap.db")


def test_faz99_100_final_master_plan_certification():
    cert = certify_faz100_master_plan(REPO_ROOT, today=date(2026, 12, 25))
    assert cert.missing_paths == (), f"Eksik dosyalar: {cert.missing_paths}"
    assert cert.blue_team_passed is True
    assert cert.release_ready is True
    assert cert.certified is True
    assert cert.total_phases_certified == TOTAL_MASTER_PLAN_PHASES == 55
