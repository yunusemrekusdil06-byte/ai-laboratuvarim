"""One-shot, ledger-backed Codex synthetic pilot. No project write tasks.

Invoke from a trusted, clean checkout using python -m scripts.ledger_task_bridge.
Issue body must be the exact canonical approved job JSON. The caller supplies
its SHA-256 independently, not from an issue comment. One host only.
"""
from __future__ import annotations

import argparse
import asyncio
import fcntl
import hashlib
import hmac
import os
import re
import signal
import stat
import subprocess
import tempfile
import time
from pathlib import Path

from scripts import quota_probe, codex_isolation
from scripts.approved_task_dispatch import dispatch_once
from scripts.gemini_handoff import canonical, digest, strict_object, MAX_BODY
from scripts.task_bridge import BridgeError, CODEX_ENV, REPO, gh_api
from scripts.task_controller import PilotController
from scripts.task_ledger import TaskLedger

PREFIX = "GOKBORU_LEDGER_BRIDGE_V2"
MODEL = "gpt-6.2-sol"
ROOT = Path(__file__).resolve().parents[1]


def approved_job(issue, number, approval):
    if (type(number) is not int or number <= 0 or
            issue.get("number") != number or issue.get("state") != "open"
            or not re.fullmatch(r"[0-9a-f]{64}", approval)):
        raise BridgeError("invalid approval")
    body = issue.get("body")
    if not isinstance(body, str) or len(body) > MAX_BODY or not hmac.compare_digest(
            hashlib.sha256(body.encode()).hexdigest(), approval):
        raise BridgeError("issue changed")
    job = strict_object(body)
    PilotController(job, approval)
    if job["model"] != MODEL or canonical(job) != body:
        raise BridgeError("unsupported job")
    return job


def fresh_openai():
    with tempfile.TemporaryDirectory(prefix="gokboru-quota-") as cwd:
        result = asyncio.run(quota_probe.codex_result(cwd))
        observed = int(time.time())
        return {"version": 3, "observed_at": observed,
                "openai": quota_probe.status(quota_probe.codex_windows(result, observed))}


def clean_head():
    env = {k: os.environ[k] for k in CODEX_ENV if k in os.environ}
    def git(*args):
        return subprocess.run(["git", "--no-optional-locks", *args], cwd=ROOT,
                              env=env, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              text=True, timeout=10, check=True).stdout.strip()
    if Path(git("rev-parse", "--show-toplevel")).resolve() != ROOT:
        raise BridgeError("wrong checkout")
    if git("status", "--porcelain", "--untracked-files=normal"):
        raise BridgeError("checkout is dirty")
    return git("rev-parse", "--verify", "HEAD")


def stopped_process(command, workspace, env, timeout):
    """A returned exit code requires the original process group to be gone.

    This is not a containment proof for descendants that escape the group.
    The live CLI's read-only sandbox must be independently verified.
    """
    with subprocess.Popen(command, cwd=workspace, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          start_new_session=True) as proc:
        try:
            code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            code = 124
        finally:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait(timeout=5)
        try:
            os.killpg(proc.pid, 0)
        except ProcessLookupError:
            return code
        raise BridgeError("process group exit uncertain")


def bounded_answer(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_BODY:
            return ""
        data = stream.read(MAX_BODY + 1)
    return data.decode("utf-8") if len(data) <= MAX_BODY else ""


def codex_worker(model, payload):
    if not codex_isolation.live_worker_allowed():
        raise BridgeError("live isolation not accepted")
    if model != MODEL:
        raise BridgeError("model forbidden")
    task = strict_object(payload)
    remaining = min(180, task["expires_at"] - int(time.time()))
    if remaining <= 0:
        return ""
    with tempfile.TemporaryDirectory(prefix="gokboru-codex-pilot-") as folder:
        workspace = Path(folder)
        probe = workspace / "task.json"
        body = canonical({"task": task, "task_digest": digest(task)})
        probe.write_text(body, encoding="utf-8")
        answer = workspace / "answer.txt"
        env = {k: os.environ[k] for k in CODEX_ENV if k in os.environ}
        command = ["codex", "-a", "never", "exec", "--ignore-user-config",
                   "--sandbox", "read-only", "--ephemeral", "--skip-git-repo-check",
                   "--model", MODEL, "-c", 'model_reasoning_effort="medium"',
                   "--output-last-message", str(answer),
                   "Read task.json only. Calculate the sum of task.values. "
                   "Return only JSON with version=1, nonce, task_digest, and integer result."]
        code = stopped_process(command, workspace, env, remaining)
        if code or set(workspace.iterdir()) != {probe, answer}:
            return ""
        try:
            if bounded_answer(probe) != body:
                return ""
            return bounded_answer(answer)
        except (OSError, UnicodeError):
            return ""


def run(number, approval, state_dir):
    root = Path(state_dir)
    if (not root.is_absolute() or root.resolve() != root or not root.is_dir()
            or root.is_relative_to(ROOT) or root.stat().st_uid != os.getuid()
            or stat.S_IMODE(root.stat().st_mode) & 0o077):
        raise BridgeError("private state directory outside checkout required")
    ledger = TaskLedger(root)
    # Share the legacy bridge's lock on this host.
    lock_path = Path(tempfile.gettempdir()) / f"gokboru-bridge-{os.getuid()}.lock"
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        endpoint = f"repos/{REPO}/issues/{number}"
        job = approved_job(gh_api(endpoint), number, approval)
        receipt = f"{PREFIX} {approval}"
        pages = gh_api(endpoint + "/comments", "--paginate", "--slurp")
        if not isinstance(pages, list) or any(not isinstance(p, list) for p in pages):
            raise BridgeError("invalid receipts")
        if any(str(c.get("body", "")).startswith(receipt + " ") for p in pages for c in p):
            raise BridgeError("already attempted")
        nonce = job["task"]["nonce"]
        if not ledger.submit(job, approval):
            raise BridgeError("nonce already recorded")

        def post(status):
            body = f"{receipt} {status}"
            result = gh_api(endpoint + "/comments", "--method", "POST", "-f", f"body={body}")
            if result.get("body") != body or not result.get("id"):
                raise BridgeError("receipt not confirmed")

        # Receipt precedes any dispatch, including quota-blocked jobs.
        post("STARTED")
        try:
            if not codex_isolation.live_worker_allowed():
                raise BridgeError("live isolation not accepted")
            snapshot = fresh_openai()
            base = clean_head()
        except (OSError, ValueError, TypeError, KeyError, TimeoutError, subprocess.SubprocessError, BridgeError):
            # Persist the same blocked decision used for invalid measurements.
            snapshot, base = {}, ""
        result = dispatch_once(ledger, nonce, snapshot, clock=lambda: int(time.time()),
                               actual_base=base, worker=codex_worker)
        if result == "pending":
            ledger.cancel_pending(nonce)
            result = "cancelled"
        post(result.upper())
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--issue", required=True, type=int)
    parser.add_argument("--digest", required=True)
    args = parser.parse_args()
    try:
        # One fixed private ledger per account on this host. Provision it with
        # mode 0700 before use; do not silently create a replacement ledger.
        state_dir = Path.home() / ".local/state/gokboru-bridge"
        result = run(args.issue, args.digest, state_dir)
    except Exception:
        print("TASK_ABORTED: inspect durable ledger and receipts; no retry")
        return 2
    print("TASK_" + result.upper())
    return 0 if result == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
