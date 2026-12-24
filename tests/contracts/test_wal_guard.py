from __future__ import annotations

import importlib.util
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
WAL_GUARD_FILE = REPO_ROOT / "scripts" / "wal_guard.py"


def _load_wal_guard():
    spec = importlib.util.spec_from_file_location("wal_guard_under_test", WAL_GUARD_FILE)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_missing_db_is_not_treated_as_integrity_success(tmp_path):
    wg = _load_wal_guard()
    missing_db = tmp_path / "missing.db"
    snap = tmp_path / "snap.json"

    assert wg.main(["snapshot", "--db", str(missing_db), "--out", str(snap)]) == 0
    assert wg.main(["verify", "--db", str(missing_db), "--snapshot", str(snap)]) == 2
    assert wg.main(["verify", "--db", str(missing_db), "--snapshot", str(snap), "--allow-missing"]) == 0


def test_detects_db_and_wal_mutations(tmp_path):
    wg = _load_wal_guard()
    db_file = tmp_path / "prod_copy.db"
    wal_file = tmp_path / "prod_copy.db-wal"
    snap = tmp_path / "snap.json"

    db_file.write_bytes(b"SQLite-initial-bytes")
    assert wg.main(["snapshot", "--db", str(db_file), "--out", str(snap)]) == 0
    assert wg.main(["verify", "--db", str(db_file), "--snapshot", str(snap)]) == 0

    wal_file.write_bytes(b"wal-write-detected")
    assert wg.main(["verify", "--db", str(db_file), "--snapshot", str(snap)]) == 1

    wal_file.unlink()
    db_file.write_bytes(b"SQLite-mutated-bytes")
    assert wg.main(["verify", "--db", str(db_file), "--snapshot", str(snap)]) == 1


def test_rejects_symlink_snapshot_output(tmp_path):
    wg = _load_wal_guard()
    db_file = tmp_path / "sample.db"
    real_target = tmp_path / "real.json"
    real_target.write_text("{}", encoding="utf-8")
    link_out = tmp_path / "link.json"
    link_out.symlink_to(real_target)

    assert wg.main(["snapshot", "--db", str(db_file), "--out", str(link_out)]) == 1
