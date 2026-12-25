"""Faz 72 — Çoklu Belge Karşılaştırma & Çelişki Tespiti (gokboru/app/multi_doc_compare.py).

İki veya daha fazla belge arasındaki ortak temaları, sözcük örtüşmesini (`tr_fold`)
ve aynı göstergeye ait sayısal/oran çelişkilerini yapısal olarak çıkarır.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

from gokboru.app.turkish_fts_shield import tr_fold

_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")
_METRIC_NUM_RE = re.compile(r"([a-z]{3,24})\s*[:=]?\s*(?:%\s*)?(\d+(?:[.,]\d+)?)\s*%?")


@dataclass(frozen=True)
class DocumentUnit:
    doc_id: str
    title: str
    text: str


@dataclass(frozen=True)
class NumericConflict:
    metric: str
    values_by_doc: Tuple[Tuple[str, float], ...]


@dataclass(frozen=True)
class MultiDocComparison:
    doc_ids: Tuple[str, ...]
    jaccard_overlap: float
    shared_terms: Tuple[str, ...]
    numeric_conflicts: Tuple[NumericConflict, ...]


def _extract_metric_numbers(text: str) -> Dict[str, float]:
    folded = tr_fold(text)
    out: Dict[str, float] = {}
    for m in _METRIC_NUM_RE.finditer(folded):
        key = m.group(1)
        val = float(m.group(2).replace(",", "."))
        out[key] = val
    return out


def compare_documents(docs: Sequence[DocumentUnit]) -> MultiDocComparison:
    if len(docs) < 2:
        raise ValueError("Karşılaştırma için en az 2 belge gerekir.")

    token_sets = [set(_TOKEN_RE.findall(tr_fold(d.text))) for d in docs]
    intersection = set.intersection(*token_sets) if token_sets else set()
    union = set.union(*token_sets) if token_sets else set()
    jaccard = round((len(intersection) / len(union)) if union else 0.0, 4)

    metric_map: Dict[str, List[Tuple[str, float]]] = {}
    for d in docs:
        for k, v in _extract_metric_numbers(d.text).items():
            metric_map.setdefault(k, []).append((d.doc_id, v))

    conflicts: List[NumericConflict] = []
    for metric, pairs in sorted(metric_map.items()):
        if len(pairs) >= 2:
            distinct_vals = {round(v, 4) for _, v in pairs}
            if len(distinct_vals) > 1:
                conflicts.append(NumericConflict(metric=metric, values_by_doc=tuple(pairs)))

    return MultiDocComparison(
        doc_ids=tuple(d.doc_id for d in docs),
        jaccard_overlap=jaccard,
        shared_terms=tuple(sorted(intersection)[:20]),
        numeric_conflicts=tuple(conflicts),
    )
