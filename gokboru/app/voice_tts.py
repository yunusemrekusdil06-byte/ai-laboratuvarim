"""
GÖKBÖRÜ AI v5.3 — Doğal Türkçe Seslendirme Motoru (Cartesia Sonic-3 Birincil + ElevenLabs Flash v2.5 İkincil)
Dosya: gokboru/app/voice_tts.py

Öncelik Zinciri (Robotik Edge-TTS birincil OLAMAZ):
  1) Cartesia Sonic-3 (`CARTESIA_API_KEY`, `model_id="sonic-3"`, `language="tr"`):
     - Canlı doğrulanmış doğal Türkçe sesler:
       * Almilla (Kadın): `fa7bfcdc-603c-4bf1-a600-a371400d2f8c` (Leyla TR, TTFB ~152 ms)
       * Bora (Erkek):    `c98c0a56-3371-4263-9aa5-abd5d5090c26` (Kerem TR, TTFB ~171 ms)
  2) ElevenLabs Flash v2.5 (`ELEVENLABS_API_KEY`, `model_id="eleven_flash_v2_5"`, `language_code="tr"`):
     - `/v1/text-to-speech/{voice_id}/stream?output_format=mp3_44100_64`
  3) Acil Yedek Edge-TTS (`tr-TR-EmelNeural` / `tr-TR-AhmetNeural`):
     - YALNIZCA hem Cartesia hem ElevenLabs devre dışı / kota dışıysa son acil yedek olarak çalışır.

Her TTS isteğinde ilk bayt için sert `timeout=6.0` sn uygulanır; 35–40 sn bekleme imkânsızdır.
Anahtarlar doğrudan Python `.env` okuyucusundan (`providers.load_all_env_keys`) yüklenir; `source .env` gerekmez.
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict
import hashlib
import json
import os
import queue
import re
import threading
import time
import urllib.error
import urllib.request

try:
    from app.http_client import open_pooled_stream
except ImportError:
    from http_client import open_pooled_stream  # type: ignore
from typing import Any, AsyncIterator, Dict, List, Optional, Sequence, Tuple

FIRST_BYTE_TIMEOUT_S = 6.0
CARTESIA_API_VERSION = "2025-04-16"
CARTESIA_MODEL_ID = "sonic-3.6"
CARTESIA_FALLBACK_MODEL_ID = "sonic-3"
ELEVENLABS_MODEL_ID = "eleven_flash_v2_5"

VOICE_CATALOG: Dict[str, Dict[str, str]] = {
    "almila": {
        "cartesia_voice_env": "CARTESIA_VOICE_ALMILLA",
        "cartesia_default_id": "fa7bfcdc-603c-4bf1-a600-a371400d2f8c",  # Leyla (TR Kadın — canlı 200 OK)
        "cartesia_alt_id": "8036098f-cff4-401e-bfba-f0a6a6e5e49b",      # Elif (TR Kadın — canlı 200 OK)
        "eleven_voice_env": "ELEVENLABS_VOICE_ALMILLA",
        "eleven_default_id": "EXAVITQu4vr4xnSDxMaL",
        "edge_voice": "tr-TR-EmelNeural",
        "rate": "+4%",
        "label": "Almilla (Kadın)",
    },
    "bora": {
        "cartesia_voice_env": "CARTESIA_VOICE_BORA",
        "cartesia_default_id": "c98c0a56-3371-4263-9aa5-abd5d5090c26",  # Kerem (TR Erkek — canlı 200 OK)
        "cartesia_alt_id": "c1cfee3d-532d-47f8-8dd2-8e5b2b66bf1d",      # Taylan (TR Erkek — canlı 200 OK)
        "eleven_voice_env": "ELEVENLABS_VOICE_BORA",
        "eleven_default_id": "onwK4e9ZLuTAKqWW03F9",
        "edge_voice": "tr-TR-AhmetNeural",
        "rate": "+4%",
        "label": "Bora (Erkek)",
    },
    "ava": {
        "cartesia_voice_env": "CARTESIA_VOICE_ALMILLA",
        "cartesia_default_id": "fa7bfcdc-603c-4bf1-a600-a371400d2f8c",
        "cartesia_alt_id": "8036098f-cff4-401e-bfba-f0a6a6e5e49b",
        "eleven_voice_env": "ELEVENLABS_VOICE_ALMILLA",
        "eleven_default_id": "EXAVITQu4vr4xnSDxMaL",
        "edge_voice": "tr-TR-EmelNeural",
        "rate": "+4%",
        "label": "Almilla (Kadın)",
    },
    "andrew": {
        "cartesia_voice_env": "CARTESIA_VOICE_BORA",
        "cartesia_default_id": "c98c0a56-3371-4263-9aa5-abd5d5090c26",
        "cartesia_alt_id": "c1cfee3d-532d-47f8-8dd2-8e5b2b66bf1d",
        "eleven_voice_env": "ELEVENLABS_VOICE_BORA",
        "eleven_default_id": "onwK4e9ZLuTAKqWW03F9",
        "edge_voice": "tr-TR-AhmetNeural",
        "rate": "+4%",
        "label": "Bora (Erkek)",
    },
}

_VOICE_ALIASES: Dict[str, str] = {
    "almilla": "almila",
    "almila": "almila",
    "emma": "almila",
    "emel": "almila",
    "defne": "almila",
    "leyla": "almila",
    "elif": "almila",
    "kadin": "almila",
    "kadın": "almila",
    "ava": "almila",
    "bora": "bora",
    "brian": "bora",
    "ahmet": "bora",
    "kerem": "bora",
    "taylan": "bora",
    "kaan": "bora",
    "erkek": "bora",
    "andrew": "bora",
}

_INLINE_MAP = [
    (r"\\pi\s*\^\s*\{?e\}?", "beklenen enflasyon"),
    (r"u\s*(?:\^\s*\{?\*\}?|_\s*\{?n\}?)", "doğal işsizlik oranı"),
    (r"k\s*\^\s*\{?\*\}?", "kararlı durum sermayesi"),
    (r"y\s*\^\s*\{?\*\}?", "kararlı durum çıktısı"),
    (r"P\s*\^\s*\{?\*\}?", "denge fiyatı"),
    (r"Q\s*\^\s*\{?\*\}?", "denge miktarı"),
    (r"\\frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}", r"\1 bölü \2"),
    (r"\\Delta", "değişim "),
    (r"\\%", " yüzde "),
    (r"\\pi\b", "pi"),
    (r"\\alpha\b", "alfa"),
    (r"\\beta\b", "beta"),
    (r"\\gamma\b", "gama"),
    (r"\\delta\b", "delta"),
    (r"\\sigma\b", "sigma"),
    (r"\\theta\b", "teta"),
    (r"\\lambda\b", "lambda"),
    (r"\\times|\\cdot", " çarpı "),
    (r"\\le\b|\\leq\b", " küçük eşit "),
    (r"\\ge\b|\\geq\b", " büyük eşit "),
    (r"\\neq\b", " eşit değil "),
    (r"\\approx\b", " yaklaşık "),
]

_TTS_CACHE: "OrderedDict[str, Tuple[bytes, str]]" = OrderedDict()
_TTS_CACHE_LOCK = threading.Lock()
_TTS_CACHE_MAX = 48

_ENGINE_COOLDOWN: Dict[str, Tuple[float, str]] = {}
_LAST_TTS_STATE: Dict[str, Any] = {
    "last_engine": "",
    "last_ttfb_ms": 0,
    "last_error": "",
}


def _get_tts_env() -> Dict[str, str]:
    try:
        try:
            from app.providers import load_all_env_keys
        except ImportError:
            from providers import load_all_env_keys  # type: ignore
        keys = load_all_env_keys()
    except Exception:
        keys = {}
    merged = dict(keys)
    for k in (
        "CARTESIA_API_KEY",
        "ELEVENLABS_API_KEY",
        "GEMINI_API_KEY",
        "GROQ_API_KEY",
        "CARTESIA_VOICE_ALMILLA",
        "CARTESIA_VOICE_BORA",
        "ELEVENLABS_VOICE_ALMILLA",
        "ELEVENLABS_VOICE_BORA",
    ):
        if not merged.get(k) and os.environ.get(k):
            merged[k] = os.environ[k]
    for secret_k in ("ELEVENLABS_API_KEY", "CARTESIA_API_KEY"):
        raw_val = (merged.get(secret_k) or "").strip()
        if raw_val:
            parts = []
            for item in raw_val.split(","):
                tok = item.strip()
                if tok.lower().startswith("sk_") and not tok.startswith("sk_"):
                    tok = "sk_" + tok[3:]
                if tok:
                    parts.append(tok)
            merged[secret_k] = ",".join(parts)
    return merged


def _first_key(raw: str) -> str:
    return (raw or "").split(",")[0].strip()


def _is_in_cooldown(engine_tag: str) -> bool:
    item = _ENGINE_COOLDOWN.get(engine_tag)
    return bool(item and time.monotonic() < item[0])


def _mark_cooldown(engine_tag: str, reason: str, sec: float = 180.0) -> None:
    _ENGINE_COOLDOWN[engine_tag] = (time.monotonic() + sec, reason[:180])


def get_voice_engine_status() -> Dict[str, Any]:
    """`/api/voice/status` ve arayüz için gerçek aktif TTS/STT motor durumunu döner."""
    env = _get_tts_env()
    has_cartesia = bool(_first_key(env.get("CARTESIA_API_KEY", "")))
    has_eleven = bool(_first_key(env.get("ELEVENLABS_API_KEY", "")))
    has_gemini = bool(_first_key(env.get("GEMINI_API_KEY", "")))
    has_groq = bool(_first_key(env.get("GROQ_API_KEY", "")))

    cartesia_blocked = _is_in_cooldown("cartesia")
    eleven_blocked = _is_in_cooldown("elevenlabs")

    if has_cartesia and not cartesia_blocked:
        active_id = f"cartesia/{CARTESIA_MODEL_ID}"
        active_label = "Cartesia Sonic 3.6"
    elif has_eleven and not eleven_blocked:
        active_id = f"elevenlabs/{ELEVENLABS_MODEL_ID}"
        active_label = "ElevenLabs Flash v2.5"
    else:
        active_id = "edge-tts/fallback"
        active_label = "Acil Yedek (Edge-TTS)"

    tts_chain: List[Dict[str, Any]] = [
        {
            "engine": f"cartesia/{CARTESIA_MODEL_ID}",
            "label": "Cartesia Sonic 3.6",
            "configured": has_cartesia,
            "healthy": has_cartesia and not cartesia_blocked,
        },
        {
            "engine": f"elevenlabs/{ELEVENLABS_MODEL_ID}",
            "label": "ElevenLabs Flash v2.5",
            "configured": has_eleven,
            "healthy": has_eleven and not eleven_blocked,
        },
        {
            "engine": "edge-tts/fallback",
            "label": "Acil Yedek (Edge-TTS)",
            "configured": True,
            "healthy": True,
        },
    ]
    stt_chain: List[str] = []
    if has_eleven:
        stt_chain.append("elevenlabs/scribe_v2")
    if has_gemini:
        stt_chain.append("gemini/gemini-3.5-flash-lite")
    if has_groq:
        stt_chain.append("groq/whisper-large-v3-turbo")

    return {
        "tts_active_engine": active_id,
        "tts_active_label": active_label,
        "last_used_tts_engine": _LAST_TTS_STATE.get("last_engine") or active_id,
        "last_ttfb_ms": _LAST_TTS_STATE.get("last_ttfb_ms") or 0,
        "tts_chain": tts_chain,
        "stt_chain": stt_chain,
        "voices": {
            "almila": {
                "label": VOICE_CATALOG["almila"]["label"],
                "cartesia_voice_id": env.get("CARTESIA_VOICE_ALMILLA") or VOICE_CATALOG["almila"]["cartesia_default_id"],
                "elevenlabs_voice_id": env.get("ELEVENLABS_VOICE_ALMILLA") or VOICE_CATALOG["almila"]["eleven_default_id"],
            },
            "bora": {
                "label": VOICE_CATALOG["bora"]["label"],
                "cartesia_voice_id": env.get("CARTESIA_VOICE_BORA") or VOICE_CATALOG["bora"]["cartesia_default_id"],
                "elevenlabs_voice_id": env.get("ELEVENLABS_VOICE_BORA") or VOICE_CATALOG["bora"]["eleven_default_id"],
            },
        },
    }


def resolve_voice_spec(voice_key: str = "almila") -> Tuple[str, Dict[str, str]]:
    raw_key = (voice_key or "almila").strip().lower()
    norm_key = _VOICE_ALIASES.get(raw_key, raw_key)
    if norm_key not in VOICE_CATALOG:
        norm_key = "almila"
    return norm_key, VOICE_CATALOG[norm_key]


def _speak_inline_math(expr: str) -> str:
    e = expr.strip()
    for pat, rep in _INLINE_MAP:
        e = re.sub(pat, rep, e)
    e = re.sub(r"%\s*(\d+(?:[.,]\d+)?)", r"yüzde \1", e)
    e = re.sub(r"(\d+(?:[.,]\d+)?)\s*%", r"yüzde \1", e)
    e = re.sub(r"\\[a-zA-Z]+", " ", e)
    e = re.sub(r"[{}()^_]", " ", e)
    e = e.replace("=", " eşittir ").replace("+", " artı ").replace("-", " eksi ").replace("%", " yüzde ")
    e = re.sub(r"\s+", " ", e).strip()
    if not e or len(e) > 110:
        return "matematiksel ifade"
    return e


def clean_text_for_tts(text: str, max_chars: int = 3600) -> str:
    try:
        from app.tts_normalizer import normalize_turkish_tts
    except ImportError:
        from tts_normalizer import normalize_turkish_tts  # type: ignore

    t = str(text or "").replace("\r\n", "\n")
    t = re.sub(r"<(?:figure|pre|code|script|style)\b[^>]*>[\s\S]*?</(?:figure|pre|code|script|style)>", " ", t, flags=re.IGNORECASE)
    t = re.sub(r"<img\b[^>]*>", " ", t, flags=re.IGNORECASE)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"\[\[GRAFIK_\d+\]\]", " ", t)
    t = re.sub(r"```[\s\S]*?```", " ", t)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"^\s*\|?[\s:\-]+\|[\s:\-|]*$", "", t, flags=re.MULTILINE)
    t = re.sub(r"\|", ", ", t)
    t = re.sub(r"\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\]", ". Denklem ekranda gösterildi. ", t)
    t = re.sub(
        r"\$([^$\n]+)\$|\\\(([^\n]+?)\\\)",
        lambda m: " " + _speak_inline_math(m.group(1) or m.group(2) or "") + " ",
        t,
    )
    t = t.replace(r"\%", "%").replace(r"\$", "$")
    t = re.sub(r"\(\s*%\s*\)", "(yüzde)", t)
    t = re.sub(r"\bIS\s*[-–]\s*LM\b", "I S L M", t)
    t = re.sub(r"\bAD\s*[-–]\s*AS\b", "A D A S", t)

    lines: List[str] = []
    for raw in t.split("\n"):
        line = re.sub(r"^\s*(?:#{1,6}\s+|[-*•]\s+|\d+[.)]\s+)", "", raw).strip()
        line = re.sub(r"[#*_`~>]", "", line).strip(" ,")
        if not line:
            continue
        if line[-1] not in ".!?:;":
            line += "."
        lines.append(line)
    out = " ".join(lines)
    out = normalize_turkish_tts(out)
    out = re.sub(
        r"\b(denge fiyatı|denge miktarı|doğal işsizlik oranı|beklenen enflasyon|kararlı durum sermayesi|kararlı durum çıktısı)\s+\1\b",
        r"\1",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(r"\.{2,}", ".", out)
    out = re.sub(r"\s+([.,!?;:])", r"\1", out)
    out = re.sub(r"\s+", " ", out).strip()
    return out[:max_chars]


def split_tts_stream_chunks(clean_text: str, first_max: int = 135, next_max: int = 300) -> List[str]:
    """İlk parçayı <=120-150 krk tutarak ilk-ses gecikmesini <1 sn seviyesine indirir."""
    text = (clean_text or "").strip()
    if not text:
        return []
    raw_sents = [s.strip() for s in re.split(r"(?<=[.!?;:])\s+", text) if s.strip()]
    if not raw_sents:
        return [text]

    first = raw_sents[0]
    rest = raw_sents[1:]
    if len(first) > first_max:
        m = re.search(r"[,،]\s+|\s+(?:ve|ancak|fakat|çünkü|dolayısıyla|ise)\s+", first[55:first_max])
        if m:
            cut = 55 + m.end()
            rest = [first[cut:].strip()] + rest
            first = first[:cut].strip()
        else:
            sp = first.rfind(" ", 60, first_max)
            if sp > 0:
                rest = [first[sp + 1 :].strip()] + rest
                first = first[:sp].strip()

    chunks: List[str] = []
    cur = first
    for s in rest:
        lim = first_max if not chunks else next_max
        if len(cur) + 1 + len(s) <= lim:
            cur = f"{cur} {s}"
        else:
            chunks.append(cur)
            cur = s
    if cur:
        chunks.append(cur)
    return chunks


def _is_auth_or_quota_http_error(code: int, detail: str) -> bool:
    if code in (401, 402, 403, 429):
        return True
    low = (detail or "").lower()
    if code == 400 and ("invalid_api_key" in low or "authentication_error" in low or "quota" in low):
        return True
    return False


def _build_cartesia_request(
    chunk_text: str,
    spec: Dict[str, str],
    env: Dict[str, str],
    model_id: str = CARTESIA_MODEL_ID,
) -> Optional[urllib.request.Request]:
    ckey = _first_key(env.get("CARTESIA_API_KEY", ""))
    if not ckey or _is_in_cooldown("cartesia"):
        return None
    voice_id = (env.get(spec["cartesia_voice_env"]) or spec["cartesia_default_id"]).strip()
    payload = json.dumps({
        "model_id": model_id,
        "transcript": chunk_text,
        "voice": {"mode": "id", "id": voice_id},
        "language": "tr",
        "output_format": {
            "container": "mp3",
            "bit_rate": 128000,
            "sample_rate": 44100,
        },
    }).encode("utf-8")
    return urllib.request.Request(
        "https://api.cartesia.ai/tts/bytes",
        data=payload,
        headers={
            "X-API-Key": ckey,
            "Cartesia-Version": CARTESIA_API_VERSION,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        },
        method="POST",
    )


def _build_elevenlabs_request(chunk_text: str, spec: Dict[str, str], env: Dict[str, str]) -> Optional[urllib.request.Request]:
    ekey = _first_key(env.get("ELEVENLABS_API_KEY", ""))
    if not ekey or _is_in_cooldown("elevenlabs"):
        return None
    voice_id = (env.get(spec["eleven_voice_env"]) or spec["eleven_default_id"]).strip()
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream?output_format=mp3_44100_64"
    payload = json.dumps({
        "text": chunk_text,
        "model_id": ELEVENLABS_MODEL_ID,
        "language_code": "tr",
    }).encode("utf-8")
    return urllib.request.Request(
        url,
        data=payload,
        headers={
            "xi-api-key": ekey,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        },
        method="POST",
    )


async def _stream_http_request_mp3(
    req: urllib.request.Request,
    engine_id: str,
    cooldown_key: str,
) -> AsyncIterator[bytes]:
    """urllib akışını arka plan thread'inden ilk bayt sert 6.0 sn timeout ile asenkron akıtır."""
    loop = asyncio.get_running_loop()
    pkt_q: "queue.Queue[Tuple[str, Any]]" = queue.Queue()
    stop_ev = threading.Event()
    t0 = time.perf_counter()

    def _reader() -> None:
        try:
            with open_pooled_stream(req.full_url, method=req.get_method(), data=req.data, headers=dict(req.header_items()), read_timeout=FIRST_BYTE_TIMEOUT_S) as resp:
                first = resp.read(4096)
                if not first:
                    pkt_q.put(("err", RuntimeError(f"{engine_id} boş ses yanıtı döndü.")))
                    return
                ttfb_ms = int((time.perf_counter() - t0) * 1000)
                _LAST_TTS_STATE["last_engine"] = engine_id
                _LAST_TTS_STATE["last_ttfb_ms"] = ttfb_ms
                pkt_q.put(("data", first))
                while not stop_ev.is_set():
                    blk = resp.read(8192)
                    if not blk:
                        break
                    pkt_q.put(("data", blk))
                pkt_q.put(("end", None))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")[:180]
            if _is_auth_or_quota_http_error(exc.code, detail):
                _mark_cooldown(cooldown_key, f"HTTP {exc.code}: {detail}", sec=180.0)
            pkt_q.put(("err", RuntimeError(f"{engine_id} HTTP {exc.code}: {detail}")))
        except Exception as exc:
            pkt_q.put(("err", RuntimeError(f"{engine_id}: {exc}")))

    threading.Thread(target=_reader, daemon=True).start()
    got_first = False
    try:
        while True:
            wait_s = FIRST_BYTE_TIMEOUT_S if not got_first else 8.0
            kind, payload = await asyncio.wait_for(loop.run_in_executor(None, pkt_q.get), timeout=wait_s)
            if kind == "data":
                got_first = True
                yield payload
            elif kind == "end":
                break
            elif kind == "err":
                raise payload
    finally:
        stop_ev.set()


