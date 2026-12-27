"""
GÖKBÖRÜ AI — Blok F (Faz 22–26) Google OAuth2, Kullanıcı İzolasyonu, Yönetici RBAC & Ücretsiz Google API Testleri
- Faz 22: /auth/google/login, /auth/callback CSRF state, imzalı HttpOnly oturum çerezi, /auth/me, /auth/logout
- Faz 23: Google kullanıcıları için otomatik izole profil (g_<hash>) ve yönetici eşleştirme
- Faz 24: Yönetici RBAC koruması (oturumlu normal kullanıcı ?requester_profile_id=yunus ile yetki yükseltemez -> 403)
- Faz 25: 8 ücretsiz Google Bilgi API'si & anahtar maskeleme (secret scrubbing)
- Faz 26: 11 ücretsiz Workspace OAuth2 API'si, @gmail/@drive/@takvim eklentileri ve google_auth_ui.js
"""
from __future__ import annotations

import io
import json
import subprocess
import sys
import urllib.error
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
GOKBORU_DIR = REPO_ROOT / "gokboru"
if str(GOKBORU_DIR) not in sys.path:
    sys.path.insert(0, str(GOKBORU_DIR))

from app import google_apis_free, google_auth  # noqa: E402
from app.agent_core import parse_slash_command  # noqa: E402
from app.db import DatabaseManager  # noqa: E402
from app.main import create_app  # noqa: E402


