"""Faz 16 & 17 — CLōD Unified Media Router V4 + Live Thinking Stream Trace.

Integrates CLōD (https://api.clod.io/v1 — 50 text, 5 free images, 3 free videos/day)
alongside Pollinations, Unsplash, Pixabay, Coverr, Cartesia, and ElevenLabs, plus
human-readable live Turkish thinking stages for SSE streaming.
"""
from __future__ import annotations

import os
import time
from typing import Any, Dict, List

CLOD_BASE_URL = "https://api.clod.io/v1"

MEDIA_PROVIDERS: Dict[str, List[Dict[str, Any]]] = {
    "image": [
        {"id": "clod", "env": "CLOD_API_KEY", "base_url": CLOD_BASE_URL, "daily_free": 5},
        {"id": "pollinations", "env": "POLLINATIONS_API_KEY", "base_url": "https://image.pollinations.ai", "daily_free": 50},
        {"id": "unsplash", "env": "UNSPLASH_ACCESS_KEY", "base_url": "https://api.unsplash.com", "daily_free": 50},
        {"id": "pixabay", "env": "PIXABAY_API_KEY", "base_url": "https://pixabay.com/api", "daily_free": 100},
    ],
    "video": [
        {"id": "clod", "env": "CLOD_API_KEY", "base_url": CLOD_BASE_URL, "daily_free": 3},
        {"id": "coverr", "env": "COVERR_API_KEY", "base_url": "https://api.coverr.co", "daily_free": 30},
    ],
    "audio": [
        {"id": "cartesia", "env": "CARTESIA_API_KEY", "base_url": "https://api.cartesia.ai", "daily_free": 60},
        {"id": "elevenlabs", "env": "ELEVENLABS_API_KEY", "base_url": "https://api.elevenlabs.io/v1", "daily_free": 30},
    ],
}


def get_media_fleet_status() -> Dict[str, Any]:
    """Return configured status across image, video, and audio provider chains."""
    summary: Dict[str, Any] = {}
    for modality, providers in MEDIA_PROVIDERS.items():
        chain = []
        for p in providers:
            configured = bool((os.getenv(p["env"]) or "").strip())
            chain.append({"id": p["id"], "configured": configured, "daily_free": p["daily_free"]})
        summary[modality] = {
            "total": len(chain),
            "configured": sum(1 for c in chain if c["configured"]),
            "providers": chain,
        }
    return {"version": "v4-clod-unified", "modalities": summary}


THINKING_STAGE_LABELS: Dict[str, str] = {
    "analyzing": "Soru ve bağlam çözümleniyor...",
    "memory": "Kişisel hafıza ve tercihler kontrol ediliyor...",
    "fetching_macro": "TCMB ve FRED makro verileri çekiliyor...",
    "web_search": "Güncel web kaynakları taranıyor...",
    "computing_chart": "Veri serisi hesaplanıp satır içi grafik hazırlanıyor...",
    "drafting_pdf": "Modern tipografiyle Canvas PDF belgesi derleniyor...",
    "synthesizing": "Yanıt sentezleniyor...",
}


def build_thinking_event(stage: str, detail: str = "") -> Dict[str, Any]:
    """Build a structured live thinking SSE event (replaces static 'Grafik çiziyorum' pill)."""
    label = detail.strip() or THINKING_STAGE_LABELS.get(stage, "İşlem yürütülüyor...")
    return {
        "type": "thinking_step",
        "stage": stage,
        "label": label,
        "ts": round(time.time(), 3),
    }
