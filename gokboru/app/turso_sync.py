"""
GÖKBÖRÜ AI — Turso (libSQL) Bulut SQLite Kalıcı Hafıza Senkronizasyonu
Dosya: gokboru/app/turso_sync.py

Render ücretsiz web servisi gibi geçici diskli (ephemeral) bulut ortamlarında
uyku/yeniden başlatma sonrası `gokboru.db` hafızasının, sohbetlerin, kuralların
ve profillerin ASLA sıfırlanmamasını sağlar.

Çalışma kuralı:
- Yalnızca `TURSO_DATABASE_URL` ve `TURSO_AUTH_TOKEN` tanımlıysa aktif olur.
- Test/denetim bağlamında (`is_test_or_audit_context()`) veya `:memory:` DB için
  otomatik kapalıdır.
- Saf Python standart kütüphanesi (urllib + sqlite3.backup + gzip) kullanır;
  ek C uzantısı veya derleme gerektirmez.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import os
import sqlite3
import tempfile
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple
from urllib.parse import urlparse

try:
    from app.db_guard import is_test_or_audit_context
except ImportError:
    from db_guard import is_test_or_audit_context  # type: ignore

_SYNC_LOCK = threading.Lock()
_LAST_PUSH_AT: float = 0.0
_LAST_STATUS: Dict[str, Any] = {
    "last_pull_ok": None,
    "last_push_ok": None,
    "last_error": "",
    "last_sync_utc": "",
}

_SCHEMA_SQL = (
    "CREATE TABLE IF NOT EXISTS gokboru_cloud_snapshots ("
    "id INTEGER PRIMARY KEY CHECK (id = 1), "
    "payload_b64 TEXT NOT NULL, "
    "sha256 TEXT NOT NULL, "
    "updated_at TEXT NOT NULL)"
)


def normalize_turso_http_url(raw_url: str) -> str:
    """`libsql://...` veya `https://...` adresini Turso Hrana HTTP v2 uç noktasına çevirir."""
    cleaned = (raw_url or "").strip().rstrip("/")
    if not cleaned:
        return ""
    if cleaned.startswith("libsql://"):
        cleaned = "https://" + cleaned[len("libsql://") :]
    elif cleaned.startswith("wss://"):
        cleaned = "https://" + cleaned[len("wss://") :]
    elif not cleaned.startswith(("https://", "http://")):
        cleaned = "https://" + cleaned
    if not cleaned.endswith("/v2/pipeline"):
        cleaned = f"{cleaned}/v2/pipeline"
    return cleaned


def get_turso_credentials(env: Optional[Dict[str, str]] = None) -> Tuple[str, str]:
    src = os.environ if env is None else env
    url = normalize_turso_http_url(src.get("TURSO_DATABASE_URL", ""))
    token = (src.get("TURSO_AUTH_TOKEN") or "").strip()
    return url, token


def is_turso_configured(env: Optional[Dict[str, str]] = None) -> bool:
    url, token = get_turso_credentials(env)
    return bool(url and token)


def turso_status(env: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    url, token = get_turso_credentials(env)
    host = urlparse(url).hostname if url else ""
    return {
        "configured": bool(url and token),
        "host": host or "",
        "last_pull_ok": _LAST_STATUS.get("last_pull_ok"),
        "last_push_ok": _LAST_STATUS.get("last_push_ok"),
        "last_error": _LAST_STATUS.get("last_error") or "",
        "last_sync_utc": _LAST_STATUS.get("last_sync_utc") or "",
    }


def _default_transport(
    url: str,
    token: str,
    body: Dict[str, Any],
    timeout_s: float = 12.0,
) -> Dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "GokboruAI/5.3",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _execute_pipeline(
    requests_list: list[Dict[str, Any]],
    *,
    env: Optional[Dict[str, str]] = None,
    transport: Optional[Callable[[str, str, Dict[str, Any], float], Dict[str, Any]]] = None,
    timeout_s: float = 12.0,
) -> Dict[str, Any]:
    url, token = get_turso_credentials(env)
    if not (url and token):
        raise RuntimeError("TURSO_DATABASE_URL veya TURSO_AUTH_TOKEN tanımlı değil.")
    fn = transport or _default_transport
    payload = {"requests": requests_list + [{"type": "close"}]}
    return fn(url, token, payload, timeout_s)


def _create_consistent_sqlite_bytes(db_path: Path) -> bytes:
    """SQLite WAL güvenli online yedekleme (`sqlite3.Connection.backup`) ile ham baytları alır."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        src_conn = sqlite3.connect(str(db_path), timeout=5.0)
        dst_conn = sqlite3.connect(str(tmp_path))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
            src_conn.close()
        return tmp_path.read_bytes()
    finally:
        tmp_path.unlink(missing_ok=True)


