from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

FILE = Path(__file__).resolve().parents[2] / "scripts/task_bridge.py"
SPEC = importlib.util.spec_from_file_location("task_bridge", FILE)
bridge = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bridge)


def task(action="codex-smoke", **extra):
    payload = {"version": 1, "action": action, "nonce": "a" * 32}
    payload.update(extra)
    body = json.dumps(payload, separators=(",", ":"))
    return {"number": 2, "state": "open", "body": body}, hashlib.sha256(body.encode()).hexdigest()


class BridgeTests(unittest.TestCase):
    def test_approved_task(self):
        issue, digest = task()
        self.assertIsNone(bridge.validate_issue(issue, 2, digest))

    def test_modified_body_rejected(self):
        issue, digest = task()
        issue["body"] += "\n"
        with self.assertRaises(bridge.BridgeError):
            bridge.validate_issue(issue, 2, digest)

    def test_arbitrary_command_rejected(self):
        for issue_digest in (task("shell"), task(command="echo nope"), task(version=True)):
            with self.subTest(issue_digest=issue_digest):
                issue, digest = issue_digest
                with self.assertRaises(bridge.BridgeError):
                    bridge.validate_issue(issue, 2, digest)

    def test_closed_or_wrong_issue_rejected(self):
        issue, digest = task()
        issue["state"] = "closed"
        with self.assertRaises(bridge.BridgeError):
            bridge.validate_issue(issue, 2, digest)
        issue["state"] = "open"
        with self.assertRaises(bridge.BridgeError):
            bridge.validate_issue(issue, 3, digest)

    def test_smoke_uses_synthetic_file_and_filters_env(self):
        def fake_run(command, workspace, env):
            self.assertIn("read-only", command)
            self.assertIn("--ignore-user-config", command)
            self.assertNotIn("GITHUB_TOKEN", env)
            self.assertNotIn("OPENAI_API_KEY", env)
            self.assertNotIn("TEST_APPLICATION_SECRET", env)
            workspace = Path(workspace)
            marker = (workspace / "probe.txt").read_text()
            self.assertRegex(marker, r"^[0-9a-f]{32}$")
            (workspace / "answer.txt").write_text(marker)
            return 0
        with patch.dict(os.environ, {"GITHUB_TOKEN": "fake", "OPENAI_API_KEY": "fake",
                                    "TEST_APPLICATION_SECRET": "fake"}):
            with patch.object(bridge, "codex_exit", side_effect=fake_run):
                self.assertTrue(bridge.codex_smoke())

    def test_wrong_model_output_fails(self):
        def fake_run(command, workspace, env):
            (Path(workspace) / "answer.txt").write_text("wrong")
            return 0
        with patch.object(bridge, "codex_exit", side_effect=fake_run):
            self.assertFalse(bridge.codex_smoke())

    def test_read_start_run_finish_and_replay(self):
        issue, digest = task()
        comments = []
        def api(endpoint, *args):
            if not args:
                return issue
            if "--paginate" in args:
                return [comments]
            body = args[-1].removeprefix("body=")
            record = {"id": len(comments) + 1, "body": body}
            comments.append(record)
            return record
        with tempfile.TemporaryDirectory() as path:
            with patch.object(bridge.tempfile, "gettempdir", return_value=path):
                with patch.object(bridge, "gh_api", side_effect=api):
                    with patch.object(bridge, "codex_smoke", return_value=True) as smoke:
                        self.assertTrue(bridge.run_task(2, digest))
                        self.assertTrue(comments[0]["body"].endswith(" STARTED"))
                        self.assertTrue(comments[-1]["body"].endswith(" PASS"))
                        with self.assertRaises(bridge.BridgeError):
                            bridge.run_task(2, digest)
                        smoke.assert_called_once()

    def test_cli_child_exit_code(self):
        with tempfile.TemporaryDirectory() as path:
            self.assertEqual(
                bridge.codex_exit([sys.executable, "-c", "raise SystemExit(7)"],
                                  Path(path), {}), 7
            )

    def test_timeout_stops_process_group(self):
        with patch.object(bridge.subprocess, "Popen") as popen:
            proc = popen.return_value.__enter__.return_value
            proc.wait.side_effect = [subprocess.TimeoutExpired("codex", 180), -9]
            proc.pid = 12345
            with patch.object(bridge.os, "killpg") as kill:
                self.assertEqual(bridge.codex_exit(["codex"], Path("/tmp"), {}), 124)
                kill.assert_called_once_with(12345, bridge.signal.SIGKILL)

    def test_github_uses_native_token_without_override(self):
        response = type("Response", (), {"returncode": 0, "stdout": '{"number":2}'})()
        with patch.dict(os.environ, {"GH_TOKEN": "fake-override", "GITHUB_TOKEN": "fake-native"}):
            with patch.object(bridge.subprocess, "run", return_value=response) as run:
                self.assertEqual(bridge.gh_api("repos/example/example/issues/2"), {"number": 2})
                env = run.call_args.kwargs["env"]
                self.assertEqual(env["GITHUB_TOKEN"], "fake-native")
                self.assertNotIn("GH_TOKEN", env)

    def test_failed_start_receipt_prevents_execution(self):
        issue, digest = task()
        with tempfile.TemporaryDirectory() as path:
            with patch.object(bridge.tempfile, "gettempdir", return_value=path):
                with patch.object(bridge, "gh_api", side_effect=[issue, [[]], {"id": None}]):
                    with patch.object(bridge, "codex_smoke") as smoke:
                        with self.assertRaises(bridge.BridgeError):
                            bridge.run_task(2, digest)
                        smoke.assert_not_called()


if __name__ == "__main__":
    unittest.main()
