import unittest
from scripts.opencode_budget import budget_decision

M = 'opencode/deepseek-v4.1-flash-free'

class BudgetTests(unittest.TestCase):
    def check(self, expected, model=M, **changes):
        snapshot = dict(observed_at=1000, model=M, zero_cost_verified=True, paid_fallback_disabled=True, remaining_requests=1)
        snapshot.update(changes)
        self.assertEqual(budget_decision(snapshot, model, now=1000), expected)

    def test_eligible_only(self):
        self.check('offline_eligible_only')

    def test_paid_model(self):
        self.check('model_denied', model='paid')

    def test_stale_future(self):
        for stamp in (879, 1001, True):
            self.check('stale_evidence', observed_at=stamp)

    def test_mismatch(self):
        self.check('model_mismatch', model='opencode/mimo-v2.6-flash-free')

    def test_cost(self):
        for value in (False, None, 1):
            self.check('cost_unverified', zero_cost_verified=value)
            self.check('cost_unverified', paid_fallback_disabled=value)

    def test_quota(self):
        for value in (0, -1, True, None, 1.5):
            self.check('quota_unavailable', remaining_requests=value)

    def test_missing(self):
        self.assertEqual(budget_decision(None, M, now=1000), 'evidence_unavailable')