def _synth_cloud_chunk_sync(chunk_text: str, spec: Dict[str, str], env: Dict[str, str]) -> Optional[Tuple[bytes, str]]:
    """1) Cartesia Sonic 3.6 (yedek: Sonic 3) -> 2) ElevenLabs Flash v2.5 (sert 6.0 sn ilk bayt / okuma timeout)."""
    for c_mid in (CARTESIA_MODEL_ID, CARTESIA_FALLBACK_MODEL_ID):
        t0 = time.perf_counter()
        c_req = _build_cartesia_request(chunk_text, spec, env, model_id=c_mid)
        if c_req is None:
            break
        try:
            with open_pooled_stream(c_req.full_url, method=c_req.get_method(), data=c_req.data, headers=dict(c_req.header_items()), read_timeout=FIRST_BYTE_TIMEOUT_S) as resp:
                first = resp.read(4096)
                ttfb_ms = int((time.perf_counter() - t0) * 1000)
                rest = resp.read()
                data = first + rest
                if len(data) > 256:
                    eng = f"cartesia/{c_mid}"
                    _LAST_TTS_STATE["last_engine"] = eng
                    _LAST_TTS_STATE["last_ttfb_ms"] = ttfb_ms
                    return data, eng
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")[:180]
            _LAST_TTS_STATE["last_error"] = f"cartesia/{c_mid} HTTP {exc.code}: {detail}"
            if _is_auth_or_quota_http_error(exc.code, detail):
                _mark_cooldown("cartesia", f"HTTP {exc.code}: {detail}", sec=180.0)
                break
        except Exception as exc:
            _LAST_TTS_STATE["last_error"] = f"cartesia/{c_mid}: {exc}"
            break

    t1 = time.perf_counter()
    e_req = _build_elevenlabs_request(chunk_text, spec, env)
    if e_req is not None:
        try:
            with open_pooled_stream(e_req.full_url, method=e_req.get_method(), data=e_req.data, headers=dict(e_req.header_items()), read_timeout=FIRST_BYTE_TIMEOUT_S) as resp:
                first = resp.read(4096)
                ttfb_ms = int((time.perf_counter() - t1) * 1000)
                rest = resp.read()
                data = first + rest
                if len(data) > 256:
                    eng = f"elevenlabs/{ELEVENLABS_MODEL_ID}"
                    _LAST_TTS_STATE["last_engine"] = eng
                    _LAST_TTS_STATE["last_ttfb_ms"] = ttfb_ms
                    return data, eng
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")[:180]
            _LAST_TTS_STATE["last_error"] = f"elevenlabs HTTP {exc.code}: {detail}"
            if _is_auth_or_quota_http_error(exc.code, detail):
                _mark_cooldown("elevenlabs", f"HTTP {exc.code}: {detail}", sec=180.0)
        except Exception as exc:
            _LAST_TTS_STATE["last_error"] = f"elevenlabs: {exc}"

    return None


