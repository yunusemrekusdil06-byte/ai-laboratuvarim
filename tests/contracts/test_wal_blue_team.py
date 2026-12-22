"""Offline tests: never touch the project database or make network requests."""
from __future__ import annotations

import contextlib
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gokboru import blue_team_audit as audit
from gokboru.app.db_guard import DatabaseGuardError, PRODUCTION_DB
from scripts import wal_guard as wal


class WalBlueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = self.root / "test.db"
        self.env = patch.dict(os.environ, {
            "GOKBORU_DB_MODE": "test", "GOKBORU_TEST_DB_ROOT": str(self.root)
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        with contextlib.closing(sqlite3.connect(self.db)) as conn:
            conn.executescript("""
                CREATE TABLE memories(id INTEGER, topic TEXT, content TEXT,
                                      profile_id TEXT, status TEXT);
                CREATE TABLE lessons_learned(id INTEGER, rule_text TEXT,
                                             profile_id TEXT, active INTEGER);
            """)
            conn.commit()

    def run_cli(self, action, baseline="", path=None):
        return subprocess.run(
            [sys.executable, "-B", "-m", "scripts.wal_guard", action,
             "--db", str(path or self.db)], input=baseline, text=True,
            capture_output=True, timeout=10,
        )

    def check_db(self, path=None):
        rep = audit.AuditReport()
        audit.check_database_hygiene(rep, str(path or self.db))
        return rep

    def test_stable_snapshot_and_cli(self):
        first = self.run_cli("snapshot")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(set(json.loads(first.stdout)["files"]), {"", "-wal", "-shm", "-journal"})
        second = self.run_cli("verify", first.stdout)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn("UNCHANGED", second.stdout)
        self.assertEqual({p.name for p in self.root.iterdir()}, {"test.db"})

    def test_missing_db_rejected(self):
        self.db.unlink()
        with self.assertRaises(DatabaseGuardError):
            wal.capture(self.db)
        self.assertEqual(self.run_cli("snapshot").returncode, 2)
        self.assertFalse(self.db.exists())

    def test_changed_db_detected(self):
        before = self.run_cli("snapshot")
        self.assertEqual(before.returncode, 0)
        with self.db.open("ab") as stream:
            stream.write(b"x")
        self.assertEqual(self.run_cli("verify", before.stdout).returncode, 1)

    def test_each_sidecar_change_detected(self):
        for suffix in ("-wal", "-shm", "-journal"):
            with self.subTest(suffix=suffix):
                before = wal.capture(self.db)
                side = Path(str(self.db) + suffix)
                side.write_bytes(b"fake")
                self.assertFalse(wal.unchanged(before, wal.capture(self.db)))
                side.unlink()

    def test_removed_sidecar_detected(self):
        side = Path(str(self.db) + "-wal")
        side.write_bytes(b"fake")
        before = wal.capture(self.db)
        side.unlink()
        self.assertFalse(wal.unchanged(before, wal.capture(self.db)))

    def test_different_filename_detected(self):
        before = wal.capture(self.db)
        other = self.db.with_name("other.db")
        self.db.rename(other)
        self.assertFalse(wal.unchanged(before, wal.capture(other)))

    def test_invalid_baselines_rejected(self):
        for raw in ("", "{}", "null", '{"version":1,"version":1}', "not json", "x" * 65537):
            with self.subTest(length=len(raw)):
                self.assertNotEqual(self.run_cli("verify", raw).returncode, 0)

    def test_default_and_production_modes_rejected_before_filesystem(self):
        for mode in ("", "production"):
            with self.subTest(mode=mode), patch.dict(os.environ, {"GOKBORU_DB_MODE": mode}):
                with patch.object(wal.DatabasePathGuard, "from_environment") as guard:
                    with self.assertRaises(DatabaseGuardError):
                        wal.capture(PRODUCTION_DB)
                    guard.assert_not_called()
                with patch.object(audit.sqlite3, "connect") as connect:
                    self.assertTrue(self.check_db(PRODUCTION_DB).failures)
                    connect.assert_not_called()

    def test_production_path_refused_in_test_mode(self):
        with self.assertRaises(DatabaseGuardError):
            wal.capture(PRODUCTION_DB)
        with patch.object(audit.sqlite3, "connect") as connect:
            self.assertTrue(self.check_db(PRODUCTION_DB).failures)
            connect.assert_not_called()

    def test_symlink_and_hardlink_sidecar_rejected(self):
        for kind in ("symlink", "hardlink"):
            with self.subTest(kind=kind):
                side = Path(str(self.db) + "-shm")
                if kind == "symlink":
                    side.symlink_to(self.db)
                else:
                    os.link(self.db, side)
                try:
                    with self.assertRaises(DatabaseGuardError):
                        wal.capture(self.db)
                finally:
                    side.unlink()

    def test_memory_refused(self):
        with self.assertRaises(DatabaseGuardError):
            wal.capture(":memory:")

    def test_clean_db_and_no_writes(self):
        before = wal.capture(self.db)
        rep = self.check_db()
        self.assertEqual(len(rep.passes), 2)
        self.assertFalse(rep.failures or rep.warnings)
        self.assertEqual(before, wal.capture(self.db))

    def test_sqlite_connection_is_readonly_immutable(self):
        real_connect = sqlite3.connect
        with patch.object(audit.sqlite3, "connect", wraps=real_connect) as connect:
            self.assertEqual(len(self.check_db().passes), 2)
            connect.assert_called_once_with(self.db.as_uri() + "?mode=ro&immutable=1", uri=True)

    def test_git_error_is_not_reported_clean(self):
        (self.root / ".gitignore").write_text(".env\n*.db\n")
        with patch.object(audit, "REPO_ROOT", self.root), patch.object(
            audit.subprocess, "run", return_value=subprocess.CompletedProcess([], 128, "", "")
        ):
            rep = audit.AuditReport()
            audit.check_git_and_security(rep)
        self.assertTrue(rep.failures)
        self.assertFalse(any("Git güvenlik taraması temiz" in msg for msg in rep.passes))

    def test_bad_rows_counted_not_exposed(self):
        with contextlib.closing(sqlite3.connect(self.db)) as conn:
            conn.execute("INSERT INTO memories VALUES (1,'EconChess SECRET_SENTINEL','synthetic','yunus','active')")
            conn.execute("INSERT INTO lessons_learned VALUES (1,'text bloğu SECRET_SENTINEL','yunus',1)")
            conn.commit()
        rep = self.check_db()
        self.assertEqual(len(rep.failures), 2)
        self.assertNotIn("SECRET_SENTINEL", str(rep.failures))
        self.assertFalse(rep.passes)

    def test_wal_db_refused_before_connection(self):
        with contextlib.closing(sqlite3.connect(self.db)) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("INSERT INTO memories VALUES (1,'a','b','yunus','active')")
            conn.commit()
            self.assertTrue(Path(str(self.db) + "-wal").exists())
            before = wal.capture(self.db)
            with patch.object(audit.sqlite3, "connect") as connect:
                self.assertTrue(self.check_db().failures)
                connect.assert_not_called()
            self.assertEqual(before, wal.capture(self.db))

    def test_missing_db_audit_fails_without_creating(self):
        self.db.unlink()
        with patch.object(audit.sqlite3, "connect") as connect:
            self.assertTrue(self.check_db().failures)
            connect.assert_not_called()
        self.assertFalse(self.db.exists())

    def test_missing_schema_fails_without_leak(self):
        self.db.unlink()
        with contextlib.closing(sqlite3.connect(self.db)):
            pass
        rep = self.check_db()
        self.assertTrue(rep.failures)
        self.assertFalse(rep.passes)

    def test_missing_argument_is_not_pass(self):
        rep = audit.AuditReport()
        with patch.object(audit.sqlite3, "connect") as connect:
            audit.check_database_hygiene(rep)
            connect.assert_not_called()
        self.assertTrue(rep.warnings)
        self.assertFalse(rep.passes)

    def test_drift_during_audit_is_failure(self):
        before = wal.capture(self.db)
        changed = dict(before, version=100)
        with patch.object(audit, "capture", side_effect=[before, changed]):
            rep = self.check_db()
        self.assertTrue(rep.failures)
        self.assertFalse(rep.passes)

    def test_strict_fails_on_skipped_live_checks_and_never_networks(self):
        def noop(rep):
            pass
        with contextlib.ExitStack() as stack:
            for name in ("check_python_syntax_and_imports", "check_dead_patch_files",
                         "check_frontend_duplicates", "check_git_and_security"):
                stack.enter_context(patch.object(audit, name, noop))
            stack.enter_context(patch.object(audit, "ROOT", self.root))
            static = self.root / "static"
            static.mkdir()
            (static / "index.html").write_text('<script src="static/app.js"></script>')
            (static / "app.js").write_text("const a = 1;")
            stack.enter_context(patch.object(audit, "STATIC_DIR", static))
            ledger = self.root / "engineering_ledger"
            ledger.mkdir()
            (ledger / "events.jsonl").touch()
            (ledger / "LESSONS_SUMMARY.md").touch()
            network = stack.enter_context(patch("urllib.request.urlopen", side_effect=AssertionError("network")))
            stdout = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            with self.assertRaises(SystemExit) as err:
                audit.main(["--strict", "--test-db", str(self.db)])
            self.assertEqual(err.exception.code, 1)
            self.assertIn("Canlı HTTP", stdout.getvalue())
            network.assert_not_called()

    def test_compile_no_pyc_and_empty_scope_fails(self):
        app = self.root / "app"
        app.mkdir()
        with patch.object(audit, "APP_DIR", app):
            rep = audit.AuditReport()
            audit.check_python_syntax_and_imports(rep)
            self.assertTrue(rep.failures)
            (app / "main.py").write_text("from app.agent_core import hello\n")
            (app / "agent_core.py").write_text("def hello(): pass\n")
            rep = audit.AuditReport()
            audit.check_python_syntax_and_imports(rep)
            self.assertFalse(rep.failures)
            self.assertFalse((app / "__pycache__").exists())
            (app / "main.py").write_text("broken syntax!\n")
            rep = audit.AuditReport()
            audit.check_python_syntax_and_imports(rep)
            self.assertTrue(rep.failures)


if __name__ == "__main__":
    unittest.main()
