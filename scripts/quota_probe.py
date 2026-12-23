"""Read-only provider quota snapshot. No model turns, raw logs or credentials."""
import asyncio
import json
import os
import re
import signal
import subprocess
import tempfile
import time
from datetime import datetime, timezone

ENV_KEYS = ("PATH", "HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "CODEX_HOME",
            "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME",
            "SSL_CERT_FILE", "SSL_CERT_DIR")
GROUPS = ("Gemini Models", "Claude and GPT models")
WINDOWS = {"Five Hour Limit Remaining": "five_hour", "Weekly Limit Remaining": "weekly"}
DURATIONS = {300: "five_hour", 10080: "weekly"}
TIMEOUT = 45
AGY_TIMEOUT = 90


def environment():
    return {k: os.environ[k] for k in ENV_KEYS if k in os.environ}


def window(remaining, reset, now):
    if (type(remaining) not in (float, int) or not 0 <= remaining <= 100
            or type(reset) is not int or reset <= now):
        raise ValueError("invalid quota")
    return {"remaining_percent": remaining, "resets_at": reset}


def codex_windows(result, now):
    if not isinstance(result, dict):
        raise ValueError("invalid response")
    buckets = result.get("rateLimitsByLimitId")
    if buckets is not None:
        bucket = buckets["codex"]
    else:
        bucket = result["rateLimits"]
    if bucket.get("limitId") != "codex":
        raise ValueError("unexpected quota bucket")
    limits = {}
    for key in ("primary", "secondary"):
        entry = bucket.get(key)
        if not isinstance(entry, dict):
            raise ValueError("missing quota window")
        name = DURATIONS[entry["windowDurationMins"]]
        if name in limits:
            raise ValueError("duplicate quota window")
        used = entry["usedPercent"]
        if type(used) not in (int, float) or not 0 <= used <= 100:
            raise ValueError("invalid usage")
        limits[name] = window(100 - used, entry["resetsAt"], now)
    return limits


def agy_details(text, now):
    """Only trusted row identities and quota fields leave this parser."""
    if not isinstance(text, str) or len(text) > 65536:
        raise ValueError("invalid response")
    results = {group: {} for group in GROUPS}
    reasons = {group: {} for group in GROUPS}
    unknown_rows = 0
    unknown_shapes = []
    value_shapes = {group: {} for group in GROUPS}
    def shape(line):
        return {"group": next((g for g in GROUPS if g in line), None),
                "window": next((n for label, n in WINDOWS.items() if label in line), None),
                "has_percent": bool(re.search(r"\d+%", line)),
                "has_iso_date": bool(re.search(r"\d{4}-\d{2}-\d{2}", line)),
                "has_disabled": "disabled" in line.lower()}
    for raw in text.splitlines():
        # Terminal color escapes have no semantic meaning.
        line = re.sub(r"\x1b\[[0-9;]*m", "", raw).strip()
        if line in ("", "Quota:"):
            continue
        match = re.fullmatch(
            r"(Gemini Models|Claude and GPT models)\s+"
            r"(Weekly Limit Remaining|Five Hour Limit Remaining)\s+(.+)", line)
        if not match:
            unknown_rows += 1
            if len(unknown_shapes) < 12:
                unknown_shapes.append(shape(line))
            continue
        group, label, value = match.groups()
        name = WINDOWS[label]
        if name in reasons[group]:
            reasons[group][name] = "duplicate"
            results[group].pop(name, None)
            continue
        if value.strip().lower() == "disabled":
            reasons[group][name] = "disabled"
            continue
        fields = re.fullmatch(
            r"(\d{1,3}(?:\.\d+)?)%\s+"
            r"(\d{4}-\d\d-\d\d[ T]\d\d:\d\d(?::\d\d)?)"
            r"(?: UTC|Z|\+00:00)", value.strip())
        if fields is None:
            reasons[group][name] = "unknown_value_format"
            value_shapes[group][name] = shape(value)
            continue
        remaining, reset = fields.groups()
        try:
            epoch = int(datetime.fromisoformat(reset).replace(
                tzinfo=timezone.utc).timestamp())
            results[group][name] = window(float(remaining), epoch, now)
        except (ValueError, OverflowError):
            reasons[group][name] = "invalid_or_expired"
        else:
            reasons[group][name] = "measured"
    for group in GROUPS:
        for name in WINDOWS.values():
            reasons[group].setdefault(name, "missing")
    # Unrecognized nonempty rows could be additional applicable limits.
    # Never treat an unrecognized table as a complete measurement.
    complete = {g: v if not unknown_rows and set(v) == set(WINDOWS.values())
                and all(reason == "measured" for reason in reasons[g].values())
                else None for g, v in results.items()}
    return complete, {"rows": reasons, "unrecognized_row_count": unknown_rows,
                      "unrecognized_shapes": unknown_shapes, "value_shapes": value_shapes}


