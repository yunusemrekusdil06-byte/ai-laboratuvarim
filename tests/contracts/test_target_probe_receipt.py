import hashlib
import json
import os
import subprocess
import unittest
from unittest.mock import patch

from scripts import target_probe_receipt as r


class ReceiptTests(unittest.TestCase):
    def test_positive_and_failed_status(self):
        self.assertEqual(r.parse("sandbox", 0, b"CANARY_PASS_ONLY\n")["exit"], 0)
        self.assertEqual(r.parse("sandbox", 1, b"NOT_VERIFIED\n")["exit"], 1)
        self.assertEqual(r.parse("process", 0,
            b"exit: PID_CANARY_PASS_ONLY\ntimeout: PID_CANARY_PASS_ONLY\n")["exit"], 0)

    def test_detailed_failures_are_sanitized_and_cannot_pass(self):
        for status in r.SANDBOX_STATUSES - {"CANARY_PASS_ONLY"}:
            self.assertEqual(r.parse("sandbox", 1, status.encode())["status"], status)
            self.assertEqual(r.parse("sandbox", 0, status.encode())["status"], "INVALID_RESULT")

    def test_untrusted_output_is_not_forwarded(self):
        for code, data in [(0, b"NOT_VERIFIED"), (1, b"CANARY_PASS_ONLY"),
                           (0, b"CANARY_PASS_ONLY\nsecret"), (1, b"x"*513)]:
            self.assertEqual(r.parse("sandbox", code, data),
                             {"status": "INVALID_RESULT", "exit": None})
        self.assertEqual(r.parse("process", 0,
            b"exit: PID_CANARY_PASS_ONLY\ntimeout: NOT_VERIFIED")["status"], "INVALID_RESULT")

    def test_pinned_bytes_required(self):
        with patch.object(r.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"changed")):
            with self.assertRaises(ValueError):
                r.trusted_blob("sandbox")

    def test_diagnostic_does_not_inherit_credentials(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "dummy", "GH_TOKEN": "dummy",
                                     "GITHUB_TOKEN": "dummy"}):
            with patch.object(r, "trusted_blob", return_value=b"print('CANARY_PASS_ONLY')"):
                with patch.object(r.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"CANARY_PASS_ONLY\n")) as run:
                    self.assertEqual(r.probe("sandbox")["exit"], 0)
                    self.assertEqual(set(run.call_args.kwargs["env"]), {"HOME", "PATH", "LANG"})

    def test_report_never_authorizes_live(self):
        with patch.object(r, "probe", return_value={"status": "CANARY_PASS_ONLY", "exit": 0}):
            self.assertIs(r.collect()["live_model_authorized"], False)

    def test_arbitrary_receipt_payload_rejected(self):
        with patch.object(r.subprocess, "run") as run:
            with self.assertRaises(ValueError):
                r.post({"secret": "dummy"})
            run.assert_not_called()

    def test_receipt_checked(self):
        report = {"version": 2, "base": r.BASE, "live_model_authorized": False,
                  "sandbox": {"status": "NOT_RUN", "exit": None},
                  "process": {"status": "NOT_RUN", "exit": None}}
        def fake(args, **kwargs):
            self.assertEqual(args[6], r.ENDPOINT)
            body = args[-1].removeprefix("body=")
            return subprocess.CompletedProcess(args, 0, json.dumps({"id": 42, "body": body}).encode())
        with patch.object(r.subprocess, "run", side_effect=fake):
            r.post(report)
        with patch.object(r.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b'{"id":42,"body":"different"}')):
            with self.assertRaises(ValueError):
                r.post(report)
