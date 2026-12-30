"""D12 12-B — inspect actual text and page bounds, not just the PDF signature."""
import io
import sys
from pathlib import Path

import pymupdf
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pypdf import PdfReader

from gokboru.app import pdf_engine_v4 as engine


def test_canvas_fallback_unicode_and_pagination(monkeypatch):
    monkeypatch.setitem(sys.modules, "weasyprint", None)
    title = "Çığ ŞİÖÜ " * 14 + "Başlığın sonu"
    subtitle = "Ölçüm ve değerlendirme"
    rows = [f"Satır {i} İstanbul Iğdır Çeşme öğüt şİıĞ" for i in range(145)]
    body = "\n".join([*rows, "W" * 410 + "Kesilmedi", "son sözcük " * 60, "BİTTİ"])
    data = engine.render_pdf_bytes_v4(title, body, subtitle)
    reader = PdfReader(io.BytesIO(data))
    assert len(reader.pages) >= 3
    extracted = "".join(page.extract_text() for page in reader.pages)
    assert "".join(extracted.split()) == "".join((title + subtitle + body).split())
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        for page in doc:
            for x0, y0, x1, y1, *_ in page.get_text("blocks"):
                assert 45 <= x0 < x1 <= page.rect.width - 45
                assert 40 <= y0 < y1 <= page.rect.height - 40


def test_canvas_preview_matches_download(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "gokboru"))
    from gokboru.app import v4_part3_router

    monkeypatch.setattr(engine, "ARTIFACTS_DIR", tmp_path)
    app = FastAPI()
    app.include_router(v4_part3_router.router)
    body = "Üretim İstanbul " * 20 + "Çığlık"
    with TestClient(app) as client:
        response = client.post("/api/canvas/pdf", json={"content_md": body})
        assert response.status_code == 200
        card = response.json()
        preview = client.get(card["preview_url"])
        download = client.get(card["download_url"])
        assert preview.headers["content-disposition"].startswith("inline")
        assert download.headers["content-disposition"].startswith("attachment")
        assert preview.content == download.content == (tmp_path / (card["id"] + ".pdf")).read_bytes()
        assert len(preview.content) == card["size_bytes"]
        assert "Çığlık" in PdfReader(io.BytesIO(download.content)).pages[0].extract_text()
