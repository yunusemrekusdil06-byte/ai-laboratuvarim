"""Persistent synthetic job ledger, not a worker or a production database.

The trusted launcher supplies an exclusive private state directory, approvals,
clock and local quota snapshots. Never point it at a project/data directory.
A reserved job is not retried on restart; recovery needs proof of worker exit.
"""
import json
import os
import sqlite3
import stat
from contextlib import closing, contextmanager
from pathlib import Path

from scripts.gemini_handoff import canonical, check_response, digest
from scripts.task_controller import PilotController

APP_ID = 0x47424C31
FILENAME = "synthetic-task-ledger.sqlite3"


class TaskLedger:
    def __init__(self, directory):
        root = Path(directory)
        if root.is_symlink() or not root.is_dir() or root.resolve() != root.absolute():
            raise ValueError("explicit private directory required")
        if stat.S_IMODE(root.stat().st_mode) & 0o077:
            raise ValueError("state directory must be private")
        self.path = root / FILENAME
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(fd)
        with self._transaction() as db:
            app = db.execute("PRAGMA application_id").fetchone()[0]
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if app == APP_ID and version == 1:
                return
            if app or version or db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                raise ValueError("not an empty or recognized ledger")
            db.execute("""CREATE TABLE jobs (
                nonce TEXT PRIMARY KEY, job TEXT NOT NULL, approval TEXT NOT NULL,
                state TEXT NOT NULL CHECK(state IN
                    ('pending','reserved','passed','failed','blocked','cancelled')),
                started INTEGER)""")
            db.execute("CREATE UNIQUE INDEX one_active_job ON jobs(state) WHERE state='reserved'")
            db.execute(f"PRAGMA application_id={APP_ID}")
            db.execute("PRAGMA user_version=1")

    @contextmanager
    def _transaction(self):
        info = self.path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_mode & 0o077:
            raise ValueError("unsafe ledger file")
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=5)) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db

    def submit(self, job, approved_digest):
        PilotController(job, approved_digest)  # validates scope and approval
        nonce = job["task"]["nonce"]
        with self._transaction() as db:
            return db.execute(
                "INSERT OR IGNORE INTO jobs VALUES (?,?,?,'pending',NULL)",
                (nonce, canonical(job), approved_digest)).rowcount == 1

    def state(self, nonce):
        with self._transaction() as db:
            row = db.execute("SELECT state FROM jobs WHERE nonce=?", (nonce,)).fetchone()
            return row[0] if row else None

    def reserve(self, nonce, snapshot, *, now, actual_base):
        with self._transaction() as db:
            row = db.execute("SELECT job,approval,state FROM jobs WHERE nonce=?", (nonce,)).fetchone()
            if not row or row[2] != "pending":
                return None
            if db.execute("SELECT 1 FROM jobs WHERE state='reserved'").fetchone():
                return None
            job = json.loads(row[0])
            controller = PilotController(job, row[1])
            result = controller.reserve(snapshot, now=now, actual_base=actual_base)
            db.execute("UPDATE jobs SET state=?,started=? WHERE nonce=?",
                       ("reserved" if result is not None else "blocked",
                        now if result is not None else None, nonce))
            return result

    def accept(self, nonce, body, *, now):
        """Caller must verify worker termination before accepting any response."""
        with self._transaction() as db:
            row = db.execute("SELECT job,approval,state,started FROM jobs WHERE nonce=?", (nonce,)).fetchone()
            if not row or row[2] != "reserved":
                return False
            job = json.loads(row[0])
            PilotController(job, row[1])  # detect invalid stored approval
            task = job["task"]
            ok = type(now) is int and type(row[3]) is int and now >= row[3] and check_response(
                task, body, digest(task), now=now)
            db.execute("UPDATE jobs SET state=? WHERE nonce=?", ("passed" if ok else "failed", nonce))
            return ok

    def cancel_pending(self, nonce):
        """A running/abandoned reservation must not be cancelled without exit proof."""
        with self._transaction() as db:
            return db.execute("UPDATE jobs SET state='cancelled' WHERE nonce=? AND state='pending'",
                              (nonce,)).rowcount == 1
