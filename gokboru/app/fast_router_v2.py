"""Faz 64 — Sıfır-LLM Derlenmiş Regex/Heuristik Yönlendirici (gokboru/app/fast_router_v2.py).

Ön-LLM karar çağrısını ortadan kaldırarak tur başına çağrı sayısını ~1,05'e
indirir ve <1 ms içinde görev türü, araç bayrakları ve sıfır-LLM deterministik
sohbet başlığı üretir.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List

_CHART_THEORY_RE = re.compile(
    r"\b(arz[\s\-]*talep|is[\s\-]*lm|ad[\s\-]*as|phillips|edgeworth|lac|zarf\s+eğrisi|"
    r"cournot|nash|farksızlık|bütçe\s+doğrusu|marjinal\s+maliyet|grafi[kğ]\w*\s+çiz|"
    r"eğrisi(ni)?\s+çiz|parabol|fonksiyon\s+grafi[kğ]\w*)\b",
    re.IGNORECASE,
)
_CHART_DATA_RE = re.compile(
    r"\b(bar\s+grafi[kğ]\w*|sütun\s+grafi[kğ]\w*|pasta\s+grafi[kğ]\w*|zaman\s+serisi|"
    r"karşılaştırma\s+grafi[kğ]\w*|yıllara\s+göre\s+.*grafi[kğ]\w*|"
    r"enflasyon\s+grafi[kğ]\w*|gsyh\s+grafi[kğ]\w*)\b",
    re.IGNORECASE,
)
_DIAGRAM_RE = re.compile(
    r"\b(akış\s+şeması|flowchart|mermaid|karar\s+ağacı|oyun\s+ağacı|diyagram|mimari\s+şema)\b",
    re.IGNORECASE,
)
_CODE_RE = re.compile(
    r"\b(python|javascript|typescript|html|css|sql|fastapi|kod\s+yaz|hata\s+ayıkla|debug|"
    r"refactor|regex|fonksiyon\s+yaz|script)\b",
    re.IGNORECASE,
)
_ACADEMIC_RE = re.compile(
    r"\b(makale|literatür|openalex|arxiv|doi|atıf|kaynakça|akademik\s+çalışma|ampirik\s+bulgu)\b",
    re.IGNORECASE,
)
_MACRO_RE = re.compile(
    r"\b(tcmb|evds|tüfe|üfe|enflasyon\s+oranı|politika\s+faizi|dolar\s+kuru|fred|gsyh|işsizlik\s+oranı)\b",
    re.IGNORECASE,
)
_WEB_RE = re.compile(
    r"\b(bugün|güncel|son\s+dakika|2026|2027|haber|fiyatı\s+ne\s+kadar|canlı)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class FastRouteDecision:
    task_type: str
    needs_chart: bool
    chart_engine: str  # "" | "theory" | "data" | "diagram"
    needs_academic: bool
    needs_macro_data: bool
    needs_web: bool
    needs_rag: bool
    llm_calls_used: int = 0


def route_query_zero_llm(user_message: str, has_documents: bool = False) -> FastRouteDecision:
    txt = (user_message or "").strip()
    is_diagram = bool(_DIAGRAM_RE.search(txt))
    is_data_chart = bool(_CHART_DATA_RE.search(txt))
    is_theory_chart = bool(_CHART_THEORY_RE.search(txt)) and not is_data_chart and not is_diagram
    is_code = bool(_CODE_RE.search(txt))
    is_academic = bool(_ACADEMIC_RE.search(txt))
    is_macro = bool(_MACRO_RE.search(txt))
    is_web = bool(_WEB_RE.search(txt))

    if is_diagram:
        return FastRouteDecision("diagram", True, "diagram", is_academic, is_macro, is_web, has_documents)
    if is_data_chart:
        return FastRouteDecision("chart_data", True, "data", is_academic, is_macro, is_web, has_documents)
    if is_theory_chart:
        return FastRouteDecision("chart_theory", True, "theory", is_academic, is_macro, is_web, has_documents)
    if is_code:
        return FastRouteDecision("code", False, "", False, False, is_web, has_documents)
    if is_academic:
        return FastRouteDecision("academic", False, "", True, is_macro, is_web, has_documents)
    if is_macro:
        return FastRouteDecision("econ_macro", False, "", False, True, is_web, has_documents)
    return FastRouteDecision("general", False, "", False, False, is_web, has_documents)


def deterministic_chat_title(user_message: str, max_len: int = 44) -> str:
    """Sıfır LLM çağrısıyla temiz, anlamlı sohbet başlığı üretir."""
    clean = re.sub(r"^/[a-zA-ZçğıöşüÇĞİÖŞÜ0-9_-]+\s*", "", (user_message or "").strip())
    clean = re.sub(r"\s+", " ", clean).strip(" .,:;?!\"'")
    if not clean:
        return "Yeni Sohbet"
    words: List[str] = clean.split()
    out = ""
    for w in words:
        cand = f"{out} {w}".strip()
        if len(cand) > max_len:
            break
        out = cand
    if not out:
        out = clean[:max_len].strip()
    return out[0].upper() + out[1:]
