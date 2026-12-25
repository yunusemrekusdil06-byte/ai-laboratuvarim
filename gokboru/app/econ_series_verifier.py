"""Faz 71 — TCMB EVDS / FRED / Dünya Bankası İktisadi Seri Doğrulama (gokboru/app/econ_series_verifier.py).

İktisadi zaman serilerinde kaynak kökenini (provenance), nominal-reel ayrımını,
birim tutarlılığını ve kesin Fisher reel faiz hesabını doğrular.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Sequence, Set, Tuple

TRUSTED_ECON_SOURCES = frozenset({"TCMB_EVDS", "FRED", "WORLD_BANK", "TUIK", "IMF", "OECD"})
VALID_VALUE_BASES = frozenset({"nominal", "real", "rate_pct", "index"})


@dataclass(frozen=True)
class EconSeriesPoint:
    indicator: str
    source: str
    period: str
    value: float
    unit: str
    basis: str


@dataclass(frozen=True)
class EconVerificationResult:
    valid: bool
    issues: Tuple[str, ...]


def compute_real_rate_fisher(nominal_pct: float, inflation_pct: float) -> float:
    """Kesin Fisher denklemi: ((1 + i) / (1 + pi) - 1) * 100."""
    i = float(nominal_pct) / 100.0
    pi = float(inflation_pct) / 100.0
    if pi <= -1.0:
        raise ValueError("Enflasyon oranı -%100 veya daha düşük olamaz.")
    return round((((1.0 + i) / (1.0 + pi)) - 1.0) * 100.0, 4)


def verify_econ_series_points(points: Sequence[EconSeriesPoint]) -> EconVerificationResult:
    if not points:
        return EconVerificationResult(False, ("empty_series",))

    issues: List[str] = []
    by_indicator_basis: Dict[str, Set[str]] = {}
    by_indicator_unit: Dict[str, Set[str]] = {}

    for idx, pt in enumerate(points):
        src = (pt.source or "").strip().upper()
        if src not in TRUSTED_ECON_SOURCES:
            issues.append(f"untrusted_source[{idx}]:{src}")
        if not (pt.period or "").strip():
            issues.append(f"missing_period[{idx}]")
        basis = (pt.basis or "").strip().lower()
        if basis not in VALID_VALUE_BASES:
            issues.append(f"invalid_basis[{idx}]:{basis}")
        by_indicator_basis.setdefault(pt.indicator, set()).add(basis)
        by_indicator_unit.setdefault(pt.indicator, set()).add((pt.unit or "").strip())

    for ind, bases in by_indicator_basis.items():
        if "nominal" in bases and "real" in bases:
            issues.append(f"mixed_nominal_and_real:{ind}")

    for ind, units in by_indicator_unit.items():
        if len(units) > 1:
            issues.append(f"mixed_units:{ind}:{','.join(sorted(units))}")

    return EconVerificationResult(valid=(len(issues) == 0), issues=tuple(issues))
