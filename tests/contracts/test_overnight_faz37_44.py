"""
GÖKBÖRÜ AI — Gece Otonom Sprint (Faz 37–44) Sözleşme ve Gerçek Çalıştırma Testleri
"""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
GOKBORU_DIR = ROOT / "gokboru"
if str(GOKBORU_DIR) not in sys.path:
    sys.path.insert(0, str(GOKBORU_DIR))

from app.agent_core import _EXPLICIT_CHART_REQUEST_RE
from app.chart_studio import _run_scientific_sandbox
from app.db import DatabaseManager
from app.econ_templates import (
    build_template_matplotlib_code,
    detect_econ_template,
    extract_template_params,
    verify_template_with_sympy,
)
from app.google_auth import build_google_auth_router, sanitize_redirect_uri


def test_faz37_deterministic_matplotlib_auto_healer_fixes_clipped_curve() -> None:
    clipped_code = """
import numpy as np
import matplotlib.pyplot as plt
fig, ax = plt.subplots(figsize=(7.2, 5.0), dpi=180)
x = np.linspace(1, 10, 220)
y = 20.0 + 1.5 * (x - 5.0) ** 2
ax.plot(x, y, label='SAC_1')
ax.set_xlim(1, 10)
ax.set_ylim(0, 30)
ax.set_title('Auto-Healer Testi')
ax.legend(loc='upper right')
"""
    res = _run_scientific_sandbox(clipped_code)
    assert res["ok"], f"Sandbox failed: {res.get('stderr')}"
    assert res.get("plots"), "PNG grafik üretilmedi"
    issues = res.get("geometry_issues") or []
    assert not any("CLIPPED_CURVE" in item for item in issues), f"Auto-Healer CLIPPED_CURVE onaramadı: {issues}"


def test_faz38_parametric_edgeworth_and_lac_envelope_real_render() -> None:
    ew_prompt = (
        "Toplam X=100, Y=100 olan ekonomide U_A = X_A^0.5 Y_A^0.5 ve "
        "U_B = X_B^0.3 Y_B^0.7 için ω=(20, 80) başlangıç donanımıyla Edgeworth kutusu çiz."
    )
    assert detect_econ_template(ew_prompt) == "edgeworth"
    ew_params = extract_template_params("edgeworth", ew_prompt)
    assert ew_params["Wx"] == 100.0
    assert ew_params["Wy"] == 100.0
    assert ew_params["alpha"] == 0.5
    assert ew_params["beta"] == 0.3
    assert ew_params["wx_a"] == 20.0
    assert ew_params["wy_a"] == 80.0
    ew_proof = verify_template_with_sympy("edgeworth", ew_params)
    ew_code = build_template_matplotlib_code("edgeworth", ew_params, ew_proof)
    assert "ax.twiny()" in ew_code and "ax.twinx()" in ew_code
    assert "fill_between" in ew_code
    ew_res = _run_scientific_sandbox(ew_code)
    assert ew_res["ok"] and ew_res.get("plots")
    assert not (ew_res.get("geometry_issues") or []), f"Edgeworth geom issues: {ew_res.get('geometry_issues')}"

    lac_prompt = (
        "5 farklı tesis boyutu için U-şekilli SAC eğrilerini ve alttan teğet geçen "
        "Uzun Dönem Ortalama Maliyet (LAC) zarf eğrisini 3 ölçek bölgesiyle çiz."
    )
    assert detect_econ_template(lac_prompt) == "lac_envelope"
    lac_params = extract_template_params("lac_envelope", lac_prompt)
    lac_proof = verify_template_with_sympy("lac_envelope", lac_params)
    assert lac_proof["verified"] and len(lac_proof["tangency_pts"]) == 5
    lac_code = build_template_matplotlib_code("lac_envelope", lac_params, lac_proof)
    lac_res = _run_scientific_sandbox(lac_code)
    assert lac_res["ok"] and lac_res.get("plots")
    assert not (lac_res.get("geometry_issues") or []), f"LAC geom issues: {lac_res.get('geometry_issues')}"


