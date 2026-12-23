import concurrent.futures
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from scripts.task_ledger import TaskLedger, FILENAME
from scripts.task_controller import make_job, job_digest
from scripts.gemini_handoff import canonical, digest

NOW = 1800000000
BASE = "b" * 40


def job(i=1):
    return make_job(f"{i:032x}", NOW, NOW + 60, BASE, "gpt-6.2-sol")


def quota(p=29):
    return {"version": 3, "observed_at": NOW, "openai": {"status": "measured",
            "windows": {w: {"remaining_percent": p, "resets_at": NOW + 1000}
                        for w in ("weekly", "five_hour")}}}


def response(j, value=89):
    t = j["task"]
    return canonical({"version": 1, "nonce": t["nonce"], "task_digest": digest(t), "result": value})


def competing_reserve(args):
    path, nonce = args
    return TaskLedger(path).reserve(nonce, quota(), now=NOW, actual_base=BASE)


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.ledger = TaskLedger(self.root)

    def add(self, i=1):
        j = job(i)
        self.assertTrue(self.ledger.submit(j, job_digest(j)))
        return j, j["task"]["nonce"]

    def reserve(self, n, p=29, now=NOW, base=BASE):
        return self.ledger.reserve(n, quota(p), now=now, actual_base=base)

    def test_restart_no_replay(self):
        j, n = self.add()
        self.assertEqual(self.reserve(n), j)
        fresh = TaskLedger(self.root)
        self.assertEqual(fresh.state(n), "reserved")
        self.assertFalse(fresh.submit(j, job_digest(j)))
        self.assertIsNone(fresh.reserve(n, quota(), now=NOW, actual_base=BASE))
        self.assertTrue(fresh.accept(n, response(j), now=NOW))
        self.assertFalse(TaskLedger(self.root).accept(n, response(j), now=NOW))
        self.assertEqual(TaskLedger(self.root).state(n), "passed")

    def test_one_active_across_processes(self):
        pairs = [self.add(i) for i in range(1, 9)]
        with concurrent.futures.ProcessPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(competing_reserve, [(self.root, n) for _, n in pairs]))
        self.assertEqual(sum(r is not None for r in results), 1)
        self.assertEqual(sum(self.ledger.state(n) == "reserved" for _, n in pairs), 1)

    def test_pending_stays_pending_while_busy(self):
        j, n = self.add()
        _, m = self.add(2)
        self.reserve(n)
        self.assertIsNone(self.reserve(m))
        self.assertFalse(self.ledger.cancel_pending(n))
        self.assertEqual(self.ledger.state(m), "pending")
        self.assertTrue(self.ledger.accept(n, response(j), now=NOW))
        self.assertIsNotNone(self.reserve(m))

    def test_quota_block_terminal(self):
        _, n = self.add()
        self.assertIsNone(self.reserve(n, p=25))
        self.assertEqual(TaskLedger(self.root).state(n), "blocked")
        self.assertIsNone(self.reserve(n))

    def test_expired_and_wrong_base(self):
        _, n = self.add()
        _, m = self.add(2)
        self.assertIsNone(self.reserve(n, now=NOW+60))
        self.assertIsNone(self.reserve(m, base="c"*40))
        self.assertEqual(self.ledger.state(m), "blocked")

    def test_invalid_result_no_retry(self):
        j, n = self.add()
        self.reserve(n)
        self.assertFalse(self.ledger.accept(n, response(j, 88), now=NOW))
        self.assertEqual(TaskLedger(self.root).state(n), "failed")
        self.assertFalse(self.ledger.accept(n, response(j), now=NOW))

    def test_late_and_rollback(self):
        j, n = self.add()
        self.reserve(n, now=NOW+1)
        self.assertFalse(self.ledger.accept(n, response(j), now=NOW))
        j, n = self.add(2)
        self.reserve(n)
        self.assertFalse(self.ledger.accept(n, response(j), now=NOW+60))

    def test_cancel_pending(self):
        j, n = self.add()
        self.assertFalse(self.ledger.accept(n, response(j), now=NOW))
        self.assertTrue(self.ledger.cancel_pending(n))
        self.assertFalse(TaskLedger(self.root).submit(j, job_digest(j)))
        self.assertIsNone(self.reserve(n))

    def test_bad_approval_and_nonce_collision(self):
        j, n = self.add()
        changed = make_job(n, NOW, NOW+59, BASE, "gpt-6.2-sol")
        self.assertFalse(self.ledger.submit(changed, job_digest(changed)))
        with self.assertRaises(ValueError):
            self.ledger.submit(job(2), "0"*64)

    def test_reject_wrong_db_and_symlink(self):
        with tempfile.TemporaryDirectory() as path:
            p = Path(path) / FILENAME
            with sqlite3.connect(p) as db:
                db.execute("CREATE TABLE unrelated (x)")
            os.chmod(p, 0o600)
            before = p.read_bytes()
            with self.assertRaises(ValueError):
                TaskLedger(path)
            self.assertEqual(p.read_bytes(), before)
        with tempfile.TemporaryDirectory() as path:
            p = Path(path) / FILENAME
            p.symlink_to(self.root / FILENAME)
            with self.assertRaises(ValueError):
                TaskLedger(path)


if __name__ == "__main__":
    unittest.main()
