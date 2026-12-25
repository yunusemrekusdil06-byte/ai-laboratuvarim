"""Faz 80 — 12 Ocak Kod Dondurma & 14 Ocak Turkcell Vitrin Hazırlık Kapısı (gokboru/app/release_freeze.py).

- Dalga 1+2 zorunlu dosyalarının eksiksizliğini ve Blue Team 5/5 kapısını doğrular.
- 4–13 Ocak 2027 DEÜ final dondurması, 12 Ocak kod dondurma ve 14 Ocak Turkcell
  erken teslim (resmi son tarih 15 Ocak 2027) takvim durumunu deterministik raporlar.
- Kamuya açık `gokboru-ai-architecture` vitrin manifestosunu özel verilerden ve
  diğer projelerden (Gökbörü AI Studio, EconChess, ÜRET-EM) kesin biçimde izole eder.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Dict, List, Tuple

from gokboru.app.blue_team_gates import run_blue_team_gates

CODE_FREEZE_DATE = date(2027, 1, 12)
TURKCELL_EARLY_DELIVERY_DATE = date(2027, 1, 14)
TURKCELL_OFFICIAL_DEADLINE = date(2027, 1, 15)

FORBIDDEN_ISOLATION_TERMS = (
    "econchess",
    "uret-em",
    "üret-em",
    "gokboru ai studio",
    "gökbörü ai studio",
)

REQUIRED_WAVE1_WAVE2_PATHS: Tuple[str, ...] = (
    "gokboru/app/http_client.py",
    "gokboru/app/chat_lock.py",
    "gokboru/app/quota_guard.py",
    "gokboru/app/router_welfare.py",
    "gokboru/app/chart_spec_v2.py",
    "gokboru/app/pdf_chart_bridge.py",
    "gokboru/app/fast_router_v2.py",
    "gokboru/app/prompt_builder_v2.py",
    "gokboru/app/reasoning_calibration.py",
    "gokboru/app/mode_pipelines.py",
    "gokboru/app/academic_gate.py",
    "gokboru/app/turkish_fts_shield.py",
    "gokboru/app/canvas_sandbox_guard.py",
    "gokboru/app/blue_team_gates.py",
    "gokboru/app/canary_probe.py",
    "gokboru/static/math_safe.js",
    "gokboru/static/theory_solver.js",
    "gokboru/static/theory_engine_v2.js",
    "gokboru/static/data_chart_v2.js",
    "gokboru/static/label_layout.js",
    "gokboru/static/diagram_and_3d_v2.js",
    "gokboru/static/math_svg_v2.js",
    "gokboru/static/design_tokens_v2.css",
    "gokboru/static/composer_ux_v2.js",
    "gokboru/static/stream_ux_v2.js",
    "docs/TURKCELL_SHOWCASE_ARCHITECTURE.md",
    "engineering_ledger/events.jsonl",
    "engineering_ledger/LESSONS_SUMMARY.md",
)


@dataclass(frozen=True)
class ReleaseReadinessReport:
    ready: bool
    missing_files: Tuple[str, ...]
    blue_team_passed: bool
    showcase_isolated: bool
    freeze_status: str
    days_to_early_delivery: int


def evaluate_release_readiness(repo_root: Path, today: date) -> ReleaseReadinessReport:
    root = Path(repo_root).resolve()
    missing: List[str] = [rel for rel in REQUIRED_WAVE1_WAVE2_PATHS if not (root / rel).exists()]

    bt = run_blue_team_gates(root)

    showcase_doc = root / "docs" / "TURKCELL_SHOWCASE_ARCHITECTURE.md"
    isolated = True
    if showcase_doc.exists():
        low = showcase_doc.read_text(encoding="utf-8").lower()
        for term in FORBIDDEN_ISOLATION_TERMS:
            if term in low:
                isolated = False
                break
    else:
        isolated = False

    if today < CODE_FREEZE_DATE:
        freeze_status = "pre_freeze_active_dev"
    elif today <= TURKCELL_EARLY_DELIVERY_DATE:
        freeze_status = "code_freeze_window"
    else:
        freeze_status = "post_delivery_wave3"

    days_left = (TURKCELL_EARLY_DELIVERY_DATE - today).days
    ready = (len(missing) == 0) and bt.all_passed and isolated
    return ReleaseReadinessReport(
        ready=ready,
        missing_files=tuple(missing),
        blue_team_passed=bt.all_passed,
        showcase_isolated=isolated,
        freeze_status=freeze_status,
        days_to_early_delivery=days_left,
    )


def build_showcase_manifest() -> Dict[str, object]:
    """Kamuya açık `gokboru-ai-architecture` vitrin deposu için izinli dosya manifestosu."""
    return {
        "showcase_repo": "gokboru-ai-architecture",
        "visibility": "public_architecture_only",
        "early_delivery_date": TURKCELL_EARLY_DELIVERY_DATE.isoformat(),
        "official_deadline": TURKCELL_OFFICIAL_DEADLINE.isoformat(),
        "included_docs": [
            "docs/TURKCELL_SHOWCASE_ARCHITECTURE.md",
            "engineering_ledger/LESSONS_SUMMARY.md",
        ],
        "excluded_globs": [
            ".env*",
            "*.db",
            "*.sqlite*",
            "gokboru/config/*.local.json",
            "artifacts/*",
        ],
    }
