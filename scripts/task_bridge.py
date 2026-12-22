"""One explicitly approved, read-only Codex transport test in Codespaces."""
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

REPO = "yunusemrekusdil06-byte/ai-laboratuvarim"
PREFIX = "GOKBORU_TASK_BRIDGE_V1"
CODEX_ENV = (
    "PATH", "HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "TERM",
    "CODEX_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME",
    "SSL_CERT_FILE", "SSL_CERT_DIR",
)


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