# ---------------------------------------------------------------------------
# FAZ 22-24: OAuth2 Akışı, İzole Profil Oluşturma & Yönetici RBAC
# ---------------------------------------------------------------------------
def test_faz22_23_24_google_oauth_isolation_and_admin_rbac(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_ID", "900069276205-fake.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_SECRET", "GOCSPX-fake-test-secret")
    monkeypatch.setenv("GOOGLE_OAUTH_REDIRECT_URI", "https://gokboru-ai.onrender.com/auth/callback")
    monkeypatch.setenv("GOKBORU_SESSION_SECRET", "test-session-secret-0123456789")
    monkeypatch.setenv("GOKBORU_ADMIN_EMAILS", "yunusemrekusdil06@gmail.com")

    db = DatabaseManager(tmp_path / "faz22_oauth.db")
    app = create_app(db=db)
    client = TestClient(app)

    # 1. Giriş yapılmamış /auth/me
    me0 = client.get("/auth/me")
    assert me0.status_code == 200
    assert me0.json()["authenticated"] is False
    assert me0.json()["oauth_configured"] is True
    assert me0.json()["redirect_uri"] == "https://gokboru-ai.onrender.com/auth/callback"

    # 2. /auth/google/login -> Google consent yönlendirmesi + state çerezi
    login_res = client.get("/auth/google/login", follow_redirects=False)
    assert login_res.status_code == 302
    loc = login_res.headers["location"]
    assert "accounts.google.com/o/oauth2/v2/auth" in loc
    state_cookie = login_res.cookies.get(google_auth.STATE_COOKIE_NAME)
    assert state_cookie

    # 3. Yanlış state ile /auth/callback -> HTTP 400 (CSRF koruması)
    bad_cb = client.get("/auth/callback", params={"code": "fake_code", "state": "wrong_state"})
    assert bad_cb.status_code == 400

    # 4. Normal Google kullanıcısı callback -> otomatik izole profil + oturum çerezi
    monkeypatch.setattr(
        google_auth,
        "exchange_code_for_tokens",
        lambda code, redirect_uri: {
            "access_token": "ya29.fake_user_token",
            "expires_in": 3600,
            "scope": "openid email profile",
        },
    )
    monkeypatch.setattr(
        google_auth,
        "fetch_google_userinfo",
        lambda tok: {
            "sub": "google-sub-normal-001",
            "email": "misafir@example.com",
            "name": "Misafir Öğrenci",
            "picture": "https://example.com/p.png",
        },
    )

    cb_res = client.get(
        "/auth/callback",
        params={"code": "valid_code", "state": state_cookie},
        follow_redirects=False,
    )
    assert cb_res.status_code == 302
    assert google_auth.SESSION_COOKIE_NAME in cb_res.cookies

    me_user = client.get("/auth/me").json()
    assert me_user["authenticated"] is True
    assert me_user["workspace_connected"] is False
    assert me_user["email"] == "misafir@example.com"
    assert me_user["is_admin"] is False
    assert me_user["profile_id"].startswith("g_")

    # 5. RBAC YETKİ YÜKSELTME ENGELİ: Normal kullanıcı ?requester_profile_id=yunus gönderse bile 403!
    r_tel = client.get("/api/admin/telemetry/report", params={"requester_profile_id": "yunus"})
    assert r_tel.status_code == 403
    r_sc = client.get("/api/self-code", params={"requester_profile_id": "yunus"})
    assert r_sc.status_code == 403

    # 6. Çıkış (/auth/logout)
    lo = client.post("/auth/logout")
    assert lo.status_code == 200
    assert client.get("/auth/me").json()["authenticated"] is False

    # 7. Yönetici (Yunus Bey) girişi -> admin profili + /api/self-code ve /api/admin/telemetry/report 200 OK
    login_admin = client.get("/auth/google/login", params={"workspace": "true"}, follow_redirects=False)
    admin_state = login_admin.cookies.get(google_auth.STATE_COOKIE_NAME)
    monkeypatch.setattr(
        google_auth,
        "exchange_code_for_tokens",
        lambda code, redirect_uri: {
            "access_token": "ya29.fake_admin_ws_token",
            "expires_in": 3600,
            "scope": "openid email profile https://www.googleapis.com/auth/drive.file",
        },
    )
    monkeypatch.setattr(
        google_auth,
        "fetch_google_userinfo",
        lambda tok: {
            "sub": "google-sub-yunus-admin",
            "email": "yunusemrekusdil06@gmail.com",
            "name": "Yunus Emre Kuşdil",
        },
    )
    cb_admin = client.get("/auth/callback", params={"code": "admin_code", "state": admin_state}, follow_redirects=False)
    assert cb_admin.status_code == 302

    me_admin = client.get("/auth/me").json()
    assert me_admin["is_admin"] is True
    assert me_admin["workspace_connected"] is True
    assert client.get("/api/self-code").status_code == 200
    assert client.get("/api/admin/telemetry/report").status_code == 200


# ---------------------------------------------------------------------------
# FAZ 25-26: 8 Ücretsiz Google Bilgi API'si + 11 Workspace API + Ön Yüz
# ---------------------------------------------------------------------------
def test_faz25_26_google_free_apis_workspace_and_ui(tmp_path: Path, monkeypatch) -> None:
    # 1. /api/google/status tüm 8 standart + 11 Workspace API'yi bildirmeli
    monkeypatch.setenv("GOOGLE_CLOUD_API_KEY", "AIzaFakeSecretKeyForScrubTest999")
    db = DatabaseManager(tmp_path / "faz25_apis.db")
    app = create_app(db=db)
    client = TestClient(app)

    st = client.get("/api/google/status")
    assert st.status_code == 200
    data = st.json()
    assert data["standard_apis_ready"] is True
    assert data["standard_apis_count"] == 8
    assert data["workspace_apis_count"] == 11

    # 2. Hata durumunda API anahtarı asla sızmamalı (secret scrubbing)
    def fail_403(req, timeout=8.0):
        raise urllib.error.HTTPError(
            req.full_url, 403, "Forbidden", hdrs=None, fp=io.BytesIO(b'{"error":"key=AIzaFakeSecretKeyForScrubTest999"}')
        )

    monkeypatch.setattr("urllib.request.urlopen", fail_403)
    with pytest.raises(RuntimeError) as exc_info:
        google_apis_free.search_google_books("iktisat", api_key="AIzaFakeSecretKeyForScrubTest999")
    assert "AIzaFakeSecretKeyForScrubTest999" not in str(exc_info.value)
    assert "REDACTED" in str(exc_info.value)

    # 3. Workspace API token olmadan PermissionError vermeli
    with pytest.raises(PermissionError):
        google_apis_free.list_gmail_messages("")
    with pytest.raises(PermissionError):
        google_apis_free.search_drive_files("")
    with pytest.raises(PermissionError):
        google_apis_free.list_calendar_events("")

    # 4. @gmail, @drive, @takvim ayrıştırıcı ve google_auth_ui.js sözdizimi
    _, _, forced_g, _ = parse_slash_command("@gmail son faturaları özetle")
    assert forced_g.get("google_workspace") is True

    js_path = GOKBORU_DIR / "static" / "google_auth_ui.js"
    proc = subprocess.run(["node", "--check", str(js_path)], capture_output=True, text=True)
    assert proc.returncode == 0, f"google_auth_ui.js sözdizimi hatası: {proc.stderr}"
    html = (GOKBORU_DIR / "static" / "index.html").read_text(encoding="utf-8")
    assert "/static/google_auth_ui.js" in html
