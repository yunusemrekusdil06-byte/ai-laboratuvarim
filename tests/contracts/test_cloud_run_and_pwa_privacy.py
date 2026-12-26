"""Google Cloud Run Dockerfile, Arama Motoru Görünmezlik Kalkanı (noindex) ve Gökbörü PWA İkon Testleri."""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from gokboru.app.main import app

client = TestClient(app)
REPO_ROOT = Path(__file__).resolve().parents[2]


def test_cloud_run_dockerfile_and_dockerignore_ready() -> None:
    df = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM python:3.11-slim" in df
    assert "libpango-1.0-0" in df
    assert "fonts-dejavu-core" in df
    assert "uvicorn app.main:app --app-dir gokboru" in df
    assert "${PORT:-8080}" in df

    di = (REPO_ROOT / ".dockerignore").read_text(encoding="utf-8")
    assert ".env" in di
    assert ".git" in di


def test_search_engine_invisibility_shield_everywhere() -> None:
    r_robots = client.get("/robots.txt")
    assert r_robots.status_code == 200
    assert "User-agent: *" in r_robots.text
    assert "Disallow: /" in r_robots.text

    for url in ("/", "/api/health", "/manifest.json"):
        res = client.get(url)
        assert res.status_code == 200
        tag = res.headers.get("x-robots-tag", "").lower()
        assert "noindex" in tag and "nofollow" in tag, f"Missing X-Robots-Tag on {url}: {tag}"

    idx = (REPO_ROOT / "gokboru/static/index.html").read_text(encoding="utf-8")
    assert 'name="robots" content="noindex, nofollow' in idx


def test_pwa_name_is_gokboru_and_zero_cat_icon_served() -> None:
    mf = client.get("/manifest.json").json()
    assert mf["name"] == "Gökbörü"
    assert mf["short_name"] == "Gökbörü"
    srcs = [ic["src"] for ic in mf["icons"]]
    assert "/static/splash_assets/icon-192.png" in srcs
    assert "/static/splash_assets/icon-512.png" in srcs
    assert "/icon.svg" not in srcs

    # Eski /icon.svg ve /favicon.ico asla eski kedi SVG'sini döndürmemeli — gerçek PNG logo dönmeli
    r_svg = client.get("/icon.svg")
    assert r_svg.status_code == 200
    assert r_svg.headers["content-type"].startswith("image/png")
    assert r_svg.content.startswith(b"\x89PNG")

    r_fav = client.get("/favicon.ico")
    assert r_fav.status_code == 200
    assert r_fav.headers["content-type"].startswith("image/png")
    assert r_fav.content.startswith(b"\x89PNG")


def test_gokboru_shape_emblem_assets_and_wiring() -> None:
    assets_dir = REPO_ROOT / "gokboru/static/splash_assets"
    for fname in ("gokboru_shape_transparent.webp", "gokboru_shape_avatar.webp", "icon-192.png", "icon-512.png"):
        path = assets_dir / fname
        assert path.exists() and path.stat().st_size > 1000, f"Missing or tiny asset: {fname}"
        res = client.get(f"/static/splash_assets/{fname}")
        assert res.status_code == 200

    splash_js = (REPO_ROOT / "gokboru/static/splash_logo_v3.js").read_text(encoding="utf-8")
    assert "/static/splash_assets/gokboru_shape_transparent.webp" in splash_js
    assert "gb-splash-emblem-v4" in splash_js

    cards_js = (REPO_ROOT / "gokboru/static/canvas_cards_v4.js").read_text(encoding="utf-8")
    assert "/static/splash_assets/gokboru_shape_avatar.webp" in cards_js
    assert "gb-asst-emblem-v4" in cards_js
