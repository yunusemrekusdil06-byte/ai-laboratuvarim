"""
GÖKBÖRÜ AI — STT Terim Sözlüğü (Faz 2 v2)
Dosya: gokboru/app/stt_terms.py

- Whisper `prompt` alanı ve LLM onarım katmanı için ortak Türkçe terim kaynağı.
- Faz 7 köprüsü: `gokboru/config/stt_user_terms.json` varsa (kişisel terimler + ses düzeltmeleri)
  otomatik okunup her STT çağrısına eklenir. Dosya yoksa sessizce atlanır.
  Biçim: {"terms": ["Terim", ...], "corrections": {"yanlış duyulan": "Doğru"}}
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Tuple

_USER_TERMS_PATH = Path(__file__).resolve().parent.parent / "config" / "stt_user_terms.json"

# Önem sırasına göre: Whisper prompt'unun yalnızca son ~224 token'ı etkilidir, en önemlileri sona konur.
GOKBORU_TERMS = ("Gökbörü", "Kün", "Alaz", "Yalın", "Bilge", "Bora", "Almilla")
SOFTWARE_TERMS = (
    "Python", "FastAPI", "SQLite", "SVG", "PDF", "GitHub", "Matplotlib", "JavaScript",
    "uvicorn", "API", "NVIDIA", "Gemini", "Groq",
)
ECON_TERMS = (
    "Keynes", "Keynesyen", "likidite tuzağı", "Phillips eğrisi", "NAIRU",
    "Edgeworth kutusu", "IS-LM", "AD-AS", "monopolcü rekabet", "tekel",
    "Solow", "Solow büyüme modeli", "dışlama etkisi", "ölü yük", "süper normal kâr",
    "enflasyon", "işsizlik", "marjinal maliyet", "marjinal gelir", "marjinal fayda",
    "farksızlık eğrisi", "sözleşme eğrisi", "Pareto etkinliği", "TCMB", "EVDS", "FRED",
)

# Bilinen ses-metin hatalarının mekanik (LLM'siz, 0 ms) düzeltmesi. Anahtarlar küçük harf, sözcük sınırlı.
BUILTIN_CORRECTIONS: Dict[str, str] = {
    "philips eğrisi": "Phillips eğrisi",
    "philips ayırsı": "Phillips eğrisi",
    "filips eğrisi": "Phillips eğrisi",
    "eçvört kutusu": "Edgeworth kutusu",
    "edgevort kutusu": "Edgeworth kutusu",
    "eçvort kutusu": "Edgeworth kutusu",
    "pareto etkinliği": "Pareto etkinliği",
    "keynes in": "Keynes'in",
    "keynesin": "Keynes'in",
    "likidite tuzagı": "likidite tuzağı",
    "monopolcu rekabet": "monopolcü rekabet",
    "nayru": "NAIRU",
    "nairu": "NAIRU",
    "ayes elem": "IS-LM",
    "is lm": "IS-LM",
    "ad as": "AD-AS",
    "solov": "Solow",
    "fast api": "FastAPI",
    "gök börü": "Gökbörü",
    "gökbörü ai": "Gökbörü AI",
}


@lru_cache(maxsize=1)
def _load_user_file(mtime_key: float) -> Tuple[List[str], Dict[str, str]]:
    try:
        data = json.loads(_USER_TERMS_PATH.read_text(encoding="utf-8"))
        terms = [str(t).strip() for t in (data.get("terms") or []) if str(t).strip()]
        corr = {str(k).strip().lower(): str(v).strip() for k, v in (data.get("corrections") or {}).items() if str(k).strip() and str(v).strip()}
        return terms, corr
    except Exception:
        return [], {}


def user_terms() -> Tuple[List[str], Dict[str, str]]:
    """Kişisel terim/düzeltme sözlüğü (dosya değişince otomatik yeniden okunur)."""
    try:
        return _load_user_file(_USER_TERMS_PATH.stat().st_mtime)
    except OSError:
        return [], {}


def all_corrections() -> Dict[str, str]:
    merged = dict(BUILTIN_CORRECTIONS)
    merged.update(user_terms()[1])
    return merged


def build_whisper_prompt(max_chars: int = 640) -> str:
    """Doğal cümle biçiminde terim ipucu (Whisper prompt'u listeden çok bağlamı taklit eder)."""
    extra = user_terms()[0]
    parts = [
        "Gökbörü yapay zekâ asistanıyla iktisat ve yazılım üzerine Türkçe sohbet.",
        "Yazılım: " + ", ".join(SOFTWARE_TERMS) + ".",
        "İktisat: " + ", ".join(ECON_TERMS) + ".",
    ]
    if extra:
        parts.append("Kişisel terimler: " + ", ".join(extra[:20]) + ".")
    parts.append("Katmanlar: " + ", ".join(GOKBORU_TERMS) + ".")
    text = " ".join(parts)
    while len(text) > max_chars and len(parts) > 2:
        parts.pop(1)  # en az önemli (yazılım) bölümden başlayarak kısalt
        text = " ".join(parts)
    return text[-max_chars:] if len(text) > max_chars else text


def apply_mechanical_corrections(text: str) -> str:
    """Bilinen yanlış duyulan sözcük öbeklerini büyük/küçük harf duyarsız, sözcük sınırıyla düzeltir."""
    out = text or ""
    for wrong, right in sorted(all_corrections().items(), key=lambda kv: -len(kv[0])):
        out = re.sub(rf"(?<!\w){re.escape(wrong)}(?!\w)", right, out, flags=re.IGNORECASE)
    return out


def glossary_for_llm() -> str:
    extra = user_terms()[0]
    return ", ".join(list(ECON_TERMS) + list(SOFTWARE_TERMS) + list(GOKBORU_TERMS) + extra)
