import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import codex_isolation as iso


class IsolationTests(unittest.TestCase):
    def test_live_gate_has_no_bypass(self):
        with patch.dict("os.environ", {"GOKBORU_ISOLATION_APPROVED": "1"}):
            with patch.object(iso, "diagnostic", return_value="CANARY_PASS_ONLY"):
                self.assertFalse(iso.live_worker_allowed())

    def test_missing_cli(self):
        with patch.object(iso.shutil, "which", return_value=None):
            self.assertEqual(iso.diagnostic(), "UNAVAILABLE")

    def test_diagnostic_checks_exit_and_marker(self):
        for rc, stdout, expected in [(0, iso.PASS.encode(), "CANARY_PASS_ONLY"),
                                     (1, iso.PASS.encode(), "NOT_VERIFIED"),
                                     (0, b"", "NOT_VERIFIED")]:
            with self.subTest(rc=rc, stdout=stdout):
                with patch.object(iso.shutil, "which", return_value="/usr/bin/true"):
                    with patch.object(iso.subprocess, "run",
                                      return_value=subprocess.CompletedProcess([], rc, stdout)) as call:
                        self.assertEqual(iso.diagnostic(), expected)
                        args, kwargs = call.call_args
                        self.assertIn("-P", args[0])
                        self.assertNotIn("OPENAI_API_KEY", kwargs["env"])
                        self.assertNotIn("exec", args[0])
                        self.assertNotEqual(Path(kwargs["env"]["HOME"]), Path.home())

    def test_timeout_fails_closed(self):
        with patch.object(iso.shutil, "which", return_value="/usr/bin/true"):
            with patch.object(iso.subprocess, "run",
                              side_effect=subprocess.TimeoutExpired([], 20)):
                self.assertEqual(iso.diagnostic(), "NOT_VERIFIED")

    def test_profile_is_read_only_and_network_closed(self):
        args = iso.profile_args(Path("/tmp/synthetic"))
        self.assertIn('"/tmp/synthetic"="read"', args[1])
        self.assertIn('enabled=false', args[3])
        self.assertNotIn('"write"', args[1])
