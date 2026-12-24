import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import ledger_task_bridge as bridge
from scripts.gemini_handoff import canonical, digest
from scripts.task_controller import make_job, job_digest
from scripts.task_ledger import TaskLedger

NOW = 1800000000
BASE = "b" * 40


def quota(p=70, observed=NOW):
    return {"version": 3, "observed_at": observed, "openai": {
        "status": "measured", "windows": {name: {
            "remaining_percent": p, "resets_at": NOW+900}
            for name in ("weekly", "five_hour")}}}


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = self.tmp.name
        self.job = make_job("a"*32, NOW, NOW+60, BASE, bridge.MODEL)
        self.approval = job_digest(self.job)
        self.issue = {"number": 8, "state": "open", "body": canonical(self.job)}
        self.receipts = []
        p = patch.object(bridge.codex_isolation, "live_worker_allowed", return_value=True)
        p.start()
        self.addCleanup(p.stop)
        for name, value in (("gh_api", self.api), ("fresh_openai", lambda: quota()),
                            ("clean_head", lambda: BASE)):
            p = patch.object(bridge, name, side_effect=value)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(bridge.time, "time", return_value=NOW)
        p.start()
        self.addCleanup(p.stop)
        p = patch.object(bridge, "codex_worker", side_effect=self.worker)
        self.worker_mock = p.start()
        self.addCleanup(p.stop)

    def api(self, endpoint, *args):
        if not args:
            return self.issue
        if "--paginate" in args:
            return [self.receipts]
        body = args[-1].removeprefix("body=")
        c = {"id": len(self.receipts)+1, "body": body}
        self.receipts.append(c)
        return c

    def worker(self, model, payload):
        self.assertEqual(TaskLedger(self.state).state("a"*32), "reserved")
        self.assertTrue(self.receipts[0]["body"].endswith(" STARTED"))
        task = json.loads(payload)
        return canonical({"version": 1, "nonce": task["nonce"],
                          "task_digest": digest(task), "result": sum(task["values"])})

    def execute(self):
        return bridge.run(8, self.approval, self.state)

    def test_success_and_replay(self):
        self.assertEqual(self.execute(), "passed")
        self.assertTrue(self.receipts[-1]["body"].endswith(" PASSED"))
        with self.assertRaises(bridge.BridgeError):
            self.execute()
        self.worker_mock.assert_called_once()

    def test_isolation_gate_closed_before_quota_and_worker(self):
        bridge.codex_isolation.live_worker_allowed.return_value = False
        self.assertEqual(self.execute(), "blocked")
        bridge.fresh_openai.assert_not_called()
        self.worker_mock.assert_not_called()
        self.assertTrue(self.receipts[-1]["body"].endswith(" BLOCKED"))

    def test_low_quota(self):
        bridge.fresh_openai.side_effect = lambda: quota(5)
        self.assertEqual(self.execute(), "blocked")
        self.worker_mock.assert_not_called()

    def test_stale_quota(self):
        bridge.fresh_openai.side_effect = lambda: quota(observed=NOW-121)
        self.assertEqual(self.execute(), "blocked")
        self.worker_mock.assert_not_called()

    def test_wrong_base(self):
        bridge.clean_head.side_effect = lambda: "c"*40
        self.assertEqual(self.execute(), "blocked")
        self.worker_mock.assert_not_called()

    def test_quota_failure(self):
        bridge.fresh_openai.side_effect = OSError("private details")
        self.assertEqual(self.execute(), "blocked")
        self.assertEqual(TaskLedger(self.state).state("a"*32), "blocked")
        self.worker_mock.assert_not_called()

    def test_modified_issue(self):
        self.issue["body"] += " "
        with self.assertRaises(bridge.BridgeError):
            self.execute()
        self.worker_mock.assert_not_called()

    def test_non_codex_model(self):
        job = make_job("a"*32, NOW, NOW+60, BASE, "gemini-helium-low")
        self.issue["body"] = canonical(job)
        self.approval = job_digest(job)
        with self.assertRaises(bridge.BridgeError):
            self.execute()
        self.worker_mock.assert_not_called()

    def test_unconfirmed_start(self):
        bridge.gh_api.side_effect = [self.issue, [[]], {"id": None}]
        with self.assertRaises(bridge.BridgeError):
            self.execute()
        self.worker_mock.assert_not_called()

    def test_worker_uncertain_exit(self):
        self.worker_mock.side_effect = bridge.BridgeError("uncertain")
        self.assertEqual(self.execute(), "reserved")
        self.assertEqual(TaskLedger(self.state).state("a"*32), "reserved")

    def test_busy_reservation_blocks_different_job(self):
        first = make_job("c"*32, NOW, NOW+60, BASE, bridge.MODEL)
        ledger = TaskLedger(self.state)
        ledger.submit(first, job_digest(first))
        ledger.reserve("c"*32, quota(), now=NOW, actual_base=BASE)
        self.assertEqual(self.execute(), "cancelled")
        self.assertEqual(ledger.state("c"*32), "reserved")
        self.worker_mock.assert_not_called()

    def test_invalid_result(self):
        self.worker_mock.side_effect = lambda *_: "wrong"
        self.assertEqual(self.execute(), "failed")


