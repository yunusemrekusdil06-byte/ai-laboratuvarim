from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
GOKBORU_DIR = REPO_ROOT / "gokboru"
AUDIT_FILE = GOKBORU_DIR / "blue_team_audit.py"
if str(GOKBORU_DIR) not in sys.path:
    sys.path.insert(0, str(GOKBORU_DIR))

from app.db import DatabaseManager  # noqa: E402
from app.db_guard import ProductionDBAccessError  # noqa: E402


def _load_audit_module():
    spec = importlib.util.spec_from_file_location("blue_team_audit_under_test", AUDIT_FILE)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_audit_blocks_production_db_in_audit_mode_without_override(monkeypatch):
    audit = _load_audit_module()
    monkeypatch.setenv("GOKBORU_AUDIT_MODE", "1")
    monkeypatch.delenv("GOKBORU_DB_PATH", raising=False)

    with pytest.raises(ProductionDBAccessError):
        audit.resolve_audit_db_path()


def test_audit_uses_isolated_db_override_and_passes_hygiene(tmp_path, monkeypatch):
    audit = _load_audit_module()
    iso_db = tmp_path / "isolated_audit.db"
    DatabaseManager(str(iso_db))

    monkeypatch.setenv("GOKBORU_AUDIT_MODE", "1")
    monkeypatch.setenv("GOKBORU_DB_PATH", str(iso_db))

    assert audit.resolve_audit_db_path() == iso_db
    rep = audit.AuditReport()
    audit.check_database_hygiene(rep)

    assert not rep.failures, rep.failures
    assert not rep.warnings, rep.warnings
    assert len(rep.passes) == 2
