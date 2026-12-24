"""
GÖKBÖRÜ AI v5.3 — Sert Zaman Aşımlı (<12 sn) & Üç Katmanlı Doğal Türkçe STT Zinciri
Öncelik Sırası:
  1) ElevenLabs Scribe v2 (`scribe_v2`, `language_code="tr"`, sert <=8.0 sn timeout)
  2) Google Gemini Native Audio (`gemini-3.5-flash-lite` / `gemini-3.1-flash-lite`, inline ses + iktisat sözlüğü, sert <=8.0 sn timeout)
  3) Groq `whisper-large-v3-turbo` (`language="tr"`, `stt_terms.py` prompt, sert <=8.0 sn timeout)
Son aşama: Koruyucu fonetik onarım (`stt_repair.py`, sert <=3.0 sn timeout; zaman aşımında ham metin hemen döner).
Boş, bozuk veya <0.3 sn ses kayıtları `AudioValidationError` (HTTP 400) ile anında reddedilir.
Dosya: gokboru/app/voice_stt.py
"""

from __future__ import annotations

import base64
import io
import json
import os
import struct
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import wave
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:
    from app.stt_terms import build_whisper_prompt, glossary_for_llm
    from app.stt_repair import repair_transcript
    from app import stt_elevenlabs
    from app.providers import load_all_env_keys
except ImportError:
    from stt_terms import build_whisper_prompt, glossary_for_llm  # type: ignore
    from stt_repair import repair_transcript  # type: ignore
    import stt_elevenlabs  # type: ignore
    from providers import load_all_env_keys  # type: ignore

_GROQ_MAX_BYTES = 24 * 1024 * 1024
_GEMINI_MAX_BYTES = 8 * 1024 * 1024
_MIN_AUDIO_SEC = 0.30
_MIN_COMPRESSED_BYTES = 512

_TOTAL_BUDGET_S = 11.4       # Toplam /api/voice/transcribe süresi ASLA 12.0 sn'yi geçemez
_PROVIDER_TIMEOUT_S = 8.0    # Sağlayıcı başına sert üst sınır
_REPAIR_TIMEOUT_S = 3.0      # stt_repair.py sert üst sınır

# Canlı 200 OK doğrulanmış hızlı Gemini Native Audio modelleri (~800-1100 ms)
_GEMINI_AUDIO_MODELS: Tuple[str, ...] = (
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-flash-lite-latest",
)

# MPEG1/2/2.5 Layer III bitrate tabloları (kbps)
_MP3_BR_V1_L3 = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0)
_MP3_BR_V2_L3 = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0)


class AudioValidationError(ValueError):
    """HTTP 400 ile reddedilmesi gereken boş, bozuk veya <0.3 sn ses kayıtları."""


def _split_keys(raw: str) -> List[str]:
    return [k.strip() for k in (raw or "").split(",") if k.strip()]


def _inspect_wav_duration(data: bytes) -> float:
    try:
        with wave.open(io.BytesIO(data), "rb") as wf:
            rate = wf.getframerate()
            frames = wf.getnframes()
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            if rate <= 0 or ch <= 0 or sw <= 0 or frames <= 0:
                raise AudioValidationError("WAV ses kaydı boş veya bozuk.")
            return float(frames) / float(rate)
    except AudioValidationError:
        raise
    except Exception:
        # IEEE float WAV (format=3) wave modülünde açılmazsa RIFF chunk'larından hesapla
        if len(data) < 44 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
            raise AudioValidationError("Bozuk WAV başlığı.")
        pos = 12
        byte_rate = 0
        data_size = 0
        while pos + 8 <= len(data):
            cid = data[pos : pos + 4]
            csz = struct.unpack("<I", data[pos + 4 : pos + 8])[0]
            body_start = pos + 8
            if cid == b"fmt " and csz >= 16 and body_start + 16 <= len(data):
                byte_rate = struct.unpack("<I", data[body_start + 8 : body_start + 12])[0]
            elif cid == b"data":
                data_size = min(csz, max(0, len(data) - body_start))
                break
            pos = body_start + csz + (csz % 2)
        if byte_rate <= 0 or data_size <= 0:
            raise AudioValidationError("Bozuk veya boş WAV verisi.")
        return float(data_size) / float(byte_rate)


