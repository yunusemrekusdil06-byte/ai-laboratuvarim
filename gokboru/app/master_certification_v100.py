"""Faz 99–100 — 55 Fazlık Master Plan Büyük Kapanış Sertifikasyonu (gokboru/app/master_certification_v100.py).

Blok I (Faz 46–53), Blok II (Faz 54–63), Blok III (Faz 64–73), Blok IV (Faz 74–78),
Dalga 2 (Faz 79–80), Blok V (Faz 81–94) ve Blok VI (Faz 95–100) varlıklarını tek
bir deterministik kapanış kapısında doğrular.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Tuple

from gokboru.app.blue_team_gates import run_blue_team_gates
from gokboru.app.release_freeze import REQUIRED_WAVE1_WAVE2_PATHS, evaluate_release_readiness

REQUIRED_WAVE3_AND_BLOK6_PATHS: Tuple[str, ...] = (
    "gokboru/app/hybrid_rag_v2.py",
    "gokboru/app/econ_series_verifier.py",
    "gokboru/app/multi_doc_compare.py",
    "gokboru/app/citation_guard.py",
    "gokboru/app/rate_session_guard.py",
    "gokboru/app/export_integrity_guard.py",
    "gokboru/static/workspace_ui_v2.js",
    "gokboru/app/telemetry_budget.py",
    "gokboru/app/backup_recovery_v2.py",
    "gokboru/app/master_certification_v100.py",
)

TOTAL_MASTER_PLAN_PHASES = 55  # Faz 46..100


@dataclass(frozen=True)
class MasterCertificationReport:
    certified: bool
    total_phases_certified: int
    missing_paths: Tuple[str, ...]
    blue_team_passed: bool
    release_ready: bool


def certify_faz100_master_plan(repo_root: Path, today: date | None = None) -> MasterCertificationReport:
    root = Path(repo_root).resolve()
    all_required = REQUIRED_WAVE1_WAVE2_PATHS + REQUIRED_WAVE3_AND_BLOK6_PATHS
    missing = tuple(rel for rel in all_required if not (root / rel).exists())

    bt = run_blue_team_gates(root)
    rel = evaluate_release_readiness(root, today=today or date(2026, 12, 25))
    certified = (len(missing) == 0) and bt.all_passed and rel.ready

    return MasterCertificationReport(
        certified=certified,
        total_phases_certified=TOTAL_MASTER_PLAN_PHASES if certified else 0,
        missing_paths=missing,
        blue_team_passed=bt.all_passed,
        release_ready=rel.ready,
    )
