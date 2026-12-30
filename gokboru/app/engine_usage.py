"""Per-call provider accounting. Unknown prices or counts must never look free."""
import json
import os
from decimal import Decimal, InvalidOperation


def usage_record(provider, model, usage):
    """Normalize native counters. OpenAI completion_tokens already includes reasoning."""
    def count(key):
        value = usage.get(key)
        return value if type(value) is int and value >= 0 else None

    gemini = provider == "gemini"
    prompt = count("promptTokenCount" if gemini else "prompt_tokens")
    output = count("candidatesTokenCount" if gemini else "completion_tokens")
    total = count("totalTokenCount" if gemini else "total_tokens")
    details = usage if gemini else usage.get("completion_tokens_details") or {}
    if not isinstance(details, dict):
        details = {}
    reasoning = details.get("thoughtsTokenCount" if gemini else "reasoning_tokens")
    if type(reasoning) is not int or reasoning < 0:
        reasoning = None
    billed_output = output
    if gemini and output is not None:
        billed_output = output + (reasoning or 0)
    if total is None and prompt is not None and billed_output is not None:
        total = prompt + billed_output
    cost = None
    if prompt is not None and billed_output is not None and total == prompt + billed_output:
        try:
            prices = json.loads(os.getenv("GOKBORU_USD_PER_MILLION", "{}"))
            rates = prices[f"{provider}/{model}"]
            p, c = (Decimal(str(rates[k])) for k in ("input", "output"))
            if all(x.is_finite() and 0 <= x <= 1_000_000 for x in (p, c)):
                cost = float((p * prompt + c * billed_output) / 1_000_000)
        except (KeyError, TypeError, ValueError, InvalidOperation):
            pass
    return {"input_tokens": prompt, "output_tokens": output, "thought_tokens": reasoning,
            "total_tokens": total, "estimated_usd": cost}