async def _synth_edge_fallback_bytes(chunk_text: str, spec: Dict[str, str]) -> Tuple[bytes, str]:
    """3) Son Acil Yedek: Edge-TTS (sert 6.0 sn ilk bayt timeout)."""
    import edge_tts  # type: ignore

    comm = edge_tts.Communicate(chunk_text, voice=spec["edge_voice"], rate=spec.get("rate", "+4%"))
    buf: List[bytes] = []
    t0 = time.perf_counter()
    ait = comm.stream().__aiter__()
    got_first = False
    while True:
        try:
            msg = await asyncio.wait_for(ait.__anext__(), timeout=(FIRST_BYTE_TIMEOUT_S if not got_first else 8.0))
        except StopAsyncIteration:
            break
        if msg.get("type") == "audio" and msg.get("data"):
            if not got_first:
                got_first = True
                _LAST_TTS_STATE["last_engine"] = "edge-tts/fallback"
                _LAST_TTS_STATE["last_ttfb_ms"] = int((time.perf_counter() - t0) * 1000)
            buf.append(msg["data"])
    data = b"".join(buf)
    if len(data) < 256:
        raise RuntimeError("Acil yedek Edge-TTS ses üretemedi.")
    return data, "edge-tts/fallback"


async def _synth_chunk_with_engine(chunk_text: str, spec: Dict[str, str], env: Dict[str, str]) -> Tuple[bytes, str]:
    cloud = await asyncio.to_thread(_synth_cloud_chunk_sync, chunk_text, spec, env)
    if cloud is not None:
        return cloud
    return await _synth_edge_fallback_bytes(chunk_text, spec)


