"""GÖKBÖRÜ AI — Deterministik Türkçe TTS Normalleştirici.

URL, dosya yolu ve sürüm etiketlerini koruyarak; ondalık, kesir, yüzde ve
temel iktisat kısaltmalarını Cartesia Sonic 3.6 için doğal Türkçeye çevirir.
"""
from __future__ import annotations

import re
from typing import List

_PROTECT_RE = re.compile(
    r"(https?://\S+|localhost:\d+(?:/\S*)?|\./(?:api|static)/\S+|\bv\d+\.\d+(?:\.\d+)?\b)",
    re.IGNORECASE,
)
_DATE_RE = re.compile(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b")
_PCT_PREFIX_RE = re.compile(r"%\s*(\d+)(?:[.,](\d+))?")
_PCT_SUFFIX_RE = re.compile(r"(\d+)(?:[.,](\d+))?\s*%")
_FRACTION_RE = re.compile(r"(?<!\d)(\d{1,4})\s*/\s*(\d{1,4})(?!\d)")
_DECIMAL_RE = re.compile(r"(?<!\d)(\d+)[.,](\d+)(?!\d)")


def _fmt_num(int_part: str, dec_part: str | None) -> str:
    if dec_part:
        return f"{int_part} virgül {dec_part}"
    return int_part


def normalize_turkish_tts(text: str) -> str:
    """Türkçe TTS için deterministik normalizasyon (URL/yol/sürüm korumalı)."""
    if not text:
        return ""

    stash: List[str] = []

    def _hold(m: re.Match[str]) -> str:
        idx = len(stash)
        stash.append(m.group(0))
        return f" __GB_HOLD_{idx}__ "

    t = _PROTECT_RE.sub(_hold, text)
    t = _DATE_RE.sub(_hold, t)

    # Yüzde ifadeleri (%32,37 / 32.37%)
    t = _PCT_PREFIX_RE.sub(lambda m: f"yüzde {_fmt_num(m.group(1), m.group(2))}", t)
    t = _PCT_SUFFIX_RE.sub(lambda m: f"yüzde {_fmt_num(m.group(1), m.group(2))}", t)

    # İktisat kısaltmaları
    t = re.sub(r"\bMR\s*=\s*MC\b", "marjinal gelir eşittir marjinal maliyet", t)
    t = re.sub(r"\bQ\s*\*", "Q yıldız", t)
    t = re.sub(r"\bP\s*\*", "P yıldız", t)
    t = re.sub(r"\bATC\b", "ortalama toplam maliyet", t)
    t = re.sub(r"\bDWL\b", "ölü yük kaybı", t)

    # Kesir/oran (12/12 -> 12 bölü 12)
    t = _FRACTION_RE.sub(r"\1 bölü \2", t)

    # Ondalık sayılar (32.27 / 32,27 -> 32 virgül 27)
    t = _DECIMAL_RE.sub(lambda m: f"{m.group(1)} virgül {m.group(2)}", t)

    # Korunan tokenları geri yükle
    for idx, orig in enumerate(stash):
        t = t.replace(f"__GB_HOLD_{idx}__", orig)

    return re.sub(r"\s+", " ", t).strip()