def test_faz39_chart_regex_thinking_budget_and_anti_hallucination() -> None:
    for q in (
        "Yani bunu çok beğenmedim. Biraz daha zor bir şey çizebilirsin bence",
        "5 tesis için LAC zarf eğrisi çizer misin",
        "Bunu görselleştir",
        "Giffen malı için Slutsky ayrıştırmasını çizsene",
    ):
        assert _EXPLICIT_CHART_REQUEST_RE.search(q), f"Grafik tetikleyici eşleşmedi: {q}"

    agent_src = (GOKBORU_DIR / "app" / "agent_core.py").read_text(encoding="utf-8")
    assert "DÜŞÜNME BÜTÇESİ ODAK KURALI" in agent_src
    assert "KRİTİK GÖRSEL KİLİDİ (HALÜSİNASYON ENGELİ)" in agent_src


def test_faz40_oauth_markdown_sanitizer_and_local_email_password_auth(tmp_path: Path) -> None:
    dirty = "[https://gokboru-ai.onrender.com/auth/callback](https://gokboru-ai.onrender.com/auth/callback)"
    assert sanitize_redirect_uri(dirty) == "https://gokboru-ai.onrender.com/auth/callback"
    assert sanitize_redirect_uri("  'https://gokboru-ai.onrender.com/auth/callback'  ") == "https://gokboru-ai.onrender.com/auth/callback"

    db = DatabaseManager(db_path=tmp_path / "auth_test.db")
    app = FastAPI()
    app.include_router(build_google_auth_router(db))
    client = TestClient(app)

    # 1. Başlangıçta oturum kapalı
    me0 = client.get("/auth/me").json()
    assert me0["authenticated"] is False
    assert me0["local_auth_enabled"] is True

    # 2. Yeni kullanıcı kaydı (izole u_ profili)
    reg = client.post(
        "/auth/register",
        json={"name": "Ayşe Yılmaz", "email": "ayse.test@example.com", "password": "GucluSifre123"},
    )
    assert reg.status_code == 200, reg.text
    reg_data = reg.json()
    assert reg_data["authenticated"] is True
    assert reg_data["profile_id"].startswith("u_")
    assert reg_data["is_admin"] is False

    # 3. Aynı e-posta ile tekrar kayıt -> 409
    dup = client.post(
        "/auth/register",
        json={"name": "Ayşe 2", "email": "ayse.test@example.com", "password": "GucluSifre123"},
    )
    assert dup.status_code == 409

    # 4. Oturum çereziyle /auth/me doğrulaması
    me1 = client.get("/auth/me").json()
    assert me1["authenticated"] is True
    assert me1["email"] == "ayse.test@example.com"
    assert me1["profile_id"] == reg_data["profile_id"]

    # 5. Çıkış ve yanlış şifre -> 401
    client.post("/auth/logout")
    bad = client.post("/auth/login", json={"email": "ayse.test@example.com", "password": "YanlisSifre"})
    assert bad.status_code == 401

    # 6. Doğru şifre ile giriş -> 200
    good = client.post("/auth/login", json={"email": "ayse.test@example.com", "password": "GucluSifre123"})
    assert good.status_code == 200
    assert good.json()["profile_id"] == reg_data["profile_id"]


def test_faz41_43_header_auth_modal_no_hardcoded_dev_card_and_cache_bust() -> None:
    html = (GOKBORU_DIR / "static" / "index.html").read_text(encoding="utf-8")
    js = (GOKBORU_DIR / "static" / "google_auth_ui.js").read_text(encoding="utf-8")
    css = (GOKBORU_DIR / "static" / "theme_v8.css").read_text(encoding="utf-8")

    # Sol alt sabit geliştirici profil kartı kaldırılmış olmalı
    assert "Kişisel Hesap • İzole hafıza" not in html
    assert 'id="gbHeaderAuthHost"' in html
    assert 'href="/static/theme_v8.css?v=77"' in html
    assert 'src="/static/google_auth_ui.js?v=45"' in html
    assert 'src="/static/mention_plugins.js?v=2"' in html
    assert "gb-tts-stop-btn hidden" in html
    assert "Genel Notlar" in html

    # Üst çubuk Giriş Yap & modal desteği
    assert "gbHeaderLoginBtn" in js
    assert "/auth/register" in js
    assert "/auth/login" in js
    assert "/auth/google/login" in js
    assert ".gb-auth-modal" in css
    assert ".gb-auth-header-btn" in css
