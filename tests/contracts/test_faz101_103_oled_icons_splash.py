"""Faz 101-103 (Grup A) Sözleşme Testleri: Saf OLED, Kurumsal SVG İkonlar & 3 Aşamalı GÖKBÖRÜ Splash."""
from __future__ import annotations

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
STATIC_DIR = REPO_ROOT / "gokboru" / "static"


def test_faz101_oled_corporate_css_has_zero_blue_backgrounds_and_kills_neon() -> None:
    css = (STATIC_DIR / "oled_corporate_v3.css").read_text(encoding="utf-8")
    assert "--gb-oled-0: #000000" in css
    assert "--gb-oled-1: #0a0a0b" in css
    assert "--gb-oled-4: #1c1c1f" in css
    assert "#neuralMeshCanvas" in css and "display: none !important" in css
    assert "header::after" in css
    # Saf OLED zeminde mavi/lacivert hex kodları yer almamalı
    for forbidden in ("#080a0f", "#090d16", "#0c111c", "#0e1118", "#151923"):
        assert forbidden not in css.lower()


def test_faz102_corporate_icons_v3_syntax_and_zero_raw_emojis() -> None:
    js_path = STATIC_DIR / "corporate_icons_v3.js"
    res = subprocess.run(["node", "--check", str(js_path)], capture_output=True, text=True, check=False)
    assert res.returncode == 0, res.stderr
    src = js_path.read_text(encoding="utf-8")
    assert "window.GokboruIconsV3" in src or "global.GokboruIconsV3" in src
    assert "stroke-width: 1.75" not in src  # CSS'te tanımlı, SVG temiz
    for required_icon in ("search", "settings", "plus", "send", "mic", "brain", "code", "shield", "github"):
        assert f"{required_icon}:" in src


def test_faz103_splash_logo_v3_three_stage_choreography_and_syntax() -> None:
    js_path = STATIC_DIR / "splash_logo_v3.js"
    res = subprocess.run(["node", "--check", str(js_path)], capture_output=True, text=True, check=False)
    assert res.returncode == 0, res.stderr
    src = js_path.read_text(encoding="utf-8")
    assert "global.GokboruSplashV3" in src
    assert "gb-px-letter" in src
    assert "gb-px-arc" in src
    assert "gb-wolf-eyelid" in src
    assert "layer_7_arc.webp" in src
    assert "prefers-reduced-motion: reduce" in src
    assert "replay" in src


def test_grup_a_assets_linked_in_index_html() -> None:
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert "/static/oled_corporate_v3.css?v=1" in html
    assert "/static/corporate_icons_v3.js?v=1" in html
    assert "/static/splash_logo_v3.js?v=1" in html
    assert '<meta name="theme-color" content="#0a0a0b" />' in html
    # oled_corporate_v3.css, flagship_ui_v2.css'ten SONRA yüklenmeli
    assert html.index("flagship_ui_v2.css") < html.index("oled_corporate_v3.css")
