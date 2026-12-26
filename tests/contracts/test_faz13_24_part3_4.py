"""Part 3 + Part 4 (Faz 13–24) Contract Tests.

Verifies:
- Faz 13: Internal code reader (admin-only 403, secret/traversal guard, local tree)
- Faz 14: Modern WeasyPrint/ReportLab PDF engine (valid %PDF- with Turkish UTF-8 + Canvas API)
- Faz 15: Persistent inline charts SQLite store + raw Python code sanitizer
- Faz 16-17: CLōD unified media router + live Turkish thinking trace builder
- Faz 19-23: Frontend Canvas Cards, Clean Stream, Voice Polish & Dev Panel wiring
"""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from gokboru.app.chart_persistence import ChartPersistenceStore, strip_raw_chart_python_code
from gokboru.app.code_introspect import list_local_tree, read_local_file
from gokboru.app.main import app
from gokboru.app.media_router_v4 import build_thinking_event, get_media_fleet_status
from gokboru.app.pdf_engine_v4 import render_pdf_bytes_v4

client = TestClient(app)


def test_faz13_internal_code_reader_security_and_local_tree() -> None:
    # Anonymous user MUST receive 403 on all internal code endpoints
    assert client.get("/api/internal/code/tree").status_code == 403
    assert client.get("/api/internal/code/read", params={"path": "gokboru/app/main.py"}).status_code == 403
    assert client.get("/api/internal/code/github/commits").status_code == 403

    # Local tree returns real repository files without leaking .env or secrets
    tree = list_local_tree(prefix="gokboru/app", limit=50)
    assert tree["count"] >= 5
    assert all(".env" not in p for p in tree["files"])

    # Secret and path traversal reads MUST raise PermissionError
    for forbidden in (".env", "../secret.txt", "secrets/token.json"):
        raised = False
        try:
            read_local_file(forbidden)
        except PermissionError:
            raised = True
        assert raised, f"Forbidden path was not blocked: {forbidden}"


def test_faz14_modern_pdf_engine_turkish_utf8_and_canvas_api() -> None:
    md = (
        "# Makro İktisat Değerlendirmesi\n\n"
        "Türkiye ekonomisinde **enflasyon**, **faiz** ve **büyüme** göstergeleri:\n\n"
        "- Çekirdek enflasyon eğilimi ve ğ, ü, ş, ı, İ, ö, ç karakter doğruluğu\n"
        "- İşgücü verimliliği artışı\n"
    )
    pdf_bytes = render_pdf_bytes_v4(
        title="GÖKBÖRÜ İktisat Raporu — ĞÜŞİÖÇ",
        content_md=md,
        subtitle="İzmir · 2026 Özeti",
    )
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 1500

    # End-to-end API creation + inline & download retrieval
    res = client.post(
        "/api/canvas/pdf",
        json={"title": "Test Raporu ĞÜŞİÖÇ", "subtitle": "Alt Başlık", "content_md": md},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["id"].startswith("pdf_")
    assert data["size_bytes"] > 1500

    dl = client.get(data["download_url"])
    assert dl.status_code == 200
    assert dl.headers["content-type"].startswith("application/pdf")
    assert dl.content.startswith(b"%PDF-")


def test_faz15_persistent_charts_and_code_sanitizer(tmp_path: Path) -> None:
    store = ChartPersistenceStore(db_path=tmp_path / "test_charts.db")
    saved = store.save_chart(
        chat_id="chat_42",
        message_id="msg_9",
        title="TÜFE Yıllık Değişim (%)",
        chart_type="svg",
        spec={"series": [38.2, 34.1, 29.8]},
        svg_markup='<svg viewBox="0 0 100 40"><polyline points="0,30 50,20 100,10"/></svg>',
    )
    assert saved["chart_id"].startswith("cht_")

    reloaded = store.list_charts_for_chat("chat_42")
    assert len(reloaded) == 1
    assert reloaded[0]["title"] == "TÜFE Yıllık Değişim (%)"
    assert "<svg" in reloaded[0]["svg_markup"]

    # Sanitizer MUST remove raw matplotlib Python code fences and keep prose
    dirty = "İşte enflasyon grafiği:\n```python\nimport matplotlib.pyplot as plt\nplt.plot([1,2,3])\nplt.savefig('x.png')\n```\nSonuçlar aşağıda özetlenmiştir."
    cleaned = strip_raw_chart_python_code(dirty)
    assert "matplotlib" not in cleaned
    assert "plt.savefig" not in cleaned
    assert "Sonuçlar aşağıda özetlenmiştir." in cleaned

    # Live API roundtrip
    post_res = client.post(
        "/api/chats/chat_api_test/charts",
        json={"message_id": "m1", "title": "API Grafik", "svg_markup": "<svg></svg>"},
    )
    assert post_res.status_code == 200
    get_res = client.get("/api/chats/chat_api_test/charts")
    assert get_res.status_code == 200
    assert any(c["title"] == "API Grafik" for c in get_res.json()["charts"])


def test_faz16_17_media_router_and_thinking_events() -> None:
    status = get_media_fleet_status()
    assert status["version"] == "v4-clod-unified"
    assert "image" in status["modalities"] and "video" in status["modalities"]

    ev = build_thinking_event("web_search", "TCMB verileri doğrulanıyor")
    assert ev["type"] == "thinking_step"
    assert "TCMB" in ev["label"]

    api_status = client.get("/api/media/fleet/status")
    assert api_status.status_code == 200
    assert api_status.json()["version"] == "v4-clod-unified"


def test_faz19_23_part4_frontend_assets_and_wiring() -> None:
    repo = Path(__file__).resolve().parents[2]
    idx = (repo / "gokboru/static/index.html").read_text(encoding="utf-8")
    js = (repo / "gokboru/static/canvas_cards_v4.js").read_text(encoding="utf-8")
    css = (repo / "gokboru/static/glass_v4.css").read_text(encoding="utf-8")

    assert "/static/canvas_cards_v4.js" in idx
    for required_token in (
        "openPdfCanvas",
        "Drive'a kaydet",
        "Google Dokümanlara kaydet",
        "gb-user-attachments-above",
        "Tekrar dene",
        "Dinle",
        "Kopyala",
        "gb-thinking-live-v4",
        "gb-voice-bars-v4",
        "sandbox=\"allow-scripts\"",
    ):
        assert required_token in js, f"Missing Part 4 JS token: {required_token}"

    for css_token in (
        ".gb-canvas-card-v4",
        ".gb-canvas-shell-v4",
        ".gb-canvas-menu-v4",
        ".gb-user-attachments-above",
        ".gb-voice-bars-v4",
    ):
        assert css_token in css, f"Missing Part 4 CSS class: {css_token}"
