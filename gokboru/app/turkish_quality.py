"""
GÖKBÖRÜ AI — Faz 4: Doğal Türkçe Yanıt Kalitesi ve BİLGE AI Entegrasyon Katmanı
Dosya: gokboru/app/turkish_quality.py

1. İngilizce kalıp çevirisi ("çeviri kokan Türkçe") ifadeleri engelleyen sistem disiplini
   ve kod/LaTeX/URL/[[GRAFIK_N]] bloklarına dokunmayan deterministik Türkçe son-temizleyici.
2. TÜBİTAK BİLGEM açık ağırlıklı BİLGE model ailesi (Bilge-gemma3-27B-it, Bilge-gemma3-9B-it,
   Bilge-gemma3-27B-translate) için self-hosted (vLLM / Ollama / HF Endpoint) mimari köprüsü.
"""

from __future__ import annotations

import json
import re
import urllib.request
from typing import Any, Dict, List, Mapping, Optional, Tuple

BILGE_DEFAULT_CHAT_MODEL = "bilge-gemma3-27b-it"
BILGE_FAST_CHAT_MODEL = "bilge-gemma3-9b-it"
BILGE_TRANSLATE_MODEL = "bilge-gemma3-27b-translate"

BILGE_TIER_CHAINS: Dict[str, List[str]] = {
    "yalin": [BILGE_FAST_CHAT_MODEL, BILGE_DEFAULT_CHAT_MODEL, "bilge-27b"],
    "alaz": [BILGE_DEFAULT_CHAT_MODEL, "bilge-27b"],
    "kun": [BILGE_DEFAULT_CHAT_MODEL, "bilge-27b"],
}

TURKISH_QUALITY_CONSTITUTION = (
    "5. DOĞAL TÜRKÇE DİL DİSİPLİNİ & ÇEVİRİ DİLİ YASAĞI:\n"
    "   - İngilizceden birebir çevrilmiş yapay kalıpları ASLA kullanma: 'günün sonunda', 'derinlemesine dalmak', "
    "'masaya yatırmak', 'kritik bir rol oynamaktadır', 'hayati öneme sahiptir', 'anahtar çıkarımlar', "
    "'büyük resmi görmek', 'oyunun kurallarını değiştiren', 'harika bir soru', 'kesinlikle haklısınız'.\n"
    "   - Hantal edilgen çeviri cümleleri ('... tarafından gerçekleştirilmektedir') yerine duru, etken ve doğrudan Türkçe fiiller kur.\n"
    "   - Yerleşik Türkçe iktisat ve yazılım terimlerini esas al: trade-off yerine 'ödünleşim', steady-state yerine 'kararlı durum', "
    "crowding-out yerine 'dışlama etkisi', output gap yerine 'çıktı açığı', indifference curve yerine 'farksızlık eğrisi', "
    "marginal rate of substitution yerine 'marjinal ikame oranı' kullan (gerekirse İngilizcesini yalnızca ilk geçişte parantez içinde ver).\n"
    "   - Yanıt metnine Çince/CJK veya alakasız yabancı alfabe karakterleri sızdırma."
)

# Yalnızca düz metin (kod ve LaTeX dışı) üzerinde uygulanan muhafazakâr çeviri-kalıbı düzeltmeleri
_PROSE_CALQUE_RULES: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"^\s*(?:Harika bir soru[!.,]\s*|Çok güzel bir soru[!.,]\s*|Mükemmel bir soru[!.,]\s*)", re.IGNORECASE), ""),
    (re.compile(r"\bgünün sonunda\b", re.IGNORECASE), "sonuç olarak"),
    (re.compile(r"\banahtar çıkarımlar\b", re.IGNORECASE), "temel bulgular"),
    (re.compile(r"\bderinlemesine dalalım\b", re.IGNORECASE), "ayrıntılı inceleyelim"),
    (re.compile(r"\boyunun kurallarını değiştiren\b", re.IGNORECASE), "çığır açıcı"),
)

# Qwen/çok-dilli modellerin Türkçe akışta zaman zaman sızdırdığı CJK karakter aralığı
_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+")

# Kod bloğu, satır içi kod, LaTeX ($$..$$, $..$, \[..\], \(..\)), URL ve [[GRAFIK_N]] koruma maskesi
_PROTECTED_SPAN_RE = re.compile(
    r"(```[\s\S]*?```|`[^`\n]+`|\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\]|\\\([\s\S]*?\\\)|\$[^$\n]+\$|\[\[GRAFIK_\d+\]\]|https?://\S+)"
)


def strip_cjk_leakage(text: str) -> str:
    """Canlı token akışında kod dışı yabancı CJK karakter sızıntısını temizler."""
    if not text or not _CJK_RE.search(text):
        return text
    return _CJK_RE.sub("", text)


def _match_case(src: str, replacement: str) -> str:
    if not src or not replacement:
        return replacement
    if src[0].isupper():
        return replacement[0].upper() + replacement[1:]
    return replacement


def _clean_prose_segment(seg: str) -> str:
    if not seg:
        return seg
    out = _CJK_RE.sub("", seg)
    for pat, rep in _PROSE_CALQUE_RULES:
        if not rep:
            out = pat.sub("", out)
        else:
            out = pat.sub(lambda m, r=rep: _match_case(m.group(0), r), out)
    return out


