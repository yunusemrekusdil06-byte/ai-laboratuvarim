import importlib.util
from pathlib import Path
import pytest

spec = importlib.util.spec_from_file_location("quota_probe", Path(__file__).resolve().parents[2] / "scripts/quota_probe.py")
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
NOW = 1798066800
FUTURE = NOW + 1000000


def bucket(p=65, s=10):
    return {"limitId":"codex", "primary":{"usedPercent":p,"windowDurationMins":300,"resetsAt":FUTURE},
            "secondary":{"usedPercent":s,"windowDurationMins":10080,"resetsAt":FUTURE}}


def test_openai_minimum_and_window_order():
    data = bucket(95, 20)
    data["primary"], data["secondary"] = data["secondary"], data["primary"]
    state = q.status(q.codex_windows({"rateLimits":data}, NOW))
    assert state["minimum_remaining_percent"] == 5
    assert state["reserve_stop"] is True
    assert state["windows"]["weekly"]["remaining_percent"] == 80


def test_select_correct_bucket():
    data = {"rateLimits":bucket(0), "rateLimitsByLimitId":{"codex":bucket(75)}}
    assert q.status(q.codex_windows(data,NOW))["minimum_remaining_percent"] == 25


@pytest.mark.parametrize("value", [True, -1, 101, "30", float("nan"), None])
def test_invalid_usage(value):
    with pytest.raises(ValueError):
        q.codex_windows({"rateLimits":bucket(value)}, NOW)


@pytest.mark.parametrize("field,value", [("resetsAt",NOW),("windowDurationMins",10080),("resetsAt",True)])
def test_invalid_window(field,value):
    data = bucket()
    data["primary"][field] = value
    with pytest.raises((ValueError,KeyError)):
        q.codex_windows({"rateLimits":data},NOW)


def test_malformed_bucket_does_not_fallback():
    with pytest.raises(KeyError):
        q.codex_windows({"rateLimits":bucket(),"rateLimitsByLimitId":{}},NOW)


AGY = """Quota:
Gemini Models          Weekly Limit Remaining     3%        2027-01-01 23:53 UTC
Gemini Models          Five Hour Limit Remaining  100%      2027-01-01 05:28 UTC
Claude and GPT models  Weekly Limit Remaining     0%        2027-01-02 13:41 UTC
Claude and GPT models  Five Hour Limit Remaining  disabled
"""


def test_agy_group_isolation_and_disabled():
    result = q.agy_windows(AGY,NOW)
    assert q.status(result["Gemini Models"])["minimum_remaining_percent"] == 3
    assert q.status(result["Gemini Models"])["reserve_stop"] is True
    assert q.status(result["Claude and GPT models"])["status"] == "unavailable"


@pytest.mark.parametrize("text", [AGY+"Gemini Models Weekly Limit Remaining 10% 2027-01-01 23:53 UTC\n",
                                   AGY.replace("3%", "101%"), AGY.replace("3%", "3 credits"),
                                   AGY.replace("2027-01-01", "2020-01-01"), AGY+"unknown row"])
def test_agy_fail_closed(text):
    assert q.agy_windows(text,NOW)["Gemini Models"] is None


def test_missing_agy_window():
    assert q.agy_windows(AGY.splitlines()[1],NOW)["Gemini Models"] is None


def test_collect_no_model_authorization_and_no_raw_output(monkeypatch):
    async def fake(cwd):
        return {"rateLimits":bucket(), "private":"NEVER_PRINT"}
    monkeypatch.setattr(q,"codex_result",fake)
    monkeypatch.setattr(q.time,"time",lambda:NOW)
    monkeypatch.setattr(q.subprocess,"run",lambda *a,**k: q.subprocess.CompletedProcess(a,0,AGY))
    result = q.collect()
    assert result["openai"]["minimum_remaining_percent"] == 35
    assert result["extra_credit_disabled_verified"] is False
    assert result["model_execution_authorized"] is False
    assert "NEVER_PRINT" not in q.json.dumps(result)
    assert result["observed_at"] == NOW


