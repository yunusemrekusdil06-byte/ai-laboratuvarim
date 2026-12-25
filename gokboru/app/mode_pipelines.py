"""Faz 67 — Gerçek Fiziksel Mod Boru Hatları (gokboru/app/mode_pipelines.py).

Yalın / Alaz / Kün v2 modlarını metin eki olmaktan çıkarıp fiziksel yürütme
sözleşmelerine ayırır:
- Yalın: Tek çağrı, araçsız hızlı yanıt (<3s hedefi).
- Alaz: Hedefe yönelik tek turlu araç doğrulamalı analitik yürütme.
- Kün v2: 4 evreli boru hattı (plan -> tools -> critic -> synthesis).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple


@dataclass(frozen=True)
class PhysicalModeSpec:
    tier: str
    stages: Tuple[str, ...]
    max_tool_rounds: int
    enable_critic: bool
    enable_thinking: bool
    target_ttft_sec: float


PHYSICAL_MODE_SPECS: Dict[str, PhysicalModeSpec] = {
    "yalin": PhysicalModeSpec(
        tier="yalin",
        stages=("direct_answer",),
        max_tool_rounds=0,
        enable_critic=False,
        enable_thinking=False,
        target_ttft_sec=3.0,
    ),
    "alaz": PhysicalModeSpec(
        tier="alaz",
        stages=("tool_verify", "analytical_answer"),
        max_tool_rounds=1,
        enable_critic=False,
        enable_thinking=True,
        target_ttft_sec=6.0,
    ),
    "kun": PhysicalModeSpec(
        tier="kun",
        stages=("plan", "tools", "critic", "synthesis"),
        max_tool_rounds=2,
        enable_critic=True,
        enable_thinking=True,
        target_ttft_sec=10.0,
    ),
}


def get_physical_mode_spec(tier: str) -> PhysicalModeSpec:
    return PHYSICAL_MODE_SPECS.get((tier or "alaz").strip().lower(), PHYSICAL_MODE_SPECS["alaz"])
