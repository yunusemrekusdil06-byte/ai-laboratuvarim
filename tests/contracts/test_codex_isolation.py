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
                self.assertEqual(iso.diagnostic(), "PROBE_TIMEOUT")

    def test_npm_node_runtime_path_is_preserved_without_credentials(self):
        with patch.object(iso.shutil, "which", return_value="/home/test/nvm/bin/node"):
            with patch.dict("os.environ", {"OPENAI_API_KEY": "dummy", "PATH": "/unsafe"}):
                env = iso.runtime_env(Path("/tmp/synthetic"))
                self.assertEqual(env["PATH"], "/home/test/nvm/bin:/usr/bin:/bin")
                self.assertNotIn("OPENAI_API_KEY", env)
                self.assertNotIn("/unsafe", env["PATH"])

    def test_synthetic_codex_home_exists_at_cli_launch(self):
        def fake(args, **kwargs):
            path = Path(kwargs["env"]["CODEX_HOME"])
            self.assertTrue(path.is_dir())
            self.assertEqual(list(path.iterdir()), [])
            return subprocess.CompletedProcess(args, 0, iso.PASS.encode())
        with patch.object(iso.shutil, "which", return_value="/usr/bin/true"):
            with patch.object(iso.subprocess, "run", side_effect=fake):
                self.assertEqual(iso.diagnostic(), "CANARY_PASS_ONLY")

    def test_failure_classification_never_returns_raw_stderr(self):
        for rc, stdout, stderr, expected in [
            (1, b"", b"bwrap: Operation not permitted secret", "KERNEL_DENIED"),
            (127, b"", b"env: node: No such file or directory", "NODE_UNAVAILABLE"),
            (2, b"", b"unexpected argument -P", "CLI_OPTION_UNSUPPORTED"),
            (7, b"OUTSIDE_READ_ALLOWED", b"secret", "OUTSIDE_READ_ALLOWED"),
            (1, b"secret", b"secret", "NOT_VERIFIED")]:
            self.assertEqual(iso.failure_code(subprocess.CompletedProcess([], rc, stdout, stderr)), expected)

    def test_profile_is_read_only_and_network_closed(self):
        args = iso.profile_args(Path("/tmp/synthetic"))
        self.assertIn('"/tmp/synthetic"="read"', args[1])
        self.assertIn('enabled=false', args[3])
        self.assertNotIn('"write"', args[1])