def _inspect_mp3_duration(data: bytes) -> float:
    pos = 0
    if data[:3] == b"ID3" and len(data) >= 10:
        sz_bytes = data[6:10]
        if any(b & 0x80 for b in sz_bytes):
            raise AudioValidationError("Bozuk ID3/MP3 başlığı.")
        tag_sz = ((sz_bytes[0] << 21) | (sz_bytes[1] << 14) | (sz_bytes[2] << 7) | sz_bytes[3]) + 10
        pos = min(len(data), tag_sz)

    # İlk geçerli MPEG ses çerçevesini bul
    limit = min(len(data) - 4, pos + 8192)
    while pos <= limit:
        b0, b1, b2 = data[pos], data[pos + 1], data[pos + 2]
        if b0 == 0xFF and (b1 & 0xE0) == 0xE0:
            ver_id = (b1 >> 3) & 0x03
            layer_id = (b1 >> 1) & 0x03
            br_idx = (b2 >> 4) & 0x0F
            sr_idx = (b2 >> 2) & 0x03
            if ver_id != 1 and layer_id != 0 and br_idx not in (0, 15) and sr_idx != 3:
                kbps = _MP3_BR_V1_L3[br_idx] if ver_id == 3 else _MP3_BR_V2_L3[br_idx]
                if kbps > 0:
                    payload_bytes = max(0, len(data) - pos)
                    return (payload_bytes * 8.0) / (kbps * 1000.0)
        pos += 1
    raise AudioValidationError("Geçerli MP3 ses çerçevesi bulunamadı.")


def validate_audio_payload(
    audio_bytes: bytes,
    filename: str = "voice.webm",
    mime_type: str = "audio/webm",
    client_duration_ms: Optional[int] = None,
) -> None:
    """Boş, bozuk veya <0.3 sn ses kayıtlarını ağ çağrısı yapmadan anında reddeder."""
    if not audio_bytes:
        raise AudioValidationError("Ses kaydı boş.")
    if client_duration_ms is not None and 0 < int(client_duration_ms) < int(_MIN_AUDIO_SEC * 1000):
        raise AudioValidationError(f"Ses kaydı çok kısa ({client_duration_ms} ms < 300 ms).")
    if len(audio_bytes) < 44:
        raise AudioValidationError("Ses kaydı bozuk veya çok kısa.")

    # 1) WAV (RIFF....WAVE)
    if audio_bytes[:4] == b"RIFF" and audio_bytes[8:12] == b"WAVE":
        dur = _inspect_wav_duration(audio_bytes)
        if dur < _MIN_AUDIO_SEC:
            raise AudioValidationError(f"Ses kaydı çok kısa ({dur:.2f} sn < 0.30 sn).")
        return

    # 2) FLAC (fLaC)
    if audio_bytes[:4] == b"fLaC":
        if len(audio_bytes) < 42:
            raise AudioValidationError("Bozuk FLAC başlığı.")
        # STREAMINFO blok: byte 18..25 içinde 20-bit sample_rate ve 36-bit total_samples
        b_info = audio_bytes[18:26]
        val64 = struct.unpack(">Q", b_info)[0]
        sr = (val64 >> 44) & 0xFFFFF
        tot_samples = val64 & 0xFFFFFFFFF
        if sr <= 0 or (tot_samples > 0 and (tot_samples / float(sr)) < _MIN_AUDIO_SEC):
            raise AudioValidationError("FLAC ses kaydı çok kısa (<0.30 sn).")
        if len(audio_bytes) < _MIN_COMPRESSED_BYTES:
            raise AudioValidationError("FLAC ses kaydı çok kısa (<0.30 sn).")
        return

    # 3) WebM / Matroska EBML (\x1a\x45\xdf\xa3)
    if audio_bytes[:4] == b"\x1a\x45\xdf\xa3":
        if len(audio_bytes) < _MIN_COMPRESSED_BYTES:
            raise AudioValidationError("WebM ses kaydı çok kısa (<0.30 sn).")
        return

    # 4) Ogg Opus / Vorbis (OggS)
    if audio_bytes[:4] == b"OggS":
        if len(audio_bytes) < _MIN_COMPRESSED_BYTES or audio_bytes.count(b"OggS") < 2:
            raise AudioValidationError("Ogg ses kaydı boş veya çok kısa (<0.30 sn).")
        return

    # 5) MP4 / M4A (....ftyp)
    if len(audio_bytes) >= 12 and audio_bytes[4:8] == b"ftyp":
        if len(audio_bytes) < _MIN_COMPRESSED_BYTES:
            raise AudioValidationError("M4A/MP4 ses kaydı çok kısa (<0.30 sn).")
        return

    # 6) MP3 (ID3 veya MPEG frame sync)
    if audio_bytes[:3] == b"ID3" or (audio_bytes[0] == 0xFF and (audio_bytes[1] & 0xE0) == 0xE0):
        dur = _inspect_mp3_duration(audio_bytes)
        if dur < _MIN_AUDIO_SEC or len(audio_bytes) < _MIN_COMPRESSED_BYTES:
            raise AudioValidationError(f"MP3 ses kaydı çok kısa ({dur:.2f} sn < 0.30 sn).")
        return

    raise AudioValidationError("Desteklenmeyen veya bozuk ses dosyası biçimi.")


