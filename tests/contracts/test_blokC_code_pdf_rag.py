"""
GÖKBÖRÜ AI — Blok C (Faz 11–14) Sözleşme ve Gerçek Uçtan Uca Doğrulama Testleri
- Faz 11: "Aç" butonlu daraltılabilir kod kartı ve Canvas kod görüntüleyici (code_canvas.js + index.html)
- Faz 12: Eksiksiz kod kalitesi & üretim sözleşmesi (agent_core.py)
- Faz 13: PDF Stüdyosu & çoklu PDF birleştirme + bozuk PDF koruması (faz5_routes.py + pdf_engine.py)
- Faz 14: Dosya/PDF RAG çıkarma, Türkçe arama ve bozuk/taranmış/boş PDF uç durumları (rag_processor.py)
"""
from __future__ import annotations

import io
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pypdf import PdfReader
from reportlab.pdfgen import canvas as rl_canvas

REPO_ROOT = Path(__file__).resolve().parents[2]
GOKBORU_DIR = REPO_ROOT / "gokboru"
if str(GOKBORU_DIR) not in sys.path:
    sys.path.insert(0, str(GOKBORU_DIR))

from app.agent_core import build_system_prompt  # noqa: E402
from app.faz5_routes import _validate_pdf_attachment, build_faz5_router  # noqa: E402
from app.rag_processor import (  # noqa: E402
    extract_pdf_pages,
    format_chunks_for_prompt,
    process_uploaded_file,
    search_chunks,
)


def _make_real_pdf_bytes(page_texts: list[str]) -> bytes:
    """ReportLab ile gerçek çok sayfalı PDF baytları üretir (boş metin = taranmış/metinsiz sayfa)."""
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf)
    for text in page_texts:
        if text:
            c.setFont("Helvetica", 12)
            c.drawString(60, 750, text)
        c.showPage()
    c.save()
    return buf.getvalue()


# ---------------------------------------------------------------------------
# FAZ 11: "Aç" Butonlu Daraltılabilir Kod Kartı & Canvas Görüntüleyici
# ---------------------------------------------------------------------------
def test_faz11_code_canvas_js_syntax_and_exports() -> None:
    js_path = GOKBORU_DIR / "static" / "code_canvas.js"
    assert js_path.exists(), "code_canvas.js bulunamadı"

    proc = subprocess.run(["node", "--check", str(js_path)], capture_output=True, text=True)
    assert proc.returncode == 0, f"code_canvas.js sözdizimi hatası: {proc.stderr}"

    src = js_path.read_text(encoding="utf-8")
    for token in (
        "window.GokboruCodeCanvas",
        "enhanceCodeBlock",
        "openModal",
        "closeModal",
        "downloadCode",
        "copyCode",
        "data-gb-code-open",
        "data-gb-code-toggle",
        "gokboruCodeCanvasModal",
        "'Aç'",
        "'Kopyala'",
        "İndir",
        "'Genişlet'",
        "'Daralt'",
    ):
        assert token in src, f"code_canvas.js içinde beklenen öğe eksik: {token}"


def test_faz11_index_html_wires_code_canvas() -> None:
    html_src = (GOKBORU_DIR / "static" / "index.html").read_text(encoding="utf-8")
    assert "/static/code_canvas.js" in html_src, "index.html code_canvas.js betiğini yüklemiyor"
    assert "GokboruCodeCanvas.enhanceCodeBlock" in html_src, "renderMarkdownSafe code_canvas.js delegasyonu eksik"


