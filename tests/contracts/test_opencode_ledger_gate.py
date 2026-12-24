import tempfile
import unittest
from scripts.opencode_contract import MODELS
from scripts.task_budget import budget_decision
from scripts.task_controller import make_job, job_digest
from scripts.task_ledger import TaskLedger

class OpenCodeLedgerGateTests(unittest.TestCase):
    def test_persistent_block(self):
        for model in MODELS:
            with tempfile.TemporaryDirectory() as root:
                nonce = 'a' * 32
                base = 'b' * 40
                job = make_job(nonce, 100, 200, base, model)
                ledger = TaskLedger(root)
                self.assertTrue(ledger.submit(job, job_digest(job)))
                snapshot = dict(version=3, observed_at=101, opencode=dict(zero_cost_verified=True, paid_fallback_disabled=True, remaining_requests=100))
                self.assertEqual(budget_decision(snapshot, model, 'implementation', now=101), 'opencode_live_unverified')
                self.assertIsNone(ledger.reserve(nonce, snapshot, now=101, actual_base=base))
                reopened = TaskLedger(root)
                self.assertEqual(reopened.state(nonce), 'blocked')
                self.assertFalse(reopened.submit(job, job_digest(job)))
                self.assertIsNone(reopened.reserve(nonce, snapshot, now=102, actual_base=base))
                self.assertFalse(reopened.accept(nonce, '{}', now=102))
