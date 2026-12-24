import tempfile
import unittest
from pathlib import Path

from scripts.approved_task_dispatch import dispatch_once
from scripts.gemini_handoff import canonical, digest
from scripts.task_controller import make_job, job_digest
from scripts.task_ledger import TaskLedger

NOW = 1_800_000_000
BASE = "b" * 40


def snapshot(remaining=29):
    return {"version": 3, "observed_at": NOW, "openai": {
        "status": "measured", "windows": {
            name: {"remaining_percent": remaining, "resets_at": NOW + 900}
            for name in ("weekly", "five_hour")}}}


class ApprovedDispatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ledger = TaskLedger(Path(self.tmp.name))
        self.job = make_job("a" * 32, NOW, NOW + 60, BASE, "gpt-6.2-sol")
        self.nonce = self.job["task"]["nonce"]
        self.ledger.submit(self.job, job_digest(self.job))
        self.current = NOW

    def clock(self):
        return self.current

    def valid_worker(self, model, payload):
        task = __import__("json").loads(payload)
        self.assertEqual(model, "gpt-6.2-sol")
        self.assertEqual(set(task), {"version", "operation", "nonce", "issued_at", "expires_at", "values"})
        return canonical({"version": 1, "nonce": task["nonce"],
                          "task_digest": digest(task), "result": sum(task["values"])})

    def test_success_uses_ledger_reservation_and_is_not_replayed(self):
        self.assertEqual(dispatch_once(self.ledger, self.nonce, snapshot(),
                         clock=self.clock, actual_base=BASE, worker=self.valid_worker), "passed")
        self.assertEqual(self.ledger.state(self.nonce), "passed")
        self.assertEqual(dispatch_once(self.ledger, self.nonce, snapshot(),
                         clock=self.clock, actual_base=BASE, worker=self.valid_worker), "already_passed")

    def test_quota_or_base_block_prevents_worker(self):
        for remaining, base in ((5, BASE), (29, "c" * 40)):
            with self.subTest(remaining=remaining, base=base):
                tmp = tempfile.TemporaryDirectory()
                self.addCleanup(tmp.cleanup)
                ledger = TaskLedger(Path(tmp.name))
                job = make_job("c" * 32, NOW, NOW + 60, BASE, "gpt-6.2-sol")
                ledger.submit(job, job_digest(job))
                called = []
                outcome = dispatch_once(ledger, job["task"]["nonce"], snapshot(remaining),
                    clock=self.clock, actual_base=base,
                    worker=lambda *_: called.append(True))
                self.assertEqual(outcome, "blocked")
                self.assertEqual(called, [])

    def test_invalid_response_is_terminal_and_not_retried(self):
        called = []
        outcome = dispatch_once(self.ledger, self.nonce, snapshot(), clock=self.clock,
                                actual_base=BASE,
                                worker=lambda *_: called.append(True) or "not a response")
        self.assertEqual(outcome, "failed")
        self.assertEqual(self.ledger.state(self.nonce), "failed")
        self.assertEqual(dispatch_once(self.ledger, self.nonce, snapshot(), clock=self.clock,
                         actual_base=BASE, worker=self.valid_worker), "failed")
        self.assertEqual(len(called), 1)

    def test_expiry_during_worker_fails(self):
        def late_worker(*_):
            self.current = NOW + 60
            return self.valid_worker("gpt-6.2-sol", canonical(self.job["task"]))
        self.assertEqual(dispatch_once(self.ledger, self.nonce, snapshot(), clock=self.clock,
                         actual_base=BASE, worker=late_worker), "failed")
        self.assertEqual(self.ledger.state(self.nonce), "failed")

    def test_worker_exception_keeps_reservation_for_exit_recovery(self):
        def broken(*_):
            raise RuntimeError("secret provider response must not be returned")
        self.assertEqual(dispatch_once(self.ledger, self.nonce, snapshot(), clock=self.clock,
                         actual_base=BASE, worker=broken), "reserved")
        self.assertEqual(self.ledger.state(self.nonce), "reserved")
        self.assertEqual(dispatch_once(self.ledger, self.nonce, snapshot(), clock=self.clock,
                         actual_base=BASE, worker=self.valid_worker), "reserved")


if __name__ == "__main__":
    unittest.main()
