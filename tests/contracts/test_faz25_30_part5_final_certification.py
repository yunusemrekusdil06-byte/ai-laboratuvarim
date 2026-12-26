"""Part 5 (Faz 25–30) Final Certification, Multi-User Concurrency & Release Readiness Tests."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

from gokboru.app.main import app

client = TestClient(app)
REPO_ROOT = Path(__file__).resolve().parents[2]


def test_faz25_multiuser_concurrent_chart_and_pdf_isolation() -> None:
    def worker(idx: int) -> tuple[str, int]:
        chat_id = f"stress_user_{idx}"
        r_chart = client.post(
            f"/api/chats/{chat_id}/charts",
            json={
                "message_id": f"m_{idx}",
                "title": f"Kullanıcı {idx} Grafiği",
                "svg_markup": f"<svg><text>{idx}</text></svg>",
            },
        )
        assert r_chart.status_code == 200
        r_pdf = client.post(
            "/api/canvas/pdf",
            json={
                "title": f"Kullanıcı {idx} Raporu ĞÜŞİÖÇ",
                "subtitle": "Eşzamanlı Stres Testi",
                "content_md": f"# Rapor {idx}\n\nİzole içerik #{idx} (ğ, ü, ş, ı, İ, ö, ç).",
            },
        )
        assert r_pdf.status_code == 200
        return chat_id, r_pdf.json()["size_bytes"]

    with ThreadPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(worker, range(6)))

    assert len(results) == 6
    for idx, (chat_id, size_bytes) in enumerate(results):
        assert size_bytes > 1500
        lst = client.get(f"/api/chats/{chat_id}/charts").json()["charts"]
        assert len(lst) >= 1
        assert all(c["chat_id"] == chat_id for c in lst)
        assert any(f"Kullanıcı {idx} Grafiği" == c["title"] for c in lst)


def test_faz26_pwa_manifest_has_real_gokboru_icons_zero_legacy_svg() -> None:
    res = client.get("/manifest.json")
    assert res.status_code == 200
    data = res.json()
    srcs = [ic["src"] for ic in data.get("icons", [])]
    assert "/static/splash_assets/icon-192.png" in srcs
    assert "/static/splash_assets/icon-512.png" in srcs
    assert "/icon.svg" not in srcs
    assert (REPO_ROOT / "gokboru/static/splash_assets/icon-192.png").is_file()
    assert (REPO_ROOT / "gokboru/static/splash_assets/icon-512.png").is_file()


def test_faz27_admin_email_and_render_yaml_consistency() -> None:
    expected_admin = "yunusemrekusdil06@gmail.com"
    for rel in (
        "render.yaml",
        "gokboru/app/google_auth.py",
        "gokboru/app/dynamic_quota.py",
        "gokboru/static/glass_ui_v4.js",
    ):
        txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert expected_admin in txt, f"{expected_admin} missing in {rel}"
        assert "yunusemrekustil06" not in txt, f"Typo yunusemrekustil06 found in {rel}"

    ci_txt = (REPO_ROOT / "gokboru/app/code_introspect.py").read_text(encoding="utf-8")
    assert "yunusemrekusdil06-byte/ai-laboratuvarim" in ci_txt

    ry = (REPO_ROOT / "render.yaml").read_text(encoding="utf-8")
    assert "branch: deploy/render-live" in ry
    assert "GITHUB_TOKEN" in ry
    assert "CLOD_API_KEY" in ry
    assert "sync: false" in ry


def test_faz28_29_production_endpoints_and_lockdown() -> None:
    assert client.get("/api/health").status_code == 200
    v2 = client.get("/api/v2/status")
    assert v2.status_code == 200
    assert v2.json()["certified"] is True

    # Strict anonymous 403 lockdown on all internal code endpoints
    for path in (
        "/api/internal/code/tree",
        "/api/internal/code/github/commits",
    ):
        assert client.get(path).status_code == 403
