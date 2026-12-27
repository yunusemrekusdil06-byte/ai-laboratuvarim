"""
GÖKBÖRÜ AI — Blok G (Faz 27–30) Yönetici Salt-Okunur Canlı Kod Farkındalığı,
Sandbox Yama Önerisi & GitHub Dal / PR Köprüsü Sözleşme Testleri
"""
from __future__ import annotations

import io
import json
import sys
import urllib.error
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
GOKBORU_DIR = REPO_ROOT / "gokboru"
if str(GOKBORU_DIR) not in sys.path:
    sys.path.insert(0, str(GOKBORU_DIR))

from app import google_auth, self_code_bridge  # noqa: E402
from app.db import DatabaseManager  # noqa: E402
from app.main import create_app  # noqa: E402


# ---------------------------------------------------------------------------
# FAZ 27: Yönetici Salt-Okunur Canlı Kod Manifesti, Arama & RBAC
# ---------------------------------------------------------------------------
def _login_admin(client, monkeypatch):
    monkeypatch.setenv("GOKBORU_ADMIN_EMAILS", "admin@example.invalid")
    cookie = google_auth.sign_session_token(dict(profile_id="yunus", email="admin@example.invalid", is_admin=True))
    client.cookies.set(google_auth.SESSION_COOKIE_NAME, cookie)


