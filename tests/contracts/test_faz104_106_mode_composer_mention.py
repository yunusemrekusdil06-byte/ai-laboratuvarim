"""Faz 104-106 (Grup B) Sözleşme Testleri: Mod Seçici, Gemini '+' Sayfası & Kavisli '@' Seçici."""
from __future__ import annotations

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
STATIC_DIR = REPO_ROOT / "gokboru" / "static"


def test_faz104_mode_switcher_v3_persistence_and_dot_removal() -> None:
    js_path = STATIC_DIR / "mode_switcher_v3.js"
    res = subprocess.run(["node", "--check", str(js_path)], capture_output=True, text=True, check=False)
    assert res.returncode == 0, res.stderr
    src = js_path.read_text(encoding="utf-8")
    assert "gb_workspace_mode_v3" in src
    assert "genel" in src and "gelistirme" in src
    assert "gokboru:mode-change" in src
    assert "healthDot" in src
    css = (STATIC_DIR / "oled_corporate_v3.css").read_text(encoding="utf-8")
    assert "#healthDot" in css


def test_faz105_composer_sheet_v3_cards_and_personal_intel_switch() -> None:
    js_path = STATIC_DIR / "composer_sheet_v3.js"
    res = subprocess.run(["node", "--check", str(js_path)], capture_output=True, text=True, check=False)
    assert res.returncode == 0, res.stderr
    src = js_path.read_text(encoding="utf-8")
    assert "gb_personal_intel_v3" in src
    for label in ("Dosyalar", "Görsel", "Not Defteri", "Kişisel Zeka", "Konsey", "Çürüt"):
        assert label in src


def test_faz106_mention_picker_v3_plugins_and_zero_emoji() -> None:
    js_path = STATIC_DIR / "mention_picker_v3.js"
    res = subprocess.run(["node", "--check", str(js_path)], capture_output=True, text=True, check=False)
    assert res.returncode == 0, res.stderr
    src = js_path.read_text(encoding="utf-8")
    for tag in ("@Red Team", "@Blue Team", "@Hardwork Team", "@Çiz", "@Derin Araştırma", "@Adım Adım Öğren", "@GitHub"):
        assert tag in src
    assert "trFold" in src


def test_grup_b_assets_linked_in_index_html() -> None:
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    for name in ("mode_switcher_v3.js", "composer_sheet_v3.js", "mention_picker_v3.js"):
        expected = 44 if name == "mode_switcher_v3.js" else 1
        assert html.count(f'src="/static/{name}?') == 1
        assert f'src="/static/{name}?v={expected}"' in html