def _normalize_audio_mime(mime_type: str, filename: str) -> str:
    m = (mime_type or "").split(";", 1)[0].strip().lower()
    if m in ("audio/webm", "audio/ogg", "audio/wav", "audio/mp3", "audio/mpeg", "audio/mp4", "audio/x-m4a", "audio/flac"):
        return "audio/mp4" if m == "audio/x-m4a" else ("audio/mp3" if m == "audio/mpeg" else m)
    ext = Path(filename or "voice.webm").suffix.lower()
    return {
        ".webm": "audio/webm",
        ".ogg": "audio/ogg",
        ".wav": "audio/wav",
        ".mp3": "audio/mp3",
        ".m4a": "audio/mp4",
        ".mp4": "audio/mp4",
        ".flac": "audio/flac",
    }.get(ext, "audio/webm")


def _normalize_audio_filename(filename: str, clean_mime: str) -> str:
    mime_to_ext = {
        "audio/webm": ".webm",
        "audio/ogg": ".ogg",
        "audio/wav": ".wav",
        "audio/mp3": ".mp3",
        "audio/mp4": ".m4a",
        "audio/flac": ".flac",
    }
    expected_ext = mime_to_ext.get(clean_mime, ".webm")
    raw_name = Path(filename or f"voice{expected_ext}").name
    stem = Path(raw_name).stem or "voice"
    cur_ext = Path(raw_name).suffix.lower()
    allowed = {".webm", ".ogg", ".wav", ".mp3", ".m4a", ".mp4", ".flac"}
    if cur_ext not in allowed or (clean_mime in mime_to_ext and cur_ext != expected_ext and not (clean_mime == "audio/mp4" and cur_ext == ".mp4")):
        return f"{stem}{expected_ext}"
    return raw_name


