"""Faz 70 — Hibrit BM25 + Vektör RAG RRF Füzyonu (gokboru/app/hybrid_rag_v2.py).

512 MB Render sınırında ağır ML kütüphanesi gerektirmeden `tr_fold()` tabanlı
BM25 + kosinüs vektör skorlarını Reciprocal Rank Fusion (RRF) ile birleştirir
ve kesin token bütçesi içinde bağlam dilimleri seçer.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Dict, List, Mapping, Sequence, Tuple

from gokboru.app.turkish_fts_shield import tr_fold

_WORD_RE = re.compile(r"[0-9a-z]{2,}")


@dataclass(frozen=True)
class RagChunk:
    chunk_id: str
    doc_id: str
    text: str
    embedding: Tuple[float, ...] = ()


@dataclass(frozen=True)
class FusedChunk:
    chunk: RagChunk
    rrf_score: float
    bm25_rank: int
    dense_rank: int


def _terms(text: str) -> List[str]:
    return _WORD_RE.findall(tr_fold(text))


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    na = math.sqrt(sum(a * a for a in vec_a))
    nb = math.sqrt(sum(b * b for b in vec_b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def bm25_rank_chunks(
    query: str,
    chunks: Sequence[RagChunk],
    *,
    k1: float = 1.5,
    b: float = 0.75,
) -> List[Tuple[str, float]]:
    q_terms = _terms(query)
    if not q_terms or not chunks:
        return []
    docs_terms = [_terms(c.text) for c in chunks]
    n_docs = len(chunks)
    avgdl = sum(len(t) for t in docs_terms) / max(1, n_docs)

    df: Dict[str, int] = {}
    for tlist in docs_terms:
        for t in set(tlist):
            df[t] = df.get(t, 0) + 1

    scored: List[Tuple[str, float]] = []
    for chunk, tlist in zip(chunks, docs_terms):
        dl = len(tlist)
        tf: Dict[str, int] = {}
        for t in tlist:
            tf[t] = tf.get(t, 0) + 1
        score = 0.0
        for qt in q_terms:
            f = tf.get(qt, 0)
            if f == 0:
                continue
            idf = math.log(1.0 + (n_docs - df.get(qt, 0) + 0.5) / (df.get(qt, 0) + 0.5))
            denom = f + k1 * (1.0 - b + b * (dl / max(1.0, avgdl)))
            score += idf * ((f * (k1 + 1.0)) / denom)
        scored.append((chunk.chunk_id, score))

    scored.sort(key=lambda x: x[1], reverse=True)
    return scored


def hybrid_rrf_fuse(
    query: str,
    chunks: Sequence[RagChunk],
    *,
    query_embedding: Sequence[float] = (),
    rrf_k: int = 60,
    top_n: int = 6,
) -> List[FusedChunk]:
    if not chunks:
        return []
    by_id: Mapping[str, RagChunk] = {c.chunk_id: c for c in chunks}
    bm25_ranked = bm25_rank_chunks(query, chunks)
    bm25_pos = {cid: idx for idx, (cid, _sc) in enumerate(bm25_ranked, start=1)}

    dense_scored = sorted(
        ((c.chunk_id, cosine_similarity(query_embedding, c.embedding)) for c in chunks),
        key=lambda x: x[1],
        reverse=True,
    )
    dense_pos = {cid: idx for idx, (cid, _sc) in enumerate(dense_scored, start=1)}

    fused: List[FusedChunk] = []
    for cid, chunk in by_id.items():
        r_bm25 = bm25_pos.get(cid, len(chunks) + 1)
        r_dense = dense_pos.get(cid, len(chunks) + 1)
        score = (1.0 / (rrf_k + r_bm25)) + (1.0 / (rrf_k + r_dense) if query_embedding else 0.0)
        fused.append(FusedChunk(chunk=chunk, rrf_score=round(score, 6), bm25_rank=r_bm25, dense_rank=r_dense))

    fused.sort(key=lambda x: x.rrf_score, reverse=True)
    return fused[: max(1, int(top_n))]


def select_rag_context_within_budget(fused: Sequence[FusedChunk], max_tokens: int = 1200) -> List[FusedChunk]:
    max_chars = int(max(100, max_tokens) * 3.5)
    selected: List[FusedChunk] = []
    used = 0
    for item in fused:
        ln = len(item.chunk.text)
        if used + ln > max_chars and selected:
            break
        selected.append(item)
        used += ln
    return selected
