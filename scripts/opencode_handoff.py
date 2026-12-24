"""Offline normalization into the existing shared synthetic handoff contract."""
from scripts.gemini_handoff import canonical, digest, check_response
from scripts.opencode_result import validate_receipt


def normalize(task, raw, *, exit_code, now):
    if not isinstance(task, dict):
        return None
    if not validate_receipt(raw, nonce=task.get('nonce'), exit_code=exit_code):
        return None
    try:
        task_digest = digest(task)
        body = canonical(dict(version=1, nonce=task['nonce'], task_digest=task_digest, result=89))
        return body if check_response(task, body, task_digest, now=now) else None
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
        return None
