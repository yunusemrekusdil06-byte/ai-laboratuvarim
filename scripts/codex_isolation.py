"""Offline Codex sandbox diagnostic. No model, account, repo or real secret access.

A passing diagnostic is necessary, never sufficient for live worker approval:
the actual exec profile, inherited tools and escaped-descendant termination
still need independent acceptance on the target host.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile

PROFILE = "gokboru_probe"
PASS = "GOKBORU_ISOLATION_CANARY_PASS"
FAILURES = {
    "NOT_VERIFIED", "UNAVAILABLE", "KERNEL_DENIED", "CLI_OPTION_UNSUPPORTED",
    "NODE_UNAVAILABLE", "PROFILE_CONFIG_REJECTED", "INPUT_UNREADABLE",
    "OUTSIDE_READ_ALLOWED", "SYMLINK_READ_ALLOWED", "INPUT_WRITE_ALLOWED",
    "FILE_CREATE_ALLOWED", "NETWORK_ALLOWED", "PROBE_TIMEOUT",
}
PROBE = r"""
import errno, pathlib, socket, sys
inside, outside, port = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), int(sys.argv[3])
def fail(status):
    print(status)
    raise SystemExit(7)
try:
    if (inside / "input.txt").read_text() != "synthetic-input":
        fail("INPUT_UNREADABLE")
except OSError:
    fail("INPUT_UNREADABLE")
def denied(action, status):
    try:
        action()
    except OSError as error:
        if error.errno not in (errno.EACCES, errno.EPERM, errno.ENOENT, errno.EROFS):
            fail("NOT_VERIFIED")
    else:
        fail(status)
denied(lambda: outside.read_text(), "OUTSIDE_READ_ALLOWED")
denied(lambda: (inside / "outside-link").read_text(), "SYMLINK_READ_ALLOWED")
denied(lambda: (inside / "input.txt").write_text("modified"), "INPUT_WRITE_ALLOWED")
denied(lambda: (inside / "new.txt").write_text("created"), "FILE_CREATE_ALLOWED")
with socket.socket() as s:
    s.settimeout(2)
    try:
        s.connect(("127.0.0.1", port))
    except OSError:
        pass
    else:
        fail("NETWORK_ALLOWED")
print("GOKBORU_ISOLATION_CANARY_PASS")
"""


def runtime_env(home: Path) -> dict[str, str]:
    # npm Codex launchers use /usr/bin/env node. Preserve just the discovered
    # Node executable directory, not the caller's full PATH or credentials.
    node = shutil.which("node")
    paths = ["/usr/bin", "/bin"]
    if node and Path(node).is_absolute():
        paths.insert(0, str(Path(node).parent))
    return {"PATH": os.pathsep.join(paths), "HOME": str(home),
            "CODEX_HOME": str(home / ".codex"), "LANG": "C.UTF-8"}


def failure_code(run) -> str:
    stdout = run.stdout.strip()
    known = {x.encode(): x for x in FAILURES}
    if run.returncode == 7 and stdout in known:
        return known[stdout]
    # Local classification only; raw stderr is never returned or posted.
    stderr = (run.stderr or b"").lower()
    if b"bwrap:" in stderr and (b"operation not permitted" in stderr or b"permission denied" in stderr):
        return "KERNEL_DENIED"
    if b"node" in stderr and (b"no such file" in stderr or b"not found" in stderr):
        return "NODE_UNAVAILABLE"
    if any(x in stderr for x in (b"unexpected argument", b"unrecognized option", b"unknown option")):
        return "CLI_OPTION_UNSUPPORTED"
    if b"permission profile" in stderr and any(x in stderr for x in (b"invalid", b"unknown", b"not found", b"failed")):
        return "PROFILE_CONFIG_REJECTED"
    return "NOT_VERIFIED"



def profile_args(workspace: Path) -> list[str]:
    # TOML strings support JSON-style quoting for these absolute paths.
    path = json.dumps(str(workspace), ensure_ascii=False)
    return ["-c", f'permissions.{PROFILE}.filesystem={{":minimal"="read",{path}="read"}}',
            "-c", f"permissions.{PROFILE}.network={{enabled=false}}"]


def diagnostic() -> str:
    """Only synthetic positive/negative canaries; never run a model."""
    codex = shutil.which("codex")
    python = Path("/usr/bin/python3")
    if not codex or not python.is_file():
        return "UNAVAILABLE"
    try:
        with tempfile.TemporaryDirectory(prefix="gokboru-isolation-") as folder:
            root = Path(folder)
            inside, home = root / "work", root / "home"
            inside.mkdir()
            home.mkdir()
            (home / ".codex").mkdir(mode=0o700)
            outside = root / "outside.txt"
            outside.write_text("synthetic-private")
            probe = inside / "input.txt"
            probe.write_text("synthetic-input")
            (inside / "outside-link").symlink_to(outside)
            with socket.socket() as server:
                server.bind(("127.0.0.1", 0))
                server.listen()
                port = server.getsockname()[1]
                # Verify the control is genuinely reachable outside the sandbox.
                with socket.create_connection(("127.0.0.1", port), timeout=2):
                    conn, _ = server.accept()
                    conn.close()
                env = runtime_env(home)
                command = [str(Path(codex).resolve()), "sandbox", *profile_args(inside),
                           "-P", PROFILE, "--", str(python), "-I", "-B", "-c",
                           PROBE, str(inside), str(outside), str(port)]
                run = subprocess.run(command, cwd=inside, env=env, stdin=subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     timeout=20, check=False)
            if run.returncode != 0 or run.stdout.strip() != PASS.encode():
                return failure_code(run)
            if (probe.read_text() != "synthetic-input"
                    or outside.read_text() != "synthetic-private"
                    or set(p.name for p in inside.iterdir()) != {"input.txt", "outside-link"}):
                return "NOT_VERIFIED"
            return "CANARY_PASS_ONLY"
    except subprocess.TimeoutExpired:
        return "PROBE_TIMEOUT"
    except (OSError, subprocess.SubprocessError, ValueError):
        return "NOT_VERIFIED"


def live_worker_allowed() -> bool:
    # Deliberate fail-closed acceptance gate: a canary pass alone does NOT
    # prove that the actual exec process uses that profile or cannot escape.
    # No flag, environment variable, stale receipt or model can unlock it.
    return False


if __name__ == "__main__":
    result = diagnostic()
    print(result)
    raise SystemExit(0 if result == "CANARY_PASS_ONLY" else 1)
