import fcntl
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import codex_process_probe as p


class ProcessProbeTests(unittest.TestCase):
    def test_mounts_and_pid_boundary(self):
        cmd = p.command("/usr/bin/bwrap", Path("/tmp/probe"), "timeout")
        self.assertIn("--unshare-pid", cmd)
        self.assertIn("--unshare-user", cmd)
        self.assertIn("--die-with-parent", cmd)
        self.assertIn("--clearenv", cmd)
        self.assertNotIn("/", cmd)
        self.assertNotIn(str(Path.home()), cmd)
        self.assertIn("os.setsid()", cmd[-2])

    def test_invalid_modes(self):
        with self.assertRaises(ValueError):
            p.command("/usr/bin/bwrap", Path("/tmp/probe"), "unknown")
        with self.assertRaises(ValueError):
            p.probe("unknown")

    def test_missing_runtime_is_not_success(self):
        with patch.object(p.shutil, "which", return_value=None):
            self.assertEqual(p.probe("timeout"), "UNAVAILABLE")

    def test_child_launch_failure_is_not_success(self):
        with patch.object(p.shutil, "which", return_value="/usr/bin/bwrap"):
            with patch.object(p.subprocess, "Popen", side_effect=OSError):
                self.assertEqual(p.probe("timeout"), "NOT_VERIFIED")

    def test_lock_positive_and_negative_controls(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "canary"
            file.touch()
            self.assertTrue(p.lock_available(file))
            with file.open("r+") as stream:
                fcntl.flock(stream, fcntl.LOCK_EX)
                self.assertFalse(p.lock_available(file))
            self.assertTrue(p.lock_available(file))
