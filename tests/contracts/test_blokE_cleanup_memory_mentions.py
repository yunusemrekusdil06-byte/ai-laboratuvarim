"""
GÖKBÖRÜ AI — Blok E (Faz 18–21) Arayüz Temizliği, Kişisel Hafıza & @ Eklenti Sistemi Testleri
- Faz 18: Uyurken Ara, Hata/Kural Anayasası ve herkese açık Çoklu Profil temizliği (index.html)
- Faz 19: Kişisel Hafıza uçtan uca CRUD, yedekleme/aktarım ve sistem istemine geri çağırma
- Faz 20-21: @konsey, @curut/@çürüt, @grafik, @evds, @fred, @web, @akademik, @resmigazete eklenti ayrıştırıcı & ön yüz menüsü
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

from app.agent_core import (  # noqa: E402
    _select_relevant_memories,
    build_system_prompt,
    parse_slash_command,
    decide_tools,
)
from app.db import DatabaseManager  # noqa: E402
from app.main import create_app  # noqa: E402


# ---------------------------------------------------------------------------
# FAZ 18: Arayüz Temizliği (Uyurken Ara, Hata/Kural Anayasası, Açık Çoklu Profil)
# ---------------------------------------------------------------------------
def test_faz18_ui_cleanup_hides_deprecated_controls() -> None:
    html = (GOKBORU_DIR / "static" / "index.html").read_text(encoding="utf-8")
    assert ">Uyurken Ara<" not in html, "Uyurken Ara etiketi hâlâ görünür durumda"
    assert ">Hata/Kural Anayasası<" not in html, "Hata/Kural Anayasası sekmesi hâlâ görünür durumda"
    assert "Profil değiştir • İzole hafıza" not in html, "Kenar çubuğunda açık çoklu profil metni kaldı"
    assert 'id="gbHeaderAuthHost"' in html


# ---------------------------------------------------------------------------
# FAZ 19: Kişisel Hafıza Uçtan Uca Kayıt, Geri Çağırma, Yedekle & Aktar
# ---------------------------------------------------------------------------
def test_faz19_personal_memory_end_to_end_crud_and_recall(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "faz19_memory.db")
    pid = db.list_profiles()[0]["id"]
    app = create_app(db=db)
    client = TestClient(app)

    # 1. Yeni kişisel hafıza kaydı ekle
    add_res = client.post(
        "/api/memories",
        json={
            "topic": "Doktora Tezi",
            "content": "Yunus Bey İzmir'de ekonometrik enflasyon modellemesi üzerine çalışıyor.",
            "importance": 5,
            "profile_id": pid,
        },
    )
    assert add_res.status_code == 200, add_res.text
    mem_id = add_res.json()["id"]

    # 2. Listele ve doğrula
    list_res = client.get("/api/memories", params={"profile_id": pid})
    assert list_res.status_code == 200
    raw_list = list_res.json()
    items = raw_list["memories"] if isinstance(raw_list, dict) else raw_list
    assert any(m["id"] == mem_id and "ekonometrik" in m["content"] for m in items)

    # 3. Güncelle
    upd_res = client.patch(
        f"/api/memories/{mem_id}",
        json={"content": "Yunus Bey İzmir'de TÜKSEL 2027 için Gökbörü AI ve ekonometri çalışıyor.", "profile_id": pid},
    )
    assert upd_res.status_code == 200

    # 4. Yedekle (export) -> Sil -> Geri Aktar (import)
    exp_res = client.get("/api/memory/export", params={"profile_id": pid})
    assert exp_res.status_code == 200
    bundle_str = json.dumps(exp_res.json(), ensure_ascii=False)

    del_res = client.delete(f"/api/memories/{mem_id}", params={"profile_id": pid})
    assert del_res.status_code == 200

    imp_res = client.post("/api/memory/import", json={"bundle_json": bundle_str, "profile_id": pid})
    assert imp_res.status_code == 200
    assert imp_res.json()["memories_imported"] >= 1

    # 5. Sistem istemine geri çağırma (recall) doğrulaması
    reloaded = db.list_memories(profile_id=pid)
    relevant = _select_relevant_memories("TÜKSEL 2027 ve ekonometri çalışmalarım neler?", reloaded)
    assert relevant and any("TÜKSEL 2027" in m["content"] for m in relevant)
    sp = build_system_prompt({}, relevant, [], {"greeting_name": "Yunus Bey", "role": "İktisat"})
    assert "TÜKSEL 2027" in sp


# ---------------------------------------------------------------------------
# FAZ 20-21: @ Eklenti Sistemi (Backend Ayrıştırıcı + Ön Yüz Menüsü)
# ---------------------------------------------------------------------------
def test_faz20_21_mention_plugins_backend_and_frontend() -> None:
    # 1. @konsey -> council modu + kun katmanı
    t1, m1, f1, tier1 = parse_slash_command("@konsey TCMB faiz kararını tartış")
    assert t1 == "TCMB faiz kararını tartış"
    assert m1 == "council"
    assert tier1 == "kun"
    assert f1 == {}

    # 2. @çürüt (Türkçe karakterli) -> devil modu
    t2, m2, _, tier2 = parse_slash_command("Bu savı @çürüt lütfen")
    assert t2 == "Bu savı lütfen"
    assert m2 == "devil"
    assert tier2 == "alaz"

    # 3. Çoklu @eklenti: @konsey + @evds + @grafik -> decide_tools zorlamaları aktif
    t3, m3, f3, tier3 = parse_slash_command("@konsey @evds @grafik 2026 enflasyon trendini göster")
    assert m3 == "council" and tier3 == "kun"
    assert f3.get("evds") is True and f3.get("python") is True
    plan = decide_tools(t3, forced=f3, has_documents=False)
    assert plan.use_evds and plan.use_python and not plan.use_market
    assert decide_tools("kur", forced={"market": True}, has_documents=False).use_market
    _, _, tcmb, _ = parse_slash_command("@tcmb veri")
    assert decide_tools("veri", forced=tcmb, has_documents=False).use_evds

    # 4. E-posta adresleri (@gmail.com vb.) eklenti sanılıp silinmemeli!
    t4, m4, f4, _ = parse_slash_command("İletişim: yunus@gmail.com adresine gönder")
    assert "yunus@gmail.com" in t4
    assert m4 == "fast" and f4 == {}

    # 5. Ön yüz mention_plugins.js sözdizimi ve index.html bağlantısı
    js_path = GOKBORU_DIR / "static" / "mention_plugins.js"
    assert js_path.exists()
    proc = subprocess.run(["node", "--check", str(js_path)], capture_output=True, text=True)
    assert proc.returncode == 0, f"mention_plugins.js sözdizimi hatası: {proc.stderr}"
    js_src = js_path.read_text(encoding="utf-8")
    for tag in ("@konsey", "@curut", "@grafik", "@evds", "@fred", "@web", "window.GokboruMentions"):
        assert tag in js_src
    html = (GOKBORU_DIR / "static" / "index.html").read_text(encoding="utf-8")
    assert "/static/mention_plugins.js" in html
