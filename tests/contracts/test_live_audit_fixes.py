"""Canlı Tarayıcı Denetimi (Live Audit) 6 Gerçek Hata Düzeltme Kontrat Testleri."""

from __future__ import annotations

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
GOKBORU_DIR = REPO_ROOT / "gokboru"
if str(GOKBORU_DIR) not in sys.path:
    sys.path.insert(0, str(GOKBORU_DIR))

from app.econ_templates import (
    build_template_matplotlib_code,
    detect_econ_template,
    extract_template_params,
    verify_template_with_sympy,
)
from app.google_auth import _get_oauth_config


def test_cournot_nash_template_detects_verifies_and_renders_real_png(tmp_path):
    """Nash / Neş / Cournot dengesi SymPy ile doğrulanır ve iki ayrı eğri + pozitif eksenle PNG üretir."""
    assert detect_econ_template("bana bir neş dengesi grafiği çiz") == "cournot_nash"
    assert detect_econ_template("Cournot düopolü tepki eğrileri ve Nash dengesi") == "cournot_nash"

    params = extract_template_params("cournot_nash", "bana bir neş dengesi grafiği çiz")
    proof = verify_template_with_sympy("cournot_nash", params)
    assert proof["verified"] is True
    assert proof["q1_star"] == 15.0
    assert proof["q2_star"] == 15.0
    assert proof["P_star"] == 60.0
    assert proof["pi_star"] == 450.0

    code = build_template_matplotlib_code("cournot_nash", params, proof)
    assert "ax.set_xlim(0," in code
    assert "ax.set_ylim(0," in code
    assert "#2563EB" in code and "#DC2626" in code  # İki ayrı renkli tepki eğrisi

    out_png = tmp_path / "cournot_nash.png"
    ns: dict = {}
    exec(
        "import matplotlib\nmatplotlib.use('Agg')\n" + code + f"\nplt.savefig({str(out_png)!r}, bbox_inches='tight')\nplt.close('all')\n",
        ns,
    )
    assert out_png.exists() and out_png.stat().st_size > 15_000


def test_mention_menu_code_canvas_and_ui_have_no_transparent_missing_tailwind_bugs():
    """@ menüsü ve Kod Canvas'ı eksik statik Tailwind sınıflarına dayanmaz; click-through engellenir."""
    mp = (GOKBORU_DIR / "static" / "mention_plugins.js").read_text(encoding="utf-8")
    cc = (GOKBORU_DIR / "static" / "code_canvas.js").read_text(encoding="utf-8")
    css = (GOKBORU_DIR / "static" / "theme_v8.css").read_text(encoding="utf-8")
    idx = (GOKBORU_DIR / "static" / "index.html").read_text(encoding="utf-8")

    # @ menüsü opak arka plan, yüksek z-index ve click-through engeli
    assert "menu.style.zIndex = '9999'" in mp
    assert "menu.style.backgroundColor = '#0d121d'" in mp
    assert "stopPropagation()" in mp
    assert "pointerdown" in mp
    assert "#gokboruMentionPluginMenu" in css

    # Kod Canvas sabit arka plan ve yükseklik
    assert "height:88vh;background:#0b0f17" in cc
    assert "modal.style.zIndex = '9998'" in cc

    # Not Defteri otomatik varsayılan defter + Splash z-index
    assert "Genel Notlar" in idx
    assert 'id="splashScreen" style="z-index:9999;background:#080a0f;"' in idx


def test_google_auth_accepts_both_oauth_and_short_env_names(monkeypatch):
    """Google OAuth yapılandırması hem GOOGLE_OAUTH_* hem kısa GOOGLE_* adlarını kabul eder."""
    monkeypatch.delenv("GOOGLE_OAUTH_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_OAUTH_CLIENT_SECRET", raising=False)
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "cid-short")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "csec-short")
    cfg = _get_oauth_config()
    assert cfg["client_id"] == "cid-short"
    assert cfg["client_secret"] == "csec-short"


def test_zero_missing_arbitrary_tailwind_classes_across_entire_frontend():
    """Kalıcı mimari kapı: gokboru/static içindeki hiçbir JS/HTML dosyası tanımsız [...] CSS sınıfı kullanamaz."""
    import re
    all_css = (
        (GOKBORU_DIR / "static" / "vendor_tailwind.css").read_text(encoding="utf-8")
        + "\n"
        + (GOKBORU_DIR / "static" / "theme_v8.css").read_text(encoding="utf-8")
    )
    missing_report = {}
    static_dir = GOKBORU_DIR / "static"
    for fp in sorted(static_dir.glob("*.js")) + [static_dir / "index.html"]:
        text = fp.read_text(encoding="utf-8")
        arb = set(re.findall(r"\b(?:bg|text|border|z|h|w|max-h|min-h|max-w|min-w|from|via|to|tracking)-\[[^\]]+\](?:/\d+)?", text))
        missing = []
        for cls in sorted(arb):
            esc = cls.replace("[", r"\[").replace("]", r"\]").replace("/", r"\/").replace("#", r"\#").replace(".", r"\.").replace("%", r"\%").replace("(", r"\(").replace(")", r"\)")
            if esc not in all_css:
                missing.append(cls)
        if missing:
            missing_report[fp.name] = missing
    assert missing_report == {}, f"Tanımsız statik CSS sınıfları tespit edildi: {missing_report}"