def agy_windows(text, now):
    return agy_details(text, now)[0]


def status(limits):
    if not limits:
        return {"status": "unavailable", "windows": None}
    lowest = min(v["remaining_percent"] for v in limits.values())
    return {"status": "measured", "windows": limits, "minimum_remaining_percent": lowest,
            "reserve_stop": lowest <= 5}


async def codex_result(cwd):
    proc = await asyncio.create_subprocess_exec(
        "codex", "app-server", cwd=cwd, env=environment(),
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL, start_new_session=True, limit=65536)

    async def send(msg):
        proc.stdin.write((json.dumps(msg) + "\n").encode())
        await proc.stdin.drain()

    async def response(expected):
        for _ in range(128):
            raw = await proc.stdout.readline()
            if not raw:
                raise ValueError("no response")
            msg = json.loads(raw)
            if not isinstance(msg, dict):
                raise ValueError("bad rpc message")
            if msg.get("id") == expected and type(msg.get("id")) is int:
                if "error" in msg or "result" not in msg:
                    raise ValueError("rpc failed")
                return msg["result"]
            if "id" in msg:
                raise ValueError("unexpected rpc request")
        raise ValueError("too many messages")

    async def exchange():
        await send({"id": 0, "method": "initialize", "params": {
            "clientInfo": {"name": "gokboru_quota_probe", "version": "1.0.0"}}})
        await response(0)
        await send({"method": "initialized", "params": {}})
        await send({"id": 1, "method": "account/rateLimits/read"})
        return await response(1)

    try:
        return await asyncio.wait_for(exchange(), TIMEOUT)
    finally:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        await proc.wait()


def collect():
    snapshot = {"version": 3, "openai": status(None),
                "agy_diagnostic": "not_measured",
                "agy": {g: status(None) for g in GROUPS},
                "extra_credit_disabled_verified": False,
                "model_execution_authorized": False}
    with tempfile.TemporaryDirectory(prefix="gokboru-quota-") as cwd:
        try:
            result = asyncio.run(codex_result(cwd))
            snapshot["openai"] = status(codex_windows(result, int(time.time())))
        except (OSError, ValueError, TypeError, KeyError, AttributeError, TimeoutError):
            pass
        try:
            result = subprocess.run(["agy", "usage", "--output-format", "text"],
                                    cwd=cwd, env=environment(), stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    timeout=AGY_TIMEOUT, check=True, text=True)
            limits, details = agy_details(result.stdout, int(time.time()))
            snapshot["agy_details"] = details
            snapshot["agy"] = {g: status(limits[g]) for g in GROUPS}
            snapshot["agy_diagnostic"] = (
                "complete" if all(limits.values()) else
                "unrecognized_or_invalid_quota_output" if details["unrecognized_row_count"]
                else "missing_or_disabled_window")
        except FileNotFoundError:
            snapshot["agy_diagnostic"] = "cli_not_found"
        except subprocess.TimeoutExpired:
            snapshot["agy_diagnostic"] = "timeout"
        except subprocess.CalledProcessError:
            snapshot["agy_diagnostic"] = "cli_nonzero_exit"
        except (ValueError, TypeError):
            snapshot["agy_diagnostic"] = "unrecognized_or_invalid_quota_output"
        except (OSError, subprocess.SubprocessError):
            snapshot["agy_diagnostic"] = "cli_execution_error"
    snapshot["observed_at"] = int(time.time())
    return snapshot


if __name__ == "__main__":
    print(json.dumps(collect(), sort_keys=True, allow_nan=False))
