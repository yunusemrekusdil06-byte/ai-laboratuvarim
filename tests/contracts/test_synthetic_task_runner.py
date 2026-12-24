import tempfile
import unittest
from pathlib import Path

from scripts.task_controller import make_job, job_digest
from scripts.task_ledger import TaskLedger
from scripts.synthetic_task_runner import run_once

NOW = 1800000000
BASE = "b" * 40


def quota(p=29):
    return {"version": 3, "observed_at": NOW, "openai": {
        "status": "measured", "windows": {
            name: {"remaining_percent": p, "resets_at": NOW + 1000}
            for name in ("weekly", "five_hour")}}}


class SyntheticRunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ledger = TaskLedger(Path(self.tmp.name))
        self.job = make_job("a" * 32, NOW, NOW + 60, BASE, "gpt-6.2-sol")
        self.nonce = self.job["task"]["nonce"]
        self.ledger.submit(self.job, job_digest(self.job))

    def run_job(self, snapshot=None, *, now=NOW, base=BASE):
        return run_once(self.ledger, self.nonce, snapshot or quota(),
                        now=now, actual_base=base)

    def test_success_is_persisted_and_not_replayed(self):
        self.assertEqual(self.run_job(), "passed")
        self.assertEqual(self.ledger.state(self.nonce), "passed")
        self.assertEqual(self.run_job(), "already_passed")

    def test_quota_failure_does_not_run(self):
        self.assertEqual(self.run_job(quota(25)), "blocked")
        self.assertEqual(self.ledger.state(self.nonce), "blocked")

    def test_busy_job_is_left_pending(self):
        first = make_job("c" * 32, NOW, NOW + 60, BASE, "gpt-6.2-sol")
        first_nonce = first["task"]["nonce"]
        self.ledger.submit(first, job_digest(first))
        self.assertIsNotNone(self.ledger.reserve(first_nonce, quota(), now=NOW,
                                                 actual_base=BASE))
        self.assertEqual(self.run_job(), "pending")
        self.assertEqual(self.ledger.state(self.nonce), "pending")

    def test_wrong_base_blocks_without_replay(self):
        self.assertEqual(self.run_job(base="c" * 40), "blocked")
        self.assertEqual(self.ledger.state(self.nonce), "blocked")


if __name__ == "__main__":
    unittest.main()
