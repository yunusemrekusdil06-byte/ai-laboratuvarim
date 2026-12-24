"""Validate normalized synthetic receipts, not raw OpenCode events."""
import json
import re

MAX_BYTES = 4096


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate key')
        result[key] = value
    return result


def validate_receipt(raw, *, nonce, exit_code):
    if type(exit_code) is not int or exit_code != 0:
        return False
    if not isinstance(nonce, str) or not re.fullmatch(r'[0-9a-f]{32}', nonce):
        return False
    if not isinstance(raw, bytes) or len(raw) > MAX_BYTES:
        return False
    try:
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        return False
    return (isinstance(data, dict) and set(data) == {'version', 'nonce', 'status', 'result'}
            and type(data['version']) is int and data['version'] == 1
            and data['nonce'] == nonce and data['status'] == 'SUCCESS'
            and type(data['result']) is int and data['result'] == 89)
