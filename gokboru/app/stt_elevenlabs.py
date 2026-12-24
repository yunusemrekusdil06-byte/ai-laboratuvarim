"""
GÖKBÖRÜ AI — ElevenLabs Scribe v2 STT Adaptörü (Sert 8 sn Timeout + İzin Koruması)
Dosya: gokboru/app/stt_elevenlabs.py

`.env` içinde ELEVENLABS_API_KEY tanımlıysa voice_stt.py bunu 1. sıraya alır.
API çağrısı `model_id="scribe_v2"` ve `language_code="tr"` ile yapılır.
"""

from __future__ import annotations

import io
import json
import time
import urllib.error
import urllib.request
import uuid
from typing import Dict, Tuple

ENV_KEY = "ELEVENLABS_API_KEY"
ENGINE_NAME = "elevenlabs/scribe_v2"
_URL = "https://api.elevenlabs.io/v1/speech-to-text"

# Kısıtlı anahtar (speech_to_text izni kapalı 401/403) gelirse aynı anahtarı 3 dk boyunca tekrar bekletme
_AUTH_COOLDOWN: Dict[str, Tuple[float, str]] = {}
_COOLDOWN_SEC = 180.0


def transcribe(
    audio_bytes: bytes,
    filename: str,
    mime_type: str,
    api_key: str,
    language: str = "tr",
    timeout_s: float = 8.0,
) -> Dict[str, str]:
    clean_key = (api_key or "").strip()
    if clean_key.lower().startswith("sk_") and not clean_key.startswith("sk_"):
        clean_key = "sk_" + clean_key[3:]
    if not clean_key:
        raise RuntimeError("ELEVENLABS_API_KEY boş.")

    key_tag = clean_key[-8:]
    cached_block = _AUTH_COOLDOWN.get(key_tag)
    now = time.monotonic()
    if cached_block and now < cached_block[0]:
        raise RuntimeError(cached_block[1])

    lang_code = "tr" if language.lower().startswith("tr") else language.lower()
    hard_timeout = max(1.0, min(8.0, float(timeout_s)))

    boundary = f"----GokboruScribe{uuid.uuid4().hex}"
    body = io.BytesIO()
    for name, val in (
        ("model_id", "scribe_v2"),
        ("language_code", lang_code),
        ("tag_audio_events", "false"),
    ):
        body.write(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{val}\r\n'.encode("utf-8")
        )
    body.write(
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {mime_type}\r\n\r\n".encode("utf-8")
    )
    body.write(audio_bytes)
    body.write(f"\r\n--{boundary}--\r\n".encode("utf-8"))

    req = urllib.request.Request(
        _URL,
        data=body.getvalue(),
        headers={
            "xi-api-key": clean_key,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": "GokboruAI/5.2",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=hard_timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")[:180]
        msg = f"ElevenLabs Scribe HTTP {exc.code}: {detail}"
        if exc.code in (401, 402, 403) or (
            exc.code == 400 and ("invalid_api_key" in detail or "authentication_error" in detail)
        ):
            _AUTH_COOLDOWN[key_tag] = (now + _COOLDOWN_SEC, msg)
        raise RuntimeError(msg)

    return {"text": str(data.get("text") or "").strip(), "engine": ENGINE_NAME}
