"""Dalga 3 — Blok III İleri Fazlar (Faz 70–73) Sözleşme Testleri."""

from __future__ import annotations

import pytest

from gokboru.app.citation_guard import audit_citations
from gokboru.app.hybrid_rag_v2 import RagChunk, hybrid_rrf_fuse, select_rag_context_within_budget
from gokboru.app.econ_series_verifier import (
    EconSeriesPoint,
    compute_real_rate_fisher,
    verify_econ_series_points,
)
from gokboru.app.multi_doc_compare import DocumentUnit, compare_documents


def test_faz70_hybrid_rag_rrf_and_budget():
    chunks = [
        RagChunk("c1", "d1", "TCMB politika faizi ve enflasyon beklentileri analizi", (0.9, 0.1, 0.0)),
        RagChunk("c2", "d1", "Deniz biyolojisi ve mercan resifleri sıcaklığı", (0.0, 0.1, 0.9)),
        RagChunk("c3", "d2", "İktisat politikasında faiz ve enflasyon ilişkisi " * 20, (0.85, 0.15, 0.0)),
    ]
    fused = hybrid_rrf_fuse("faiz enflasyon", chunks, query_embedding=(0.95, 0.05, 0.0), top_n=3)
    assert len(fused) == 3
    assert fused[0].chunk.chunk_id in ("c1", "c3")
    assert fused[-1].chunk.chunk_id == "c2"

    trimmed = select_rag_context_within_budget(fused, max_tokens=120)
    assert 1 <= len(trimmed) < len(fused)


def test_faz71_macro_verifier_and_fisher():
    # Kesin Fisher: (1.45 / 1.30 - 1) * 100 = 11.5385%
    assert compute_real_rate_fisher(45.0, 30.0) == 11.5385
    with pytest.raises(ValueError):
        compute_real_rate_fisher(10.0, -100.0)

    good = verify_econ_series_points([
        EconSeriesPoint("GSYH", "TUIK", "2026-Q3", 3.4, "%", "real"),
        EconSeriesPoint("GSYH", "TUIK", "2026-Q4", 3.8, "%", "real"),
    ])
    assert good.valid is True

    bad = verify_econ_series_points([
        EconSeriesPoint("GSYH", "TUIK", "2026-Q3", 3.4, "%", "real"),
        EconSeriesPoint("GSYH", "BLOG_X", "2026-Q4", 42.0, "TRY_BLN", "nominal"),
    ])
    assert bad.valid is False
    joined = " ".join(bad.issues)
    assert "untrusted_source" in joined
    assert "mixed_nominal_and_real:GSYH" in joined
    assert "mixed_units:GSYH" in joined


def test_faz72_multi_doc_compare_and_conflict_detection():
    d1 = DocumentUnit("rapor_a", "Rapor A", "2026 yılı enflasyon 38.5 ve büyüme 3.2 olarak öngörüldü.")
    d2 = DocumentUnit("rapor_b", "Rapor B", "2026 yılı enflasyon 41.0 ve büyüme 3.2 seviyesinde tahmin edildi.")
    comp = compare_documents([d1, d2])
    assert comp.jaccard_overlap > 0.2
    metrics = {c.metric: dict(c.values_by_doc) for c in comp.numeric_conflicts}
    assert "enflasyon" in metrics
    assert metrics["enflasyon"] == {"rapor_a": 38.5, "rapor_b": 41.0}
    assert "buyume" not in metrics


def test_faz73_citation_guard_blocks_phantom_sources():
    clean = audit_citations(
        "Politika faizi beklentileri etkiler [1] (DOI: 10.1257/aer.20240001) https://openalex.org/W123.",
        allowed_ids=["1"],
        allowed_dois=["10.1257/aer.20240001"],
        allowed_urls=["https://openalex.org/W123"],
    )
    assert clean.valid is True

    dirty = audit_citations(
        "Uydurma bulgu [9] DOI 10.9999/fake.2026 ve https://uydurma.example/rapor.",
        allowed_ids=["1"],
        allowed_dois=["10.1257/aer.20240001"],
        allowed_urls=["https://openalex.org/W123"],
    )
    assert dirty.valid is False
    assert dirty.unknown_ids == ("9",)
    assert dirty.unknown_dois == ("10.9999/fake.2026",)
    assert dirty.unknown_urls == ("https://uydurma.example/rapor",)
