"""One-shot deterministic runner for the synthetic task contract only.

This module does not launch a model, invoke a CLI, access the network, or
modify project files. It proves the ledger-to-result path with local arithmetic.
"""
from scripts.gemini_handoff import canonical, digest


def run_once(ledger, nonce, snapshot, *, now, actual_base):
    """Reserve and finish one synthetic sum job; return a terminal/status label.

    A missing reservation is never retried here. Busy jobs remain pending;
    quota, expiry, or base failures are terminal in the ledger.
    """
    job = ledger.reserve(nonce, snapshot, now=now, actual_base=actual_base)
    if job is None:
        state = ledger.state(nonce)
        return "already_passed" if state == "passed" else (state or "missing")

    task = job["task"]
    response = canonical({
        "version": 1,
        "nonce": task["nonce"],
        "task_digest": digest(task),
        "result": sum(task["values"]),
    })
    accepted = ledger.accept(nonce, response, now=now)
    return "passed" if accepted else "failed"