async def stream_tts_mp3_with_meta(text: str, voice_key: str = "almila") -> Tuple[str, AsyncIterator[bytes]]:
    """İlk ses baytını doğrulayıp `(aktif_motor_id, mp3_byte_iterator)` döner."""
    clean = clean_text_for_tts(text, max_chars=3600)
    if not clean:
        raise ValueError("Seslendirilecek metin boş.")

    real_key, spec = resolve_voice_spec(voice_key)
    env = _get_tts_env()
    status_preview = get_voice_engine_status()["tts_active_engine"]
    cache_key = hashlib.sha1(f"v8-tr:{real_key}:{status_preview}:{clean}".encode("utf-8")).hexdigest()

    with _TTS_CACHE_LOCK:
        cached_item = _TTS_CACHE.get(cache_key)
        if cached_item:
            _TTS_CACHE.move_to_end(cache_key)
            cached_bytes, cached_eng = cached_item
            _LAST_TTS_STATE["last_engine"] = cached_eng

            async def _cached_gen() -> AsyncIterator[bytes]:
                for i in range(0, len(cached_bytes), 16384):
                    yield cached_bytes[i : i + 16384]

            return cached_eng, _cached_gen()

    chunks = split_tts_stream_chunks(clean)
    if not chunks:
        raise ValueError("Seslendirilecek metin boş.")

    # İlk parçada gerçek akışlı sağlayıcıyı hemen başlat ve ilk paketi doğrula -> X-TTS-Engine %100 gerçek!
    first_chunk_text = chunks[0]
    chosen_engine = ""
    first_stream_it: Optional[AsyncIterator[bytes]] = None
    first_pkt: bytes = b""

    for eng_id, cd_key, req_builder in (
        (f"cartesia/{CARTESIA_MODEL_ID}", "cartesia", lambda: _build_cartesia_request(first_chunk_text, spec, env, model_id=CARTESIA_MODEL_ID)),
        (f"cartesia/{CARTESIA_FALLBACK_MODEL_ID}", "cartesia", lambda: _build_cartesia_request(first_chunk_text, spec, env, model_id=CARTESIA_FALLBACK_MODEL_ID)),
        (f"elevenlabs/{ELEVENLABS_MODEL_ID}", "elevenlabs", lambda: _build_elevenlabs_request(first_chunk_text, spec, env)),
    ):
        req_obj = req_builder()
        if req_obj is None:
            continue
        ait = _stream_http_request_mp3(req_obj, eng_id, cd_key).__aiter__()
        try:
            first_pkt = await ait.__anext__()
            chosen_engine = eng_id
            first_stream_it = ait
            break
        except Exception as exc:
            _LAST_TTS_STATE["last_error"] = str(exc)
            continue

    if not chosen_engine:
        fb_bytes, chosen_engine = await _synth_edge_fallback_bytes(first_chunk_text, spec)
        first_pkt = fb_bytes
        first_stream_it = None

    sem = asyncio.Semaphore(2)

    async def _prefetch(ch: str) -> bytes:
        async with sem:
            b, _ = await _synth_chunk_with_engine(ch, spec, env)
            return b

    bg_tasks: List[asyncio.Task[bytes]] = [asyncio.create_task(_prefetch(ch)) for ch in chunks[1:]]

    async def _body_gen() -> AsyncIterator[bytes]:
        collected: List[bytes] = []
        try:
            if first_pkt:
                collected.append(first_pkt)
                yield first_pkt
            if first_stream_it is not None:
                async for pkt in first_stream_it:
                    if pkt:
                        collected.append(pkt)
                        yield pkt
            for tsk in bg_tasks:
                part_bytes = await tsk
                if part_bytes:
                    collected.append(part_bytes)
                    for i in range(0, len(part_bytes), 16384):
                        yield part_bytes[i : i + 16384]
        finally:
            for tsk in bg_tasks:
                if not tsk.done():
                    tsk.cancel()

        if collected:
            full_audio = b"".join(collected)
            with _TTS_CACHE_LOCK:
                _TTS_CACHE[cache_key] = (full_audio, chosen_engine)
                while len(_TTS_CACHE) > _TTS_CACHE_MAX:
                    _TTS_CACHE.popitem(last=False)

    return chosen_engine, _body_gen()


