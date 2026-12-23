import importlib.util
from pathlib import Path
import pytest

spec = importlib.util.spec_from_file_location("task_budget", Path(__file__).resolve().parents[2] / "scripts/task_budget.py")
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)
NOW = 1800000000


def snapshot(p=29, agy=3):
    def state(n):
        return {"status":"measured","windows":{
            "weekly":{"remaining_percent":n,"resets_at":NOW+10000},
            "five_hour":{"remaining_percent":100,"resets_at":NOW+1000}}}
    return {"version":3,"observed_at":NOW,"openai":state(p),
            "agy":{"Gemini Models":state(agy),"Claude and GPT models":{"status":"unavailable"}},
            "extra_credit_disabled_verified":False, "agy_diagnostic":"missing_or_disabled_window",
            "agy_details":{"unrecognized_row_count":0}}


def decide(s, model="gpt-6.2-sol", purpose="implementation", now=NOW):
    return b.budget_decision(s,model,purpose,now=now)


@pytest.mark.parametrize("p,purpose,expected", [
    (29,"implementation","budget_eligible_only"),
    (25,"implementation","architecture_reserve"),
    (25,"architecture","budget_eligible_only"),
    (15,"architecture","critical_only"),
    (15,"critical_review","budget_eligible_only"),
    (5,"critical_review","reserve_stop"),
    (0,"implementation","reserve_stop"),
])
def test_openai_thresholds(p,purpose,expected):
    assert decide(snapshot(p),purpose=purpose)==expected


def test_independent_groups():
    s=snapshot()
    assert decide(s,"gemini-helium-low")=="reserve_stop"
    assert decide(s,"claude-sonnet-5-5-low")=="quota_unavailable"
    assert decide(s)=="budget_eligible_only"


def test_extra_credit_gate():
    s=snapshot(29,100)
    assert decide(s,"gemini-helium-low")=="overage_unverified"
    s["extra_credit_disabled_verified"]=True
    assert decide(s,"gemini-helium-low")=="budget_eligible_only"
    s["agy_details"]["unrecognized_row_count"]=1
    assert decide(s,"gemini-helium-low")=="quota_unavailable"


@pytest.mark.parametrize("age", [-1,121])
def test_freshness(age):
    assert decide(snapshot(),now=NOW+age)=="stale_or_invalid_snapshot"


@pytest.mark.parametrize("remaining", [True, "100", float("nan"), -1, 101])
def test_invalid_values(remaining):
    s=snapshot()
    s["openai"]["windows"]["weekly"]["remaining_percent"]=remaining
    assert decide(s)=="quota_unavailable"


def test_expired_window_and_unknown_model():
    s=snapshot()
    s["openai"]["windows"]["five_hour"]["resets_at"]=NOW
    assert decide(s)=="quota_unavailable"
    assert decide(snapshot(),"unknown")=="invalid_input"


def test_does_not_trust_summary_or_override():
    s=snapshot(3)
    s["openai"]["minimum_remaining_percent"]=100
    s["model_execution_authorized"]=True
    assert decide(s)=="reserve_stop"
