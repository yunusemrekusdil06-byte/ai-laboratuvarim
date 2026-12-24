import unittest
from scripts import opencode_contract as c

class ContractTests(unittest.TestCase):
    def test_allowed(self):
        for model in c.MODELS:
            self.assertEqual(c.build_command(model)[5:7], ('--model', model))
    def test_reject(self):
        for model in ('openrouter/paid', '--auto', '', None, []):
            with self.assertRaises(ValueError):
                c.build_command(model)
    def test_no_auto(self):
        for model in c.MODELS:
            self.assertNotIn('--auto', c.build_command(model))
    def test_gate(self):
        self.assertIs(c.live_worker_allowed(), False)
