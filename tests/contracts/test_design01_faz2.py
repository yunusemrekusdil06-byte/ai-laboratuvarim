"""DESIGN-01 Faz 2: 3 Ayrı Çalışma Alanı Sayfası ve Canlı API Sözleşme Testleri."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

import sys
_GOKBORU_DIR = str(Path(__file__).resolve().parents[2] / 'gokboru')
if _GOKBORU_DIR not in sys.path:
    sys.path.insert(0, _GOKBORU_DIR)
from gokboru.app.db import DatabaseManager
from gokboru.app.main import create_app

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "gokboru" / "static"
RAW_EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")


def test_design01_faz2_static_files_syntax_and_zero_emoji() -> None:
    assert (STATIC / "design01_workspaces.css").is_file()
    for html_name in ("veri_ekonomi.html", "eklentiler.html", "not_defteri.html"):
        p = STATIC / html_name
        assert p.is_file(), f"Eksik HTML: {html_name}"
        src = p.read_text(encoding="utf-8")
        assert 'href="/"' in src and "Sohbete Dön" in src

    for js_name in ("veri_ekonomi.js", "eklentiler.js", "not_defteri.js"):
        p = STATIC / js_name
        assert p.is_file(), f"Eksik JS: {js_name}"
        res = subprocess.run(["node", "--check", str(p)], capture_output=True, text=True)
        assert res.returncode == 0, f"JS sözdizimi hatası ({js_name}): {res.stderr}"
        assert not RAW_EMOJI_RE.search(p.read_text(encoding="utf-8")), f"Ham emoji bulundu: {js_name}"


def test_design01_faz2_separate_pages_and_api_endpoints(monkeypatch) -> None:
    monkeypatch.setenv("GOKBORU_TEST_MODE", "1")
    app = create_app(db=DatabaseManager(":memory:"))
    client = TestClient(app)

    # 1. Separate HTML routes
    r1 = client.get("/veri-ekonomi")
    assert r1.status_code == 200
    assert "Veri ve Ekonomi" in r1.text and "EVDS 3" in r1.text

    r2 = client.get("/eklentiler")
    assert r2.status_code == 200
    assert "Eklentiler" in r2.text and "Bağlantıyı Test Et" in r2.text

    r3 = client.get("/not-defteri")
    assert r3.status_code == 200
    assert "Not Defteri" in r3.text and "Notla Sohbet" in r3.text

    # 2. Economy overview, news, and analyze APIs
    ov = client.get("/api/economy/overview?range=1Y&source=tr_macro")
    assert ov.status_code == 200
    ov_data = ov.json()
    assert len(ov_data["kpis"]) == 3
    assert len(ov_data["series_a"]["values"]) >= 5

    nw = client.get("/api/economy/news")
    assert nw.status_code == 200
    assert len(nw.json()["items"]) >= 3

    an = client.post("/api/economy/analyze", json={"prompt": "Reel faiz geçişkenliğini hesapla", "context": ""})
    assert an.status_code == 200
    assert an.json()["ok"] is True and len(an.json()["answer"]) > 20

    # 3. Plugins status & test APIs (zero secret leakage)
    ps = client.get("/api/plugins/status")
    assert ps.status_code == 200
    handles = {p["handle"] for p in ps.json()["plugins"]}
    assert handles == {"@tcmb", "@fred", "@web", "@grafik", "@pdf", "@github"}

    pt = client.post("/api/plugins/test", json={"plugin_id": "tcmb", "query": "TÜFE"})
    assert pt.status_code == 200
    assert pt.json()["ok"] is True


def test_workspace_provenance_and_unsupported_source(monkeypatch):
    from unittest.mock import AsyncMock
    from gokboru.app import design01_routes as routes
    monkeypatch.setenv("GOKBORU_TEST_MODE", "1")
    routes._CACHE.clear()
    client = TestClient(create_app(db=DatabaseManager(":memory:")))
    ref = client.get("/api/economy/overview?source=tr_macro").json()
    assert not ref["live"] and all(x["provenance"] == "reference" for x in ref["kpis"])
    assert len(client.get("/api/economy/overview?range=1A").json()["labels"]) == 1
    assert len(client.get("/api/economy/overview?range=6A").json()["labels"]) == 3
    empty = client.get("/api/economy/overview?source=indices").json()
    assert not empty["kpis"] and not empty["series_a"]["values"]
    assert client.post("/api/plugins/test", json={"plugin_id": "tcmb"}).json()["verification"] == "fixture"
    assert client.post("/api/economy/analyze", json={"prompt":"risk","context":"not"}).json()["mode"] == "rule_based"
    monkeypatch.delenv("GOKBORU_TEST_MODE", raising=False)
    monkeypatch.setenv("TCMB_EVDS_API_KEY", "test-placeholder")
    monkeypatch.setattr(routes, "_fetch_live_evds_usdtry", AsyncMock(return_value=42.0))
    partial = client.get("/api/economy/overview?source=tr_macro").json()
    assert not partial["live"] and partial["partial_live"]
    assert [x["provenance"] for x in partial["kpis"]] == ["reference","reference","provider"]
    assert partial["series_a"]["provenance"] == "reference"
    routes._CACHE.clear()
