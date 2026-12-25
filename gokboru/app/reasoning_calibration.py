"""Faz 66 — Sağlayıcı Bazlı Akıl Yürütme & Token Kalibrasyonu (gokboru/app/reasoning_calibration.py).

Sağlayıcıya özel HTTP 400 ve 0-token kesilme hatalarını önler:
1. Gemini Helium: temperature / top_p / top_k gönderilmez.
2. Gemini 3.8 Flash / 4 Hydrogen: 'minimal' thinkingLevel asla gönderilmez -> 'low'.
3. OpenRouter akıl yürütme modelleri: max_tokens >= reasoning.max_tokens + 2048.
"""

from __future__ import annotations

import copy
from typing import Any, Dict

OPENROUTER_OUTPUT_HEADROOM = 2048


def calibrate_provider_payload(provider: str, model: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(payload or {})
    prov = (provider or "").strip().lower()
    mod = (model or "").strip().lower()

    if prov == "gemini":
        gen_cfg = out.get("generationConfig")
        if isinstance(gen_cfg, dict):
            # 1) Gemini Helium: örnekleme parametreleri gönderilmez
            if "helium" in mod:
                for k in ("temperature", "topP", "topK", "top_p", "top_k"):
                    gen_cfg.pop(k, None)

            # 2) Gemini 3.8 Flash / 4 Hydrogen: "minimal" -> HTTP 400 önlemi
            t_cfg = gen_cfg.get("thinkingConfig")
            if isinstance(t_cfg, dict) and ("3.8" in mod or "hydrogen" in mod or "gemini-4" in mod):
                lvl = str(t_cfg.get("thinkingLevel") or "").strip().lower()
                if lvl == "minimal":
                    t_cfg["thinkingLevel"] = "low"

    if prov == "openrouter":
        reasoning = out.get("reasoning")
        if isinstance(reasoning, dict):
            r_max = int(reasoning.get("max_tokens") or 0)
            if r_max > 0:
                cur_max = int(out.get("max_tokens") or 0)
                min_needed = r_max + OPENROUTER_OUTPUT_HEADROOM
                if cur_max < min_needed:
                    out["max_tokens"] = min_needed

    return out