# ---------------------------------------------------------------------------
# FAZ 12: Detaylı Kod Kalitesi & Eksiksiz Üretim Sözleşmesi
# ---------------------------------------------------------------------------
def test_faz12_system_prompt_enforces_complete_code_contract() -> None:
    general_prompt = build_system_prompt(
        core_profile={},
        relevant_memories=[],
        lessons=[],
        profile_meta={"greeting_name": "Yunus Bey", "role": "İktisat • Yazılım"},
        tier="alaz",
        task_type="general",
    )
    assert "KOD KALİTESİ VE EKSİKSİZ ÜRETİM SÖZLEŞMESİ" in general_prompt
    assert "yer tutucu" in general_prompt.lower()
    assert "AKTİF GÖREV KİPİ — YAZILIM MÜHENDİSLİĞİ" not in general_prompt

    code_prompt = build_system_prompt(
        core_profile={},
        relevant_memories=[],
        lessons=[],
        profile_meta={"greeting_name": "Yunus Bey", "role": "İktisat • Yazılım"},
        tier="kun",
        task_type="code",
    )
    assert "AKTİF GÖREV KİPİ — YAZILIM MÜHENDİSLİĞİ" in code_prompt
    assert "eksik import" in code_prompt.lower()


# ---------------------------------------------------------------------------
# FAZ 13: PDF Stüdyosu & Çoklu PDF Birleştirme + Bozuk PDF Koruması
# ---------------------------------------------------------------------------
def test_faz13_pdf_studio_validation_security_and_merge(tmp_path: Path) -> None:
    app = FastAPI()
    reports_dir = tmp_path / "reports"
    media_dir = tmp_path / "media"
    app.include_router(build_faz5_router(reports_dir=reports_dir, media_dir=media_dir))
    client = TestClient(app)

    # 1. PDF eki doğrulayıcı: gerçek PDF'i kabul etmeli, bozuk PDF'i HTTP 400 ile reddetmeli
    valid_pdf_bytes = _make_real_pdf_bytes(["Ek Belge 1 Sayfa 1", "Ek Belge 1 Sayfa 2"])
    valid_path = tmp_path / "valid_att.pdf"
    valid_path.write_bytes(valid_pdf_bytes)
    _validate_pdf_attachment(valid_path, "valid_att.pdf")
    assert len(PdfReader(str(valid_path)).pages) == 2

    # 2. Sahte/bozuk PDF eki (başlığı %PDF olsa bile gövdesi bozuk) HTTP 400 ile reddedilmeli
    corrupt_pdf = b"%PDF-1.4\nTHIS_IS_CORRUPTED_GARBAGE_NOT_A_VALID_PDF_STREAM"
    res_bad = client.post(
        "/api/reports/pdf-with-attachments",
        data={"markdown_text": "# Test", "title": "Bozuk Ek Testi"},
        files=[("attachments", ("bozuk.pdf", corrupt_pdf, "application/pdf"))],
    )
    assert res_bad.status_code == 400
    assert "bozuk" in res_bad.json()["detail"].lower() or "okunamayan" in res_bad.json()["detail"].lower()

    # 3. PDF olmayan uzantı (.txt) HTTP 400 ile reddedilmeli
    res_txt = client.post(
        "/api/reports/pdf-with-attachments",
        data={"markdown_text": "# Test", "title": "Uzantı Testi"},
        files=[("attachments", ("notlar.txt", b"duz metin", "text/plain"))],
    )
    assert res_txt.status_code == 400

    # 4. İndirme uç noktası güvenlik kontrolü (geçersiz uzantı -> 400, olmayan PDF -> 404)
    assert client.get("/api/reports/download/secret.txt").status_code == 400
    assert client.get("/api/reports/download/olmayan_rapor.pdf").status_code == 404

    # 5. PyMuPDF (fitz) kurulu ortamlarda (Render/Codespaces) tam uçtan uca üretim + çoklu birleştirme
    try:
        import fitz  # type: ignore

        att2 = _make_real_pdf_bytes(["Ek Belge 2 Sayfa 1"])
        res_merge = client.post(
            "/api/reports/pdf-with-attachments",
            data={
                "markdown_text": "# Birleşik Rapor\n\nAna metin özeti.",
                "title": "Birleşik Dosya",
                "insert_appendix_dividers": "true",
            },
            files=[
                ("attachments", ("tcmb_ek1.pdf", valid_pdf_bytes, "application/pdf")),
                ("attachments", ("tuik_ek2.pdf", att2, "application/pdf")),
            ],
        )
        assert res_merge.status_code == 200, res_merge.text
        mrep = res_merge.json()["report"]
        assert mrep["appended_pdfs"] == 2
        assert mrep["appended_pages"] == 3
        with fitz.open(str(reports_dir / mrep["filename"])) as mdoc:
            assert len(mdoc) == mrep["page_count"]
    except ImportError:
        # fitz olmayan yerel ortamda list/download sözleşmesi gerçek PDF ile doğrulanır
        reports_dir.mkdir(parents=True, exist_ok=True)
        (reports_dir / "ornek_rapor.pdf").write_bytes(valid_pdf_bytes)
        lst = client.get("/api/reports/list")
        assert lst.status_code == 200 and lst.json()["count"] == 1
        dl = client.get("/api/reports/download/ornek_rapor.pdf")
        assert dl.status_code == 200 and dl.content.startswith(b"%PDF")


