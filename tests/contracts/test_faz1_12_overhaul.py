"""Part 1 + Part 2 (Faz 1–12) Sözleşme ve Regresyon Doğrulama Testleri."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from gokboru.app.dynamic_quota import DynamicQuotaEngine, congestion_beta
from gokboru.app.main import PWA_MANIFEST, app
from gokboru.app.providers import ModelRouter

ROOT = Path(__file__).resolve().parents[2]
GOKBORU = ROOT / "gokboru"


def test_faz1_15_provider_router_wiring():
    keys = {
        "GEMINI_API_KEY": "AQ.test1,AQ.test2",
        "GROQ_API_KEY": "gsk_test",
        "NVIDIA_API_KEY": "nvapi-test",
        "OPENROUTER_API_KEY": "sk-or-test",
        "CLOUDFLARE_ACCOUNT_ID": "215426aec582e7d90284cf6d0bda918e",
        "CLOUDFLARE_API_TOKEN": "cfut_test",
        "MISTRAL_API_KEY": "mstrl_test",
        "SAMBANOVA_API_KEY": "sn_test",
        "COHERE_API_KEY": "DtAn_test",
        "ZAI_API_KEY": "zai_test",
        "UPSTAGE_API_KEY": "up_test",
        "NOVITA_API_KEY": "sk_nov_test",
        "INFERENCE_API_KEY": "sk-inference-test",
        "CLOD_API_KEY": "eyJ_test",
        "KILO_API_KEY": "kilo_pat_test",
        "POLLINATIONS_API_KEY": "sk_pol_test",
    }
    router = ModelRouter(keys=keys)
    counts = router.provider_key_counts()
    assert counts["gemini"] == 2
    for pid in (
        "groq", "nvidia", "openrouter", "cloudflare", "mistral",
        "sambanova", "cohere", "zai", "upstage", "novita",
        "inference", "clod", "kilo", "pollinations",
    ):
        assert counts.get(pid, 0) >= 1, f"{pid} etkinleşmedi"


def test_faz2_dynamic_quota_math_and_guest_limit():
    engine = DynamicQuotaEngine(alpha=0.45)
    assert congestion_beta(0.5) == 1.0
    assert congestion_beta(1.0) < 1.0

    # Kurucu/yönetici toplam premium kapasitesinin %100'üne erişir (D5)
    adm = engine.evaluate("yunus", "kun", email="yunusemrekusdil06@gmail.com", is_admin=True)
    assert adm.allowed and adm.is_admin and not adm.locked
    assert adm.remaining == engine._premium_capacity()

    # Oturumsuz misafir Kün havuzundan pay alamaz.
    yakin = engine.evaluate("samet", "kun", provider_key_counts={"nvidia": 1, "groq": 1, "sambanova": 1, "gemini": 2})
    misafir = engine.evaluate("guest", "kun", provider_key_counts={"nvidia": 1, "groq": 1, "sambanova": 1, "gemini": 2})
    assert not misafir.allowed and misafir.reason == "login_required"
    assert yakin.dynamic_limit > misafir.dynamic_limit


def test_faz3_self_code_anonymous_locked_403():
    client = TestClient(app)
    r1 = client.get("/api/self-code")
    r2 = client.get("/api/self-code/files")
    assert r1.status_code == 403
    assert r2.status_code == 403
    assert "providers.py" not in r2.text


def test_faz2_quota_status_endpoint_live():
    client = TestClient(app)
    r = client.get("/api/quota/status?profile_id=guest")
    assert r.status_code == 200
    data = r.json()
    assert "tiers" in data and set(data["tiers"].keys()) == {"yalin", "alaz", "kun"}


def test_faz5_brand_and_oled_manifest_clean():
    assert PWA_MANIFEST["background_color"] == "#000000"
    assert PWA_MANIFEST["theme_color"] == "#000000"
    assert "Samet Temizer" not in PWA_MANIFEST["description"]
    idx_html = (GOKBORU / "static" / "index.html").read_text(encoding="utf-8")
    assert "Samet Temizer" not in idx_html
    assert "is_admin: true" not in idx_html
    assert "document.addEventListener('selectionchange'" not in idx_html


def test_faz7_8_real_pixel_8layer_assets_and_blink():
    assets = GOKBORU / "static" / "splash_assets"
    manifest = json.loads((assets / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["layers"]) == 8
    assert len(manifest["wolf_eyes"]) == 3
    for lyr in manifest["layers"]:
        fname = Path(lyr["src"]).name
        assert (assets / fname).is_file(), f"Eksik katman: {fname}"
    assert (assets / "logo_header.webp").is_file()
    assert (assets / "icon-192.png").is_file()
    assert (assets / "icon-512.png").is_file()
    js = (GOKBORU / "static" / "splash_logo_v3.js").read_text(encoding="utf-8")
    assert "gb-wolf-eyelid" in js
    assert "<text" not in js
