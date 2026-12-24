"""Offline eligibility only; no trusted live evidence collector exists yet."""
from scripts.opencode_contract import MODELS


def budget_decision(snapshot, model, *, now):
    if not isinstance(model, str) or model not in MODELS:
        return 'model_denied'
    if not isinstance(snapshot, dict) or type(now) is not int:
        return 'evidence_unavailable'
    observed = snapshot.get('observed_at')
    if type(observed) is not int or not 0 <= now - observed <= 120:
        return 'stale_evidence'
    if snapshot.get('model') != model:
        return 'model_mismatch'
    if snapshot.get('zero_cost_verified') is not True or snapshot.get('paid_fallback_disabled') is not True:
        return 'cost_unverified'
    remaining = snapshot.get('remaining_requests')
    if type(remaining) is not int or remaining <= 0:
        return 'quota_unavailable'
    return 'offline_eligible_only'
