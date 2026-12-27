"""
GÖKBÖRÜ AI — Turso (libSQL) Bulut SQLite Kalıcı Hafıza Senkronizasyonu
Dosya: gokboru/app/turso_sync.py

Render ücretsiz web servisi gibi geçici diskli (ephemeral) bulut ortamlarında
uyku/yeniden başlatma sonrası `gokboru.db` hafızasının, sohbetlerin, kuralların
ve profillerin yedeklenmesine yardımcı olur.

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
        "pending": _LAST_STATUS.get("pending",0),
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
    reply = fn(url, token, payload, timeout_s)
    results = reply["results"]
    if len(results) != len(payload["requests"]):
        raise ValueError("Eksik işlem sonucu")
    for req, result in zip(payload["requests"], results):
        if result.get("type") != "ok" or "error" in result or result["response"]["type"] != req["type"]:
            raise ValueError("İşlem reddedildi")
        if req["type"] == "execute" and not isinstance(result["response"]["result"], dict):
            raise ValueError("Eksik sorgu sonucu")
    return reply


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



# Keep the immediately preceding version in the same remote UPDATE transaction.
_PREVIOUS = "CREATE TABLE IF NOT EXISTS gokboru_previous (id INTEGER PRIMARY KEY, payload_b64 TEXT, sha256 TEXT, updated_at TEXT)"
_ARCHIVE = """CREATE TRIGGER IF NOT EXISTS gokboru_keep_previous
BEFORE UPDATE ON gokboru_cloud_snapshots WHEN OLD.sha256 <> NEW.sha256
BEGIN
  DELETE FROM gokboru_previous WHERE id=OLD.id;
  INSERT INTO gokboru_previous VALUES(OLD.id,OLD.payload_b64,OLD.sha256,OLD.updated_at);
