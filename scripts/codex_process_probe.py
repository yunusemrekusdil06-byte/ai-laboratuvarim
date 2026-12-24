"""Offline Linux PID-namespace acceptance probe; never invokes a model.

Only synthetic child code runs inside bubblewrap. The child calls setsid,
acquires an advisory lock, and holds it until killed. A parent marks readiness
only after the child holds the lock. Check the same lock from the host before
and after termination; a process-group kill alone cannot kill this child.
"""
from __future__ import annotations

import fcntl
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time

CHILD = r"""
import fcntl, os, pathlib, sys, time
root = pathlib.Path("/probe")
pid = os.fork()
if pid == 0:
    os.setsid()
    with (root / "held").open("r+") as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        (root / "ready.tmp").write_text("escaped-session")
        (root / "ready.tmp").rename(root / "ready")
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            time.sleep(.1)
else:
    while not (root / "ready").exists():
        time.sleep(.01)
    if sys.argv[1] == "exit":
        while not (root / "release").exists():
            time.sleep(.01)
        os._exit(0)
    while True:
        time.sleep(1)
"""


def lock_available(path: Path) -> bool:
    with path.open("r+") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        fcntl.flock(stream, fcntl.LOCK_UN)
        return True


def await_condition(check, seconds=3):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(.02)
    return check()


def command(bwrap: str, root: Path, mode: str):
    if mode not in {"exit", "timeout"}:
        raise ValueError("invalid probe mode")
    return [bwrap, "--unshare-user", "--unshare-pid", "--die-with-parent",
            "--ro-bind", "/usr", "/usr", "--ro-bind", "/lib", "/lib",
            "--ro-bind", "/lib64", "/lib64", "--proc", "/proc",
            "--dev", "/dev", "--bind", str(root), "/probe",
            "--chdir", "/probe", "--clearenv", "--setenv", "PATH", "/usr/bin",
            "--", "/usr/bin/python3", "-I", "-B", "-c", CHILD, mode]


def _kill_group(proc):
    if proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    proc.wait(timeout=5)


def probe(mode: str) -> str:
    """Test one exit mode. No positive assertion from mere process exit."""
    if mode not in {"exit", "timeout"}:
        raise ValueError("invalid probe mode")
    binary = shutil.which("bwrap")
    if not binary or not Path("/usr/bin/python3").is_file():
        return "UNAVAILABLE"
    try:
        with tempfile.TemporaryDirectory(prefix="gokboru-pid-probe-") as folder:
            root = Path(folder)
            held, ready = root / "held", root / "ready"
            held.touch(mode=0o600)
            cmd = command(str(Path(binary).resolve()), root, mode)
            proc = subprocess.Popen(cmd, cwd=root, env={"PATH": "/usr/bin:/bin"},
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, start_new_session=True)
            try:
                if not await_condition(lambda: ready.is_file() or proc.poll() is not None):
                    return "NOT_VERIFIED"
                if (proc.poll() is not None or not ready.is_file()
                        or ready.read_text() != "escaped-session" or lock_available(held)):
                    return "NOT_VERIFIED"
                if mode == "exit":
                    (root / "release").touch()
                    if proc.wait(timeout=5) != 0:
                        return "NOT_VERIFIED"
                else:
                    try:
                        proc.wait(timeout=.2)
                        return "NOT_VERIFIED"
                    except subprocess.TimeoutExpired:
                        _kill_group(proc)
                return "PID_CANARY_PASS_ONLY" if await_condition(lambda: lock_available(held)) else "NOT_VERIFIED"
            finally:
                _kill_group(proc)
    except (OSError, subprocess.SubprocessError):
        return "NOT_VERIFIED"


if __name__ == "__main__":
    results = {mode: probe(mode) for mode in ("exit", "timeout")}
    for mode, result in results.items():
        print(f"{mode}: {result}")
    raise SystemExit(0 if all(x == "PID_CANARY_PASS_ONLY" for x in results.values()) else 1)
