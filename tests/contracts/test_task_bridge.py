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
from datetime import datetime, timezone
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



class AgyOfflineTests(unittest.TestCase):
    NOW = datetime(2026, 12, 23, 0, 0, tzinfo=timezone.utc)
    GEMINI = "gemini-helium-low"
    CLAUDE = "claude-sonnet-5-5-low"
    CATALOG = "gemini-helium-low\tGemini Helium (Low)\nclaude-sonnet-5-5-low\tClaude Sonnet 5.5 (Low)\n"

    def setUp(self):
        # Offline tests must never invoke either CLI or any network subprocess.
        for name in ("run", "Popen"):
            guard = patch.object(bridge.subprocess, name,
                                 side_effect=AssertionError("real subprocess forbidden"))
            guard.start()
            self.addCleanup(guard.stop)

    def usage(self, group="Gemini Models", weekly="80%", five="100%",
              reset="2026-12-25T13:41:32Z"):
        return (f"{group}\tWeekly Limit Remaining\t{weekly}\t{reset}\n"
                f"{group}\tFive Hour Limit Remaining\t{five}\t{reset}\n")

    def probe(self, runner, **kwargs):
        data = dict(model=self.GEMINI, usage=self.usage(), catalog=self.CATALOG,
                    now=self.NOW, runner=runner)
        data.update(kwargs)
        return bridge.agy_smoke_offline(**data)

    def test_both_groups_and_strict_reserve(self):
        for model, group in ((self.GEMINI, "Gemini Models"),
                             (self.CLAUDE, "Claude and GPT models")):
            with self.subTest(model=model):
                self.assertTrue(bridge.agy_quota_allows(
                    model, self.usage(group, weekly="6%"), now=self.NOW))
                for weekly, five in (("3%", "100%"), ("100%", "0%"),
                                     ("5%", "100%"), ("100%", "5%"),
                                     ("0%", "disabled"), ("101%", "100%"),
                                     ("unknown", "100%"), ("10", "100%")):
                    self.assertFalse(bridge.agy_quota_allows(
                        model, self.usage(group, weekly, five), now=self.NOW))

    def test_real_snapshot_blocks_both_pools(self):
        snapshot = self.usage(weekly="3%") + self.usage(
            "Claude and GPT models", weekly="0%", five="disabled")
        for model in (self.GEMINI, self.CLAUDE):
            self.assertFalse(bridge.agy_quota_allows(model, snapshot, now=self.NOW))

    def test_missing_duplicate_expired_invalid_and_wrong_group_block(self):
        for usage in ("", self.usage().splitlines()[0],
                      self.usage() + self.usage(),
                      self.usage(reset="2026-12-22T12:00:00Z"),
                      self.usage(reset="invalid"), self.usage(reset="2026-12-25"),
                      self.usage("Claude and GPT models"), None,
                      self.usage().replace("Weekly Limit Remaining", "Other")):
            with self.subTest(usage=usage):
                self.assertFalse(bridge.agy_quota_allows(self.GEMINI, usage, now=self.NOW))

    def test_reject_unknown_model_or_missing_catalog_without_runner(self):
        for overrides in (dict(model="gemini-4-neon-xhigh"), dict(catalog=""),
                          dict(catalog=self.CATALOG + self.CATALOG),
                          dict(usage=self.usage(weekly="3%")),
                          dict(model=self.CLAUDE)):
            with self.subTest(overrides=overrides):
                with patch("subprocess.Popen") as real_process:
                    def forbidden(*args):
                        self.fail("runner must not be invoked")
                    self.assertFalse(self.probe(forbidden, **overrides))
                    real_process.assert_not_called()

    def test_validated_fake_response_command_and_secret_filter(self):
        calls = []
        def fake(command, workspace, env):
            calls.append(command)
            self.assertEqual(command[0], "agy")
            self.assertEqual(command[command.index("--model") + 1], self.GEMINI)
            self.assertEqual(command[command.index("--mode") + 1], "plan")
            self.assertIn("--sandbox", command)
            self.assertNotIn("--dangerously-skip-permissions", command)
            self.assertNotIn("GITHUB_TOKEN", env)
            self.assertNotIn("GEMINI_API_KEY", env)
            self.assertNotIn("ANTHROPIC_API_KEY", env)
            self.assertNotIn("CODEX_HOME", env)
            self.assertEqual(list(workspace.iterdir()), [workspace / "probe.txt"])
            marker = (workspace / "probe.txt").read_text()
            return subprocess.CompletedProcess(command, 0,
                json.dumps({"status": "SUCCESS", "response": marker}), "")
        with patch.dict(os.environ, {"GITHUB_TOKEN":"fake", "GEMINI_API_KEY":"fake",
                                     "ANTHROPIC_API_KEY":"fake", "CODEX_HOME":"fake"}):
            self.assertTrue(self.probe(fake))
        self.assertEqual(len(calls), 1)

    def test_claude_pool_selected_without_gemini_fallback(self):
        usage = self.usage(weekly="0%") + self.usage("Claude and GPT models")
        def fake(command, workspace, env):
            self.assertEqual(command[command.index("--model") + 1], self.CLAUDE)
            marker = (workspace / "probe.txt").read_text()
            return subprocess.CompletedProcess(command, 0,
                json.dumps({"status": "SUCCESS", "response": marker}), "")
        self.assertTrue(self.probe(fake, model=self.CLAUDE, usage=usage))

    def test_zero_exit_is_not_enough(self):
        for code, status, stderr, answer in (
            (1, "SUCCESS", "", True), (0, "ERROR", "", True),
            (0, "SUCCESS", "tool denied", True), (0, "SUCCESS", "", False),
            (0, "WAITING", "", True), (0, "SUCCESS", "", None)):
            with self.subTest(code=code, status=status, stderr=stderr, answer=answer):
                def fake(command, workspace, env):
                    marker = (workspace / "probe.txt").read_text()
                    value = marker if answer else ("wrong" if answer is False else None)
                    return subprocess.CompletedProcess(command, code,
                        json.dumps({"status": status, "response": value}), stderr)
                self.assertFalse(self.probe(fake))

    def test_unexpected_workspace_mutation_fails(self):
        def fake(command, workspace, env):
            marker = (workspace / "probe.txt").read_text()
            (workspace / "unexpected.txt").write_text("changed")
            return subprocess.CompletedProcess(command, 0,
                json.dumps({"status": "SUCCESS", "response": marker}), "")
        self.assertFalse(self.probe(fake))

    def test_malformed_response_and_timeout_fail(self):
        for value in ("not-json", "[]", "x" * 65537):
            with self.subTest(value=value[:20]):
                self.assertFalse(self.probe(lambda c, w, e:
                    subprocess.CompletedProcess(c, 0, value, "")))
        def timeout(*args):
            raise subprocess.TimeoutExpired("agy", 120)
        self.assertFalse(self.probe(timeout))

    def test_issue_schema_cannot_enable_live_agy(self):
        for action in ("agy-smoke", "agy-dry-run"):
            issue, digest = task(action)
            with self.assertRaises(bridge.BridgeError):
                bridge.validate_issue(issue, 2, digest)


if __name__ == "__main__":
    unittest.main()