def test_rpc_only_reads_quota(tmp_path, monkeypatch):
    fake = tmp_path / "codex"
    fake.write_text("#!/usr/bin/env python3\n" + '''
import json, sys
assert sys.argv[1:] == ["app-server"]
first = json.loads(input())
assert first["method"] == "initialize"
print(json.dumps({"id":0,"result":{}}),flush=True)
assert json.loads(input())["method"] == "initialized"
assert json.loads(input()) == {"id":1,"method":"account/rateLimits/read"}
print(json.dumps({"method":"notification","params":{"secret":"hidden"}}),flush=True)
print(json.dumps({"id":1,"result":{"sentinel":42}}),flush=True)
''')
    fake.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path)+":"+q.os.environ["PATH"])
    assert q.asyncio.run(q.codex_result(tmp_path)) == {"sentinel":42}


def test_missing_clients_produce_unknown(monkeypatch):
    async def missing(cwd):
        raise FileNotFoundError("private path")
    def no_agy(*args, **kwargs):
        raise FileNotFoundError("private path")
    monkeypatch.setattr(q,"codex_result",missing)
    monkeypatch.setattr(q.subprocess,"run",no_agy)
    snapshot = q.collect()
    assert snapshot["openai"]["status"] == "unavailable"
    assert all(x["status"] == "unavailable" for x in snapshot["agy"].values())
    assert "private path" not in q.json.dumps(snapshot)


@pytest.mark.parametrize("failure,code", [
    (FileNotFoundError("secret"), "cli_not_found"),
    (q.subprocess.TimeoutExpired("secret", 90), "timeout"),
    (q.subprocess.CalledProcessError(1, "secret"), "cli_nonzero_exit"),
    (PermissionError("secret"), "cli_execution_error"),
])
def test_agy_safe_diagnostics(monkeypatch, failure, code):
    async def fake(cwd):
        return {"rateLimits":bucket()}
    def fail(*a, **kw):
        assert kw["timeout"] == 90
        raise failure
    monkeypatch.setattr(q,"codex_result",fake)
    monkeypatch.setattr(q.time,"time",lambda:NOW)
    monkeypatch.setattr(q.subprocess,"run",fail)
    result = q.collect()
    assert result["agy_diagnostic"] == code
    assert result["model_execution_authorized"] is False
    assert "secret" not in q.json.dumps(result)


def test_agy_unknown_output_not_forwarded(monkeypatch):
    async def fake(cwd):
        return {"rateLimits":bucket()}
    monkeypatch.setattr(q,"codex_result",fake)
    monkeypatch.setattr(q.time,"time",lambda:NOW)
    monkeypatch.setattr(q.subprocess,"run",lambda *a,**k: q.subprocess.CompletedProcess(a,0,"SECRET_RAW"))
    result = q.collect()
    assert result["agy_diagnostic"] == "unrecognized_or_invalid_quota_output"
    assert "SECRET_RAW" not in q.json.dumps(result)


def test_agy_indented_table():
    assert q.agy_windows("\n".join("  "+row for row in AGY.splitlines()),NOW) == q.agy_windows(AGY,NOW)


def test_one_expired_group_does_not_hide_other_group():
    text = AGY.replace("2027-01-02", "2020-01-02")
    limits, details = q.agy_details(text, NOW)
    assert q.status(limits["Gemini Models"])["minimum_remaining_percent"] == 3
    assert limits["Claude and GPT models"] is None
    assert details["rows"]["Claude and GPT models"]["weekly"] == "invalid_or_expired"


def test_safe_shape_diagnostics():
    limits, details = q.agy_details(AGY.replace("3%", "secret-value"), NOW)
    assert limits["Gemini Models"] is None
    assert details["rows"]["Gemini Models"]["weekly"] == "unknown_value_format"
    assert "secret-value" not in q.json.dumps(details)


def test_duplicate_invalidates_even_with_valid_second_row():
    limits, details = q.agy_details(AGY + AGY.splitlines()[1] + "\n", NOW)
    assert limits["Gemini Models"] is None
    assert details["rows"]["Gemini Models"]["weekly"] == "duplicate"


def test_color_and_iso_seconds():
    text = AGY.replace("3%", "\x1b[32m3.5%\x1b[0m").replace("23:53 UTC", "23:53:00Z")
    assert q.status(q.agy_windows(text, NOW)["Gemini Models"])["minimum_remaining_percent"] == 3.5
