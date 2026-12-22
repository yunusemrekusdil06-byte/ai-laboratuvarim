"""Byte-integrity measurements for isolated, quiescent test databases only.

No production access, SQLite connection or implicit snapshot file. Equal
measurements are not proof that no transient writes occurred between them.
Run from repo root: python -m scripts.wal_guard snapshot --db PATH
or pipe its saved JSON to: python -m scripts.wal_guard verify --db PATH
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
from pathlib import Path

from gokboru.app.db_guard import DatabaseGuardError, DatabasePathGuard, SIDECARS

MAX_BASELINE = 65536


def test_guard(db_path: str | Path) -> DatabasePathGuard:
    # Reject production before even invoking the disk path policy.
    if os.environ.get("GOKBORU_DB_MODE") != "test":
        raise DatabaseGuardError("WAL audit requires explicit test mode")
    guard = DatabasePathGuard.from_environment(db_path)
    if guard.mode != "test":
        raise DatabaseGuardError("WAL audit requires an isolated disk database")
    return guard


def _metadata(info: os.stat_result) -> tuple[int, ...]:
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise DatabaseGuardError("Database file or sidecar is not a single regular file")
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _state(directory: int, name: str) -> tuple[int, ...] | None:
    try:
        return _metadata(os.stat(name, dir_fd=directory, follow_symlinks=False))
    except FileNotFoundError:
        return None


def capture(db_path: str | Path) -> dict:
    guard = test_guard(db_path)
    path = Path(guard.path)
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory)
        if ((info.st_dev, info.st_ino) != guard.root_identity
                or info.st_uid != os.getuid() or info.st_mode & 0o077):
            raise DatabaseGuardError("Test directory changed")
        before = {suffix: _state(directory, path.name + suffix) for suffix in SIDECARS}
        if before[""] is None:
            raise DatabaseGuardError("Test database missing")
        files = {}
        for suffix, expected in before.items():
            if expected is None:
                files[suffix] = None
                continue
            with os.fdopen(os.open(path.name + suffix, os.O_RDONLY | os.O_NOFOLLOW |
                                   os.O_NONBLOCK, dir_fd=directory), "rb") as stream:
                if _metadata(os.fstat(stream.fileno())) != expected:
                    raise DatabaseGuardError("Database changed during measurement")
                digest = hashlib.sha256()
                for block in iter(lambda: stream.read(65536), b""):
                    digest.update(block)
                if _metadata(os.fstat(stream.fileno())) != expected:
                    raise DatabaseGuardError("Database changed during measurement")
            files[suffix] = {"metadata": list(expected), "sha256": digest.hexdigest()}
        if before != {suffix: _state(directory, path.name + suffix) for suffix in SIDECARS}:
            raise DatabaseGuardError("Database changed during measurement")
        guard.verify(path)
        return {"version": 1, "path": str(path), "root": list(guard.root_identity), "files": files}
    finally:
        os.close(directory)


def _canonical(value: dict) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def unchanged(before: dict, after: dict) -> bool:
    return _canonical(before) == _canonical(after)


def _unique_pairs(pairs: list) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate snapshot key")
        result[key] = value
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("snapshot", "verify"))
    parser.add_argument("--db", required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == "snapshot":
            print(_canonical(capture(args.db)))
            return 0
        raw = sys.stdin.read(MAX_BASELINE + 1)
        if not raw or len(raw) > MAX_BASELINE:
            raise ValueError("Missing or oversized baseline")
        baseline = json.loads(raw, object_pairs_hook=_unique_pairs)
        current = capture(args.db)
        if not unchanged(baseline, current):
            print("WAL_DRIFT_OR_INVALID_BASELINE", file=sys.stderr)
            return 1
        print("TEST_DB_BYTES_AND_METADATA_UNCHANGED")
        return 0
    except (DatabaseGuardError, OSError, ValueError, RecursionError) as exc:
        print(f"WAL_AUDIT_REFUSED: {type(exc).__name__}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
