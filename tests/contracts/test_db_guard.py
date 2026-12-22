"""DatabaseManager path-policy contracts; real production files are never read."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from gokboru.app import db_guard as guard
from gokboru.app.db import DatabaseManager


class DatabaseGuardTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {guard.MODE_ENV: "", guard.TEST_ROOT_ENV: ""})
        env.start()
        self.addCleanup(env.stop)
        temp = tempfile.TemporaryDirectory(prefix="gokboru-db-contract-")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / "isolated"
        self.root.mkdir(mode=0o700)
        self.sentinel = self.base / "synthetic-protected.db"
        self.sentinel.write_bytes(b"synthetic protected bytes")
        self.test_db = self.root / "test.db"

    def enable_test_mode(self):
        os.environ[guard.MODE_ENV] = "test"
        os.environ[guard.TEST_ROOT_ENV] = str(self.root)

    def assert_blocked(self, path):
        before = self.sentinel.read_bytes()
        with patch("gokboru.app.db.sqlite3.connect") as connect:
            with self.assertRaises(guard.DatabaseGuardError):
                DatabaseManager(path)
            connect.assert_not_called()
        self.assertEqual(self.sentinel.read_bytes(), before)

    def test_file_default_denied_before_any_side_effect(self):
        nonexistent = self.base / "must-not-create" / "data.db"
        self.assert_blocked(nonexistent)
        self.assertFalse(nonexistent.parent.exists())
        self.assert_blocked(self.sentinel)
        self.assertFalse(self.test_db.exists())

    def test_canonical_path_also_requires_explicit_mode(self):
        with patch.object(guard, "PRODUCTION_DB", self.sentinel), \
                patch.object(guard, "sys", SimpleNamespace(modules={})), \
                patch.dict(os.environ):
            os.environ.pop("PYTEST_CURRENT_TEST", None)
            self.assert_blocked(self.sentinel)

    def test_memory_without_mode_works(self):
        db = DatabaseManager(":memory:")
        try:
            self.assertTrue(db.get_core_profile("yunus"))
            self.assertEqual(db.get_core_profile("samet"), {})
            self.assertFalse(self.test_db.exists())
        finally:
            db.close()

    def test_valid_isolated_db_real_sqlite(self):
        self.enable_test_mode()
        db = DatabaseManager(self.test_db)
        try:
            self.assertTrue(self.test_db.is_file())
            with db._connect() as conn:
                self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0], "wal")
                self.assertEqual(conn.execute("PRAGMA foreign_keys").fetchone()[0], 1)
                conn.execute("CREATE TABLE IF NOT EXISTS synthetic_probe (value INTEGER)")
                conn.execute("INSERT INTO synthetic_probe VALUES (7)")
            with db._connect() as conn:
                self.assertEqual(conn.execute("SELECT value FROM synthetic_probe").fetchone()[0], 7)
        finally:
            db.close()
        self.assertEqual(self.sentinel.read_bytes(), b"synthetic protected bytes")

    def test_test_case_does_not_accept_protected_or_nested_path(self):
        self.enable_test_mode()
        for path in (self.sentinel, self.root / ".." / self.sentinel.name,
                     self.root / "nested" / "test.db", guard.PRODUCTION_DB):
            with self.subTest(path=path):
                self.assert_blocked(path)
        self.assertFalse((self.root / "nested").exists())

    def test_missing_invalid_and_unsafe_roots_are_denied(self):
        self.enable_test_mode()
        for root in ("", "relative", str(self.base / "not-created"),
                     str(guard.PROJECT_ROOT), str(guard.PROJECT_ROOT.parent)):
            with self.subTest(root=root):
                os.environ[guard.TEST_ROOT_ENV] = root
                self.assert_blocked(self.test_db)
        self.root.chmod(0o755)
        os.environ[guard.TEST_ROOT_ENV] = str(self.root)
        self.assert_blocked(self.test_db)

    def test_symlink_and_hardlink_db_rejected(self):
        self.enable_test_mode()
        self.test_db.symlink_to(self.sentinel)
        self.assert_blocked(self.test_db)
        self.test_db.unlink()
        os.link(self.sentinel, self.test_db)
        self.assert_blocked(self.test_db)

    def test_symlinked_root_rejected(self):
        self.enable_test_mode()
        link = self.base / "root-link"
        link.symlink_to(self.root, target_is_directory=True)
        os.environ[guard.TEST_ROOT_ENV] = str(link)
        self.assert_blocked(link / "test.db")

    def test_sidecar_symlink_and_hardlink_rejected(self):
        self.enable_test_mode()
        for suffix in ("-wal", "-shm", "-journal"):
            with self.subTest(suffix=suffix):
                sidecar = self.test_db.with_name(self.test_db.name + suffix)
                sidecar.symlink_to(self.sentinel)
                self.assert_blocked(self.test_db)
                sidecar.unlink()
                os.link(self.sentinel, sidecar)
                self.assert_blocked(self.test_db)
                sidecar.unlink()

    def test_special_file_and_uri_rejected(self):
        self.enable_test_mode()
        for path in ("", "file:" + str(self.sentinel) + "?mode=rw",
                     "file::memory:?cache=shared", b"test.db", None):
            with self.subTest(path=path):
                self.assert_blocked(path)
        self.test_db.mkdir()
        self.assert_blocked(self.test_db)

    def test_invalid_mode_and_production_in_test_rejected(self):
        os.environ[guard.MODE_ENV] = "invented"
        self.assert_blocked(self.test_db)
        os.environ[guard.MODE_ENV] = "production"
        with patch.object(guard, "PRODUCTION_DB", self.sentinel):
            self.assert_blocked(self.sentinel)  # unittest is itself a test context
            with patch.dict(os.environ, {"PYTEST_CURRENT_TEST": "synthetic"}):
                self.assert_blocked(self.sentinel)
            with patch.dict(os.environ, {guard.TEST_ROOT_ENV: str(self.root)}):
                self.assert_blocked(self.sentinel)
        self.assert_blocked(self.test_db)

    def test_production_policy_on_synthetic_path_only(self):
        os.environ[guard.MODE_ENV] = "production"
        # Test the production path predicate on synthetic data; no SQLite call.
        with patch.object(guard, "PRODUCTION_DB", self.sentinel), \
                patch.object(guard, "sys", SimpleNamespace(modules={})), \
                patch.dict(os.environ):
            os.environ.pop("PYTEST_CURRENT_TEST", None)
            permitted = guard.DatabasePathGuard.from_environment(self.sentinel)
            self.assertEqual(permitted.verify(self.sentinel), str(self.sentinel))
            self.assert_blocked(self.test_db)
        self.assertEqual(self.sentinel.read_bytes(), b"synthetic protected bytes")

    def test_recheck_blocks_changed_path_and_mode(self):
        self.enable_test_mode()
        db = DatabaseManager(self.test_db)
        try:
            with patch("gokboru.app.db.sqlite3.connect") as connect:
                db.db_path = str(self.sentinel)
                with self.assertRaises(guard.DatabaseGuardError):
                    with db._connect():
                        self.fail("changed path must not connect")
                db.db_path = str(self.test_db)
                os.environ[guard.MODE_ENV] = ""
                with self.assertRaises(guard.DatabaseGuardError):
                    db._create_connection()
                connect.assert_not_called()
        finally:
            db.close()

    def test_recheck_detects_root_replacement(self):
        self.enable_test_mode()
        db = DatabaseManager(self.test_db)
        try:
            old = self.base / "old-root"
            self.root.rename(old)
            self.root.mkdir(mode=0o700)
            with patch("gokboru.app.db.sqlite3.connect") as connect:
                with self.assertRaises(guard.DatabaseGuardError):
                    db._create_connection()
                connect.assert_not_called()
            self.assertFalse(self.test_db.exists())
        finally:
            db.close()

    def test_recheck_detects_late_sidecar_symlink(self):
        self.enable_test_mode()
        db = DatabaseManager(self.test_db)
        try:
            sidecar = self.test_db.with_name("test.db-journal")
            sidecar.symlink_to(self.sentinel)
            with patch("gokboru.app.db.sqlite3.connect") as connect:
                with self.assertRaises(guard.DatabaseGuardError):
                    db._create_connection()
                connect.assert_not_called()
        finally:
            db.close()

    def test_memory_path_mutation_rejected(self):
        db = DatabaseManager(":memory:")
        try:
            db.db_path = str(self.sentinel)
            with self.assertRaises(guard.DatabaseGuardError):
                with db._connect():
                    self.fail("mutated memory path must not be accepted")
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
