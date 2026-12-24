"""
GÖKBÖRÜ AI — Blok D (Faz 15–17) Hibrit Ses (Cartesia + ElevenLabs) & STT/TTS Sözleşme Testleri
- Faz 15: Cartesia -> ElevenLabs tembel (lazy) akış yedeklemesi, 429 cooldown & mobil Sk_ anahtar normalizasyonu
- Faz 16: ElevenLabs Scribe v2 çoklu anahtar dönüşümü, hibrit STT yedek zinciri & ses doğrulama
- Faz 17: FastAPI /api/voice/status, /api/voice/speak, /api/voice/transcribe uçtan uca doğrulama
"""
from __future__ import annotations

import asyncio
import io
import json
import os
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

from app import stt_elevenlabs, voice_stt, voice_tts  # noqa: E402
from app.main import create_app  # noqa: E402


# ---------------------------------------------------------------------------
# FAZ 15: Cartesia -> ElevenLabs Tembel Akış Yedeklemesi & 429 Cooldown
# ---------------------------------------------------------------------------
def test_faz15_stream_failover_429_skips_cartesia_fallback_and_uses_elevenlabs(monkeypatch) -> None:
    voice_tts._ENGINE_COOLDOWN.clear()
    voice_tts._TTS_CACHE.clear()
    monkeypatch.setattr(
        voice_tts,
        "_get_tts_env",
        lambda: {
            "CARTESIA_API_KEY": "sk_car_test_001",
            "ELEVENLABS_API_KEY": "sk_el_test_002",
        },
    )

    called_urls: list[str] = []

    class FakeAudioResp:
        def __init__(self, data: bytes) -> None:
            self._bio = io.BytesIO(data)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, n: int = -1) -> bytes:
            return self._bio.read(n)

    def fake_urlopen(req, timeout=6.0):
        url = req.full_url
        called_urls.append(url)
        if "api.cartesia.ai" in url:
            raise urllib.error.HTTPError(
                url, 429, "Too Many Requests", hdrs=None, fp=io.BytesIO(b'{"error":"rate_limit_exceeded"}')
            )
        if "api.elevenlabs.io" in url:
            return FakeAudioResp(b"ID3" + b"\x00" * 512)
        raise AssertionError(f"Beklenmeyen URL: {url}")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    async def _run():
        eng, gen = await voice_tts.stream_tts_mp3_with_meta("Enflasyon beklentisi geriliyor.", voice_key="almila")
        chunks = [c async for c in gen]
        return eng, b"".join(chunks)

    engine_used, audio_bytes = asyncio.run(_run())
    assert engine_used == f"elevenlabs/{voice_tts.ELEVENLABS_MODEL_ID}"
    assert audio_bytes.startswith(b"ID3") and len(audio_bytes) > 256
    # Cartesia 429 sonrası cooldown'a girdiği için sonic-3 ikinci kez çağrılmamalı!
    cartesia_hits = [u for u in called_urls if "api.cartesia.ai" in u]
    eleven_hits = [u for u in called_urls if "api.elevenlabs.io" in u]
    assert len(cartesia_hits) == 1, f"Cartesia 429 sonrası ikinci kez çağrıldı: {cartesia_hits}"
    assert len(eleven_hits) == 1
    assert voice_tts._is_in_cooldown("cartesia")


def test_faz15_env_normalizes_mobile_keys_and_exposes_stt_chain(monkeypatch) -> None:
    voice_tts._ENGINE_COOLDOWN.clear()
    monkeypatch.setenv("CARTESIA_API_KEY", "Sk_car_mobile123")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "Sk_el_mobile456,Sk_el_backup789")
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaFakeGeminiKey")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_fake_groq")

    # load_all_env_keys boş dönse bile os.environ yedekinden okunmalı ve Sk_ -> sk_ normalleşmeli
    import app.providers as providers_mod

    monkeypatch.setattr(providers_mod, "load_all_env_keys", lambda: {})
    env = voice_tts._get_tts_env()
    assert env["CARTESIA_API_KEY"] == "sk_car_mobile123"
    assert env["ELEVENLABS_API_KEY"] == "sk_el_mobile456,sk_el_backup789"
    assert env["GEMINI_API_KEY"] == "AIzaFakeGeminiKey"
    assert env["GROQ_API_KEY"] == "gsk_fake_groq"

    st = voice_tts.get_voice_engine_status()
    assert st["tts_active_engine"].startswith("cartesia/")
    assert "elevenlabs/scribe_v2" in st["stt_chain"]
    assert "groq/whisper-large-v3-turbo" in st["stt_chain"]


