from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
GOKBORU_DIR = REPO_ROOT / "gokboru"
if str(GOKBORU_DIR) not in sys.path:
    sys.path.insert(0, str(GOKBORU_DIR))

from app.rag_processor import (  # noqa: E402
    chunk_text,
    extract_question_numbers,
    format_chunks_for_prompt,
    is_summary_query,
    search_chunks,
    turkish_lower,
)


def test_turkish_lower_and_question_number_extraction():
    assert turkish_lower("İSTANBUL ve IĞDIR") == "istanbul ve ığdır"
    assert set(extract_question_numbers("9. sorudaki Phillips eğrisini ve Soru 12'yi çöz")) == {9, 12}
    assert is_summary_query("Bu belgenin genel bakış özetini ver") is True
    assert is_summary_query("TCMB politika faizi kaç?") is False


def test_chunk_text_is_loop_safe_even_with_extreme_overlap():
    text = "İktisat politikası " * 250
    chunks = chunk_text(text, max_chars=200, overlap=250)
    assert len(chunks) > 5
    assert all(len(c) > 0 for c in chunks)


def test_search_chunks_preserves_location_labels_and_matches_turkish_terms():
    chunks = [
        {"location_label": "Sayfa 1", "content": "Para politikası ve faiz aktarım mekanizması."},
        {"location_label": "Sayfa 4", "content": "Soru 7: Solow büyüme modelinde kararlı durum sermaye stoku."},
        {"location_label": "Sayfa 9", "content": "Maliye politikası bütçe açığı ve borç dinamiği."},
    ]
    hits = search_chunks("7. sorudaki Solow kararlı durum nedir?", chunks, top_k=2)
    assert len(hits) >= 1
    assert hits[0]["location_label"] == "Sayfa 4"

    formatted = format_chunks_for_prompt(hits)
    assert "Sayfa 4" in formatted
    assert "Solow" in formatted