class AdapterTests(unittest.TestCase):
    def setUp(self):
        p = patch.object(bridge.codex_isolation, "live_worker_allowed", return_value=True)
        p.start()
        self.addCleanup(p.stop)

    def test_direct_adapter_rejects_unaccepted_isolation(self):
        bridge.codex_isolation.live_worker_allowed.return_value = False
        now = int(time.time())
        task = make_job("a"*32, now, now+60, BASE, bridge.MODEL)["task"]
        with patch.object(bridge, "stopped_process", return_value=1) as child:
            with self.assertRaises(bridge.BridgeError):
                bridge.codex_worker(bridge.MODEL, canonical(task))
            child.assert_not_called()

    def test_real_child_exit_and_timeout(self):
        with tempfile.TemporaryDirectory() as cwd:
            self.assertEqual(bridge.stopped_process(
                [sys.executable, "-c", "raise SystemExit(7)"], cwd, {}, 2), 7)
            started = time.monotonic()
            self.assertEqual(bridge.stopped_process(
                [sys.executable, "-c", "import time; time.sleep(30)"], cwd, {}, .1), 124)
            self.assertLess(time.monotonic()-started, 5)

    def test_answer_rejects_link_fifo_and_large_file(self):
        with tempfile.TemporaryDirectory() as cwd:
            root = Path(cwd)
            p = root/"answer"
            p.symlink_to("/dev/null")
            with self.assertRaises(OSError):
                bridge.bounded_answer(p)
            p.unlink()
            os.mkfifo(p)
            self.assertEqual(bridge.bounded_answer(p), "")
            p.unlink()
            p.write_bytes(b"x"*5000)
            self.assertEqual(bridge.bounded_answer(p), "")

    def test_adapter_fixed_command_and_no_secret_env(self):
        now = int(time.time())
        task = make_job("a"*32, now, now+60, BASE, bridge.MODEL)["task"]
        def fake(command, cwd, env, timeout):
            self.assertIn("read-only", command)
            self.assertIn("--ignore-user-config", command)
            self.assertNotIn("GITHUB_TOKEN", env)
            self.assertNotIn("OPENAI_API_KEY", env)
            self.assertEqual(set(p.name for p in cwd.iterdir()), {"task.json"})
            self.assertLessEqual(timeout, 60)
            (cwd/"answer.txt").write_text("synthetic mock")
            return 0
        with patch.dict(os.environ, {"GITHUB_TOKEN": "fake", "OPENAI_API_KEY": "fake"}):
            with patch.object(bridge, "stopped_process", side_effect=fake):
                self.assertEqual(bridge.codex_worker(bridge.MODEL, canonical(task)), "synthetic mock")

    def test_adapter_detects_input_mutation(self):
        now = int(time.time())
        task = make_job("a"*32, now, now+60, BASE, bridge.MODEL)["task"]
        def fake(command, cwd, env, timeout):
            (cwd/"task.json").write_text("changed")
            (cwd/"answer.txt").write_text("mock")
            return 0
        with patch.object(bridge, "stopped_process", side_effect=fake):
            self.assertEqual(bridge.codex_worker(bridge.MODEL, canonical(task)), "")

class LegacyEntryPointTests(unittest.TestCase):
    def test_legacy_cli_cannot_dispatch(self):
        from scripts import task_bridge
        with patch.object(task_bridge, "run_task") as old:
            self.assertEqual(task_bridge.main(), 2)
            old.assert_not_called()
