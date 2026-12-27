"""Faz 107-108 (Grup C) Sözleşme Testleri: Çerçevesiz Sol Menü & Çift Modlu Sağ Panel."""
from __future__ import annotations

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
STATIC_DIR = REPO_ROOT / "gokboru" / "static"


def test_faz107_sidebar_v3_syntax_and_mode_labels() -> None:
    js_path = STATIC_DIR / "sidebar_v3.js"
    res = subprocess.run(["node", "--check", str(js_path)], capture_output=True, text=True, check=False)
    assert res.returncode == 0, res.stderr
    src = js_path.read_text(encoding="utf-8")
    assert "Akademik Stüdyo" in src
    assert "Geliştirici Kokpiti" in src
    assert "gokboru:mode-change" in src
    assert "gb-sb-search-ico-v3" in src


def test_faz108_dual_panel_v3_sandbox_isolation_and_modes() -> None:
    js_path = STATIC_DIR / "dual_panel_v3.js"
    res = subprocess.run(["node", "--check", str(js_path)], capture_output=True, text=True, check=False)
    assert res.returncode == 0, res.stderr
    src = js_path.read_text(encoding="utf-8")
    assert "Akademik Stüdyo" in src
    assert "Geliştirici Kokpiti" in src
    assert 'sandbox="allow-scripts"' in src
    # Güvenlik kuralı: allow-same-origin kesinlikle allow-scripts ile birleştirilemez
    assert "allow-same-origin" not in src.replace("allow-same-origin YOK", "")
    assert "loadCode" in src


def test_grup_c_assets_linked_in_index_html() -> None:
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert "/static/sidebar_v3.js?v=1" in html
    assert "/static/dual_panel_v3.js?v=2" in html
