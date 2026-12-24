"""Blok H (Faz 31–36) Kontrat ve 15 Ocak 2027 TÜKSEL Uçtan Uca Stres Testleri.

Kapsam:
- Faz 31: Canlı akış LaTeX motoru (ui_polish.js + renderStreamingLightweight)
- Faz 32: Sol kenar çubuğu tek tık sohbet/defter seçimi ve yarış-güvenli yükleme
- Faz 33: Modern Kişisel Hafıza kategori filtreleri/rozetleri & Not Defteri hızlı not
- Faz 34: DeX / Mobil / Dokunmatik duyarlılık CSS kuralları (theme_v8.css)
- Faz 35–36: 15 Ocak 2027 TÜKSEL çok kullanıcılı izolasyon, RBAC ve uçtan uca stres testi
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
GOKBORU_DIR = REPO_ROOT / "gokboru"
if str(GOKBORU_DIR) not in sys.path:
    sys.path.insert(0, str(GOKBORU_DIR))

from app.db import DatabaseManager
from app.google_auth import provision_google_user, sign_session_token
from app.main import create_app


def test_faz31_streaming_latex_runtime_and_index_wiring():
    """Faz 31: ui_polish.js gerçek Node.js çalışmasında kapanmış LaTeX'i işler, yarım kalana dokunmaz."""
    ui_js = GOKBORU_DIR / "static" / "ui_polish.js"
    assert ui_js.exists()

    syntax = subprocess.run(["node", "--check", str(ui_js)], capture_output=True, text=True)
    assert syntax.returncode == 0, syntax.stderr

    node_script = f"""
    const ui = require({json.dumps(str(ui_js))});
    const sample = [
      'Talep dengesi: $$\\\\frac{{MU_x}}{{P_x}} = \\\\frac{{MU_y}}{{P_y}}$$',
      'Satır içi: $P^* = 42$ ve \\\\(Q^* = 15\\\\) ve blok \\\\[E = mc^2\\\\]',
      'Kod bloğu korunur: ```python\\nprice = "$x^2$"\\n```',
      'Fiyat aralığı bozulmaz: $50$ TL',
      'Akışta yarım kalan ifade: $$\\\\frac{{dU}}{{dx}}'
    ].join('\\n');
    const res = ui.extractStreamingMathBlocks(sample);
    const fakeKatex = {{
      renderToString: (expr, opts) => (opts.displayMode ? '<BLOCK:' + expr + '>' : '<INLINE:' + expr + '>')
    }};
    const rendered = ui.renderStreamingMathTokens(res.processed, res.mathItems, fakeKatex);
    console.log(JSON.stringify({{ count: res.mathItems.length, rendered }}));
    """
    run = subprocess.run(["node", "-e", node_script], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    data = json.loads(run.stdout.strip())
    assert data["count"] == 4
    assert "<BLOCK:\\frac{MU_x}{P_x} = \\frac{MU_y}{P_y}>" in data["rendered"]
    assert "<INLINE:P^* = 42>" in data["rendered"]
    assert "<INLINE:Q^* = 15>" in data["rendered"]
    assert "<BLOCK:E = mc^2>" in data["rendered"]
    assert 'price = "$x^2$"' in data["rendered"]
    assert "$50$ TL" in data["rendered"]
    assert "Akışta yarım kalan ifade: $$\\frac{dU}{dx}" in data["rendered"]

    index_html = (GOKBORU_DIR / "static" / "index.html").read_text(encoding="utf-8")
    assert '/static/ui_polish.js?v=1' in index_html
    assert "extractStreamingMathBlocks" in index_html
    assert "renderStreamingMathTokens" in index_html


def test_faz32_33_34_one_click_sidebar_modern_memory_notes_and_dex_mobile_css():
    """Faz 32-34: Tek tık sohbet seçimi, modern hafıza/not defteri ve DeX/mobil CSS doğrulanır."""
    index_html = (GOKBORU_DIR / "static" / "index.html").read_text(encoding="utf-8")
    css = (GOKBORU_DIR / "static" / "theme_v8.css").read_text(encoding="utf-8")

    # Faz 32: Tam satır tek-tık seçim, stopPropagation ve yarış-güvenli yükleme
    assert 'data-chat-row="${c.id}" onclick="openChat(${c.id})"' in index_html
    assert 'event.stopPropagation(); togglePinChat' in index_html
    assert 'event.stopPropagation(); confirmDeleteChat' in index_html
    assert 'state._chatLoadSeq' in index_html
    assert 'data-notebook-row="${nb.id}" onclick="selectNotebook(${nb.id})"' in index_html

    # Faz 33: Modern Kişisel Hafıza kategori filtreleri & Not Defteri hızlı not/arama
    assert 'id="memoryCategoryPills"' in index_html
    assert 'function setMemoryCategoryFilter' in index_html
    assert 'function toggleMemoryStatusQuick' in index_html
    assert 'function submitQuickNotePage' in index_html
    assert 'function filterWorkspaceNotes' in index_html
    assert 'id="quickNoteTitle"' in index_html
    assert 'id="workspaceNoteSearch"' in index_html

    # Faz 34: DeX / Mobil / Dokunmatik CSS
    assert "touch-action: manipulation;" in css
    assert "@media (hover: none)" in css
    assert "safe-area-inset-bottom" in css
    assert ".gb-chat-row.gb-chat-row-active" in css
    assert ".gb-memory-card" in css


def test_faz35_36_tuksel_2027_end_to_end_multiuser_stress_and_release_readiness(tmp_path, monkeypatch):
    """Faz 35-36: 15 Ocak 2027 TÜKSEL uçtan uca çok kullanıcılı izolasyon ve tüm alt sistem stres testi."""
    monkeypatch.setenv("GOKBORU_SESSION_SECRET", "tuksel-2027-release-secret-key-9999")
    monkeypatch.setenv("GOKBORU_ADMIN_EMAILS", "yunus@gokboru.ai")
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)

    db = DatabaseManager(tmp_path / "tuksel_stress.db")
    app = create_app(db=db)
    client = TestClient(app)

    # 1. Sağlık ve ön yüz yükleme
    assert client.get("/api/health").status_code == 200
    home = client.get("/")
    assert home.status_code == 200
    assert "ui_polish.js" in home.text

    # 2. 10 bağımsız Google kullanıcısı + 1 yönetici ile çok kullanıcılı izolasyon stres testi
    user_profiles = []
    for idx in range(10):
        email = f"ogrenci{idx}@ikcu.edu.tr"
        prof = provision_google_user(
            db,
            userinfo={"sub": f"sub-tuksel-{idx}", "email": email, "name": f"Öğrenci {idx}"},
            tokens={"access_token": f"tok-{idx}"},
        )
        assert prof["is_admin"] is False
        user_profiles.append((prof["profile_id"], email))

        # Her kullanıcı kendi sohbetini, not defterini, not sayfasını ve hafızasını oluşturur
        chat_res = client.post("/api/chats", json={"title": f"İktisat Dersi {idx}", "profile_id": prof["profile_id"]})
        assert chat_res.status_code == 200
        chat_id = chat_res.json()["id"]
        assert client.patch(f"/api/chats/{chat_id}", json={"is_pinned": True, "profile_id": prof["profile_id"]}).status_code == 200

        nb_res = client.post("/api/notebooks", json={"name": f"Defter {idx}", "description": "TÜKSEL", "profile_id": prof["profile_id"]})
        assert nb_res.status_code == 200
        nb_id = nb_res.json()["id"]

        page_res = client.post(
            f"/api/notebooks/{nb_id}/pages",
            json={"title": f"Not {idx}", "content": f"$$Y = C + I + G + NX$$ — Kullanıcı {idx}", "profile_id": prof["profile_id"]},
        )
        assert page_res.status_code == 200
        pages_get = client.get(f"/api/notebooks/{nb_id}/pages")
        assert pages_get.status_code == 200
        assert len(pages_get.json()["pages"]) == 1

        mem_res = client.post(
            "/api/memories",
            json={
                "profile_id": prof["profile_id"],
                "topic": f"Gizli Hedef {idx}",
                "content": f"Sadece öğrenci {idx} görmeli",
                "category": "course",
                "importance": 5,
            },
        )
        assert mem_res.status_code == 200

    # Çapraz sızıntı kontrolü: Öğrenci 0, Öğrenci 9'un hafızasını veya sohbetini göremez
    pid0, email0 = user_profiles[0]
    pid9, _ = user_profiles[9]
    mems0 = client.get(f"/api/memories?profile_id={pid0}").json()["memories"]
    assert len(mems0) == 1
    assert "öğrenci 0" in mems0[0]["content"]
    assert all("öğrenci 9" not in m["content"] for m in mems0)

    chats0 = client.get(f"/api/chats?profile_id={pid0}").json()["chats"]
    assert len(chats0) == 1
    assert chats0[0]["title"] == "İktisat Dersi 0"
    assert chats0[0]["is_pinned"] in (1, True)

    # Standart kullanıcı yönetici kod uç noktalarına erişemez (403)
    user_cookie = sign_session_token({"profile_id": pid0, "email": email0, "name": "Öğrenci 0", "is_admin": False})
    r_denied = client.get("/api/admin/code/manifest", cookies={"gokboru_session": user_cookie})
    assert r_denied.status_code == 403

    # 3. Yönetici oturumu ile self-code & dry-run PR köprüsü + ses durumu
    admin_cookie = sign_session_token({"profile_id": "yunus", "email": "yunus@gokboru.ai", "name": "Yunus", "is_admin": True})
    manifest = client.get("/api/admin/code/manifest", cookies={"gokboru_session": admin_cookie})
    assert manifest.status_code == 200
    assert len(manifest.json()["files"]) >= 20

    dry_pr = client.post(
        "/api/admin/code/github-pr",
        cookies={"gokboru_session": admin_cookie},
        json={
            "branch_name": "auto/tuksel-stress-check",
            "title": "TÜKSEL 2027 Stres Testi Taslak PR",
            "body": "Sıfır otomatik birleştirme doğrulaması",
            "dry_run": True,
            "file_changes": [{"path": "gokboru/app/config.py", "content": "# dry run syntax ok\nVALUE = 2027\n"}],
        },
    )
    assert dry_pr.status_code == 200
    assert dry_pr.json()["auto_merge"] is False
    assert dry_pr.json()["draft"] is True

    # Ses hattı durum uç noktası
    voice_st = client.get("/api/voice/status")
    assert voice_st.status_code == 200
    assert "tts_chain" in voice_st.json()

    # 4. Hafıza dışa aktarma doğrulanır
    exp = client.get(f"/api/memory/export?profile_id={pid9}")
    assert exp.status_code == 200
    assert "Gizli Hedef 9" in exp.text
