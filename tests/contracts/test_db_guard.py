from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
GOKBORU_DIR = REPO_ROOT / "gokboru"
if str(GOKBORU_DIR) not in sys.path:
    sys.path.insert(0, str(GOKBORU_DIR))

from app.db import DatabaseManager  # noqa: E402
from app.db_guard import (  # noqa: E402
    PRODUCTION_DB_PATH,
    ProductionDBAccessError,
    assert_safe_db_path,
    is_production_db_path,
    is_test_or_audit_context,
    resolve_safe_db_path,
)


def test_blocks_production_db_in_test_and_audit_contexts(tmp_path):
    fake_prod = (tmp_path / "gokboru.db").resolve()

    assert is_production_db_path(fake_prod, prod_path=fake_prod) is True
    assert is_production_db_path(f"{fake_prod}-wal", prod_path=fake_prod) is True
    assert is_production_db_path(f"{fake_prod}-shm", prod_path=fake_prod) is True
    assert is_production_db_path(f"file:{fake_prod}?mode=rwc", prod_path=fake_prod) is True

    for env in (
        {"PYTEST_CURRENT_TEST": "tests/contracts/test_db_guard.py::test_case"},
        {"GOKBORU_TEST_MODE": "1"},
        {"GOKBORU_DB_GUARD": "true"},
        {"GOKBORU_AUDIT_MODE": "yes"},
        {"CI": "true"},
    ):
        assert is_test_or_audit_context(env) is True
        with pytest.raises(ProductionDBAccessError):
            assert_safe_db_path(fake_prod, env=env, prod_path=fake_prod)


def test_blocks_symlink_to_production_db(tmp_path):
    fake_prod = (tmp_path / "gokboru.db").resolve()
    link_path = tmp_path / "alias_prod.db"
    link_path.symlink_to(fake_prod)

    assert is_production_db_path(link_path, prod_path=fake_prod) is True
    with pytest.raises(ProductionDBAccessError):
        assert_safe_db_path(link_path, env={"GOKBORU_TEST_MODE": "1"}, prod_path=fake_prod)


def test_allows_isolated_temp_and_memory_databases(tmp_path):
    fake_prod = (tmp_path / "gokboru.db").resolve()
    isolated = tmp_path / "isolated_test.db"

    assert is_production_db_path(":memory:", prod_path=fake_prod) is False
    assert is_production_db_path("file::memory:?cache=shared", prod_path=fake_prod) is False
    assert is_production_db_path(isolated, prod_path=fake_prod) is False

    env = {"GOKBORU_TEST_MODE": "1"}
    assert assert_safe_db_path(":memory:", env=env, prod_path=fake_prod) == ":memory:"
    assert assert_safe_db_path(isolated, env=env, prod_path=fake_prod) == str(isolated)

    db = DatabaseManager(str(isolated))
    assert isolated.is_file()
    assert db.db_path == str(isolated)


def test_allows_production_db_outside_test_and_audit_context(tmp_path):
    fake_prod = (tmp_path / "gokboru.db").resolve()
    clean_env: dict[str, str] = {}

    assert is_test_or_audit_context(clean_env) is False
    assert assert_safe_db_path(fake_prod, env=clean_env, prod_path=fake_prod) == str(fake_prod)

    with pytest.raises(ProductionDBAccessError):
        assert_safe_db_path(fake_prod, env=clean_env, strict=True, prod_path=fake_prod)


def test_resolve_safe_db_path_respects_override_and_blocks_prod(tmp_path):
    fake_prod = (tmp_path / "gokboru.db").resolve()
    isolated = tmp_path / "override.db"

    env_safe = {"GOKBORU_AUDIT_MODE": "1", "GOKBORU_DB_PATH": str(isolated)}
    assert resolve_safe_db_path(fake_prod, env=env_safe, prod_path=fake_prod) == str(isolated)

    env_unsafe = {"GOKBORU_AUDIT_MODE": "1", "GOKBORU_DB_PATH": str(fake_prod)}
    with pytest.raises(ProductionDBAccessError):
        resolve_safe_db_path(isolated, env=env_unsafe, prod_path=fake_prod)


def test_database_manager_rejects_real_production_db_without_creating_files():
    existed_before = PRODUCTION_DB_PATH.exists()
    wal_before = Path(f"{PRODUCTION_DB_PATH}-wal").exists()
    shm_before = Path(f"{PRODUCTION_DB_PATH}-shm").exists()

    with pytest.raises(ProductionDBAccessError):
        DatabaseManager(str(PRODUCTION_DB_PATH))

    assert PRODUCTION_DB_PATH.exists() is existed_before
    assert Path(f"{PRODUCTION_DB_PATH}-wal").exists() is wal_before
    assert Path(f"{PRODUCTION_DB_PATH}-shm").exists() is shm_before


def test_relative_production_db_path_blocked_when_cwd_is_gokboru(monkeypatch):
    monkeypatch.chdir(GOKBORU_DIR)
    assert os.getcwd() == str(GOKBORU_DIR)
    with pytest.raises(ProductionDBAccessError):
        DatabaseManager("gokboru.db")