def polish_turkish_output(text: str) -> str:
    """Kod bloklarına, LaTeX formüllerine, URL'lere ve [[GRAFIK_N]] etiketlerine dokunmadan Türkçeyi arındırır."""
    raw = str(text or "")
    if not raw:
        return raw
    parts = _PROTECTED_SPAN_RE.split(raw)
    cleaned_parts: List[str] = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            cleaned_parts.append(part)  # korumalı kod / LaTeX / grafik etiketi
        else:
            cleaned_parts.append(_clean_prose_segment(part))
    return "".join(cleaned_parts).strip()


def inspect_bilge_status(keys: Mapping[str, str]) -> Dict[str, Any]:
    """TÜBİTAK BİLGEM BİLGE self-hosted / vLLM / HF Endpoint bağlantı durumunu raporlar."""
    base_url = str(keys.get("BILGE_API_BASE_URL") or "").strip()
    api_key = str(keys.get("BILGE_API_KEY") or "").strip()
    chat_model = str(keys.get("BILGE_MODEL") or "").strip() or BILGE_DEFAULT_CHAT_MODEL
    trans_url = str(keys.get("BILGE_TRANSLATE_URL") or base_url).strip()
    trans_model = str(keys.get("BILGE_TRANSLATE_MODEL") or "").strip() or BILGE_TRANSLATE_MODEL
    rewrite_on = str(keys.get("BILGE_TRANSLATE_REWRITE") or "").strip().lower() in ("1", "true", "yes", "on")
    primary_on = str(keys.get("BILGE_PRIMARY") or "").strip().lower() in ("1", "true", "yes", "on")
    return {
        "configured": bool(base_url),
        "base_url_configured": bool(base_url),
        "api_key_configured": bool(api_key),
        "deployment_mode": "self-hosted-openai-compatible" if base_url else "unconfigured-ready",
        "primary_model": chat_model,
        "translate_model": trans_model,
        "translate_endpoint_ready": bool(trans_url),
        "translate_rewrite_enabled": bool(base_url or trans_url) and rewrite_on,
        "prefer_primary": bool(base_url) and primary_on,
        "supported_family": [BILGE_DEFAULT_CHAT_MODEL, BILGE_FAST_CHAT_MODEL, BILGE_TRANSLATE_MODEL],
    }


def parse_model_override(model_override: Optional[str]) -> Optional[Tuple[str, Optional[str]]]:
    """'bilge/bilge-gemma3-27b-it' veya 'bilge' biçimindeki override dizgesini ayrıştırır."""
    raw = str(model_override or "").strip()
    if not raw or raw.lower() == "auto":
        return None
    if "/" in raw:
        first, rest = raw.split("/", 1)
        pid = first.strip().lower()
        if pid in ("bilge", "nvidia", "groq", "gemini", "openrouter", "cerebras", "cloudflare"):
            return (pid, rest.strip()) if rest.strip() else None
    low = raw.lower()
    if low in ("bilge", "nvidia", "groq", "gemini", "openrouter", "cerebras", "cloudflare"):
        return (low, None)
    if low.startswith("bilge-"):
        return ("bilge", raw)
    return None


def refine_with_bilge_translate(
    text: str,
    keys: Mapping[str, str],
    timeout_sec: float = 6.0,
) -> Tuple[str, bool]:
    """
    Opsiyonel BİLGE-Gemma3-27B-Translate doğal Türkçe üslup düzeltmesi.
    Yalnızca BILGE_TRANSLATE_REWRITE=1 ve uç nokta tanımlıysa çalışır; kod/LaTeX içeriyorsa veya
    hata/timeout olursa orijinal metni hiç bozmadan (text, False) döndürür.
    """
    st = inspect_bilge_status(keys)
    if not st["translate_rewrite_enabled"] or not text.strip():
        return text, False
    # Kod bloğu, yoğun LaTeX veya grafik yer tutucusu olan teknik yanıtları yeniden yazma riskine sokma
    if "```" in text or "$$" in text or "[[GRAFIK_" in text or len(text) > 3600:
        return text, False

    trans_url = str(keys.get("BILGE_TRANSLATE_URL") or keys.get("BILGE_API_BASE_URL") or "").strip().rstrip("/")
    if not trans_url:
        return text, False
    endpoint = trans_url if trans_url.endswith("/chat/completions") else f"{trans_url}/chat/completions"
    headers = {"Content-Type": "application/json", "User-Agent": "GokboruAI/4.4"}
    api_key = str(keys.get("BILGE_API_KEY") or "").split(",")[0].strip()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload = {
        "model": st["translate_model"],
        "temperature": 0.1,
        "max_tokens": min(2048, max(256, len(text))),
        "messages": [
            {
                "role": "system",
                "content": (
                    "Aşağıdaki Türkçe yanıtın hiçbir bilimsel verisini, sayısını, terimini ve Markdown yapısını "
                    "değiştirmeden yalnızca çeviri kokan yapay ifadeleri doğal, duru ve akıcı Türkçeye düzelt. "
                    "Sadece düzeltilmiş metni döndür."
                ),
            },
            {"role": "user", "content": text},
        ],
    }
    try:
        req = urllib.request.Request(endpoint, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        cand = str(((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        if cand and len(cand) >= int(len(text) * 0.65):
            return polish_turkish_output(cand), True
    except Exception:
        pass
    return text, False
