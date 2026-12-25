"""Faz 97–98 — Yedekleme Bütünlüğü & Felaket Kurtarma Planı (gokboru/app/backup_recovery_v2.py).

Turso/SQLite anlık görüntüleri için SHA-256 bütünlük doğrulaması, bozuk/değiştirilmiş
yedek reddi ve sıfır-veri-kaybı geri alma (rollback) adımları üretir.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Tuple


@dataclass(frozen=True)
class BackupManifest:
    snapshot_name: str
    created_utc: str
    sha256: str
    byte_size: int
    schema_version: str


def compute_file_sha256(path: Path) -> Tuple[str, int]:
    h = hashlib.sha256()
    total = 0
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
            total += len(chunk)
    return h.hexdigest(), total


def create_backup_manifest(snapshot_path: Path, *, created_utc: str, schema_version: str) -> BackupManifest:
    digest, size = compute_file_sha256(snapshot_path)
    return BackupManifest(
        snapshot_name=snapshot_path.name,
        created_utc=created_utc,
        sha256=digest,
        byte_size=size,
        schema_version=schema_version,
    )


def verify_backup_manifest(snapshot_path: Path, manifest: BackupManifest) -> Tuple[bool, str]:
    if not snapshot_path.exists():
        return False, "yedek dosyası bulunamadı"
    digest, size = compute_file_sha256(snapshot_path)
    if size != manifest.byte_size:
        return False, f"boyut uyuşmazlığı: {size} != {manifest.byte_size}"
    if digest != manifest.sha256:
        return False, "SHA-256 bütünlük doğrulaması başarısız"
    return True, "ok"


def build_rollback_plan(target_commit: str, snapshot_name: str) -> Tuple[str, ...]:
    commit = (target_commit or "").strip()
    snap = (snapshot_name or "").strip()
    if not commit or not snap:
        raise ValueError("Geri alma planı için hedef commit ve yedek adı zorunludur.")
    return (
        f"1. Yeni istekleri bakım moduna al ve aktif SSE akışlarının 'interrupted' kapanmasını bekle.",
        f"2. '{snap}' yedeğini SHA-256 manifestosuyla doğrula.",
        f"3. Uygulamayı doğrulanan '{commit}' sürümüne geri çevir.",
        "4. scripts/canary_check.py ve scripts/blue_team_gate_v2.py ile canlı sağlığı doğrula.",
    )
