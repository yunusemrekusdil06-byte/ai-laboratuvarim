"""Faz 101-110 Tam Kurumsal OLED Tasarım Dönüşümü Final Sertifikasyon Testleri."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
STATIC_DIR = REPO_ROOT / "gokboru" / "static"

V3_JS_FILES = [
    "corporate_icons_v3.js",
    "splash_logo_v3.js",
    "mode_switcher_v3.js",
    "composer_sheet_v3.js",
    "mention_picker_v3.js",
    "sidebar_v3.js",
    "dual_panel_v3.js",
    "settings_customize_v3.js",
]

RAW_EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF]")


def test_faz101_110_all_v3_js_pass_node_check_and_zero_raw_emojis() -> None:
    for name in V3_JS_FILES:
        path = STATIC_DIR / name
        assert path.exists(), f"Eksik v3 dosya: {name}"
        res = subprocess.run(["node", "--check", str(path)], capture_output=True, text=True, check=False)
        assert res.returncode == 0, f"JS sözdizimi hatası ({name}): {res.stderr}"
        src = path.read_text(encoding="utf-8")
        # corporate_icons_v3.js yalnızca eski emojileri temizleyen escape dizileri içerir; ham emoji yok
        assert not RAW_EMOJI_RE.search(src), f"Ham emoji sızıntısı tespit edildi: {name}"


def test_faz109_settings_customize_v3_grouped_cards_and_tr_fold() -> None:
    src = (STATIC_DIR / "settings_customize_v3.js").read_text(encoding="utf-8")
    assert "global.GokboruSettingsV3" in src
    assert "trFold" in src
    for label in ("Özelleştir", "Bellek &amp; Kişisel Zeka", "Çalışma Biçimi", "Eklentiler ve Takımlar"):
        assert label in src


def test_faz110_index_html_loads_all_v3_modules_in_order() -> None:
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert "/static/oled_corporate_v3.css?v=1" in html
    prev_pos = -1
    for name in V3_JS_FILES:
        expected = {"mode_switcher_v3.js": 44, "settings_customize_v3.js": 2, "dual_panel_v3.js": 2}.get(name, 1)
        assert html.count(f'src="/static/{name}?') == 1
        token = f'src="/static/{name}?v={expected}"'
        assert token in html, f"index.html içinde eksik: {token}"
        pos = html.index(token)
        assert pos > prev_pos, f"Yükleme sırası hatalı: {name}"
        prev_pos = pos