def _try_gemini_stt(
    audio_bytes: bytes,
    clean_mime: str,
    gemini_keys: List[str],
    timeout_s: float = _PROVIDER_TIMEOUT_S,
) -> Dict[str, str]:
    """2. Öncelik: Google Gemini Native Audio (inline ses + stt_terms iktisat sözlüğü, sert <=8.0 sn)."""
    if len(audio_bytes) > _GEMINI_MAX_BYTES:
        raise RuntimeError("Ses dosyası Gemini inline sınırını (8 MB) aşıyor.")

    provider_deadline = time.perf_counter() + max(1.0, min(_PROVIDER_TIMEOUT_S, float(timeout_s)))
    b64 = base64.b64encode(audio_bytes).decode("ascii")
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "text": (
                            "Bu Türkçe ses kaydını eksiksiz, doğru imla ve noktalama işaretleriyle birebir metne dök. "
                            f"İktisat ve teknik terim sözlüğüne özellikle dikkat et: {glossary_for_llm()}. "
                            "Sadece konuşulan Türkçe metni yaz; açıklama, ön ek veya tırnak işareti koyma. "
                            "İnsan konuşması yoksa boş string döndür."
                        )
                    },
                    {"inline_data": {"mime_type": clean_mime, "data": b64}},
                ],
            }
        ],
        "generationConfig": {"temperature": 0.0, "maxOutputTokens": 1024},
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    last_err = ""

    for model_id in _GEMINI_AUDIO_MODELS:
        rem = provider_deadline - time.perf_counter()
        if rem < 0.8:
            break
        per_call_timeout = min(4.5, rem)
        for key in gemini_keys[:1]:
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{urllib.parse.quote(model_id)}:generateContent"
            )
            req = urllib.request.Request(
                url,
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": key,
                    "User-Agent": "GokboruAI/5.3",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=per_call_timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                cands = data.get("candidates") or []
                parts = ((cands[0].get("content") or {}).get("parts") or []) if cands else []
                txt = "".join(str(p.get("text") or "") for p in parts if not p.get("thought")).strip()
                txt = txt.strip('"\'“”')
                return {"text": txt, "engine": f"gemini/{model_id}"}
            except urllib.error.HTTPError as exc:
                err_b = exc.read().decode("utf-8", errors="ignore")[:160]
                last_err = f"Gemini {model_id} HTTP {exc.code}: {err_b}"
                break
            except Exception as exc:
                last_err = f"Gemini {model_id}: {exc}"
                break
    raise RuntimeError(last_err or "Gemini Native Audio STT kullanılamadı")


def _try_groq_whisper_turbo(
    audio_bytes: bytes,
    safe_fn: str,
    clean_mime: str,
    groq_keys: List[str],
    language: str = "tr",
    timeout_s: float = _PROVIDER_TIMEOUT_S,
) -> Dict[str, str]:
    """3. Öncelik (Son Yedek): Groq whisper-large-v3-turbo (sert <=8.0 sn timeout)."""
    if len(audio_bytes) > _GROQ_MAX_BYTES:
        raise RuntimeError(f"Ses dosyası çok büyük ({len(audio_bytes) / (1024 * 1024):.1f} MB > 24 MB).")

    hard_timeout = max(1.0, min(_PROVIDER_TIMEOUT_S, float(timeout_s)))
    model_id = "whisper-large-v3-turbo"
    domain_hints = build_whisper_prompt()

    boundary = f"----GokboruSTT{uuid.uuid4().hex}"
    body = io.BytesIO()
    for f_name, f_val in (
        ("model", model_id),
        ("language", language),
        ("prompt", domain_hints),
        ("temperature", "0"),
        ("response_format", "json"),
    ):
        body.write(f"--{boundary}\r\n".encode("utf-8"))
        body.write(f'Content-Disposition: form-data; name="{f_name}"\r\n\r\n'.encode("utf-8"))
        body.write(f"{f_val}\r\n".encode("utf-8"))
    body.write(f"--{boundary}\r\n".encode("utf-8"))
    body.write(f'Content-Disposition: form-data; name="file"; filename="{safe_fn}"\r\n'.encode("utf-8"))
    body.write(f"Content-Type: {clean_mime}\r\n\r\n".encode("utf-8"))
    body.write(audio_bytes)
    body.write(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    payload = body.getvalue()

    last_err = ""
    deadline = time.perf_counter() + hard_timeout
    for key in groq_keys[:2]:
        rem = deadline - time.perf_counter()
        if rem < 0.8:
            break
        req = urllib.request.Request(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            data=payload,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "User-Agent": "GokboruAI/5.3",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=rem) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                txt = str(data.get("text") or "").strip()
                return {"text": txt, "engine": f"groq/{model_id}"}
        except urllib.error.HTTPError as exc:
            err_b = exc.read().decode("utf-8", errors="ignore")[:160]
            last_err = f"Groq {model_id} HTTP {exc.code}: {err_b}"
            if exc.code in (400, 404, 413):
                break
        except Exception as exc:
            last_err = f"Groq {model_id}: {exc}"
    raise RuntimeError(last_err or "Groq Whisper Turbo kullanılamadı")


def transcribe_audio_hybrid(
    audio_bytes: bytes,
    filename: str = "voice.webm",
    mime_type: str = "audio/webm",
    gemini_keys: str = "",
    groq_keys: str = "",
    language: str = "tr",
    elevenlabs_keys: str = "",
    client_duration_ms: Optional[int] = None,
) -> Dict[str, str]:
    """
    Sert <12.0 sn toplam bütçeyle:
      1) ElevenLabs Scribe v2 -> 2) Google Gemini Native Audio -> 3) Groq whisper-large-v3-turbo
    Ardından <=3.0 sn stt_repair (zaman daralırsa ham/mekanik metin hemen döner).
    """
    t0 = time.perf_counter()
    total_deadline = t0 + _TOTAL_BUDGET_S

    validate_audio_payload(
        audio_bytes=audio_bytes,
        filename=filename,
        mime_type=mime_type,
        client_duration_ms=client_duration_ms,
    )

    # Anahtarlar parametreyle gelmediyse Python .env okuyucusundan çek (bash source gerekmez)
    env_pool: Optional[Dict[str, str]] = None
    if not (elevenlabs_keys and gemini_keys and groq_keys):
        try:
            env_pool = load_all_env_keys()
        except Exception:
            env_pool = {}

    el_list = _split_keys(elevenlabs_keys or (env_pool or {}).get("ELEVENLABS_API_KEY", "") or os.environ.get("ELEVENLABS_API_KEY", ""))
    g_list = _split_keys(gemini_keys or (env_pool or {}).get("GEMINI_API_KEY", "") or os.environ.get("GEMINI_API_KEY", ""))
    q_list = _split_keys(groq_keys or (env_pool or {}).get("GROQ_API_KEY", "") or os.environ.get("GROQ_API_KEY", ""))

    clean_mime = _normalize_audio_mime(mime_type, filename)
    safe_fn = _normalize_audio_filename(filename, clean_mime)

    errors: List[str] = []
    result: Dict[str, str] = {}

    # 1) ElevenLabs Scribe v2 (çoklu anahtar dönüşümlü, sert <=8.0 sn)
    if el_list:
        for el_key in el_list:
            rem = total_deadline - time.perf_counter()
            if rem < 1.0:
                break
            try:
                result = stt_elevenlabs.transcribe(
                    audio_bytes=audio_bytes,
                    filename=safe_fn,
                    mime_type=clean_mime,
                    api_key=el_key,
                    language=language,
                    timeout_s=min(_PROVIDER_TIMEOUT_S, rem),
                )
                if result:
                    break
            except Exception as exc:
                errors.append(f"elevenlabs: {exc}")

    # 2) Google Gemini Native Audio (sert <=8.0 sn)
    if not result and g_list:
        rem = total_deadline - time.perf_counter()
        if rem >= 1.0:
            try:
                result = _try_gemini_stt(
                    audio_bytes=audio_bytes,
                    clean_mime=clean_mime,
                    gemini_keys=g_list,
                    timeout_s=min(_PROVIDER_TIMEOUT_S, rem),
                )
            except Exception as exc:
                errors.append(f"gemini: {exc}")

    # 3) Groq whisper-large-v3-turbo (son yedek, sert <=8.0 sn)
    if not result and q_list:
        rem = total_deadline - time.perf_counter()
        if rem >= 0.9:
            try:
                result = _try_groq_whisper_turbo(
                    audio_bytes=audio_bytes,
                    safe_fn=safe_fn,
                    clean_mime=clean_mime,
                    groq_keys=q_list,
                    language=language,
                    timeout_s=min(_PROVIDER_TIMEOUT_S, rem),
                )
            except Exception as exc:
                errors.append(f"groq: {exc}")

    if not result:
        raise RuntimeError(" | ".join(errors) or "Aktif STT anahtarı bulunamadı.")

    # Koruyucu fonetik onarım: sert <=3.0 sn ve toplam 12 sn tavanını ASLA aşmaz
    raw_txt = str(result.get("text") or "").strip()
    rem_for_repair = min(_REPAIR_TIMEOUT_S, max(0.0, total_deadline - time.perf_counter()))
    if raw_txt:
        try:
            rep = repair_transcript(raw_txt, q_list, timeout_s=rem_for_repair)
            result = dict(
                result,
                text=str(rep["text"]),
                repair=str(rep["repair"]),
                repair_ms=str(rep["ms"]),
                raw_text=raw_txt,
            )
        except Exception:
            pass

    result["elapsed_ms"] = str(int((time.perf_counter() - t0) * 1000))
    return result