END"""
_WRITE = """INSERT INTO gokboru_cloud_snapshots (id,payload_b64,sha256,updated_at)
SELECT 1,?,?,? WHERE ?='' OR EXISTS(SELECT 1 FROM gokboru_cloud_snapshots WHERE id=1)
ON CONFLICT(id) DO UPDATE SET payload_b64=excluded.payload_b64,
sha256=excluded.sha256, updated_at=excluded.updated_at
WHERE gokboru_cloud_snapshots.sha256=? OR gokboru_cloud_snapshots.sha256=excluded.sha256"""
_READ = "SELECT payload_b64, sha256, updated_at FROM gokboru_cloud_snapshots WHERE id=1"
_LIMIT = 128 * 1024 * 1024

def _stmt(sql, *values):
    return {"type":"execute","stmt":{"sql":sql,"args":[{"type":"text","value":v} for v in values]}}

def _check_file(path):
    from contextlib import closing
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)) as c:
        if c.execute("pragma integrity_check").fetchall() != [("ok",)] or c.execute("pragma foreign_key_check").fetchone():
            raise ValueError("SQLite doğrulanamadı")
        c.execute("select id,role,content,chat_id,meta_json from messages limit 0")
        c.execute("select id from users limit 0")
        c.execute("select id from chats limit 0")

def _marker(path):
    return path.with_name(path.name+".snapshot-head")

def _remember(path, digest):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(digest.encode("ascii"))
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name,_marker(path))

def push_snapshot(db_path, *, env=None, transport=None, force=False):
    if not is_turso_configured(env) or (not force and is_test_or_audit_context(env)):
        return False
    path=Path(db_path).resolve()
    if not path.is_file():
        return False
    with _SYNC_LOCK:
        try:
            # Read expected version BEFORE snapshot acquisition, even across processes.
            marker=_marker(path)
            expected=marker.read_text() if marker.exists() else ""
            raw=_create_consistent_sqlite_bytes(path)
            if len(raw)>_LIMIT:
                raise ValueError("Yedek boyutu sınırı")
            with tempfile.TemporaryDirectory(dir=path.parent) as d:
                tmp=Path(d)/"check.db"
                tmp.write_bytes(raw)
                _check_file(tmp)
            digest=hashlib.sha256(raw).hexdigest()
            data=base64.b64encode(gzip.compress(raw, compresslevel=6)).decode("ascii")
            stamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            result=_execute_pipeline([_stmt(_SCHEMA_SQL),_stmt(_PREVIOUS),_stmt(_ARCHIVE)],
                                     env=env,transport=transport)
            result=_execute_pipeline([_stmt(_WRITE,data,digest,stamp,expected,expected)],env=env,transport=transport)
            if result["results"][0]["response"]["result"].get("affected_row_count") != 1:
                raise ValueError("Uzak sürüm çatışması")
            _remember(path,digest)
            _LAST_STATUS.update(last_push_ok=True,last_error="",last_sync_utc=stamp)
            return True
        except Exception as exc:
            _LAST_STATUS.update(last_push_ok=False,last_error=type(exc).__name__)
            return False

def pull_if_missing(db_path, *, env=None, transport=None, force=False):
    if not is_turso_configured(env) or (not force and is_test_or_audit_context(env)) or str(db_path)==":memory:":
        return False
    path=Path(db_path).resolve()
    with _SYNC_LOCK:
        if path.exists():
            _check_file(path)
            return False
        try:
            import io
            reply=_execute_pipeline([_stmt(_SCHEMA_SQL),_stmt(_READ)],env=env,transport=transport)
            rows=reply["results"][1]["response"]["result"]["rows"]
            if len(rows)!=1 or len(rows[0])!=3 or any(v["type"]!="text" for v in rows[0]):
                raise ValueError("Doğrulanmış yedek yok")
            data,sha,stamp=[v["value"] for v in rows[0]]
            with gzip.GzipFile(fileobj=io.BytesIO(base64.b64decode(data,validate=True))) as f:
                raw=f.read(_LIMIT+1)
            if len(raw)>_LIMIT or hashlib.sha256(raw).hexdigest()!=sha:
                raise ValueError("Özet veya boyut uyuşmadı")
            path.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(dir=path.parent) as d:
                tmp=Path(d)/"restored.db"
                with tmp.open("wb") as f:
                    f.write(raw)
                    f.flush()
                    os.fsync(f.fileno())
                _check_file(tmp)
                if any(Path(str(path)+suffix).exists() for suffix in ("-wal","-shm","-journal")):
                    raise ValueError("Eski SQLite yan dosyası var")
                os.link(tmp,path)
                _remember(path,sha)
            _LAST_STATUS.update(last_pull_ok=True,last_error="",last_sync_utc=stamp)
            return True
        except Exception as exc:
            _LAST_STATUS.update(last_pull_ok=False,last_error=type(exc).__name__)
            raise RuntimeError("Yedek okunamadı. Boş veritabanı oluşturulmadı.") from exc

_cv=threading.Condition()
_pending={}
_worker=None
_flushing=False
_DELAY=1.0

def _drain():
    while True:
        with _cv:
            while not _pending:
                _cv.wait()
            path=min(_pending,key=lambda p:_pending[p][0])
            due,seq,tries=_pending[path]
            delay=due-time.monotonic()
            if delay>0:
                _cv.wait(delay)
                continue
        ok=push_snapshot(path)
        with _cv:
            _,latest,_=_pending[path]
            if ok and seq==latest:
                del _pending[path]
            else:
                pause=(0 if _flushing else _DELAY) if ok else min(60,2**min(tries,6))
                _pending[path]=(time.monotonic()+pause,latest,0 if ok else tries+1)
            _LAST_STATUS["pending"]=len(_pending)
            _cv.notify_all()

def schedule_push(db_path):
    global _worker
    if str(db_path)==":memory:" or is_test_or_audit_context() or not is_turso_configured():
        return
    path=Path(db_path).resolve()
    with _cv:
        due,seq,tries=_pending.get(path,(time.monotonic()+_DELAY,0,0))
        _pending[path]=(due,seq+1,tries)
        _LAST_STATUS["pending"]=len(_pending)
        if not _worker or not _worker.is_alive():
            _worker=threading.Thread(target=_drain,daemon=True,name="snapshot-worker")
            _worker.start()
        _cv.notify_all()

def flush_pending(timeout=10.0):
    global _flushing
    with _cv:
        _flushing=True
        try:
            for path,(_,seq,tries) in _pending.items():
                _pending[path]=(0,seq,tries)
            _cv.notify_all()
            return _cv.wait_for(lambda:not _pending,timeout)
        finally:
            _flushing=False
