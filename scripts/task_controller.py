"""Offline single-task controller. No network, disk writes, worker or Git access.

Only the trusted caller may supply approvals, clock and locally measured quota.
This is not a persistent scheduler or a security boundary for untrusted Python.
"""
import copy
import hashlib
import hmac
import re
import threading

from scripts.gemini_handoff import canonical, make_task, digest, check_response
from scripts.task_budget import MODEL_GROUPS, budget_decision

MAX_SECONDS = 300


def make_job(nonce, issued_at, expires_at, base, model):
    if (not isinstance(base, str) or not re.fullmatch(r"[0-9a-f]{40}", base)
            or not isinstance(model, str) or model not in MODEL_GROUPS):
        raise ValueError("invalid job target")
    task = make_task(nonce, issued_at, expires_at)
    if expires_at - issued_at > MAX_SECONDS:
        raise ValueError("job too long")
    return {"version": 1, "task": task, "base": base, "model": model,
            "purpose": "implementation", "write_paths": []}


def job_digest(job):
    return hashlib.sha256(canonical(job).encode()).hexdigest()


class PilotController:
    """One in-memory approved synthetic job, at most one reservation."""
    def __init__(self, job, approved_digest):
        try:
            t = job["task"]
            expected = make_job(t["nonce"], t["issued_at"], t["expires_at"],
                                job["base"], job["model"])
            if (canonical(expected) != canonical(job)
                    or not isinstance(approved_digest, str)
                    or not hmac.compare_digest(job_digest(expected), approved_digest)):
                raise ValueError("invalid approval")
        except (KeyError, TypeError, RecursionError, OverflowError) as exc:
            raise ValueError("invalid approval") from exc
        self._job = expected
        self._state = "pending"
        self._started_at = None
        self._lock = threading.Lock()

    @property
    def state(self):
        with self._lock:
            return self._state

    def reserve(self, snapshot, *, now, actual_base):
        """Return a detached job only once; never invokes a provider."""
        with self._lock:
            if self._state != "pending":
                return None
            task = self._job["task"]
            if type(now) is not int or not task["issued_at"] <= now < task["expires_at"]:
                self._state = "blocked"
                return None
            if actual_base != self._job["base"]:
                self._state = "blocked"
                return None
            if budget_decision(snapshot, self._job["model"],
                               self._job["purpose"], now=now) != "budget_eligible_only":
                self._state = "blocked"
                return None
            self._started_at = now
            self._state = "reserved"
            return copy.deepcopy(self._job)

    def accept(self, body, *, now):
        """A malformed/late response is terminal; no automatic retry."""
        with self._lock:
            if self._state != "reserved":
                return False
            task = self._job["task"]
            valid = (type(now) is int and now >= self._started_at
                     and check_response(task, body, digest(task), now=now))
            self._state = "passed" if valid else "failed"
            return valid

    def cancel(self):
        with self._lock:
            if self._state in ("pending", "reserved"):
                self._state = "cancelled"
                return True
            return False
