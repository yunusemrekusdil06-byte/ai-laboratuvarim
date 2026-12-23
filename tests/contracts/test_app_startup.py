"""Exercise the real startup factory with no production DB, keys or network."""
from __future__ import annotations

import importlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient


ROOT = Path(__file__).resolve().parents[2]
APP_ROOT = ROOT / "gokboru"


@pytest.fixture
def startup(monkeypatch):
    monkeypatch.syspath_prepend(str(APP_ROOT))
    monkeypatch.setenv("GOKBORU_DB_MODE", "test")
    main = importlib.import_module("app.main")
    with tempfile.TemporaryDirectory(prefix="gokboru-startup-") as temp:
        root = Path(temp)
        monkeypatch.setenv("GOKBORU_TEST_DB_ROOT", str(root))
        with patch.object(main.DatabaseManager, "_seed_default_users"), patch.object(
            main.DatabaseManager, "_seed_yunus_isolated_profile"
        ):
            db = main.DatabaseManager(str(root / "synthetic.db"))
        try:
            with patch.object(main, "load_all_env_keys", side_effect=AssertionError("key loader")), patch.object(
                main, "ModelRouter", side_effect=AssertionError("live model router")
            ):
                yield main, db, root
        finally:
            db.close()


def test_import_does_not_open_sqlite_or_load_keys():
    with tempfile.TemporaryDirectory() as home:
        env = {"PATH": os.defpath, "HOME": home, "MPLBACKEND": "Agg", "PYTHONPATH": str(APP_ROOT)}
        code = """
from unittest.mock import patch
import sqlite3
import app.providers
with patch.object(sqlite3, 'connect', side_effect=AssertionError('import opened sqlite')), patch.object(app.providers, 'load_all_env_keys', side_effect=AssertionError('import loaded keys')):
    import app.main
    assert 'app' not in vars(app.main)
    print('IMPORT_SAFE')
"""
        proc = subprocess.run([sys.executable, "-B", "-c", code], env=env, cwd=ROOT,
                              text=True, capture_output=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert "IMPORT_SAFE" in proc.stdout


def test_startup_real_asgi_and_routes(startup):
    main, db, root = startup
    with patch("socket.socket.connect", side_effect=AssertionError("network")):
        api = main.create_app(db=db)
        with TestClient(api) as client:
            health = client.get("/api/health")
            assert health.status_code == 200
            assert health.json()["status"] == "ok"
            assert health.json()["execution_mode"] == "test"
            assert health.json()["providers"] == {}
            models = client.get("/api/models")
            assert models.status_code == 200
            assert {tier["id"] for tier in models.json()["tiers"]} == {"yalin", "alaz", "kun"}
            assert models.json()["providers"] == {}
            profiles = client.get("/api/profiles")
            assert profiles.status_code == 200
            assert profiles.json() == {"profiles": db.list_profiles()}
    assert api.state.db is db
    assert api.state.router.keys == {}
    assert {route.path for route in api.routes} == {"/api/health", "/api/models", "/api/profiles"}
    assert {p.name for p in root.iterdir()} == {"synthetic.db"}


def test_test_app_never_mounts_production_static_or_mutating_routes(startup):
    main, db, root = startup
    with patch.object(main.Path, "mkdir", side_effect=AssertionError("unexpected mkdir")):
        api = main.create_app(db=db)
    with TestClient(api) as client:
        for path in ("/", "/api/manifest", "/static/index.html", "/docs", "/api/reports/list"):
            assert client.get(path).status_code == 404
        for path in ("/api/chat", "/api/users", "/api/reports/pdf"):
            assert client.post(path, json={}).status_code == 404


def test_default_and_test_mode_without_db_fail_before_connection(startup, monkeypatch):
    main, db, root = startup
    with patch.object(main.DatabaseManager, "__init__", side_effect=AssertionError("unexpected DB constructor")):
        with pytest.raises(main.DatabaseGuardError):
            main.create_app()
        monkeypatch.delenv("GOKBORU_DB_MODE")
        with pytest.raises(main.DatabaseGuardError):
            main.create_app()
        with pytest.raises(main.DatabaseGuardError):
            main.__getattr__("app")


def test_test_mode_cannot_open_default_asgi_app(startup):
    main, db, root = startup
    with patch.object(main, "create_app", side_effect=AssertionError("default app built")):
        with pytest.raises(main.DatabaseGuardError):
            main.__getattr__("app")


def test_untrusted_router_rejected(startup):
    main, db, root = startup
    agent = SimpleNamespace(db=db, router=SimpleNamespace(keys={}))
    with pytest.raises(main.DatabaseGuardError):
        main.create_app(db=db, agent=agent)


def test_nonempty_mock_keys_rejected(startup):
    main, db, root = startup
    router = main._MockModelRouter()
    router.keys["SYNTHETIC_API_KEY"] = "fake"
    agent = SimpleNamespace(db=db, router=router)
    with pytest.raises(main.DatabaseGuardError):
        main.create_app(db=db, agent=agent)


def test_mismatched_db_rejected(startup):
    main, db, root = startup
    agent = SimpleNamespace(db=object(), router=main._MockModelRouter())
    with pytest.raises(main.DatabaseGuardError):
        main.create_app(db=db, agent=agent)


def test_production_mode_cannot_use_test_dependencies(startup, monkeypatch):
    main, db, root = startup
    monkeypatch.setenv("GOKBORU_DB_MODE", "production")
    with pytest.raises(main.DatabaseGuardError):
        main.create_app(db=db)
    with patch.object(main, "DEFAULT_DB_PATH", str(root / "must-not-create.db")):
        with pytest.raises(main.DatabaseGuardError):
            main.create_app()
    assert not (root / "must-not-create.db").exists()


def test_changed_root_is_rechecked_before_app_construction(startup, monkeypatch):
    main, db, root = startup
    monkeypatch.setenv("GOKBORU_TEST_DB_ROOT", str(root / "missing"))
    with pytest.raises(main.DatabaseGuardError):
        main.create_app(db=db)


def test_lazy_production_entrypoint_is_stable_without_real_db(startup, monkeypatch):
    main, db, root = startup
    monkeypatch.setenv("GOKBORU_DB_MODE", "production")
    verify = SimpleNamespace(verify=lambda path: path)
    app = SimpleNamespace(state=SimpleNamespace(
        db=SimpleNamespace(_db_guard=verify, db_path="synthetic")
    ))
    main._production_app.cache_clear()
    try:
        with patch.object(main, "create_app", return_value=app) as create:
            assert main.__getattr__("app") is app
            assert main.__getattr__("app") is app
            create.assert_called_once_with()
            monkeypatch.setenv("GOKBORU_DB_MODE", "test")
            with pytest.raises(main.DatabaseGuardError):
                main.__getattr__("app")
    finally:
        main._production_app.cache_clear()