def push_snapshot(
    db_path: str | Path,
    *,
    env: Optional[Dict[str, str]] = None,
    transport: Optional[Callable[[str, str, Dict[str, Any], float], Dict[str, Any]]] = None,
    force: bool = False,
) -> bool:
    """Yerel SQLite dosyasını gzip + base64 olarak Turso bulutuna atomik olarak kaydeder."""
    global _LAST_PUSH_AT
    if not force and (str(db_path) == ":memory:" or is_test_or_audit_context(env)):
        return False
    if not is_turso_configured(env):
        return False

    target = Path(db_path)
    if not target.is_file():
        return False

    with _SYNC_LOCK:
        now = time.monotonic()
        if not force and (now - _LAST_PUSH_AT) < 8.0:
            return False
        try:
            raw_bytes = _create_consistent_sqlite_bytes(target)
            digest = hashlib.sha256(raw_bytes).hexdigest()
            compressed = gzip.compress(raw_bytes, compresslevel=6)
            b64 = base64.b64encode(compressed).decode("ascii")
            ts_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

            _execute_pipeline(
                [
                    {"type": "execute", "stmt": {"sql": _SCHEMA_SQL}},
                    {
                        "type": "execute",
                        "stmt": {
                            "sql": (
                                "INSERT INTO gokboru_cloud_snapshots (id, payload_b64, sha256, updated_at) "
                                "VALUES (1, ?, ?, ?) "
                                "ON CONFLICT(id) DO UPDATE SET "
                                "payload_b64 = excluded.payload_b64, "
                                "sha256 = excluded.sha256, "
                                "updated_at = excluded.updated_at"
                            ),
                            "args": [
                                {"type": "text", "value": b64},
                                {"type": "text", "value": digest},
                                {"type": "text", "value": ts_utc},
                            ],
                        },
                    },
                ],
                env=env,
                transport=transport,
            )
            _LAST_PUSH_AT = time.monotonic()
            _LAST_STATUS["last_push_ok"] = True
            _LAST_STATUS["last_error"] = ""
            _LAST_STATUS["last_sync_utc"] = ts_utc
            return True
        except Exception as exc:
            _LAST_STATUS["last_push_ok"] = False
            _LAST_STATUS["last_error"] = f"{type(exc).__name__}: {str(exc)[:160]}"
            return False


def pull_if_missing(
    db_path: str | Path,
    *,
    env: Optional[Dict[str, str]] = None,
    transport: Optional[Callable[[str, str, Dict[str, Any], float], Dict[str, Any]]] = None,
    force: bool = False,
) -> bool:
    """Yerel DB yoksa (ör. Render uykudan uyandığında) Turso'daki son anlık görüntüyü geri yükler."""
    if not force and (str(db_path) == ":memory:" or is_test_or_audit_context(env)):
        return False
    if not is_turso_configured(env):
        return False

    target = Path(db_path)
    if target.is_file() and target.stat().st_size > 0 and not force:
        return False

    with _SYNC_LOCK:
        try:
            resp = _execute_pipeline(
                [
                    {"type": "execute", "stmt": {"sql": _SCHEMA_SQL}},
                    {
                        "type": "execute",
                        "stmt": {
                            "sql": "SELECT payload_b64, sha256, updated_at FROM gokboru_cloud_snapshots WHERE id = 1"
                        },
                    },
                ],
                env=env,
                transport=transport,
            )
            results = resp.get("results") or []
            if len(results) < 2:
                return False
            rows = (((results[1].get("response") or {}).get("result") or {}).get("rows")) or []
            if not rows:
                _LAST_STATUS["last_pull_ok"] = True
                return False

            row = rows[0]
            b64_val = str(row[0].get("value") if isinstance(row[0], dict) else row[0])
            expected_sha = str(row[1].get("value") if isinstance(row[1], dict) else row[1])
            updated_at = str(row[2].get("value") if isinstance(row[2], dict) else row[2])

            raw_bytes = gzip.decompress(base64.b64decode(b64_val.encode("ascii")))
            actual_sha = hashlib.sha256(raw_bytes).hexdigest()
            if expected_sha and actual_sha != expected_sha:
                raise ValueError("Turso snapshot SHA-256 doğrulaması başarısız.")

            target.parent.mkdir(parents=True, exist_ok=True)
            tmp_restore = target.with_name(f".{target.name}.restore_tmp")
            tmp_restore.write_bytes(raw_bytes)
            tmp_restore.replace(target)

            _LAST_STATUS["last_pull_ok"] = True
            _LAST_STATUS["last_error"] = ""
            _LAST_STATUS["last_sync_utc"] = updated_at
            return True
        except Exception as exc:
            _LAST_STATUS["last_pull_ok"] = False
            _LAST_STATUS["last_error"] = f"{type(exc).__name__}: {str(exc)[:160]}"
            return False


def schedule_push(db_path: str | Path) -> None:
    """Arka planda bloklamadan Turso bulut yedeğini tetikler."""
    if str(db_path) == ":memory:" or is_test_or_audit_context() or not is_turso_configured():
        return
    t = threading.Thread(target=push_snapshot, args=(db_path,), daemon=True)
    t.start()
