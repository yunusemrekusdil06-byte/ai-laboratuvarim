"""Faz 68 — OpenAlex & arXiv Çift Aşamalı Alaka Kapısı (gokboru/app/academic_gate.py).

Alakasız makale sızıntısını kesin önler:
1. OpenAlex sorgusunda `filter=title_and_abstract.search:...` + isteğe bağlı `primary_topic.field.id`
   + ücretsiz `OPENALEX_API_KEY` kullanır.
2. Dönen kayıtları `primary_topic.score >= 0.70` VE sorgu terimleriyle en az %40
   anahtar kelime örtüşmesi kapısından geçirir.
"""

from __future__ import annotations

import os
import re
import urllib.parse
from typing import Any, Dict, List, Optional, Sequence

MIN_TOPIC_SCORE = 0.70
MIN_KEYWORD_OVERLAP = 0.40

_STOPWORDS = frozenset({
    "ve", "veya", "ile", "icin", "için", "bir", "bu", "da", "de", "the", "and",
    "of", "in", "on", "for", "to", "a", "an", "by", "with", "from", "as",
})


def _tokenize_terms(text: str) -> List[str]:
    raw = re.findall(r"[0-9a-zA-ZçğıöşüÇĞİÖŞÜ]{3,}", (text or "").lower())
    return [t for t in raw if t not in _STOPWORDS]


def build_openalex_query_url(
    query: str,
    *,
    field_id: Optional[str] = None,
    per_page: int = 10,
    api_key: Optional[str] = None,
) -> str:
    clean_q = re.sub(r"[,|]+", " ", (query or "").strip())
    filters = [f"title_and_abstract.search:{clean_q}"]
    if field_id:
        filters.append(f"primary_topic.field.id:{field_id.strip()}")
    params: Dict[str, str] = {
        "filter": ",".join(filters),
        "per-page": str(max(1, min(25, int(per_page)))),
        "sort": "relevance_score:desc",
    }
    key = (api_key if api_key is not None else os.getenv("OPENALEX_API_KEY", "")).strip()
    if key:
        params["api_key"] = key
    return "https://api.openalex.org/works?" + urllib.parse.urlencode(params)


def keyword_overlap_ratio(query: str, title: str, abstract: str = "") -> float:
    q_terms = set(_tokenize_terms(query))
    if not q_terms:
        return 0.0
    doc_terms = set(_tokenize_terms(f"{title} {abstract}"))
    if not doc_terms:
        return 0.0
    return len(q_terms & doc_terms) / len(q_terms)


def filter_academic_works(
    query: str,
    works: Sequence[Dict[str, Any]],
    *,
    min_topic_score: float = MIN_TOPIC_SCORE,
    min_overlap: float = MIN_KEYWORD_OVERLAP,
) -> List[Dict[str, Any]]:
    """Yalnızca yüksek konu skoru (>=0.70) ve yüksek anahtar kelime örtüşmesi (>=%40) geçen makaleleri döndürür."""
    kept: List[Dict[str, Any]] = []
    for w in works or []:
        if not isinstance(w, dict):
            continue
        pt = w.get("primary_topic") or {}
        score = float(pt.get("score") if isinstance(pt, dict) and pt.get("score") is not None else 0.0)
        if score < min_topic_score:
            continue
        title = str(w.get("title") or w.get("display_name") or "")
        abstract = str(w.get("abstract") or "")
        overlap = keyword_overlap_ratio(query, title, abstract)
        if overlap < min_overlap:
            continue
        enriched = dict(w)
        enriched["_gate_topic_score"] = round(score, 4)
        enriched["_gate_keyword_overlap"] = round(overlap, 4)
        kept.append(enriched)
    kept.sort(key=lambda x: (x["_gate_keyword_overlap"], x["_gate_topic_score"]), reverse=True)
    return kept
