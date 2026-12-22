"""Fail-closed SQLite path policy for DatabaseManager.

This is an accidental-write guard, not an OS security boundary. Tests must
still run in an isolated workspace without production data or credentials.
"""
from __future__ import annotations

import os
import stat
import sys
from dataclasses import dataclass
from pathlib import Path

MODE_ENV = "GOKBORU_DB_MODE"
TEST_ROOT_ENV = "GOKBORU_TEST_DB_ROOT"
PROJECT_ROOT = Path(__file__).resolve().parents[2]
PRODUCTION_DB = PROJECT_ROOT / "gokboru" / "gokboru.db"
SIDECARS = ("", "-wal", "-shm", "-journal")


class DatabaseGuardError(RuntimeError):
    """A database operation was refused before SQLite was called."""


def _path_text(value: str | os.PathLike[str]) -> str:
    try:
        raw = os.fspath(value)
    except TypeError:
        raise DatabaseGuardError("Invalid SQLite path type") from None
    if not isinstance(raw, str):
        raise DatabaseGuardError("Invalid SQLite path type")
    return raw


def _absolute_path(value: str | os.PathLike[str]) -> Path:
    try:
        raw = _path_text(value)
        if (not raw or "\x00" in raw
                or raw.startswith("file:") or raw.startswith(":")):
            raise DatabaseGuardError("Invalid SQLite filesystem path")
        path = Path(raw)
        if ".." in path.parts:
            raise DatabaseGuardError("Parent traversal is not allowed")
        return path if path.is_absolute() else Path.cwd() / path
    except (TypeError, OSError, ValueError):
        raise DatabaseGuardError("Invalid SQLite filesystem path") from None


def _directory(path: Path) -> os.stat_result:
    # lstat each component: never accept symlinked parents, including the root.
    result = None
    try:
        for part in (*reversed(path.parents), path):
            result = part.lstat()
            if not stat.S_ISDIR(result.st_mode):
                raise DatabaseGuardError("Database parent is not a real directory")
    except OSError:
        raise DatabaseGuardError("Database directory is unavailable") from None
    if result is None:
        raise DatabaseGuardError("Database directory is unavailable")
    return result


def _check_files(path: Path) -> None:
    for suffix in SIDECARS:
        try:
            info = path.with_name(path.name + suffix).lstat()
        except FileNotFoundError:
            continue
        except OSError:
            raise DatabaseGuardError("Database file metadata unavailable") from None
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise DatabaseGuardError("Database file or sidecar is not a single regular file")


def _mode() -> str:
    mode = os.environ.get(MODE_ENV, "").strip()
    if mode not in ("", "test", "production"):
        raise DatabaseGuardError("Invalid database mode")
    return mode


def _root() -> Path:
    raw = os.environ.get(TEST_ROOT_ENV, "")
    if not raw or not Path(raw).is_absolute():
        raise DatabaseGuardError("Test database root must be explicitly set to an absolute directory")
    root = _absolute_path(raw)
    if (root == PROJECT_ROOT or root.is_relative_to(PROJECT_ROOT)
            or PROJECT_ROOT.is_relative_to(root)):
        raise DatabaseGuardError("Test database root must be outside the project")
    return root


def _private_root(path: Path) -> os.stat_result:
    info = _directory(path)
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise DatabaseGuardError("Test database directory must be private to the current user")
    return info


def _production_allowed() -> None:
    # Test runners may inherit an explicit production environment.
    if (os.environ.get("PYTEST_CURRENT_TEST") is not None
            or "pytest" in sys.modules or "unittest" in sys.modules
            or os.environ.get(TEST_ROOT_ENV)):
        raise DatabaseGuardError("Production database cannot be enabled in test context")


@dataclass(frozen=True)
class DatabasePathGuard:
    path: str
    mode: str
    root_identity: tuple[int, int] | None = None

    @classmethod
    def from_environment(cls, db_path: str | os.PathLike[str]) -> DatabasePathGuard:
        mode = _mode()
        if _path_text(db_path) == ":memory:":
            return cls(":memory:", "memory")
        # Deny by default, before mkdir, sqlite3.connect or any DB file IO.
        if not mode:
            raise DatabaseGuardError("On-disk database requires an explicit database mode")
        path = _absolute_path(db_path)
        if mode == "test":
            root = _root()
            if path.parent != root:
                raise DatabaseGuardError("Test database must be directly inside its private root")
            info = _private_root(root)
        else:
            _production_allowed()
            if path != PRODUCTION_DB:
                raise DatabaseGuardError("Production database path is not the canonical path")
            info = _directory(path.parent)
        _check_files(path)
        return cls(str(path), mode, (info.st_dev, info.st_ino))

    def verify(self, db_path: str | os.PathLike[str]) -> str:
        """Recheck mutable environment and filesystem before every connection."""
        if self.mode == "memory":
            if _path_text(db_path) != ":memory:":
                raise DatabaseGuardError("In-memory database path changed")
            return self.path
        current = type(self).from_environment(db_path)
        if current != self:
            raise DatabaseGuardError("Database path, mode or directory changed")
        return self.path
