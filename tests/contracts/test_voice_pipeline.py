from __future__ import annotations

import io
import json
import sys
import urllib.error
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
GOKBORU_DIR = REPO_ROOT / "gokboru"
if str(GOKBORU_DIR) not in sys.path:
    sys.path.insert(0, str(GOKBORU_DIR))

from app import stt_elevenlabs, voice_tts  # noqa: E402
from app.tts_normalizer import normalize_turkish_tts  # noqa: E402


def test_tts_normalizer_handles_turkish_econ_percent_and_preserves_urls():
    sample = "TÜFE %32,37 oldu; GSYH büyümesi 3.5 puan. Detay: https://tcmb.gov.tr/v1.2"
    out = normalize_turkish_tts(sample)
    assert "yüzde" in out.lower()
    assert "https://tcmb.gov.tr/v1.2" in out


def test_elevenlabs_stt_normalizes_mobile_capitalized_sk_prefix_and_sets_cooldown(monkeypatch):
    stt_elevenlabs._AUTH_COOLDOWN.clear()
    captured_headers = {}

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({"text": "Phillips eğrisi"}).encode("utf-8")

    def fake_urlopen(req, timeout=8.0):
        captured_headers.update({k.lower(): v for k, v in req.header_items()})
        return FakeResp()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    res = stt_elevenlabs.transcribe(b"RIFFdata", "test.wav", "audio/wav", "Sk_fake12345678")
    assert captured_headers["xi-api-key"] == "sk_fake12345678"
    assert res["text"] == "Phillips eğrisi"

    def fail_401(req, timeout=8.0):
        raise urllib.error.HTTPError(
            req.full_url, 401, "Unauthorized", hdrs=None, fp=io.BytesIO(b'{"detail":"invalid_api_key"}')
        )

    monkeypatch.setattr("urllib.request.urlopen", fail_401)
    with pytest.raises(RuntimeError, match="401"):
        stt_elevenlabs.transcribe(b"RIFFdata", "test.wav", "audio/wav", "sk_badkey9999")
    assert "y9999" in next(iter(stt_elevenlabs._AUTH_COOLDOWN.keys()))


def test_voice_engine_status_prioritizes_cartesia_then_elevenlabs_then_edge(monkeypatch):
    voice_tts._ENGINE_COOLDOWN.clear()
    monkeypatch.setattr(
        voice_tts,
        "_get_tts_env",
        lambda: {"CARTESIA_API_KEY": "sk_car_fake", "ELEVENLABS_API_KEY": "sk_el_fake"},
    )
    st = voice_tts.get_voice_engine_status()
    assert st["tts_active_engine"].startswith("cartesia/")

    monkeypatch.setattr(
        voice_tts,
        "_get_tts_env",
        lambda: {"CARTESIA_API_KEY": "", "ELEVENLABS_API_KEY": "sk_el_fake"},
    )
    st2 = voice_tts.get_voice_engine_status()
    assert st2["tts_active_engine"].startswith("elevenlabs/")
