"""
GÖKBÖRÜ AI — Koruyucu Fonetik Onarım Katmanı (Faz 2 v2)
Dosya: gokboru/app/stt_repair.py

Whisper çıktısındaki YALNIZCA bariz terim/ses hatalarını (ör. "Philips ayırsı" -> "Phillips eğrisi") onarır.
Güvenlik: 1) önce mekanik sözlük, 2) hızlı Groq modeli (timeout <= 4 sn), 3) çıktı sıkı eşiklerden geçmezse
reddedilir; hata/timeout olursa ham transkript sessizce döner.
Canlı ölçüm (18.12.2026): llama-3.1-8b-instant Groq'ta 404; openai/gpt-oss-20b 200 OK (~350 ms).
"""

from __future__ import annotations

import difflib
import json
import re
import time
import urllib.request
from typing import Dict, List, Tuple

try:
    from app.stt_terms import apply_mechanical_corrections, glossary_for_llm
except ImportError:  # doğrudan çalıştırma
    from stt_terms import apply_mechanical_corrections, glossary_for_llm

_GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
_REPAIR_MODELS: Tuple[str, ...] = ("openai/gpt-oss-20b",)
_TIMEOUT_S = 3.0
_MAX_WORD_CHANGE_RATIO = 0.4   # kelimelerin en çok %40'ı değişebilir (en az 3 kelimelik pay)
_MIN_TEXT_LEN = 6

_SYSTEM = (
    "Sen bir Türkçe ses-metin (STT) düzeltme filtresisin. Girdi, konuşmanın otomatik yazıya dökümüdür.\n"
    "KURALLAR:\n"
    "1) YALNIZCA ses benzerliğinden doğan bariz terim/özel ad hatalarını düzelt.\n"
    "2) Cümleyi ASLA yeniden yazma, özetleme, kısaltma, genişletme; üslup, kelime sırası ve noktalamayı değiştirme.\n"
    "3) Metin zaten doğruysa girdiyi BİREBİR aynen döndür (tek harf bile değiştirme).\n"
    "4) Yalnızca düzeltilmiş metni yaz; açıklama, tırnak, ön ek ekleme.\n"
    f"Bilinen terimler: {glossary_for_llm()}\n"
    "Örnekler:\n"
    "Girdi: Bana bir Philips ayırsı çizebilir misin\nÇıktı: Bana bir Phillips eğrisi çizebilir misin\n"
    "Girdi: Eçvört kutusunda pareto etkinliğini anlat\nÇıktı: Edgeworth kutusunda Pareto etkinliğini anlat\n"
    "Girdi: Bugün hava çok güzel\nÇıktı: Bugün hava çok güzel"
)


def _word_change_ok(before: str, after: str) -> bool:
    a, b = before.split(), after.split()
    if not a or not b:
        return False
    if abs(len(a) - len(b)) > max(2, int(len(a) * 0.25)):
        return False
    sm = difflib.SequenceMatcher(None, a, b)
    changed = sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal")
    if changed > max(3, int(len(a) * _MAX_WORD_CHANGE_RATIO)):
        return False
    return difflib.SequenceMatcher(None, before.lower(), after.lower()).ratio() >= 0.6


def _clean_llm_text(raw: str) -> str:
    t = (raw or "").strip()
    t = re.sub(r"^(çıktı|düzeltilmiş metin|sonuç)\s*:\s*", "", t, flags=re.IGNORECASE)
    return t.strip().strip('"\'“”').strip()


def _call_groq(model: str, text: str, key: str, timeout_s: float = _TIMEOUT_S) -> str:
    body: Dict = {
        "model": model,
        "temperature": 0,
        "max_tokens": max(160, len(text) // 2 + 120),
        "messages": [{"role": "system", "content": _SYSTEM}, {"role": "user", "content": f"Girdi: {text}\nÇıktı:"}],
    }
    if "gpt-oss" in model:
        body["reasoning_effort"] = "low"
    req = urllib.request.Request(
        _GROQ_CHAT_URL,
        data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json", "User-Agent": "GokboruAI/5.2"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=max(0.4, min(_TIMEOUT_S, float(timeout_s)))) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return _clean_llm_text(((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "")


def repair_transcript(text: str, groq_keys: List[str], timeout_s: float = _TIMEOUT_S) -> Dict[str, object]:
    """Dönüş: {"text": nihai metin, "repair": "none|mechanical|llm|skipped:<neden>", "ms": int}"""
    t0 = time.perf_counter()
    raw = (text or "").strip()
    if len(raw) < _MIN_TEXT_LEN:
        return {"text": raw, "repair": "skipped:short", "ms": 0}

    mech = apply_mechanical_corrections(raw)
    method = "mechanical" if mech != raw else "none"
    best = mech

    budget = max(0.0, min(_TIMEOUT_S, float(timeout_s)))
    if groq_keys and budget >= 0.5:
        deadline = t0 + budget
        for model in _REPAIR_MODELS:
            remaining = deadline - time.perf_counter()
            if remaining < 0.4:
                break
            try:
                cand = _call_groq(model, mech, groq_keys[0], timeout_s=remaining)
            except Exception:
                continue  # 404/429/timeout -> anında ham/mekanik metin
            if cand and cand != mech and _word_change_ok(mech, cand):
                best, method = cand, "llm"
            break  # ilk yanıt veren model karar verir (doğruysa değişmeden kalır)
    return {"text": best, "repair": method, "ms": int((time.perf_counter() - t0) * 1000)}
