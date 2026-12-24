"""Offline, fail-closed budget policy. A positive result is NOT task authorization."""
import math
from scripts.opencode_contract import MODELS as OPENCODE_MODELS

MODEL_GROUPS = {
    "gpt-6.2-sol": "openai",
    "gemini-helium-low": "Gemini Models",
    "claude-sonnet-5-5-low": "Claude and GPT models",
}
MODEL_GROUPS.update(dict.fromkeys(OPENCODE_MODELS, "opencode"))
MAX_AGE_SECONDS = 120
PURPOSES = {"implementation", "architecture", "critical_review"}


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def budget_decision(snapshot, model, purpose, *, now):
    """Only use fresh local probe results; do not trust issue comments as permission."""
    if (not isinstance(snapshot, dict) or type(snapshot.get("version")) is not int
            or snapshot["version"] != 3 or not isinstance(model, str)
            or model not in MODEL_GROUPS or not isinstance(purpose, str)
            or purpose not in PURPOSES):
        return "invalid_input"
    observed = snapshot.get("observed_at")
    if (type(now) is not int or type(observed) is not int
            or not 0 <= now - observed <= MAX_AGE_SECONDS):
        return "stale_or_invalid_snapshot"
    group = MODEL_GROUPS[model]
    if group == "opencode":
        # No trusted live quota collector or isolated launcher exists yet.
        return "opencode_live_unverified"
    agy = snapshot.get("agy")
    state = snapshot.get("openai") if group == "openai" else (
        agy.get(group) if isinstance(agy, dict) else None)
    if not isinstance(state, dict) or state.get("status") != "measured":
        return "quota_unavailable"
    windows = state.get("windows")
    if not isinstance(windows, dict) or set(windows) != {"weekly", "five_hour"}:
        return "quota_unavailable"
    amounts = []
    for entry in windows.values():
        if not isinstance(entry, dict):
            return "quota_unavailable"
        remaining, reset = entry.get("remaining_percent"), entry.get("resets_at")
        if (not number(remaining) or not 0 <= remaining <= 100
                or type(reset) is not int or reset <= now):
            return "quota_unavailable"
        amounts.append(remaining)
    lowest = min(amounts)
    if lowest <= 5:
        return "reserve_stop"
    if group == "openai":
        if lowest <= 15 and purpose != "critical_review":
            return "critical_only"
        if lowest <= 25 and purpose == "implementation":
            return "architecture_reserve"
    else:
        # The current probe cannot prove the account's paid overage setting.
        # A caller must not promote the boolean from a GitHub issue to evidence.
        if snapshot.get("extra_credit_disabled_verified") is not True:
            return "overage_unverified"
        if snapshot.get("agy_diagnostic") not in ("complete", "missing_or_disabled_window"):
            return "quota_unavailable"
        details = snapshot.get("agy_details")
        if not isinstance(details, dict) or type(details.get("unrecognized_row_count")) is not int or details["unrecognized_row_count"] != 0:
            return "quota_unavailable"
    return "budget_eligible_only"