# ---------------------------------------------------------------------------
# FAZ 14: Dosya/PDF RAG Gerçek Çıkarma, Türkçe Arama & Uç Durum Koruması
# ---------------------------------------------------------------------------
def test_faz14_rag_real_pdf_turkish_search_and_edge_cases() -> None:
    # 1. Gerçek çok sayfalı PDF çıkarma + parçalama + Türkçe arama
    pdf_bytes = _make_real_pdf_bytes(
        [
            "Sayfa bir: Turkiye Cumhuriyet Merkez Bankasi politika faizi karari ve enflasyon gorunumu.",
            "Soru 9: Istihdam esnekligi ve ucret artisi arasindaki iliskiyi hesaplayiniz. Varyans degeri 14.5 olarak verilmistir.",
            "Sonuc bolumu: Cari acik ve doviz kuru geciskenligi makro dengeleri belirler.",
        ]
    )
    ftype, full_text, chunks = process_uploaded_file("iktisat_notlari.pdf", pdf_bytes, max_chars=500, overlap=80)
    assert ftype == "pdf"
    assert "[Sayfa 2]" in full_text
    assert len(chunks) >= 3

    db_chunks = [
        {"filename": "iktisat_notlari.pdf", "location_label": lbl, "content": txt}
        for lbl, txt in chunks
    ]
    hits = search_chunks("9. sorudaki varyans değeri kaçtır?", db_chunks, top_k=2)
    assert hits and "14.5" in hits[0]["content"]
    assert hits[0]["location_label"].startswith("Sayfa 2")

    formatted = format_chunks_for_prompt(hits)
    assert "[iktisat_notlari.pdf — Sayfa 2" in formatted

    # 2. Taranmış (metinsiz) PDF -> ValueError (Vision 1M yedek yoluna yönlendirilir)
    scanned_pdf = _make_real_pdf_bytes([""])
    with pytest.raises(ValueError, match="taranmış|okunabilir metin"):
        process_uploaded_file("tarama.pdf", scanned_pdf)

    # 3. Bozuk veya geçersiz PDF -> RuntimeError (HTTP 400 net Türkçe mesaj)
    with pytest.raises(RuntimeError, match="başlığı|bozuk|geçersiz"):
        extract_pdf_pages(b"NOT_A_PDF_AT_ALL")

    with pytest.raises(RuntimeError, match="Bozuk|okunamayan"):
        extract_pdf_pages(b"%PDF-1.7\nBROKEN_CORRUPT_CONTENT_0000")

    # 4. Boş metin/kod dosyası -> ValueError
    with pytest.raises(ValueError, match="boş|metin"):
        process_uploaded_file("bos.txt", b"   \n\t  ")

    # 5. Python kod dosyası satır etiketli parçalama
    py_src = "\n".join(f"def hesapla_{i}(x):\n    return x + {i}\n" for i in range(1, 30))
    py_type, _, py_chunks = process_uploaded_file("model.py", py_src.encode("utf-8"), max_chars=300)
    assert py_type == "py"
    assert py_chunks[0][0].startswith("Satır 1-")
