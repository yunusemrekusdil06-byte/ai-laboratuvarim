import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
from scripts import sandbox_preflight_report as report

class ReportTests(unittest.TestCase):
    def test_report_preserves_denial(self):
        expected = dict(codex='UNAVAILABLE', node='PRESENT', bwrap='UNAVAILABLE', python='PRESENT', live_model_authorized=False)
        with patch.object(report, 'inspect_runtime', return_value=expected), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(report.main(), 0)
        self.assertEqual(json.loads(output.getvalue()), expected)
