"""APP-02-TURSO isolated contract proof: local mock Turso HTTP server, two writers, 503 retry, flush_pending, and clean restart restore."""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
GOKBORU_DIR = REPO_ROOT / "gokboru"
if str(GOKBORU_DIR) not in sys.path:
    sys.path.insert(0, str(GOKBORU_DIR))

from app import turso_sync as ts  # noqa: E402
from app.db import DatabaseManager  # noqa: E402


class MockTursoServer:
    """Thread-safe in-process Turso Hrana HTTP v2 mock backed by in-memory SQLite."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(":memory:", check_same_thread=False)
        self.fail_next_exec_503 = 0
        self.requests_seen = 0
        self.write_attempts = 0
        self.token = "isolated-mock-turso-token"
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args) -> None:  # noqa: A002
                return

            def do_POST(self) -> None:  # noqa: N802
                if self.path != "/v2/pipeline":
                    self.send_response(404)
                    self.end_headers()
                    return
                if self.headers.get("Authorization") != f"Bearer {outer.token}":
                    self.send_response(401)
                    self.end_headers()
                    return
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                reqs = body.get("requests") or []
                is_write = any(
                    r.get("type") == "execute"
                    and "INSERT INTO gokboru_cloud_snapshots" in (r.get("stmt") or {}).get("sql", "")
                    for r in reqs
                )
                with outer._lock:
                    outer.requests_seen += 1
                    if is_write:
                        outer.write_attempts += 1
                        if outer.fail_next_exec_503 > 0:
                            outer.fail_next_exec_503 -= 1
                            payload = json.dumps({"error": "Service Unavailable"}).encode("utf-8")
                            self.send_response(503)
                            self.send_header("Content-Type", "application/json")
                            self.send_header("Content-Length", str(len(payload)))
                            self.end_headers()
                            self.wfile.write(payload)
                            return

                    results = []
                    try:
                        for req in reqs:
                            if req["type"] == "close":
                                results.append({"type": "ok", "response": {"type": "close"}})
                                continue
                            stmt = req["stmt"]
                            args = [a["value"] for a in stmt.get("args", [])]
                            cur = outer._conn.execute(stmt["sql"], args)
                            rows = [
                                [{"type": "text", "value": str(v)} for v in row]
                                for row in cur.fetchall()
                            ]
                            results.append({
                                "type": "ok",
                                "response": {
                                    "type": "execute",
                                    "result": {
                                        "rows": rows,
                                        "affected_row_count": max(0, cur.rowcount),
                                    },
                                },
                            })
                        outer._conn.commit()
                    except Exception as exc:
                        outer._conn.rollback()
                        results.append({"type": "error", "error": {"message": str(exc)}})

                payload = json.dumps({"results": results}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def env(self) -> dict[str, str]:
        host, port = self._server.server_address
        return {
            "TURSO_DATABASE_URL": f"http://{host}:{port}",
            "TURSO_AUTH_TOKEN": self.token,
        }

    def previous_count(self) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='gokboru_previous'"
            ).fetchone()
            if not row or row[0] == 0:
                return 0
            return int(self._conn.execute("SELECT COUNT(*) FROM gokboru_previous").fetchone()[0])

    def corrupt_snapshot_sha(self) -> None:
        with self._lock:
            self._conn.execute("UPDATE gokboru_cloud_snapshots SET sha256='0000' WHERE id=1")
            self._conn.commit()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)
        self._conn.close()


@pytest.fixture()
def mock_turso():
    server = MockTursoServer()
    try:
        yield server
    finally:
        server.close()


@pytest.fixture()
def reset_turso_worker(monkeypatch):
    with ts._cv:
        ts._pending.clear()
        ts._LAST_STATUS["pending"] = 0
    monkeypatch.setattr(ts, "_DELAY", 0.05)
    yield
    with ts._cv:
        ts._pending.clear()
        ts._LAST_STATUS["pending"] = 0


def test_app02_two_writers_cas_conflict_and_previous_archive(tmp_path, mock_turso):
    assert os.environ.get("GOKBORU_TEST_MODE") == "1"
    assert os.environ.get("GOKBORU_DB_GUARD") == "1"

    db_a_path = tmp_path / "writer_a.db"
    db_b_path = tmp_path / "writer_b.db"
    db_a = DatabaseManager(str(db_a_path))
    db_b = DatabaseManager(str(db_b_path))

    db_a.add_memory(category="ops", topic="Writer A v1", content="İlk kayıt", profile_id="yunus")
    db_b.add_memory(category="ops", topic="Writer B stale", content="Çakışan kayıt", profile_id="yunus")

    # Concurrent first writes from two independent local DBs (both expect empty remote)
    barrier = threading.Barrier(2)
    results: dict[str, bool] = {}

    def push_worker(name: str, path: Path) -> None:
        barrier.wait()
        results[name] = ts.push_snapshot(path, env=mock_turso.env, force=True)

    t_a = threading.Thread(target=push_worker, args=("a", db_a_path))
    t_b = threading.Thread(target=push_worker, args=("b", db_b_path))
    t_a.start()
    t_b.start()
    t_a.join(timeout=10)
    t_b.join(timeout=10)

    assert sorted(results.values()) == [False, True], f"Expected exactly 1 winner: {results}"
    winner_topic = "Writer A v1" if results["a"] else "Writer B stale"
    winner_path = db_a_path if results["a"] else db_b_path

    # Winner pushes a v2 update -> previous version must be archived by trigger
    winner_db = DatabaseManager(str(winner_path))
    winner_db.add_memory(category="ops", topic="Winner v2", content="İkinci kayıt", profile_id="yunus")
    assert ts.push_snapshot(winner_path, env=mock_turso.env, force=True) is True
    assert mock_turso.previous_count() == 1

    # Restore into a clean DB and confirm both v1 and v2 survived
    restored_path = tmp_path / "restored_after_two_writers.db"
    assert ts.pull_if_missing(restored_path, env=mock_turso.env, force=True) is True
    restored_db = DatabaseManager(str(restored_path))
    topics = {str(m.get("topic", "")) for m in restored_db.list_memories(profile_id="yunus")}
    assert winner_topic in topics
    assert "Winner v2" in topics


def test_app02_outage_503_retry_flush_pending_and_clean_restart(
    tmp_path, mock_turso, reset_turso_worker, monkeypatch
):
    assert os.environ.get("GOKBORU_TEST_MODE") == "1"
    assert os.environ.get("GOKBORU_DB_GUARD") == "1"

    db_path = tmp_path / "app.db"
    db = DatabaseManager(str(db_path))
    db.add_memory(category="backup", topic="Önceki Sağlam Kayıt", content="v1", profile_id="yunus")
    assert ts.push_snapshot(db_path, env=mock_turso.env, force=True) is True

    # Simulate transient 503 outage during direct push
    db.add_memory(category="backup", topic="Kesinti Sonrası Kayıt", content="v2", profile_id="yunus")
    mock_turso.fail_next_exec_503 = 1
    assert ts.push_snapshot(db_path, env=mock_turso.env, force=True) is False
    st_err = ts.turso_status(mock_turso.env)
    assert st_err["last_push_ok"] is False
    assert st_err["last_error"] == "HTTPError"

    # Now enable the isolated mock env strictly for schedule_push + flush_pending background drain
    with monkeypatch.context() as mp:
        for k, v in mock_turso.env.items():
            mp.setenv(k, v)
        mp.setattr(ts, "is_test_or_audit_context", lambda env=None: False)

        # Trigger 1 more 503 inside background retry worker, then recover automatically
        mock_turso.fail_next_exec_503 = 1
        attempts_before = mock_turso.write_attempts
        ts.schedule_push(db_path)
        ts.schedule_push(db_path)
        db.add_memory(category="backup", topic="Flush Öncesi Son Kayıt", content="v3", profile_id="yunus")
        ts.schedule_push(db_path)

        flushed = ts.flush_pending(timeout=8.0)
        assert flushed is True
        assert ts.turso_status(mock_turso.env)["pending"] == 0
        assert ts.turso_status(mock_turso.env)["last_push_ok"] is True
        assert mock_turso.write_attempts >= attempts_before + 2

    # Clean restart: pull into brand new local path and verify zero data loss
    fresh_path = tmp_path / "clean_restart" / "gokboru_restored.db"
    assert not fresh_path.exists()
    assert ts.pull_if_missing(fresh_path, env=mock_turso.env, force=True) is True
    fresh_db = DatabaseManager(str(fresh_path))
    topics = {str(m.get("topic", "")) for m in fresh_db.list_memories(profile_id="yunus")}
    assert {
        "Önceki Sağlam Kayıt",
        "Kesinti Sonrası Kayıt",
        "Flush Öncesi Son Kayıt",
    } <= topics

    # Wait briefly to make sure no background write is left hanging
    time.sleep(0.05)
    assert ts.turso_status(mock_turso.env)["pending"] == 0

    # Fail-closed check: tampered SHA must raise without creating a partial local DB
    mock_turso.corrupt_snapshot_sha()
    bad_path = tmp_path / "corrupt_restore.db"
    with pytest.raises(RuntimeError, match="Yedek okunamadı"):
        ts.pull_if_missing(bad_path, env=mock_turso.env, force=True)
    assert not bad_path.exists()
