"""Pinned, offline target diagnostics and sanitized GitHub issue receipt.

Run from the existing repository root using a trusted interpreter.
No worker, model, checkout switch, application DB or production keys.
The two diagnostic scripts are read from immutable Git objects, verified,
and run in a fresh temporary directory with only PATH and synthetic HOME.
Only fixed status codes and integer exits are sent to issue 38.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

BASE = "dc7d942680c8fba0a92a6d06f1c3b2f8b13e5517"
ENDPOINT = "repos/yunusemrekusdil06-byte/ai-laboratuvarim/issues/38/comments"
SANDBOX_STATUSES = {"CANARY_PASS_ONLY", "NOT_VERIFIED", "UNAVAILABLE",
    "KERNEL_DENIED", "CLI_OPTION_UNSUPPORTED", "NODE_UNAVAILABLE",
    "PROFILE_CONFIG_REJECTED", "INPUT_UNREADABLE", "OUTSIDE_READ_ALLOWED",
    "SYMLINK_READ_ALLOWED", "INPUT_WRITE_ALLOWED", "FILE_CREATE_ALLOWED",
    "NETWORK_ALLOWED", "PROBE_TIMEOUT"}
SPECS = {
    "sandbox": ("scripts/codex_isolation.py",
                "f19597b5cc085d0e92011d47e788eb041a1d1fce8c80ed22f0fac28f6b13b04a"),
    "process": ("scripts/codex_process_probe.py",
                "1760f9d5ef3f64cb3ecb5f0c296b62cbfc1615df351434082a306899115bd633"),
}


def trusted_blob(name):
    path, expected = SPECS[name]
    result = subprocess.run(["git", "--no-optional-locks", "show", f"{BASE}:{path}"],
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, timeout=10, check=True)
    data = result.stdout
    if len(data) > 65536 or hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("pinned blob mismatch")
    return data


def parse(name, code, output):
    invalid = {"status": "INVALID_RESULT", "exit": None}
    if type(code) is not int or code not in (0, 1) or len(output) > 512:
        return invalid
    try:
        lines = output.decode("ascii").splitlines()
    except UnicodeError:
        return invalid
    if name == "sandbox":
        if len(lines) != 1 or lines[0] not in SANDBOX_STATUSES:
            return invalid
        if (code == 0) != (lines[0] == "CANARY_PASS_ONLY"):
            return invalid
        return {"status": lines[0], "exit": code}
    if name == "process":
        if len(lines) != 2:
            return invalid
        values = {}
        for label, line in zip(("exit", "timeout"), lines):
            prefix = label + ": "
            if not line.startswith(prefix):
                return invalid
            value = line[len(prefix):]
            if value not in {"PID_CANARY_PASS_ONLY", "NOT_VERIFIED", "UNAVAILABLE"}:
                return invalid
            values[label] = value
        if (code == 0) != all(v == "PID_CANARY_PASS_ONLY" for v in values.values()):
            return invalid
        return {"status": "PID_CANARY_PASS_ONLY" if code == 0 else "NOT_VERIFIED",
                "exit": code, "modes": values}
    return invalid


def probe(name):
    try:
        script = trusted_blob(name)
        with tempfile.TemporaryDirectory(prefix="gokboru-target-receipt-") as folder:
            home = Path(folder) / "home"
            home.mkdir()
            env = {"HOME": str(home), "PATH": os.environ.get("PATH", os.defpath),
                   "LANG": "C.UTF-8"}
            result = subprocess.run([sys.executable, "-I", "-B", "-"], input=script,
                                    cwd=folder, env=env, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, timeout=60, check=False)
            return parse(name, result.returncode, result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"status": "NOT_RUN", "exit": None}


def collect():
    return {"version": 2, "base": BASE,
            "sandbox": probe("sandbox"), "process": probe("process"),
            "live_model_authorized": False}


def valid_report(report):
    if (not isinstance(report, dict) or set(report) != {"version", "base", "sandbox",
            "process", "live_model_authorized"} or type(report["version"]) is not int
            or report["version"] != 2 or report["base"] != BASE
            or report["live_model_authorized"] is not False):
        return False
    for name in SPECS:
        item = report[name]
        if not isinstance(item, dict):
            return False
        status, code = item.get("status"), item.get("exit")
        if type(status) is not str:
            return False
        if status in {"NOT_RUN", "INVALID_RESULT"}:
            if item != {"status": status, "exit": None}:
                return False
        elif name == "sandbox":
            if type(code) is not int or not isinstance(status, str):
                return False
            if parse(name, code, status.encode("utf-8")) != item:
                return False
        else:
            modes = item.get("modes")
            if (type(code) is not int or not isinstance(modes, dict)
                    or set(modes) != {"exit", "timeout"}
                    or any(not isinstance(v, str) for v in modes.values())):
                return False
            raw = f"exit: {modes['exit']}\ntimeout: {modes['timeout']}".encode()
            if parse(name, code, raw) != item:
                return False
    return True


def post(report):
    if not valid_report(report):
        raise ValueError("invalid receipt schema")
    body = "GOKBORU_TARGET_PROBE_V2\n" + json.dumps(report, sort_keys=True, separators=(",", ":"))
    # Authentication is only for trusted gh posting, not inherited by diagnostics.
    env = {k: os.environ[k] for k in ("PATH", "HOME", "USER", "LOGNAME", "LANG",
           "GH_CONFIG_DIR", "GITHUB_TOKEN", "SSL_CERT_FILE", "SSL_CERT_DIR")
           if k in os.environ}
    result = subprocess.run(["gh", "api", "--hostname", "github.com", "--method", "POST",
                             ENDPOINT, "-f", "body=" + body], env=env,
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, timeout=40, check=True)
    receipt = json.loads(result.stdout)
    if not isinstance(receipt, dict) or type(receipt.get("id")) is not int or receipt["id"] <= 0 or receipt.get("body") != body:
        raise ValueError("receipt unverified")


def main():
    report = collect()
    try:
        post(report)
    except (OSError, ValueError, subprocess.SubprocessError):
        print("RECEIPT_NOT_VERIFIED")
        return 2
    print("RECEIPT_POSTED")
    return 0 if all(report[name]["exit"] == 0 for name in SPECS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