# ---------------------------------------------------------------------------
# FAZ 16: ElevenLabs Scribe v2 Çoklu Anahtar Dönüşümü & Hibrit STT Yedekleme
# ---------------------------------------------------------------------------
def test_faz16_stt_rotates_multiple_elevenlabs_keys_and_falls_back(monkeypatch) -> None:
    stt_elevenlabs._AUTH_COOLDOWN.clear()
    # Gerçek 1.0 sn, 16 kHz mono 16-bit PCM WAV (sessizlik kontrolünü geçen 440 Hz sinüs tonu)
    import math, struct, wave
    wav_buf = io.BytesIO()
    with wave.open(wav_buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        frames = bytearray()
        for i in range(16000):
            sample = int(12000 * math.sin(2.0 * math.pi * 440.0 * i / 16000.0))
            frames.extend(struct.pack("<h", sample))
        wf.writeframes(bytes(frames))
    fake_wav = wav_buf.getvalue()
    seen_keys: list[str] = []

    def fake_el_transcribe(audio_bytes, filename, mime_type, api_key, language="tr", timeout_s=8.0):
        seen_keys.append(api_key)
        if api_key == "sk_dead1111":
            raise RuntimeError("ElevenLabs STT HTTP 401: invalid_api_key")
        return {"text": "Merkez Bankası faiz kararı", "engine": "elevenlabs/scribe_v2"}

    monkeypatch.setattr(stt_elevenlabs, "transcribe", fake_el_transcribe)
    monkeypatch.setattr(voice_stt, "repair_transcript", lambda txt, q, timeout_s=3.0: {"text": txt, "repair": "none", "ms": 1})

    res = voice_stt.transcribe_audio_hybrid(
        audio_bytes=fake_wav,
        filename="test.wav",
        mime_type="audio/wav",
        elevenlabs_keys="sk_dead1111,sk_good2222",
        gemini_keys="",
        groq_keys="",
        client_duration_ms=1500,
    )
    assert seen_keys == ["sk_dead1111", "sk_good2222"]
    assert res["engine"] == "elevenlabs/scribe_v2"
    assert "Merkez Bankası" in res["text"]

    # Tüm ElevenLabs anahtarları düşerse Gemini Native Audio yedeğine geçmeli
    monkeypatch.setattr(stt_elevenlabs, "transcribe", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("EL down")))
    monkeypatch.setattr(
        voice_stt,
        "_try_gemini_stt",
        lambda **kw: {"text": "Enflasyon hedeflemesi", "engine": "gemini/gemini-2.5-flash"},
    )
    res_fb = voice_stt.transcribe_audio_hybrid(
        audio_bytes=fake_wav,
        filename="test.wav",
        mime_type="audio/wav",
        elevenlabs_keys="sk_dead1111",
        gemini_keys="AIzaFakeKey",
        groq_keys="",
        client_duration_ms=1500,
    )
    assert res_fb["engine"].startswith("gemini/")
    assert "Enflasyon" in res_fb["text"]

    # Boş ses yükü AudioValidationError ile reddedilmeli
    with pytest.raises(voice_stt.AudioValidationError):
        voice_stt.transcribe_audio_hybrid(audio_bytes=b"", filename="bos.webm", mime_type="audio/webm")


# ---------------------------------------------------------------------------
# FAZ 17: FastAPI Ses Uç Noktaları & Ön Yüz Ses Betikleri Doğrulaması
# ---------------------------------------------------------------------------
def test_faz17_voice_endpoints_and_frontend_js_smoke(tmp_path: Path, monkeypatch) -> None:
    # 1. Ön yüz ses JS dosyaları sözdizimi kontrolü
    for js_name in ("voice_tts_ui.js", "voice_wave.js"):
        proc = subprocess.run(["node", "--check", str(GOKBORU_DIR / "static" / js_name)], capture_output=True, text=True)
        assert proc.returncode == 0, f"{js_name} sözdizimi hatası: {proc.stderr}"

    # 2. İzole FastAPI uygulaması üzerinde /api/voice/status, /api/voice/speak, /api/voice/transcribe
    from app.db import DatabaseManager

    app = create_app(db=DatabaseManager(tmp_path / "voice_test.db"))
    client = TestClient(app)

    st_res = client.get("/api/voice/status")
    assert st_res.status_code == 200
    st_json = st_res.json()
    assert "tts_active_engine" in st_json
    assert "tts_chain" in st_json and len(st_json["tts_chain"]) == 3
    assert "almila" in st_json["voices"] and "bora" in st_json["voices"]

    # Boş metinle /api/voice/speak -> HTTP 400
    assert client.post("/api/voice/speak", json={"text": "   ", "voice": "almila"}).status_code == 400

    # Geçerli metinle /api/voice/speak -> 200 + audio/mpeg + X-TTS-Engine başlığı
    async def fake_synth(text: str, voice_key: str = "almila"):
        return b"ID3" + b"\x00" * 300, "cartesia/sonic-3.6"

    import app.main as main_mod

    monkeypatch.setattr(main_mod, "synthesize_tts_mp3_with_meta", fake_synth)
    sp_res = client.post("/api/voice/speak", json={"text": "Merhaba Yunus Bey", "voice": "bora"})
    assert sp_res.status_code == 200
    assert sp_res.headers["content-type"].startswith("audio/mpeg")
    assert sp_res.headers["x-tts-engine"] == "cartesia/sonic-3.6"
    assert sp_res.headers["x-tts-voice"] == "bora"

    # Boş ses dosyasıyla /api/voice/transcribe -> HTTP 400
    tr_bad = client.post(
        "/api/voice/transcribe",
        files={"file": ("empty.webm", b"", "audio/webm")},
    )
    assert tr_bad.status_code == 400
