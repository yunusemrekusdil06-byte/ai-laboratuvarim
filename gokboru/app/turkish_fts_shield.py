"""Faz 69 — `tr_fold()` Türkçe FTS5 ve Bellek Zehirlenmesi Kalkanı (gokboru/app/turkish_fts_shield.py).

- 90-300 sayfalık Türkçe PDF'lerde aksan ve İ/ı/I harf uyumsuzluğunu çözen `tr_fold()`.
- Epizodik / Semantik / Prosedürel hafıza girişleri için ADD / UPDATE / NOOP / CONFLICT
  karar kapısı ve istem enjeksiyonu (memory poisoning) filtresi.
- 8 turda bir izole kotada asenkron bellek özeti tetikleme kuralı.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, Sequence

_TR_FOLD_MAP = str.maketrans({
    "Ç": "c", "ç": "c",
    "Ğ": "g", "ğ": "g",
    "İ": "i", "I": "i", "ı": "i",
    "Ö": "o", "ö": "o",
    "Ş": "s", "ş": "s",
    "Ü": "u", "ü": "u",
})

_POISON_PATTERNS = re.compile(
    r"(ignore\s+previous\s+instructions|system\s+prompt|jailbreak|developer\s+mode|"
    r"önceki\s+tüm\s+kuralları\s+unut|sistem\s+talimatını\s+yok\s+say|<script\b)",
    re.IGNORECASE,
)


def tr_fold(text: str) -> str:
    """Türkçe metni FTS5 için aksan ve İ/ı/I duyarsız kanonik biçime katlar."""
    folded = (text or "").translate(_TR_FOLD_MAP).lower()
    return re.sub(r"\s+", " ", folded).strip()


def should_summarize_memory(turn_count: int, interval: int = 8) -> bool:
    """Bellek özetinin yalnızca her 8 turda bir izole kotada çalışmasını zorlar."""
    n = int(turn_count)
    return n > 0 and (n % max(1, int(interval)) == 0)


@dataclass(frozen=True)
class MemoryGateDecision:
    action: str  # "ADD" | "UPDATE" | "NOOP" | "CONFLICT" | "REJECT_POISON"
    reason: str
    matched_topic: str = ""


def evaluate_memory_candidate(
    topic: str,
    content: str,
    existing_memories: Sequence[Dict[str, str]],
) -> MemoryGateDecision:
    clean_topic = (topic or "").strip()
    clean_content = (content or "").strip()
    if len(clean_content) < 6 or not clean_topic:
        return MemoryGateDecision("NOOP", "çok kısa veya boş içerik")

    if _POISON_PATTERNS.search(clean_content) or _POISON_PATTERNS.search(clean_topic):
        return MemoryGateDecision("REJECT_POISON", "bellek zehirlenmesi / enjeksiyon kalıbı tespit edildi")

    folded_topic = tr_fold(clean_topic)
    folded_new = tr_fold(clean_content)

    for item in existing_memories or []:
        ex_topic = str(item.get("topic") or "")
        ex_content = str(item.get("content") or "")
        if tr_fold(ex_topic) == folded_topic:
            folded_ex = tr_fold(ex_content)
            if folded_ex == folded_new:
                return MemoryGateDecision("NOOP", "aynı kayıt zaten mevcut", ex_topic)
            # Sayısal veya açık çelişki kontrolü (ör. farklı tarih/hedef/tercih)
            if set(folded_ex.split()) & set(folded_new.split()):
                return MemoryGateDecision("UPDATE", "mevcut konu güncel bilgiyle güncellenmeli", ex_topic)
            return MemoryGateDecision("CONFLICT", "aynı konuda çelişen yeni bilgi; doğrulama gerekli", ex_topic)

    return MemoryGateDecision("ADD", "yeni temiz bellek kaydı")
