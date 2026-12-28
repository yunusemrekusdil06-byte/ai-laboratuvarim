"""DESIGN-01 Faz 1: Saf OLED Ana Ekran, Temiz Sol Menü, 5 Satırlık '+' Menüsü Sözleşme Testi."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "gokboru" / "static"

RAW_EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")


def test_design01_faz1_assets_exist_and_js_syntax_clean() -> None:
    css_path = STATIC / "design01_faz1.css"
    js_path = STATIC / "design01_faz1.js"
    assert css_path.is_file(), "design01_faz1.css eksik"
    assert js_path.is_file(), "design01_faz1.js eksik"

    res = subprocess.run(["node", "--check", str(js_path)], capture_output=True, text=True)
    assert res.returncode == 0, f"JS sözdizimi hatası: {res.stderr}"

    js_src = js_path.read_text(encoding="utf-8")
    assert not RAW_EMOJI_RE.search(js_src), "design01_faz1.js içinde ham emoji bulundu"


def test_design01_faz1_contract_elements_present() -> None:
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    js_src = (STATIC / "design01_faz1.js").read_text(encoding="utf-8")
    css_src = (STATIC / "design01_faz1.css").read_text(encoding="utf-8")

    # Cache busting & asset wiring
    assert '/static/glass_v4.css?v=50' in html
    assert '/static/glass_ui_v4.js?v=50' in html
    assert '/static/design01_faz1.css?v=4' in html
    assert '/static/design01_faz1.js?v=3' in html

    # Welcome screen: single metallic G + "Bugün ne yapıyoruz?"
    assert "/static/splash_assets/gokboru_shape_transparent.webp" in html
    assert "Bugün ne yapıyoruz?" in html
    assert "Bugün ne yapıyoruz?" not in js_src

    # Clean sidebar navigation targets (separate pages for Faz 2)
    for target in ["/not-defteri", "/eklentiler", "/veri-ekonomi"]:
        assert target in js_src, f"Eksik sol menü rotası: {target}"
    for label in ["Not Defteri", "Kitaplık", "Eklentiler", "Veri ve Ekonomi", "Genel Mod", "Geliştirici Mod", "SON SOHBETLER", "Ayarlar"]:
        assert label in js_src, f"Eksik sol menü etiketi: {label}"

    # 5-row vertical glass '+' menu without @web/@tcmb clutter
    for item in ["Fotoğraflar", "Kamera", "Dosyalar", "Drive", "Doküman"]:
        assert item in js_src, f"Eksik '+' menü satırı: {item}"
    for forbidden in ["@web", "@tcmb", "@fred", "@grafik", "@pdf"]:
        assert forbidden not in js_src, f"İstenmeyen '+' menü kalabalığı: {forbidden}"

    # D5 tier selector preserved & pure OLED background
    assert "tierMenuWrapper" in html
    assert "tierMenuWrapper" in js_src
    assert "--d01-bg: #000000" in css_src
    assert "Yunus Emre Kuşdil" in (STATIC / "glass_ui_v4.js").read_text(encoding="utf-8")

    assert 'html[data-theme="light"]' in css_src
    assert "#gbModeSwitcherV3" in css_src
    assert (STATIC / "splash_assets" / "gokboru_shape_transparent.webp").is_file()
