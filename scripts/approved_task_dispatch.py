"""Offline reference for a ledger-gated, one-shot synthetic task handoff.

This module defines the boundary between approval/quota checks and a future
provider adapter. It does not spawn a process, call a model, access the network,
or write project files. A production adapter still needs its own isolation and
timeout implementation before it can be enabled.
"""
from __future__ import annotations

from collections.abc import Callable

from scripts.gemini_handoff import canonical
from scripts.synthetic_task_runner import run_once


Worker = Callable[[str, str], str]


def dispatch_once(ledger, nonce: str, snapshot: dict, *, clock: Callable[[], int],
                 actual_base: str, worker: Worker) -> str:
    """Run one approved synthetic task through an injected worker boundary.

    The durable ledger reserves before the worker is called and validates the
    only accepted response afterward. The worker receives only a model ID and
    the synthetic JSON task; it never receives a repository path or GitHub
    credentials. Any worker error is terminal and is not retried.
    """
    started_at = clock()
    job = ledger.reserve(nonce, snapshot, now=started_at, actual_base=actual_base)
    if job is None:
        state = ledger.state(nonce)
        return "already_passed" if state == "passed" else (state or "missing")

    task_payload = canonical(job["task"])
    try:
        response = worker(job["model"], task_payload)
    except Exception:
        # The worker returned control, so its invocation is over. Persist a
        # terminal failure without exposing provider text or retrying it.
        ledger.accept(nonce, None, now=clock())
        return "failed"

    accepted = ledger.accept(nonce, response, now=clock())
    return "passed" if accepted else "failed"


__all__ = ["dispatch_once", "run_once"]
