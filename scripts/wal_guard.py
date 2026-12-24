#!/usr/bin/env python3
"""
GÖKBÖRÜ AI — Güvenli SQLite WAL Bütünlük Ölçüm Bekçisi (scripts/wal_guard.py)

Özellikler:
- Sabit /tmp kaydı veya gizli varsayılan snapshot yazımı yapmaz.
- Üretim DB'sinin eksik olmasını sahte başarı (0) saymaz (çıkış kodu 2).
- SQLite dosyasına bağlanmadan .db / .db-wal / .db-shm için SHA-256, boyut ve varlık ölçer.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def measure_db_state(db_path: Path) -> Dict[str, Any]:
    """DB ile -wal ve -shm eşlikçilerinin salt-okunur dosya parmak izini alır."""
    resolved = db_path.expanduser().resolve(strict=False)
    targets = {
        "db": resolved,
        "wal": resolved.with_name(f"{resolved.name}-wal"),
        "shm": resolved.with_name(f"{resolved.name}-shm"),
    }
    files: Dict[str, Dict[str, Any]] = {}
    for label, target in targets.items():
        if target.is_file():
            st = target.stat()
            files[label] = {
                "exists": True,
                "size": st.st_size,
                "mtime_ns": st.st_mtime_ns,
                "sha256": _sha256_file(target),
            }
        else:
            files[label] = {
                "exists": False,
                "size": 0,
                "mtime_ns": 0,
                "sha256": "",
            }
    return {
        "db_path": str(resolved),
        "db_present": files["db"]["exists"],
        "files": files,
    }


def compare_snapshots(
    before: Dict[str, Any],
    after: Dict[str, Any],
    *,
    allow_missing: bool = False,
) -> tuple[int, List[str]]:
    """İki WAL ölçümünü karşılaştırır; 0=değişmedi, 1=değişti, 2=eksik DB."""
    if not before.get("db_present") and not after.get("db_present"):
        if allow_missing:
            return 0, ["DB_MISSING_ALLOWED"]
        return 2, ["WAL_GUARD_MISSING_DB: Üretim DB mevcut değil; eksiklik bütünlük başarısı sayılmaz."]

    diffs: List[str] = []
    for label in ("db", "wal", "shm"):
        b = before["files"][label]
        a = after["files"][label]
        if b["exists"] != a["exists"]:
            diffs.append(f"{label}: varlık değişti ({b['exists']} -> {a['exists']})")
        elif b["exists"] and (b["sha256"] != a["sha256"] or b["size"] != a["size"]):
            diffs.append(f"{label}: içerik/boyut değişti ({b['size']} -> {a['size']})")

    if diffs:
        return 1, diffs
    return 0, ["WAL_GUARD_UNCHANGED_OK"]


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Gökbörü güvenli WAL bütünlük ölçümü")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_snap = sub.add_parser("snapshot", help="Mevcut DB/WAL/SHM parmak izini al")
    p_snap.add_argument("--db", required=True, help="İzlenecek SQLite DB yolu")
    p_snap.add_argument("--out", required=True, help="Snapshot JSON çıktı dosyası (sabit /tmp yasak)")

    p_ver = sub.add_parser("verify", help="Snapshot ile güncel durumu karşılaştır")
    p_ver.add_argument("--db", required=True, help="İzlenecek SQLite DB yolu")
    p_ver.add_argument("--snapshot", required=True, help="Önceki snapshot JSON dosyası")
    p_ver.add_argument("--allow-missing", action="store_true", help="Eksik DB durumuna açıkça izin ver")

    args = parser.parse_args(argv)
    db_path = Path(args.db)

    if args.cmd == "snapshot":
        out_path = Path(args.out)
        if out_path.is_symlink():
            print("WAL_GUARD_ERR: Symlink çıktı dosyası yasak.", file=sys.stderr)
            return 1
        snap = measure_db_state(db_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(snap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"WAL_SNAPSHOT_SAVED db_present={snap['db_present']} path={out_path}")
        return 0

    before = json.loads(Path(args.snapshot).read_text(encoding="utf-8"))
    after = measure_db_state(db_path)
    code, messages = compare_snapshots(before, after, allow_missing=bool(args.allow_missing))
    for msg in messages:
        print(msg)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