def test_faz27_admin_readonly_code_manifest_search_and_rbac(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("GOKBORU_SESSION_SECRET", "blokg-secret-key-999")
    db = DatabaseManager(tmp_path / "faz27.db")
    guest = db.create_user(name="Konuk Kullanıcı", user_id="guest_faz27", is_admin=False)
    app = create_app(db=db)
    client = TestClient(app)

    # Anonymous and signed-in administrator are distinct clients.
    assert client.get("/api/admin/code/manifest").status_code == 403
    _login_admin(client, monkeypatch)
    m_res = client.get("/api/admin/code/manifest")
    assert m_res.status_code == 200
    m_data = m_res.json()
    assert m_data["read_only"] is True
    assert m_data["file_count"] >= 20
    paths = [f["path"] for f in m_data["files"]]
    assert all(".env" not in p and not p.endswith(".db") for p in paths)
    assert "app/self_code_bridge.py" in paths

    s_res = client.get("/api/admin/code/search", params={"q": "build_live_code_manifest"})
    assert s_res.status_code == 200
    assert s_res.json()["count"] >= 1

    client.cookies.clear()
    # 2. Normal kullanıcı (hem query ile hem imzalı çerezle) -> HTTP 403
    assert client.get("/api/admin/code/manifest", params={"requester_profile_id": guest["id"]}).status_code == 403
    assert client.get("/api/admin/code/search", params={"q": "def ", "requester_profile_id": guest["id"]}).status_code == 403

    guest_cookie = google_auth.sign_session_token({"profile_id": guest["id"], "is_admin": False})
    client.cookies.set(google_auth.SESSION_COOKIE_NAME, guest_cookie)
    assert client.get("/api/admin/code/manifest", params={"requester_profile_id": "yunus"}).status_code == 403


# ---------------------------------------------------------------------------
# FAZ 28: AST Doğrulamalı Sandbox Yama Önerisi (Canlı Dosyaya Yazmaz)
# ---------------------------------------------------------------------------
def test_faz28_sandbox_patch_proposal_validates_ast_and_never_mutates_live(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "faz28.db")
    app = create_app(db=db)
    client = TestClient(app)

    target_file = GOKBORU_DIR / "app" / "self_code_bridge.py"
    original_content = target_file.read_text(encoding="utf-8")

    # 1. Bozuk Python sözdizimi -> ast_syntax aşamasında reddedilmeli
    bad_res = client.post(
        "/api/admin/code/propose-patch",
        json={"filename": "self_code_bridge.py", "new_content": "def bozuk(:\n    pass\n", "apply_if_valid": True},
    )
    assert bad_res.status_code == 200
    assert bad_res.json()["ok"] is False
    assert bad_res.json()["stage"] == "ast_syntax"

    # 2. Geçerli değişiklik -> unified diff üretir, applied=False, canlı dosya değişmez
    modified = original_content + "\n# faz28_test_marker\n"
    ok_res = client.post(
        "/api/admin/code/propose-patch",
        json={"filename": "self_code_bridge.py", "new_content": modified, "apply_if_valid": True},
    )
    assert ok_res.status_code == 200
    pdata = ok_res.json()
    assert pdata["ok"] is True
    assert pdata["applied"] is False
    assert pdata["added_lines"] >= 1
    assert "+# faz28_test_marker" in pdata["unified_diff"]
    assert target_file.read_text(encoding="utf-8") == original_content


# ---------------------------------------------------------------------------
# FAZ 29-30: GitHub Dal / Taslak PR Köprüsü (Sıfır Auto-Merge & Korumalı Dal Engeli)
# ---------------------------------------------------------------------------
def test_faz29_30_github_pr_bridge_guards_and_mocked_flow(tmp_path: Path, monkeypatch) -> None:
    db = DatabaseManager(tmp_path / "faz29.db")
    app = create_app(db=db)
    client = TestClient(app)

    assert client.post("/api/admin/code/github-pr", json={"dry_run": True}).status_code == 403
    _login_admin(client, monkeypatch)
    # 1. Korumalı dallara (main, deploy/render-live) doğrudan PR dalı açılamaz -> HTTP 400
    for protected in ("main", "master", "deploy/render-live"):
        res = client.post(
            "/api/admin/code/github-pr",
            json={
                "branch_name": protected,
                "title": "Test",
                "body": "Detay",
                "file_changes": [{"path": "gokboru/app/self_code_bridge.py", "content": "x = 1\n"}],
                "dry_run": True,
            },
        )
        assert res.status_code == 400

    # 2. .env veya .db dosyası değişikliği engellenmeli -> HTTP 400
    res_env = client.post(
        "/api/admin/code/github-pr",
        json={
            "branch_name": "auto/test-fix",
            "title": "Gizli dosya denemesi",
            "body": "",
            "file_changes": [{"path": ".env", "content": "SECRET=1"}],
            "dry_run": True,
        },
    )
    assert res_env.status_code == 400

    # 3. Geçerli dry_run önizleme -> draft=True, auto_merge=False
    res_dry = client.post(
        "/api/admin/code/github-pr",
        json={
            "branch_name": "auto/faz29-bridge-check",
            "title": "feat: örnek taslak PR",
            "body": "Blue Team doğrulamalı öneri",
            "file_changes": [{"path": "gokboru/app/demo_ok.py", "content": "def ok():\n    return True\n"}],
            "dry_run": True,
        },
    )
    assert res_dry.status_code == 200
    d = res_dry.json()
    assert d["ok"] is True and d["dry_run"] is True and d["draft"] is True and d["auto_merge"] is False

    # 4. Canlı GitHub API akışı (sahte ağ yanıtıyla) + draft=True + token maskeleme
    calls: list[tuple[str, str]] = []

    class FakeResp:
        def __init__(self, obj):
            self._raw = json.dumps(obj).encode("utf-8")

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return self._raw

    def fake_urlopen(req, timeout=10.0):
        calls.append((req.get_method(), req.full_url))
        if req.full_url.endswith("/git/ref/heads/main"):
            return FakeResp({"object": {"sha": "abc1234567890"}})
        if req.full_url.endswith("/git/refs"):
            return FakeResp({"ref": "refs/heads/auto/faz30-live"})
        if "/contents/" in req.full_url:
            return FakeResp({"commit": {"sha": "def9876543210"}})
        if req.full_url.endswith("/pulls"):
            body_json = json.loads(req.data.decode("utf-8"))
            assert body_json["draft"] is True
            return FakeResp({"number": 42, "html_url": "https://github.com/yunusemrekusdil06-byte/ai-laboratuvarim/pull/42"})
        raise AssertionError(f"Beklenmeyen GitHub URL: {req.full_url}")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    live_out = self_code_bridge.create_github_pr_proposal(
        branch_name="auto/faz30-live",
        title="feat: canlı PR testi",
        body="Açıklama",
        file_changes=[{"path": "gokboru/app/demo_ok.py", "content": "x = 42\n"}],
        github_token="ghp_FakeSecretToken123456789",
        dry_run=False,
    )
    assert live_out["ok"] is True and live_out["draft"] is True and live_out["auto_merge"] is False
    assert live_out["pr_number"] == 42
    assert len(calls) == 4

    # 5. Token hata mesajında asla sızmamalı
    def fail_gh(req, timeout=10.0):
        raise urllib.error.HTTPError(
            req.full_url, 401, "Unauthorized", hdrs=None, fp=io.BytesIO(b"bad token ghp_FakeSecretToken123456789")
        )

    monkeypatch.setattr("urllib.request.urlopen", fail_gh)
    with pytest.raises(RuntimeError) as exc_info:
        self_code_bridge.create_github_pr_proposal(
            branch_name="auto/faz30-err",
            title="Hata testi",
            body="",
            file_changes=[{"path": "gokboru/app/demo_ok.py", "content": "x = 1\n"}],
            github_token="ghp_FakeSecretToken123456789",
            dry_run=False,
        )
    assert "ghp_FakeSecretToken123456789" not in str(exc_info.value)
    assert "REDACTED" in str(exc_info.value)
