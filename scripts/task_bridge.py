"""Approved Codex transport test and offline-only AGY adapter contract."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import hmac
import json
import os
import re
import secrets
import signal
import subprocess
import tempfile
from pathlib import Path
from datetime import datetime
from typing import Callable

REPO = "yunusemrekusdil06-byte/ai-laboratuvarim"
PREFIX = "GOKBORU_TASK_BRIDGE_V1"
CODEX_ENV = (
    "PATH", "HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "TERM",
    "CODEX_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME",
    "SSL_CERT_FILE", "SSL_CERT_DIR",
)


# Initial smoke tests are deliberately restricted to low-effort, single models.
AGY_MODELS = {
    "gemini-helium-low": "Gemini Models",
    "claude-sonnet-5-5-low": "Claude and GPT models",
}
AGY_RESERVE_PERCENT = 5
AGY_ENV = tuple(key for key in CODEX_ENV if key != "CODEX_HOME")
AGY_LIMITS = {"Weekly Limit Remaining", "Five Hour Limit Remaining"}


class BridgeError(Exception):
    pass


def gh_api(endpoint: str, *args: str):
    env = {key: value for key, value in os.environ.items()
           if key in (*CODEX_ENV, "GITHUB_TOKEN", "GH_CONFIG_DIR")}
    try:
        result = subprocess.run(
            ["gh", "api", "--hostname", "github.com", endpoint, *args],
            env=env, capture_output=True, text=True, timeout=40, check=False,
        )
        if result.returncode:
            raise BridgeError(f"GitHub API exit={result.returncode}")
        return json.loads(result.stdout)
    except (OSError, subprocess.TimeoutExpired, ValueError):
        raise BridgeError("GitHub API response unavailable") from None


def validate_issue(issue: dict, number: int, digest: str) -> None:
    if issue.get("number") != number or issue.get("state") != "open":
        raise BridgeError("Wrong or closed issue")
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise BridgeError("Invalid approved digest")
    body = issue.get("body")
    if not isinstance(body, str) or not hmac.compare_digest(
        hashlib.sha256(body.encode("utf-8")).hexdigest(), digest
    ):
        raise BridgeError("Issue changed since approval")
    try:
        task = json.loads(body)
    except ValueError:
        raise BridgeError("Invalid task JSON") from None
    if (not isinstance(task, dict) or set(task) != {"version", "action", "nonce"}
            or type(task["version"]) is not int or task["version"] != 1
            or task["action"] != "codex-smoke"
            or not isinstance(task["nonce"], str)
            or not re.fullmatch(r"[0-9a-f]{32}", task["nonce"])):
        raise BridgeError("Task is outside approved action schema")


def codex_exit(command: list[str], workspace: Path, env: dict[str, str]) -> int:
    with subprocess.Popen(
        command, cwd=workspace, env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
    ) as process:
        try:
            return process.wait(timeout=180)
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as error:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
            if isinstance(error, KeyboardInterrupt):
                raise
            return 124


def codex_smoke() -> bool:
    # The workspace contains only random synthetic data. Never forward model logs.
    with tempfile.TemporaryDirectory(prefix="gokboru-bridge-") as path:
        workspace = Path(path)
        marker = secrets.token_hex(16)
        (workspace / "probe.txt").write_text(marker, encoding="utf-8")
        answer = workspace / "answer.txt"
        env = {key: os.environ[key] for key in CODEX_ENV if key in os.environ}
        try:
            exit_code = codex_exit(
                ["codex", "-a", "never", "exec", "--ignore-user-config",
                 "--sandbox", "read-only", "--ephemeral", "--skip-git-repo-check",
                 "--model", "gpt-6.2-sol", "-c", 'model_reasoning_effort="medium"',
                 "--output-last-message", str(answer),
                 "Read only the local file probe.txt. Return its exact contents as plain text."],
                workspace, env,
            )
            return (
                exit_code == 0 and answer.is_file()
                and answer.stat().st_size <= 128
                and answer.read_text(encoding="utf-8").strip() == marker
            )
        except (OSError, subprocess.TimeoutExpired, UnicodeError):
            return False


def agy_quota_allows(model: str, usage: str, *, now: datetime) -> bool:
    """Fail closed on absent, expired, ambiguous or non-percentage limits."""
    group = AGY_MODELS.get(model)
    if (group is None or not isinstance(now, datetime)
            or now.tzinfo is None or now.utcoffset() is None):
        return False
    if not isinstance(usage, str) or len(usage) > 65536:
        return False
    seen = {}
    for line in usage.splitlines():
        fields = line.split("\t")
        if not fields or fields[0] != group:
            continue
        if len(fields) != 4:
            return False
        _, name, remaining, reset = fields
        if name not in AGY_LIMITS or name in seen:
            return False
        if not re.fullmatch(r"(?:100|[0-9]{1,2})%", remaining):
            return False
        try:
            reset_at = datetime.fromisoformat(reset)
            if reset_at.tzinfo is None or reset_at <= now:
                return False
        except ValueError:
            return False
        seen[name] = int(remaining[:-1])
    return set(seen) == AGY_LIMITS and min(seen.values()) > AGY_RESERVE_PERCENT


def agy_smoke_offline(
    model: str,
    *,
    usage: str,
    catalog: str,
    now: datetime,
    runner: Callable[[list[str], Path, dict[str, str]], subprocess.CompletedProcess],
) -> bool:
    """Exercise the adapter with an injected fake runner only.

    No production subprocess runner or issue action is provided in this phase.
    Supplied quota and catalog snapshots are test inputs, not authorization for
    live execution. A future live adapter must fetch fresh snapshots under lock
    and independently verify isolation and credit settings.
    """
    if (not agy_quota_allows(model, usage, now=now)
            or not isinstance(catalog, str) or len(catalog) > 65536):
        return False
    matches = [line for line in catalog.splitlines()
               if line.split("\t", 1)[0] == model]
    if len(matches) != 1 or len(matches[0].split("\t")) != 2:
        return False
    with tempfile.TemporaryDirectory(prefix="gokboru-agy-offline-") as path:
        workspace = Path(path)
        marker = secrets.token_hex(16)
        probe = workspace / "probe.txt"
        probe.write_text(marker, encoding="utf-8")
        env = {key: os.environ[key] for key in AGY_ENV if key in os.environ}
        command = [
            "agy", "-p", "Read only the local file probe.txt. Return its exact contents as plain text.",
            "--model", model, "--mode", "plan", "--sandbox",
            "--output-format", "json", "--print-timeout", "120s",
        ]
        try:
            result = runner(command, workspace, env)
            # A zero exit code alone is not evidence of a successful task.
            if result.returncode != 0 or result.stderr or not isinstance(result.stdout, str):
                return False
            if len(result.stdout) > 65536:
                return False
            payload = json.loads(result.stdout)
            return (
                isinstance(payload, dict)
                and payload.get("status") == "SUCCESS"
                and payload.get("response", "").strip() == marker
                and list(workspace.iterdir()) == [probe]
                and not probe.is_symlink()
                and probe.is_file()
                and probe.stat().st_size == 32
                and probe.read_text(encoding="utf-8") == marker
            )
        except (OSError, subprocess.TimeoutExpired, ValueError, TypeError, AttributeError):
            return False


def run_task(number: int, digest: str) -> bool:
    if number <= 0 or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise BridgeError("Invalid task identifier")
    endpoint = f"repos/{REPO}/issues/{number}"
    receipt = f"{PREFIX} {digest}"
    # Serialize runs in this Codespace. Remote receipt also prevents ordinary replays.
    lock_path = Path(tempfile.gettempdir()) / f"gokboru-bridge-{os.getuid()}.lock"
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "r+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise BridgeError("Another bridge task is running") from None
        validate_issue(gh_api(endpoint), number, digest)
        pages = gh_api(endpoint + "/comments", "--paginate", "--slurp")
        for page in pages:
            for comment in page:
                if str(comment.get("body", "")).startswith(receipt + " "):
                    raise BridgeError("Task already attempted; no automatic retry")
        def post(status: str):
            body = f"{receipt} {status}"
            result = gh_api(endpoint + "/comments", "--method", "POST", "-f", f"body={body}")
            if result.get("body") != body or not result.get("id"):
                raise BridgeError("Receipt not confirmed")
        post("STARTED")
        print("TASK_STARTED", flush=True)
        passed = codex_smoke()
        post("PASS" if passed else "FAIL")
        return passed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--issue", type=int, required=True)
    parser.add_argument("--digest", required=True)
    args = parser.parse_args()
    try:
        passed = run_task(args.issue, args.digest)
    except (BridgeError, OSError, TypeError, KeyError, AttributeError):
        print("TASK_ABORTED: check the issue receipt; no automatic retry")
        return 2
    print("TASK_PASS" if passed else "TASK_FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
