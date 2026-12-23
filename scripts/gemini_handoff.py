"""Synthetic Gemini Tasks handoff contract; no network, execution or write access."""
import hashlib
import hmac
import json
import re

MAX_BODY = 4096
MAX_LIFETIME = 86400
OPERATION = "synthetic_sum"
VALUES = [17, 29, 43]


def strict_object(text):
    if not isinstance(text, str) or len(text) > MAX_BODY:
        raise ValueError("invalid message size")
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result
    return json.loads(text, object_pairs_hook=pairs)


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)


def make_task(nonce, issued_at, expires_at):
    if (not isinstance(nonce, str) or not re.fullmatch(r"[0-9a-f]{32}", nonce)
            or type(issued_at) is not int or type(expires_at) is not int
            or not 0 < expires_at - issued_at <= MAX_LIFETIME):
        raise ValueError("invalid task")
    return {"version":1, "operation":OPERATION, "nonce":nonce,
            "issued_at":issued_at, "expires_at":expires_at, "values":VALUES.copy()}


def digest(task):
    return hashlib.sha256(canonical(task).encode()).hexdigest()


def check_response(task, body, approved_digest, *, now, already_used=False):
    """Validate a result, never dispatch an action or trust sender claims."""
    try:
        if already_used is not False or type(now) is not int:
            return False
        if not isinstance(task, dict) or not isinstance(approved_digest, str):
            return False
        expected = make_task(task["nonce"], task["issued_at"], task["expires_at"])
        if canonical(expected) != canonical(task) or not hmac.compare_digest(digest(expected), approved_digest):
            return False
        if not expected["issued_at"] <= now < expected["expires_at"]:
            return False
        result = strict_object(body)
        return (type(result) is dict and set(result) == {"version","nonce","task_digest","result"}
                and type(result["version"]) is int and result["version"] == 1
                and result["nonce"] == expected["nonce"]
                and result["task_digest"] == approved_digest
                and type(result["result"]) is int
                and result["result"] == sum(expected["values"]))
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
        return False
