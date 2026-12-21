"""GÖKBÖRÜ Faz 3 birim testleri (0 dış LLM, tmp_path izole SQLite DB)."""
from __future__ import annotations

import os
import sqlite3
import sys
import time
from pathlib import Path

import fitz  # PyMuPDF

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "gokboru") not in sys.path:
    sys.path.insert(0, str(ROOT / "gokboru"))

from app.agent_core import plan_kun_v2_steps
from app.pdf_rag import index_pdf_document, search_pdf_chunks, tr_fold, validate_page_citations
from app.providers import HybridQuotaGuard


def _init_fts_db(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS pdf_documents (
            doc_id INTEGER PRIMARY KEY,
            session_id TEXT NOT NULL DEFAULT '',
            filename TEXT NOT NULL,
            total_pages INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS pdf_chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            doc_id INTEGER NOT NULL,
            page_num INTEGER NOT NULL,
            chunk_index INTEGER NOT NULL,
            content TEXT NOT NULL,
            folded_content TEXT NOT NULL
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS pdf_chunks_fts USING fts5(
            folded_content,
            content=pdf_chunks,
            content_rowid=id,
            tokenize='unicode61 remove_diacritics 2'
        );
        CREATE TRIGGER IF NOT EXISTS pdf_chunks_ai AFTER INSERT ON pdf_chunks BEGIN
            INSERT INTO pdf_chunks_fts(rowid, folded_content) VALUES (new.id, new.folded_content);
        END;
        CREATE TRIGGER IF NOT EXISTS pdf_chunks_ad AFTER DELETE ON pdf_chunks BEGIN
            INSERT INTO pdf_chunks_fts(pdf_chunks_fts, rowid, folded_content) VALUES ('delete', old.id, old.folded_content);
        END;
        CREATE TRIGGER IF NOT EXISTS pdf_chunks_au AFTER UPDATE ON pdf_chunks BEGIN
            INSERT INTO pdf_chunks_fts(pdf_chunks_fts, rowid, folded_content) VALUES ('delete', old.id, old.folded_content);
            INSERT INTO pdf_chunks_fts(rowid, folded_content) VALUES (new.id, new.folded_content);
        END;
        """
    )
    return conn


def test_tr_fold_turkish_characters():
    assert tr_fold("İKTİSAT") == tr_fold("iktisat") == tr_fold("Iktisat") == "iktisat"
    assert tr_fold("IĞDIR") == "igdir"
    assert tr_fold("ÖLÜ YÜK") == tr_fold("olu yuk") == "olu yuk"
    assert tr_fold("Çalışma") == "calisma"


def test_fts5_100_page_turkish_pdf_search(tmp_path: Path):
    import matplotlib
    font_path = str(Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "DejaVuSans.ttf")
    doc = fitz.open()
    for pno in range(1, 101):
        page = doc.new_page()
        if pno == 87:
            text = "Sayfa 87: Marjinal İkame Oranı ve Ölü Yük Kaybı Analizi. İKTİSAT teorisi uygulaması."
        else:
            text = f"Sayfa {pno}: Genel makroekonomi notları ve talep eğrisi özeti."
        page.insert_text((72, 72), text, fontname="dejavu", fontfile=font_path, fontsize=11)
    pdf_bytes = doc.tobytes()
    doc.close()

    conn = _init_fts_db(tmp_path / "rag100.db")
    try:
        total = index_pdf_document(conn, doc_id=1, filename="iktisat100.pdf", pdf_bytes_or_path=pdf_bytes, session_id="s1")
        assert total == 100

        t0 = time.perf_counter()
        hits = search_pdf_chunks(conn, "marjinal ikame orani", session_id="s1", top_k=5)
        elapsed = time.perf_counter() - t0
        assert elapsed < 3.0, f"Arama çok yavaş: {elapsed:.2f}s"
        assert hits and any(h["page_num"] == 87 for h in hits), f"87. sayfa bulunamadı: {hits}"
    finally:
        conn.close()


def test_page_citation_lock_removes_fabricated():
    raw = "Doğru kanıt [s. 87], uydurma [s. 999] ve kapsam dışı [s. 12] iddiaları."
    cleaned, report = validate_page_citations(raw, total_pages=100, allowed_pages={87})
    assert "[s. 87]" in cleaned
    assert "[s. 999]" not in cleaned
    assert "[s. 12]" not in cleaned
    assert report["fabricated_count"] >= 2


def test_kun_v2_adaptive_steps_and_mode_lock():
    simple = plan_kun_v2_steps("Enflasyon nedir?", has_pdf=False, needs_chart=False, needs_data=False)
    complex_p = plan_kun_v2_steps(
        "PDF verilerini karşılaştır ve ölü yük kaybı grafiğini hesapla",
        has_pdf=True,
        needs_chart=True,
        needs_data=True,
    )
    assert simple["steps"] == 2 and simple["mode_lock"] == "kun"
    assert complex_p["steps"] == 3 and complex_p["mode_lock"] == "kun"


def test_hybrid_quota_guard_groq_tpm_and_cooldown(monkeypatch):
    monkeypatch.delenv("GOKBORU_MOCK_EXTERNAL_AI", raising=False)
    guard = HybridQuotaGuard(groq_tpm_limit=5500, default_cooldown_sec=60, daily_cooldown_sec=300)
    guard.reset()

    skip, reason = guard.should_skip_provider("groq", estimated_tokens=6000)
    assert skip is True and reason == "SKIPPED_TPM_GUARD"

    skip_small, _ = guard.should_skip_provider("groq", estimated_tokens=500)
    assert skip_small is False

    guard.record_error("openrouter", status_code=429, error_text="Rate limit exceeded")
    skip_cd, reason_cd = guard.should_skip_provider("openrouter", estimated_tokens=100)
    assert skip_cd is True and "COOLDOWN" in reason_cd

    snap = guard.snapshot()
    assert snap["degraded"] >= 1
    assert "openrouter" in snap["active_cooldowns"]
    assert snap["skipped_tpm_count"] >= 1