async def stream_tts_mp3(text: str, voice_key: str = "almila") -> AsyncIterator[bytes]:
    _, gen = await stream_tts_mp3_with_meta(text, voice_key=voice_key)
    async for chunk in gen:
        yield chunk


async def synthesize_tts_mp3_with_meta(text: str, voice_key: str = "almila") -> Tuple[bytes, str]:
    eng, gen = await stream_tts_mp3_with_meta(text, voice_key=voice_key)
    parts: List[bytes] = []
    async for chunk in gen:
        parts.append(chunk)
    if not parts:
        raise RuntimeError("Ses verisi üretilemedi.")
    return b"".join(parts), eng


async def synthesize_tts_mp3(text: str, voice_key: str = "almila") -> bytes:
    audio_bytes, _ = await synthesize_tts_mp3_with_meta(text, voice_key=voice_key)
    return audio_bytes


async def synthesize_podcast_turns_mp3(turns: Sequence[Tuple[str, str]]) -> bytes:
    audio_parts: List[bytes] = []
    for speaker, line_text in turns:
        clean = clean_text_for_tts(line_text, max_chars=1800)
        if not clean:
            continue
        spk = (speaker or "").lower()
        v_key = "almila" if any(k in spk for k in ("emel", "almila", "almilla", "kadın", "kadin", "leyla")) else "bora"
        mp3_b = await synthesize_tts_mp3(clean, voice_key=v_key)
        if mp3_b:
            audio_parts.append(mp3_b)
    if not audio_parts:
        raise RuntimeError("Podcast ses verisi üretilemedi.")
    return b"".join(audio_parts)
