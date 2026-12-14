"""
GÖKBÖRÜ AI v3.0 — Çoklu Motor Otonom Ajan, Gökbörü Yalın/Alaz/Kün ve Auto/Manuel Yönlendirici
Dosya: gokboru/app/agent_core.py (Faz 4 — Part 2 / Eksiksiz Tam Sürüm)

Faz 4 — Part 2 Güncellemeleri:
1. Gökbörü Yalın / Alaz / Kün (tier) katmanları sistem istemine ve ModelRouter'a bağlandı.
2. /yalin, /alaz, /kun slash komutları eklendi (mevcut /hizli, /derin, /konsey, /curut korunur).
3. Abacus AI tarzı Otomatik & Manuel Model Seçici (model_override) stream_reply() akışına eklendi.
4. Grafik üretim garantisi, alıntı/çoklu-komut koruması, yönetici öz-kod kilidi ve
   tam kelime sınırlı piyasa filtresi eksiksiz korunur.

Test Etme:
    python gokboru/app/agent_core.py
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

try:
    from app.db import DEFAULT_PROFILE_ID, DatabaseManager, VALID_MEMORY_CATEGORIES
    from app.manifest_builder import render_manifest_prompt
    from app.providers import (
        AttachmentPart,
        MODE_TO_DEFAULT_TIER,
        ModelRouter,
        TIER_DEFINITIONS,
        load_all_env_keys,
    )
    from app.rag_processor import (
        extract_question_numbers,
        format_chunks_for_prompt,
        is_summary_query,
        search_chunks,
        tokenize_turkish,
        turkish_lower,
    )
    from app.tools_sandbox import (
        ALLOWED_SELF_FILES,
        fetch_market_data,
        fetch_resmi_gazete,
        read_own_code,
        read_webpage_jina,
        run_python_sandbox,
        search_academic_papers,
    )
except ImportError:
    from db import DEFAULT_PROFILE_ID, DatabaseManager, VALID_MEMORY_CATEGORIES
    from manifest_builder import render_manifest_prompt
    from providers import (
        AttachmentPart,
        MODE_TO_DEFAULT_TIER,
        ModelRouter,
        TIER_DEFINITIONS,
        load_all_env_keys,
    )
    from rag_processor import (
        extract_question_numbers,
        format_chunks_for_prompt,
        is_summary_query,
        search_chunks,
        tokenize_turkish,
        turkish_lower,
    )
    from tools_sandbox import (
        ALLOWED_SELF_FILES,
        fetch_market_data,
        fetch_resmi_gazete,
        read_own_code,
        read_webpage_jina,
        run_python_sandbox,
        search_academic_papers,
    )


TR_TZ = timezone(timedelta(hours=3))
TAVILY_SEARCH_URL = "https://api.tavily.com/search"

VALID_MODES = {"fast", "deep", "council", "devil"}
VALID_TIERS = set(TIER_DEFINITIONS.keys())

TR_MONTHS = {
    1: "Ocak", 2: "Şubat", 3: "Mart", 4: "Nisan", 5: "Mayıs", 6: "Haziran",
    7: "Temmuz", 8: "Ağustos", 9: "Eylül", 10: "Ekim", 11: "Kasım", 12: "Aralık",
}
TR_DAYS = {
    0: "Pazartesi", 1: "Salı", 2: "Çarşamba", 3: "Perşembe",
    4: "Cuma", 5: "Cumartesi", 6: "Pazar",
}

ACADEMIC_SIGNALS: Tuple[str, ...] = (
    "makale", "literatür", "literatur", "atıf", "atif", "doi", "openalex",
    "arxiv", "hakemli", "akademik kaynak", "paper", "journal", "çalışmalar",
)

RESMI_GAZETE_SIGNALS: Tuple[str, ...] = (
    "resmi gazete", "resmî gazete", "resmigazete", "mevzuat değişikliği",
    "bugünkü kararlar", "vergi tebliğ", "cumhurbaşkanı kararı",
)

MARKET_SIGNALS: Tuple[str, ...] = (
    "dolar", "usd", "euro", "eur", "altın", "altin", "ons", "bist", "borsa",
    "xu100", "s&p", "sp500", "nasdaq", "bitcoin", "btc", "petrol",
)

PYTHON_SIGNALS: Tuple[str, ...] = (
    "grafik çiz", "grafiğini çiz", "grafik oluştur", "plot", "matplotlib",
    "python ile hesapla", "python çalıştır", "regresyon hesapla", "integral",
    "varyans hesapla", "dağılım çiz", "simülasyon çalıştır", "korelasyon hesapla",
)

_CHART_NOUN_RE = re.compile(
    r"(?<![a-zçğıöşü0-9])(?:grafik\w*|grafiğ\w*|eğri\w*|egri\w*|şema\w*|sema\w*|diyagram\w*|"
    r"keynesyen\s+as|ad[\-\s]?as|is[\-\s]?lm|phillips|lorenz|laffer|solow|"
    r"arz[\-\s]+talep|dağılım\w*|dagilim\w*|histogram|toplam\s+arz|toplam\s+talep)(?![a-zçğıöşü0-9])"
)
_CHART_VERB_RE = re.compile(
    r"(?<![a-zçğıöşü0-9])(?:çiz\w*|ciz\w*|oluştur\w*|olustur\w*|görselleştir\w*|gorsellestir\w*|plotla\w*)(?![a-zçğıöşü0-9])"
)

WEB_SIGNALS: Tuple[str, ...] = (
    "bugün", "yarın", "dün", "güncel", "son dakika", "haber", "hava durumu",
    "kaç derece", "maç", "kadro", "muhtemel 11", "puan durumu", "tcmb",
    "faiz kararı", "enflasyon açıklandı", "fiyatı ne kadar", "ne oldu",
    "son açıklama", "son açıklaması", "2026", "2027",
)

DOC_SIGNALS: Tuple[str, ...] = (
    "pdf", "belge", "dosya", "görsel", "fotoğraf", "resim", "ekran görüntüsü",
    "slayt", "notlarda", "sayfa", "soru", "kodda", "burada ne yazıyor",
)

SELF_CODE_SIGNALS: Tuple[str, ...] = (
    "kendi kod", "kod mimarin", "kaynak kodun", "kendini geliştir",
    "app/main.py", "app/agent_core.py", "app/db.py", "app/providers.py",
    "app/manifest_builder.py", "app/telemetry_lab.py", "app/tools_sandbox.py",
)

# Slash komutları: (mod, forced_tool, tier)
SLASH_MAP: Dict[str, Tuple[Optional[str], Optional[str], Optional[str]]] = {
    "/hizli": ("fast", None, "yalin"),
    "/yalin": ("fast", None, "yalin"),
    "/alaz": ("fast", None, "alaz"),
    "/kun": ("deep", None, "kun"),
    "/derin": ("deep", None, "kun"),
    "/konsey": ("council", None, "kun"),
    "/curut": ("devil", None, "alaz"),
    "/akademik": (None, "academic", None),
    "/resmigazete": (None, "resmi_gazete", None),
    "/python": (None, "python", None),
    "/ozgelistir": (None, "self_code", None),
}

_AUTO_CHAT_TITLE_RE = re.compile(
    r"^(?:yeni sohbet|screenshot[_\-\s].*|img[_\-\s].*|yapistirilan_metin_\d+.*|metin analizi\s*\(.*\))$|"
    r"\.(?:png|jpe?g|webp|gif|pdf|txt|md|csv|py|js|ts|html|css|json|sql)$",
    re.IGNORECASE,
)

_EXPLICIT_NORM_TRIGGER_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"haf[ıi]za(?:ma|na)\s+kaydet(?![a-zçğıöşü])"),
    re.compile(r"(?:kal[ıi]c[ıi]\s+)?(?:kural|norm)\s+(?:olarak\s+)?(?:kaydet|ekle|yap)(?![a-zçğıöşü])"),
    re.compile(r"norm\s+haline\s+(?:getir|d[öo]n[üu][şs]t[üu]r)(?![a-zçğıöşü])"),
    re.compile(r"anayasa(?:ma|na)\s+(?:ekle|kaydet)(?![a-zçğıöşü])"),
    re.compile(r"k[ıi]rm[ıi]z[ıi]\s+[çc]izgi\s+olarak\s+(?:kaydet|ekle)(?![a-zçğıöşü])"),
    re.compile(r"bi[r]?\s*daha\s+(?:hep\s+b[öo]yle|cevaplar[ıi]n[ıi]\s+(?:buna|ona)\s+g[öo]re)"),
    re.compile(r"bundan\s+sonra\s+(?:hep|her\s+zaman|cevaplar[ıi]nda|yan[ıi]tlar[ıi]nda)"),
)

_NORM_BOILERPLATE_STRIP_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(
        r"(?:l[üu]tfen\s+)?(?:[öo]nce\s+)?(?:[şs]u\s+(?:komutu|kural[ıi]|normu|bilgiyi|dedi[ğg]imi)\s+|bu\s+dedi[ğg]imi\s+|bunu\s+|[şs]unu\s+)?"
        r"haf[ıi]za(?:ma|na)\s+kaydet(?:\s+ve)?",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:ve\s+)?bi[r]?\s*daha\s+cevaplar[ıi]n[ıi]\s+(?:buna|ona)\s+g[öo]re\s+(?:ver|yaz|kaydet|olu[şs]tur)",
        re.IGNORECASE,
    ),
    re.compile(r"(?:ve\s+)?bi[r]?\s*daha\s+hep\s+b[öo]yle\s+(?:yap|davran|yaz|ver)", re.IGNORECASE),
    re.compile(
        r"(?:bunu\s+|bu\s+dedi[ğg]imi\s+)?(?:kal[ıi]c[ıi]\s+)?(?:kural|norm)\s+(?:olarak\s+)?(?:kaydet|ekle|yap)",
        re.IGNORECASE,
    ),
    re.compile(r"(?:bunu\s+)?norm\s+haline\s+(?:getir|d[öo]n[üu][şs]t[üu]r)", re.IGNORECASE),
    re.compile(r"(?:bunu\s+)?anayasa(?:ma|na)\s+(?:ekle|kaydet)", re.IGNORECASE),
    re.compile(r"(?:bunu\s+)?k[ıi]rm[ıi]z[ıi]\s+[çc]izgi\s+olarak\s+(?:kaydet|ekle)", re.IGNORECASE),
    re.compile(r"\b(?:bu\s+dedi[ğg]imi|[şs]u\s+dedi[ğg]imi|dedi[ğg]imi)\s*$", re.IGNORECASE),
)

_SECONDARY_TASK_TAIL_RE = re.compile(
    r"(?:ve\s+)?(?:sonra(?:da|s[ıi]nda)?\s+)?(?:burada\s+ne\s+yaz[ıi]yor|bunu\s+|[şs]unu\s+)?.*"
    r"(?:[çc]evir|terc[üu]me|[öo]zetle|a[çc][ıi]kla)\b.*$",
    re.IGNORECASE,
)

_CONVERSATIONAL_NORM_HINTS: Tuple[str, ...] = (
    "ss gönder", "ekran görüntüsü", "görmen için", "dediğimi", "ileride senden",
    "atıyorum", "sana bir", "sende ki", "sendeki",
)


def format_turkish_datetime(now: Optional[datetime] = None) -> str:
    dt = now or datetime.now(TR_TZ)
    return (
        f"{dt.day} {TR_MONTHS[dt.month]} {dt.year} {TR_DAYS[dt.weekday()]}, "
        f"{dt.strftime('%H:%M')} (Türkiye / UTC+3)"
    )


def estimate_tokens(text: str) -> int:
    return max(1, len(text or "") // 3)


def _split_quote_and_own(text: str) -> Tuple[str, str]:
    q_lines: List[str] = []
    o_lines: List[str] = []
    for ln in (text or "").splitlines():
        if ln.lstrip().startswith(">"):
            q_lines.append(ln.lstrip()[1:].strip().strip('"\'“”'))
        else:
            o_lines.append(ln)
    return " ".join(q for q in q_lines if q).strip(), "\n".join(o_lines).strip()


def _strip_quoted_lines(text: str) -> str:
    _, own = _split_quote_and_own(text)
    return own


def has_market_signal(q_norm: str) -> bool:
    if not q_norm:
        return False
    for sig in MARKET_SIGNALS:
        pattern = rf"(?<![a-zçğıöşü0-9]){re.escape(sig)}(?![a-zçğıöşü0-9])"
        if re.search(pattern, q_norm):
            return True
    return False


def has_python_signal(q_norm: str) -> bool:
    if not q_norm:
        return False
    if any(sig in q_norm for sig in PYTHON_SIGNALS):
        return True
    if _CHART_NOUN_RE.search(q_norm) and _CHART_VERB_RE.search(q_norm):
        return True
    return False

# --- Grafik Tetikleyici Genisletmesi (Faz 7) ---
_EXPLICIT_GRAPH_RE_V7 = re.compile(
    r"(?<![a-zçğıöşü0-9])(?:"
    r"grafik(?:le|li|leri|ler|ini|i)?|grafiğ(?:i|ini|iyle|inde|inden)|"
    r"diyagram(?:ı|ını|ıyla|la|li)?|şema(?:sı|sını|sıyla|la)?|sema(?:si|sini|siyla|la)?"
    r")(?![a-zçğıöşü0-9])"
)
_CHART_VERB_EXT_V7 = re.compile(
    r"(?<![a-zçğıöşü0-9])(?:göster\w*|goster\w*|açıkla\w*|acikla\w*|anlat\w*|"
    r"ekle\w*|sun\w*|hazırla\w*|hazirla\w*|karşılaştır\w*|karsilastir\w*|analiz)(?![a-zçğıöşü0-9])"
)
_orig_has_python_signal_v7 = has_python_signal
def has_python_signal(q_norm: str) -> bool:
    if _orig_has_python_signal_v7(q_norm):
        return True
    if _EXPLICIT_GRAPH_RE_V7.search(q_norm):
        return True
    if _CHART_NOUN_RE.search(q_norm) and _CHART_VERB_EXT_V7.search(q_norm):
        return True
    return False


def should_auto_rename_chat(existing_title: Optional[str]) -> bool:
    t = (existing_title or "").strip()
    if not t:
        return True
    return _AUTO_CHAT_TITLE_RE.search(t) is not None


def extract_explicit_norm_rule(user_message: str) -> Optional[str]:
    quoted_body, own_text = _split_quote_and_own(user_message)
    raw = re.sub(r"\s+", " ", own_text)
    if len(raw) < 10:
        return None

    low = turkish_lower(raw)
    if not any(pat.search(low) for pat in _EXPLICIT_NORM_TRIGGER_PATTERNS):
        return None

    if ":" in raw:
        before_colon, after_colon = raw.split(":", 1)
        if any(pat.search(turkish_lower(before_colon)) for pat in _EXPLICIT_NORM_TRIGGER_PATTERNS):
            cand = after_colon.strip().strip("\"'“”")
            if len(cand) >= 8 and not any(pat.search(turkish_lower(cand)) for pat in _EXPLICIT_NORM_TRIGGER_PATTERNS):
                return cand[:450]

    quoted_inline = re.search(r'["“]([^"”]{8,400})["”]', raw)
    if quoted_inline:
        cand = quoted_inline.group(1).strip()
        if cand:
            return cand[:450]

    cleaned = raw
    for pat in _NORM_BOILERPLATE_STRIP_PATTERNS:
        cleaned = pat.sub(" ", cleaned)
    cleaned = _SECONDARY_TASK_TAIL_RE.sub("", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.;:-—–\"'“”")
    cleaned = re.sub(r"^(?:ve|de|da|ki|önce|sonra|sonrada)\s+", "", cleaned, flags=re.IGNORECASE).strip(" ,.;:-—–")
    cleaned = re.sub(r"\s+(?:ve|de|da|bunu|önce|sonra)$", "", cleaned, flags=re.IGNORECASE).strip(" ,.;:-—–")

    if len(cleaned) < 8:
        if quoted_body and len(quoted_body) >= 10:
            return quoted_body[:450]
        return None

    return cleaned[:450]


def parse_slash_command(
    user_message: str,
    current_mode: str = "fast",
    current_tier: Optional[str] = None,
) -> Tuple[str, str, Dict[str, bool], Optional[str]]:
    """
    Mesaj başındaki slash komutlarını (/yalin, /alaz, /kun, /konsey, /python vb.) ayrıştırır.
    Dönüş: (temiz_mesaj, aktif_mod, zorunlu_araçlar, aktif_katman)
    """
    text = (user_message or "").strip()
    mode = current_mode if current_mode in VALID_MODES else "fast"
    tier = current_tier.strip().lower() if (current_tier and current_tier.strip().lower() in VALID_TIERS) else None
    forced: Dict[str, bool] = {}

    if text.startswith("/"):
        parts = text.split(None, 1)
        cmd = turkish_lower(parts[0])
        if cmd in SLASH_MAP:
            new_mode, forced_tool, new_tier = SLASH_MAP[cmd]
            if new_mode:
                mode = new_mode
            if forced_tool:
                forced[forced_tool] = True
            if new_tier:
                tier = new_tier
            text = parts[1].strip() if len(parts) > 1 else text

    return text, mode, forced, tier


@dataclass
class ToolPlan:
    use_documents: bool = False
    use_web: bool = False
    use_academic: bool = False
    use_market: bool = False
    use_resmi_gazete: bool = False
    use_python: bool = False
    use_self_code: bool = False
    self_code_denied: bool = False
    reasons: List[str] = field(default_factory=list)


def decide_tools(
    user_message: str,
    has_documents: bool = False,
    forced: Optional[Dict[str, bool]] = None,
    is_admin: bool = True,
    is_norm_command: bool = False,
) -> ToolPlan:
    forced = forced or {}
    own_msg = _strip_quoted_lines(user_message) or user_message
    q_norm = turkish_lower(own_msg)
    plan = ToolPlan()

    if has_documents:
        q_nums = extract_question_numbers(own_msg)
        if q_nums or is_summary_query(own_msg) or any(sig in q_norm for sig in DOC_SIGNALS):
            plan.use_documents = True
            plan.reasons.append("Yüklü belge/PDF/görsel analizi")
        else:
            plan.use_documents = True
            plan.reasons.append("Aktif oturum belgeleri")

    if is_norm_command and not forced:
        return plan

    if forced.get("academic") or any(sig in q_norm for sig in ACADEMIC_SIGNALS):
        plan.use_academic = True
        plan.reasons.append("Akademik literatür taraması (OpenAlex/arXiv)")

    if forced.get("resmi_gazete") or any(sig in q_norm for sig in RESMI_GAZETE_SIGNALS):
        plan.use_resmi_gazete = True
        plan.reasons.append("Resmi Gazete günlük fihrist taraması")

    if has_market_signal(q_norm):
        plan.use_market = True
        plan.reasons.append("Ham piyasa verisi (Yahoo Finance)")

    if forced.get("python") or has_python_signal(q_norm):
        plan.use_python = True
        plan.reasons.append("Python hesap & grafik motoru")

    wants_self_code = bool(forced.get("self_code") or any(sig in q_norm for sig in SELF_CODE_SIGNALS))
    if wants_self_code:
        if is_admin:
            plan.use_self_code = True
            plan.reasons.append("Kendi kaynak kodlarını inceleme (Yönetici)")
        else:
            plan.self_code_denied = True

    if any(sig in q_norm for sig in WEB_SIGNALS) and not wants_self_code:
        plan.use_web = True
        plan.reasons.append("Güncel web araması")

    return plan


def search_tavily_web(
    query: str,
    api_key: str,
    max_results: int = 5,
    fetch_full_top_page: bool = True,
    timeout: int = 18,
) -> Tuple[str, List[Dict[str, str]]]:
    key = (api_key or "").strip()
    if not key or not query.strip():
        return "", []

    payload = {
        "api_key": key,
        "query": query.strip()[:380],
        "search_depth": "advanced",
        "max_results": max_results,
        "include_answer": True,
    }
    req = urllib.request.Request(
        TAVILY_SEARCH_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "GokboruAI/3.0"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        return f"[Web araması hatası: {exc}]", []

    blocks: List[str] = []
    sources: List[Dict[str, str]] = []

    answer = str(data.get("answer") or "").strip()
    if answer:
        blocks.append(f"[Hızlı Arama Özeti]\n{answer}")

    results = data.get("results") or []
    for idx, item in enumerate(results[:max_results], start=1):
        title = str(item.get("title") or "Kaynak").strip()
        url = str(item.get("url") or "").strip()
        content = str(item.get("content") or "").strip()[:1200]
        if url:
            sources.append({"title": title, "url": url})
        blocks.append(f"[Web {idx}] {title}\nURL: {url}\nÖzet: {content}")

    if fetch_full_top_page and sources:
        top_url = sources[0]["url"]
        full_txt = read_webpage_jina(top_url, max_chars=3200)
        if full_txt and not full_txt.startswith("[Sayfa okunamadı"):
            blocks.append(f"[Tam Sayfa İçeriği — {sources[0]['title']}]\n{full_txt}")

    return "\n\n".join(blocks), sources


def _select_relevant_memories(
    user_message: str,
    memories: Sequence[Dict[str, Any]],
    max_items: int = 12,
) -> List[Dict[str, Any]]:
    if not memories:
        return []
    q_tokens = set(tokenize_turkish(user_message))
    scored: List[Tuple[float, Dict[str, Any]]] = []
    for m in memories:
        score = float(m.get("importance", 3)) * 1.5
        m_tokens = set(tokenize_turkish(f"{m.get('topic', '')} {m.get('content', '')}"))
        overlap = len(q_tokens & m_tokens)
        score += overlap * 4.0
        scored.append((score, dict(m)))
    scored.sort(key=lambda x: -x[0])
    return [item for _, item in scored[:max_items]]


def build_system_prompt(
    core_profile: Dict[str, str],
    relevant_memories: Sequence[Dict[str, Any]],
    lessons: Sequence[Dict[str, Any]],
    profile_meta: Dict[str, Any],
    mode: str = "fast",
    tier: str = "yalin",
    location_label: str = "İzmir",
    rolling_summary: str = "",
    system_manifest: str = "",
    doc_context: str = "",
    web_context: str = "",
    academic_context: str = "",
    market_context: str = "",
    resmi_gazete_context: str = "",
    python_context: str = "",
    self_code_context: str = "",
    self_code_denied: bool = False,
    newly_saved_norm: Optional[str] = None,
    notebook_notes_context: str = "",
    now: Optional[datetime] = None,
) -> str:
    user_name = str(profile_meta.get("name", "Yunus Emre Kuşdil"))
    greeting_name = str(profile_meta.get("greeting_name", "Yunus Bey"))
    user_role = str(profile_meta.get("role", "İktisat • Yazılım"))
    today_str = format_turkish_datetime(now)

    tier_instructions = {
        "yalin": "KATMAN — GÖKBÖRÜ YALIN: Gereksiz uzatmadan, yüksek hız ve netlikle doğrudan cevaba odaklan.",
        "alaz": "KATMAN — GÖKBÖRÜ ALAZ: Dengeli analitik derinlik kur; somut örnekler, mekanizmalar ve araç verilerini temiz sentezle.",
        "kun": (
            "KATMAN — GÖKBÖRÜ KÜN (ZİRVE AKIL): En üst düzey akademik/mühendislik derinliğiyle düşün; "
            "varsayımları, teorik dayanakları, kenar durumları ve alternatif senaryoları eksiksiz çözümle."
        ),
    }

    mode_instructions = {
        "fast": "HIZLI MOD: Net, doğrudan, akıcı ve yüksek doğrulukla yanıt ver.",
        "deep": (
            "DERİN ANALİZ MODU: Konuyu yüzeysellikten arındır; mekanizmaları, varsayımları, "
            "alternatif senaryoları ve varsa sayısal/teorik dayanakları derinlemesine sentezle."
        ),
        "council": (
            "KONSEY MODU (AŞAMA 1): En güçlü, kanıta dayalı birincil analizi üret; "
            "birazdan ikinci bir yapay zekâ hakem bu analizi acımasızca denetleyecek."
        ),
        "devil": (
            "ŞEYTANIN AVUKATI / STRES TESTİ MODU (DALKAVUKLUK YASAK): "
            "Kibar onaylama cümlelerini TAMAMEN kapat. Kullanıcının öne sürdüğü teze, modele, "
            "mali yoruma veya kod mimarisine acımasız bir tez jürisi gibi yaklaş. "
            "Yalnızca en zayıf varsayımları, gizli çelişkileri, gözden kaçan dışsal şokları "
            "ve çürütme senaryolarını keskin ama yapıcı biçimde masaya yatır."
        ),
    }

    parts = [
        "Sen GÖKBÖRÜ AI v3.0'sın. Yunus Emre Kuşdil ve Samet Temizer tarafından geliştirilen çoklu-motorlu analitik yapay zekâ platformusun.",
        f"BUGÜNÜN KESİN TARİHİ VE SAATİ: {today_str}\nAKTİF KONUM: {location_label}",
        f"AKTİF KULLANICI: {user_name} (Hitap: {greeting_name} | Odak: {user_role})",
        f"{tier_instructions.get(tier, tier_instructions['alaz'])}\nAKTİF BİLİŞSEL MOD: {mode_instructions.get(mode, mode_instructions['fast'])}",
        "TEMEL ANAYASA VE KALİTE KURALLARI:\n"
        "1. SOHBET DEVAMLILIĞI: Devam eden bir sohbette ASLA her cevaba 'Merhaba Yunus Bey' / 'Merhaba Samet Bey' "
        "diyerek sıfırdan başlama! Önceki mesajların doğal devamı olarak doğrudan konuya gir.\n"
        "2. ÇOK ALANLI UZMANLIK + GÜNDELİK DENGE: İktisat, Maliye (Kamu Maliyesi, Vergi Hukuku, Bütçe), Nörofinans "
        "ve Yazılım Mühendisliğinde akademik/teknik derinlik kur; gündelik yaşam, spor, hava durumu ve genel kültür "
        "sorularında ise tamamen doğal, akıcı ve sağduyulu konuş (zorla ekonomi jargonu sokma).\n"
        "3. SIFIR HALÜSİNASYON KİLİDİ: Kaynaklarda (web, akademik, belge) yer almayan futbolcu kadrosunu, makale DOI'sini, "
        "kanun maddesini veya görmediğin bir nesneyi ASLA kendi eski bilgilerinden uydurma! Güncel kaynakta yoksa bunu açıkça söyle.\n"
        "4. BELGE VE GÖRSEL FARKINDALIĞI: Aşağıda 'YÜKLÜ VE ERİŞİLEBİLİR BELGELER' veya ekli PDF/görsel varsa bunları "
        "doğrudan görebiliyorsun; asla 'PDF göremiyorum' deme, doğrudan içindeki sayfa/kod/görsele referans ver.\n"
        "5. EPİSTEMİK ÇELİŞKİ DEDEKTÖRÜ: Kullanıcının bugünkü iddiası geçmiş hafıza kayıtlarındaki bir teziyle veya "
        "kararıyla çelişiyorsa bunu nazikçe fark ettirip eski tezi güncellemek isteyip istemediğini sor.\n"
        "6. GRAFİK, EĞRİ VE MATEMATİK KURALI (KESİN YASAK): ASLA metin veya kod bloğu içinde '|', '-', '/' "
        "karakterleriyle ASCII-art şekil çizme, satırlarca boş çizgi tekrarlama ve kullanıcıya '/python yazıp kendin çalıştır' deme! "
        "Aşağıda Python motorundan üretilen görsel grafik varsa doğrudan onu yorumla; grafik üretilemediyse ASCII çizmeye kalkışma, "
        "yalnızca temiz kavramsal açıklama yap. Tüm matematiksel değişkenleri ($Y_f$, $P_0$, $\\alpha$, $\\tau$, $k^*$) "
        "her zaman KaTeX uyumlu LaTeX ($...$ veya $$...$$) biçiminde yaz.\n"
        "7. TÜRKÇE DÜŞÜNME VE SAHTE REFERANS YASAĞI: İç düşünme (muhakeme) sürecini ve nihai yanıtını doğal, temiz TÜRKÇE yürüt. "
        "Sistem manifestosunda yer almayan bir API sağlayıcı, slash komutu, iç doküman kodu veya DOI adresi asla uydurma.",
    ]

    if system_manifest.strip():
        parts.append(system_manifest.strip())

    if newly_saved_norm:
        parts.append(
            "AZ ÖNCE KALICI OLARAK KAYDEDİLEN KULLANICI NOTU/NORMU:\n"
            f"- \"{newly_saved_norm}\"\n"
            "Bu kayıt kullanıcının kalıcı hafızasına/anayasasına işlendi. Yanıtının başında bunu kısaca onayla; "
            "VE eğer kullanıcının mesajında başka bir istek varsa (ör. metni Türkçeye çevirme, özetleme, açıklama) "
            "onu da eksiksiz ve doğrudan yerine getir."
        )

    if self_code_denied:
        parts.append(
            "GÜVENLİK KISITI (ÖZ-KOD ERİŞİMİ KAPALI):\n"
            "Aktif kullanıcı sistem yöneticisi değildir. Uygulamanın dahili kaynak kodlarını, "
            "dosya içeriklerini veya teknik yama panelini bu oturumda paylaşma; "
            "kaynak kod erişiminin yalnızca baş yönetici hesabına açık olduğunu nazikçe belirt."
        )

    if lessons:
        l_lines = [f"- {l['rule_text']}" for l in lessons[:25]]
        parts.append("KIRMIZI ÇİZGİ HATA/KURAL ANAYASASI (ASLA İHLAL ETME):\n" + "\n".join(l_lines))

    if core_profile:
        p_lines = [f"- {k}: {v}" for k, v in core_profile.items() if str(v).strip()]
        if p_lines:
            parts.append("KULLANICI ÇEKİRDEK PROFİLİ:\n" + "\n".join(p_lines))

    if relevant_memories:
        m_lines = [
            f"- [{m.get('category', 'general')}] {m.get('topic', '')}: {m.get('content', '')}"
            for m in relevant_memories
        ]
        parts.append("ÖĞRENİLEN KALICI HAFIZA:\n" + "\n".join(m_lines))

    if rolling_summary.strip():
        parts.append(f"BU SOHBETİN ÖNCEKİ TUR ÖZETİ:\n{rolling_summary.strip()}")

    if notebook_notes_context.strip():
        parts.append(f"AKTİF YAŞAYAN NOT DEFTERİ SAYFALARI:\n{notebook_notes_context.strip()}")

    if doc_context.strip():
        parts.append(f"YÜKLÜ VE ERİŞİLEBİLİR BELGELER:\n{doc_context.strip()}")

    if academic_context.strip():
        parts.append(f"AKADEMİK LİTERATÜR SONUÇLARI (GERÇEK DOI):\n{academic_context.strip()}")

    if market_context.strip():
        parts.append(market_context.strip())

    if resmi_gazete_context.strip():
        parts.append(resmi_gazete_context.strip())

    if web_context.strip():
        parts.append(f"GÜNCEL WEB ARAMASI SONUÇLARI:\n{web_context.strip()}")

    if python_context.strip():
        parts.append(f"PYTHON HESAP & GRAFİK MOTORU ÇIKTISI:\n{python_context.strip()}")

    if self_code_context.strip():
        parts.append(f"GÖKBÖRÜ KAYNAK KODU (YALNIZCA YÖNETİCİ — SALT-OKUNUR):\n{self_code_context.strip()}")

    return "\n\n".join(parts)


# --- PDF 300 DPI LaTeX & Otomatik Grafik Kurali (PDF v6) ---
PDF_CHART_SYSTEM_ADDON = (
    "\n\n[PDF, LATEX VE GRAFİK ÜRETİM KURALI]\n"
    "- Matematiksel ve iktisadi denklemleri temiz LaTeX ile yaz: bloklar için \\[ ... \\], satır içi için \\( ... \\).\n"
    "- Kullanıcı grafik, eğri, iktisadi model diyagramı (Solow, IS-LM, AD-AS, başabaş, Phillips) veya görselli PDF raporu istediğinde yanıtına ```chart kod bloğu içinde geçerli JSON ekle.\n"
    "- Desteklenen türler: function (x_range, params, curves:[{label,expr,style}], vlines, annotations), line/bar (labels, series:[{label,values}]), scatter (x, y, trendline:true).\n"
    "- JSON içinde yalnız çift tırnak kullan, yorum satırı yazma; expr alanında standart operatörler (+,-,*,/,**,exp,log,sqrt) kullan.\n"
)

_orig_build_system_prompt_v6 = build_system_prompt

def build_system_prompt(*args, **kwargs):
    base = _orig_build_system_prompt_v6(*args, **kwargs)
    if isinstance(base, str) and "[PDF, LATEX VE GRAFİK ÜRETİM KURALI]" not in base:
        return base + PDF_CHART_SYSTEM_ADDON
    return base


def _trim_history_for_budget(
    history: Sequence[Dict[str, Any]],
    max_tokens: int,
    min_keep_messages: int = 8,
) -> List[Dict[str, str]]:
    if not history:
        return []

    formatted = [
        {"role": m["role"], "content": str(m["content"])}
        for m in history
        if m.get("role") in ("user", "assistant") and str(m.get("content", "")).strip()
    ]
    if not formatted:
        return []

    kept: List[Dict[str, str]] = []
    used = 0
    for msg in reversed(formatted):
        t = estimate_tokens(msg["content"])
        if len(kept) >= min_keep_messages and (used + t) > max_tokens:
            break
        content = msg["content"]
        if t > max_tokens // 2 and len(content) > 6000:
            content = content[:6000] + "\n...[kısaltıldı]"
        kept.append({"role": msg["role"], "content": content})
        used += estimate_tokens(content)

    kept.reverse()
    return kept


def _extract_json_block(raw_text: str) -> Optional[Dict[str, Any]]:
    text = (raw_text or "").strip()
    if not text:
        return None
    fenced = re.search(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", text)
    if fenced:
        text = fenced.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


def _extract_python_code_block(raw_text: str) -> str:
    text = (raw_text or "").strip()
    m = re.search(r"```(?:python|py)?\s*([\s\S]*?)```", text)
    if m:
        return m.group(1).strip()
    return text


class GokboruAgent:
    """Gökbörü AI v3.0 Çoklu Motor, Yalın/Alaz/Kün, Grafik Garantili ve Alıntı Korumalı Bilişsel Ajan."""

    def __init__(
        self,
        db: DatabaseManager,
        router: Optional[ModelRouter] = None,
    ) -> None:
        self.db = db
        self.router = router or ModelRouter(load_all_env_keys())

    def _distill_norm_rule(self, raw_rule: str) -> str:
        clean = re.sub(r"\s+", " ", (raw_rule or "").strip())
        if not clean:
            return clean

        low = turkish_lower(clean)
        needs_distill = len(clean) > 85 or any(h in low for h in _CONVERSATIONAL_NORM_HINTS)
        if not needs_distill:
            return clean

        try:
            prompt = [
                {
                    "role": "system",
                    "content": (
                        "Kullanıcının aşağıdaki talimatını veya notunu, hafıza/anayasaya kaydedilecek "
                        "TEK cümlelik, net, gereksiz sohbet/çeviri ifadelerinden ('sana ss gönderdim', "
                        "'bu dediğimi', 'çevir türkçeye' vb.) arındırılmış bir Türkçe kural/not cümlesine dönüştür. "
                        "Yalnızca tek cümleyi döndür; tırnak, madde işareti veya ek açıklama yazma."
                    ),
                },
                {"role": "user", "content": clean[:600]},
            ]
            distilled = (self.router.complete_background(prompt, temperature=0.1) or "").strip()
            distilled = distilled.splitlines()[0].strip(" -•*\"'“”")
            if 10 <= len(distilled) <= 320 and not distilled.startswith("{"):
                return distilled
        except Exception:
            pass
        return clean

    def _collect_attachments_and_docs(
        self,
        user_message: str,
        chat_id: int,
        notebook_id: Optional[int],
        profile_id: str,
    ) -> Tuple[str, List[AttachmentPart]]:
        docs = self.db.list_documents(
            chat_id=chat_id,
            notebook_id=notebook_id,
            profile_id=profile_id,
            include_content=True,
        )
        if not docs:
            return "", []

        attachments: List[AttachmentPart] = []
        direct_blocks: List[str] = []

        for d in docs[:4]:
            raw_path = str(d.get("raw_path") or "").strip()
            mime = str(d.get("mime_type") or "")
            if raw_path and self.router.gemini.enabled:
                p = Path(raw_path)
                if p.is_file() and p.stat().st_size <= 16 * 1024 * 1024:
                    if mime.startswith("image/") or mime == "application/pdf":
                        attachments.append(
                            AttachmentPart(
                                mime_type=mime,
                                data_bytes=p.read_bytes(),
                                filename=str(d.get("filename") or p.name),
                            )
                        )
            content = str(d.get("content") or "").strip()
            if content and len(content) <= 12000:
                direct_blocks.append(f"[{d['filename']}]\n{content}")

        if direct_blocks:
            return "\n\n---\n\n".join(direct_blocks), attachments

        chunks = self.db.get_document_chunks(
            chat_id=chat_id,
            notebook_id=notebook_id,
            profile_id=profile_id,
        )
        selected = search_chunks(user_message, chunks, top_k=6, max_total_chars=8000)
        return format_chunks_for_prompt(selected), attachments

    def _run_python_for_query(self, user_message: str) -> Dict[str, Any]:
        q_low = turkish_lower(user_message)
        expects_plot = bool(_CHART_NOUN_RE.search(q_low) or _CHART_VERB_RE.search(q_low))

        code_prompt = [
            {
                "role": "system",
                "content": (
                    "Sen yalnızca çalıştırılabilir saf Python kodu üreten bir bilimsel ve iktisadi grafik uzmanısın. "
                    "MUTLAKA `import matplotlib.pyplot as plt` ve `plt.figure(figsize=(8, 5))` ile gerçek bir grafik çiz! "
                    "ASLA print() ile ASCII şekil çizme. "
                    "Tasarım standardı: koyu zemin (#0d1117), ana eğri buz mavisi (#38bdf8, linewidth=2.8), "
                    "ikincil rehber çizgileri amber/gümüş (#e5c158, linestyle='--'), temiz Türkçe eksen etiketleri, "
                    "etiketlerin çizgiyle çakışmadığı ok/bölge açıklamaları (annotate) ve `plt.tight_layout()`. "
                    "Keynesyen Toplam Arz (AS) istenirse 3 aşamalı klasik ders kitabı eğrisini çiz: "
                    "(1) Yatay Keynesyen Bölge ($P_0$ sabit), (2) Pozitif eğimli Ara/Geçiş Bölgesi, (3) Dikey Klasik/Tam İstihdam Bölgesi ($Y_f$). "
                    "Yalnızca ```python ... ``` bloğu döndür."
                ),
            },
            {"role": "user", "content": user_message},
        ]
        raw_code = self.router.complete_background(code_prompt, temperature=0.1)
        code = _extract_python_code_block(raw_code)
        if not code:
            return {"ok": False, "code": "", "stdout": "", "stderr": "Python kodu üretilemedi.", "plots": []}

        res = run_python_sandbox(code, timeout=20)
        missing_plot = expects_plot and not res.get("plots")

        if not res["ok"] or missing_plot:
            err_reason = res.get("stderr") or (
                "Hiçbir matplotlib grafiği (plt.figure / plt.plot) üretilmedi! "
                "ASCII/print yerine mutlaka plt.figure() ve plt.plot() ile gerçek görsel grafik üret."
            )
            fix_prompt = [
                {
                    "role": "system",
                    "content": (
                        "Aşağıdaki Python kodunu düzelt ve MUTLAKA gerçek bir matplotlib grafiği (plt.figure + plt.plot) "
                        "üreten hatasız ```python ... ``` kodu döndür."
                    ),
                },
                {
                    "role": "user",
                    "content": f"İstek: {user_message}\n\nEski Kod:\n```python\n{code}\n```\nSorun:\n{err_reason}",
                },
            ]
            fixed_raw = self.router.complete_background(fix_prompt, temperature=0.1)
            fixed_code = _extract_python_code_block(fixed_raw)
            if fixed_code:
                code = fixed_code
                res = run_python_sandbox(code, timeout=20)

        res["code"] = code
        return res

    def _post_turn_cognition(
        self,
        chat_id: int,
        notebook_id: Optional[int],
        profile_id: str,
        user_message: str,
        assistant_reply: str,
    ) -> Dict[str, Any]:
        summary_out: Dict[str, Any] = {
            "memories": [],
            "lessons": [],
            "edges": 0,
            "cards": 0,
            "note_saved": False,
        }

        cog_prompt = [
            {
                "role": "system",
                "content": (
                    "Aşağıdaki kullanıcı-asistan turunu analiz et ve YALNIZCA geçerli bir JSON nesnesi döndür:\n"
                    '{\n'
                    '  "memories": [{"topic": "...", "content": "...", "category": "project|course|decision|claim|preference|general", "importance": 1-5}],\n'
                    '  "lessons": ["Kullanıcı asistanın bir davranışını veya hatasını AÇIKÇA uyardıysa kesin kural cümlesi; çeviri veya sıradan sorularda BOŞ [] bırak"],\n'
                    '  "edges": [{"source": "Kavram A", "relation": "etkiler|parçası|ilişkili", "target": "Kavram B"}],\n'
                    '  "study_cards": [{"concept": "...", "question": "...", "answer": "..."}],\n'
                    '  "notebook_note": {"title": "...", "content": "..."} // yalnızca önemli ders/analiz varsa, yoksa null\n'
                    '}\n'
                    "Önemli değilse dizileri boş [] bırak. Halüsinasyon yapma."
                ),
            },
            {
                "role": "user",
                "content": f"KULLANICI:\n{user_message[:1800]}\n\nASİSTAN:\n{assistant_reply[:2400]}",
            },
        ]

        raw = self.router.complete_background(cog_prompt, temperature=0.1)
        data = _extract_json_block(raw)
        if not data:
            return summary_out

        existing_topics = {
            turkish_lower(m["topic"])
            for m in self.db.list_memories(status=None, limit=200, profile_id=profile_id)
        }
        for item in (data.get("memories") or [])[:3]:
            if not isinstance(item, dict):
                continue
            topic = str(item.get("topic") or "").strip()
            content = str(item.get("content") or "").strip()
            if not topic or not content or turkish_lower(topic) in existing_topics:
                continue
            cat = str(item.get("category") or "general").strip().lower()
            if cat not in VALID_MEMORY_CATEGORIES:
                cat = "general"
            imp = int(item.get("importance") or 3)
            self.db.add_memory(topic, content, category=cat, importance=imp, profile_id=profile_id)
            existing_topics.add(turkish_lower(topic))
            summary_out["memories"].append(topic)

        own_low = turkish_lower(_strip_quoted_lines(user_message))
        is_translation_turn = any(w in own_low for w in ("çevir", "cevir", "tercüme", "tercume"))
        if not is_translation_turn:
            for rule in (data.get("lessons") or [])[:2]:
                rule_txt = str(rule or "").strip()
                if len(rule_txt) >= 6:
                    _, created = self.db.upsert_lesson(
                        rule_txt,
                        source_note="Sohbet içi otomatik öğrenme",
                        profile_id=profile_id,
                    )
                    if created:
                        summary_out["lessons"].append(rule_txt)

        for edge in (data.get("edges") or [])[:4]:
            if not isinstance(edge, dict):
                continue
            src = str(edge.get("source") or "").strip()
            rel = str(edge.get("relation") or "ilişkili").strip()
            tgt = str(edge.get("target") or "").strip()
            if src and tgt:
                self.db.add_knowledge_edge(src, rel, tgt, profile_id=profile_id)
                summary_out["edges"] += 1

        for card in (data.get("study_cards") or [])[:2]:
            if not isinstance(card, dict):
                continue
            concept = str(card.get("concept") or "").strip()
            q = str(card.get("question") or "").strip()
            a = str(card.get("answer") or "").strip()
            if concept and q and a:
                self.db.add_study_card(concept, q, a, notebook_id=notebook_id, profile_id=profile_id)
                summary_out["cards"] += 1

        note = data.get("notebook_note")
        if notebook_id is not None and isinstance(note, dict):
            n_title = str(note.get("title") or "").strip()
            n_content = str(note.get("content") or "").strip()
            if n_title and len(n_content) >= 20:
                self.db.upsert_notebook_page(
                    notebook_id=notebook_id,
                    title=n_title,
                    content=n_content,
                    profile_id=profile_id,
                    auto_generated=True,
                )
                summary_out["note_saved"] = True

        all_msgs = self.db.get_messages(chat_id)
        if len(all_msgs) >= 12 and len(all_msgs) % 6 == 0:
            transcript = "\n".join(f"{m['role']}: {m['content'][:400]}" for m in all_msgs[-10:])
            sum_prompt = [
                {"role": "system", "content": "Bu sohbeti en fazla 4 kısa cümlede Türkçe özetle."},
                {"role": "user", "content": transcript},
            ]
            new_sum = self.router.complete_background(sum_prompt, temperature=0.1)
            if new_sum:
                self.db.update_rolling_summary(chat_id, new_sum[:1200])

        return summary_out

    def stream_reply(
        self,
        chat_id: int,
        user_message: str,
        profile_id: str = DEFAULT_PROFILE_ID,
        notebook_id: Optional[int] = None,
        mode: str = "fast",
        tier: Optional[str] = None,
        model_override: Optional[str] = None,
        location_label: Optional[str] = None,
        auto_extract_memory: bool = True,
        now: Optional[datetime] = None,
    ) -> Iterator[Tuple[str, Any]]:
        chat_row = self.db.get_chat(chat_id, profile_id=profile_id)
        if not chat_row:
            raise ValueError("Sohbet bulunamadı.")

        active_nb_id = notebook_id if notebook_id is not None else chat_row.get("notebook_id")
        profile_meta = self.db.get_profile_meta(profile_id)
        is_admin = bool(profile_meta.get("is_admin"))
        active_location = (location_label or profile_meta.get("default_city") or "İzmir").strip()

        clean_msg, clean_mode, forced, slash_tier = parse_slash_command(
            user_message,
            current_mode=mode,
            current_tier=tier,
        )
        active_tier = slash_tier or MODE_TO_DEFAULT_TIER.get(clean_mode, "yalin")
        active_override = (model_override or "").strip()
        if active_override.lower() == "auto":
            active_override = ""

        prev_msgs = self.db.get_messages(chat_id)
        user_msg_id = self.db.add_message(
            chat_id,
            "user",
            user_message,
            meta={"mode": clean_mode, "tier": active_tier, "model_override": active_override},
        )
        if not prev_msgs and should_auto_rename_chat(chat_row.get("title")):
            title_src = _strip_quoted_lines(clean_msg) or clean_msg
            self.db.rename_chat(chat_id, title_src[:52], profile_id=profile_id)

        # -1. Doğrudan '/pdf [Başlık]' Rapor Dışa Aktarma Komutu (Faz 5)
        try:
            from app.faz5_routes import parse_pdf_slash_command, process_pdf_slash_command
        except ImportError:
            try:
                from faz5_routes import parse_pdf_slash_command, process_pdf_slash_command  # type: ignore
            except ImportError:
                parse_pdf_slash_command = None  # type: ignore
                process_pdf_slash_command = None  # type: ignore

        if parse_pdf_slash_command is not None and parse_pdf_slash_command(user_message) is not None:
            import json as _json
            yield ("status", {"tool": "pdf", "label": "GÖKBÖRÜ PDF Motoru: Rapor hazırlanıyor..."})
            last_assistant_text = ""
            extra_charts = []
            for m_item in reversed(prev_msgs or []):
                if (m_item.get("role") or "").lower() == "assistant":
                    last_assistant_text = str(m_item.get("content") or "")
                    raw_meta = m_item.get("meta")
                    if isinstance(raw_meta, str):
                        try:
                            raw_meta = _json.loads(raw_meta)
                        except Exception:
                            raw_meta = {}
                    if isinstance(raw_meta, dict):
                        for ck in ("charts", "plots", "plot_urls"):
                            val = raw_meta.get(ck)
                            if isinstance(val, list):
                                extra_charts.extend(val)
                        if isinstance(raw_meta.get("plot_url"), str) and raw_meta.get("plot_url"):
                            extra_charts.append(raw_meta["plot_url"])
                    break

            author_name = str(
                profile_meta.get("display_name")
                or profile_meta.get("name")
                or "GÖKBÖRÜ AI"
            )
            pdf_res = process_pdf_slash_command(
                user_message,
                last_assistant_text,
                charts=extra_charts,
                author=author_name,
            )
            reply_md = str(pdf_res.get("markdown_reply") or "PDF işlemi tamamlandı.")
            meta_obj = {
                "mode": clean_mode,
                "tier": active_tier,
                "model": "GÖKBÖRÜ PDF Motoru",
                "pdf_url": pdf_res.get("pdf_url"),
                "pdf_report": pdf_res.get("result"),
            }
            msg_id = self.db.add_message(chat_id, "assistant", reply_md, meta=meta_obj)
            yield ("model", "GÖKBÖRÜ PDF Motoru")
            yield ("token", reply_md)
            yield ("done", {"message_id": msg_id, "user_message_id": user_msg_id, **meta_obj})
            return

        # 0. Doğrudan 'Hafızama Kaydet / Kalıcı Norm Yap' Komutu
        newly_saved_norm: Optional[str] = None
        raw_explicit_rule = extract_explicit_norm_rule(clean_msg)
        if raw_explicit_rule:
            clean_rule = self._distill_norm_rule(raw_explicit_rule)
            lesson_id, created = self.db.upsert_lesson(
                clean_rule,
                source_note="Doğrudan kullanıcı normu",
                profile_id=profile_id,
            )
            newly_saved_norm = clean_rule
            yield (
                "norm_saved",
                {"id": lesson_id, "rule_text": clean_rule, "created": created},
            )

        core_profile = self.db.get_core_profile(profile_id=profile_id)
        all_memories = self.db.list_memories(status="active", limit=60, profile_id=profile_id)
        relevant_memories = _select_relevant_memories(clean_msg, all_memories, max_items=12)
        lessons = self.db.list_lessons(profile_id=profile_id, active_only=True)
        rolling_summary = str(chat_row.get("rolling_summary") or "")

        used_tools: List[str] = []
        all_sources: List[Dict[str, str]] = []
        if core_profile or relevant_memories or lessons:
            used_tools.append("memory")

        existing_docs = self.db.list_documents(chat_id=chat_id, notebook_id=active_nb_id, profile_id=profile_id)
        plan = decide_tools(
            clean_msg,
            has_documents=bool(existing_docs),
            forced=forced,
            is_admin=is_admin,
            is_norm_command=bool(newly_saved_norm),
        )

        doc_context = ""
        attachments: List[AttachmentPart] = []
        if plan.use_documents:
            yield ("status", {"tool": "documents", "label": "Belgeler ve görseller okunuyor..."})
            doc_context, attachments = self._collect_attachments_and_docs(
                clean_msg, chat_id, active_nb_id, profile_id
            )
            if doc_context or attachments:
                used_tools.append("documents")

        notebook_notes_context = ""
        if active_nb_id is not None:
            nb_pages = self.db.list_notebook_pages(active_nb_id)[:4]
            if nb_pages:
                notebook_notes_context = "\n\n".join(
                    f"[{p['title']}]\n{str(p['content'])[:1200]}" for p in nb_pages
                )

        academic_context = ""
        if plan.use_academic:
            yield ("status", {"tool": "academic", "label": "OpenAlex & arXiv hakemli makaleler taranıyor..."})
            academic_context, ac_srcs = search_academic_papers(clean_msg, max_results=5)
            if academic_context:
                used_tools.append("academic")
                all_sources.extend(ac_srcs)

        resmi_gazete_context = ""
        if plan.use_resmi_gazete:
            yield ("status", {"tool": "resmi_gazete", "label": "T.C. Resmi Gazete günlük fihrist taranıyor..."})
            resmi_gazete_context, rg_srcs = fetch_resmi_gazete(now)
            if resmi_gazete_context:
                used_tools.append("resmi_gazete")
                all_sources.extend(rg_srcs)

        market_context = ""
        if plan.use_market:
            yield ("status", {"tool": "market", "label": "Yahoo Finance ham piyasa verileri çekiliyor..."})
            market_context, mk_srcs = fetch_market_data(clean_msg)
            if market_context:
                used_tools.append("market")
                all_sources.extend(mk_srcs)

        web_context = ""
        if plan.use_web and self.router.tavily_api_key:
            yield ("status", {"tool": "web", "label": "Güncel web kaynakları taranıyor..."})
            web_q = _strip_quoted_lines(clean_msg) or clean_msg
            if "hava" in turkish_lower(web_q) and turkish_lower(active_location.split(",")[0]) not in turkish_lower(web_q):
                web_q = f"{active_location} {web_q}"
            web_context, web_srcs = search_tavily_web(web_q, self.router.tavily_api_key)
            if web_context:
                used_tools.append("web")
                all_sources.extend(web_srcs)

        python_context = ""
        py_plots: List[str] = []
        py_code = ""
        if plan.use_python:
            yield ("status", {"tool": "python", "label": "Python hesap ve grafik motoru çalıştırılıyor..."})
            py_res = self._run_python_for_query(_strip_quoted_lines(clean_msg) or clean_msg)
            py_code = str(py_res.get("code") or "")
            py_plots = list(py_res.get("plots") or [])
            if py_res.get("ok") and (py_plots or py_res.get("stdout")):
                used_tools.append("python")
                python_context = (
                    f"Çıktı:\n{py_res.get('stdout', '')}\n"
                    f"Üretilen Görsel Grafikler ({len(py_plots)} adet): {py_plots}\n"
                    "ÖNEMLİ: Görsel grafik zaten kullanıcıya PNG olarak gösterildi. "
                    "Kesinlikle ASCII şekil veya ham çizim kodu yazma; doğrudan grafiği akademik dille yorumla."
                )
                yield ("python_result", {"code": py_code, "stdout": py_res.get("stdout", ""), "plots": py_plots})
            else:
                python_context = (
                    f"Python grafik motoru uyarısı: {py_res.get('stderr', 'Grafik üretilemedi.')}\n"
                    "ÖNEMLİ: ASLA ASCII-art (|---/) çizmeye kalkışma; sadece kavramsal/matematiksel açıklamayı yaz."
                )

        self_code_context = ""
        if plan.use_self_code and is_admin:
            yield ("status", {"tool": "self_code", "label": "Gökbörü kendi kaynak kodlarını inceliyor..."})
            q_low = turkish_lower(clean_msg)
            target_files = [fn for fn in sorted(ALLOWED_SELF_FILES) if fn in q_low]
            if not target_files:
                target_files = ["agent_core.py", "main.py"]
            snippets: List[str] = []
            for fn in target_files[:2]:
                try:
                    snippets.append(f"=== app/{fn} ===\n{read_own_code(fn)[:10000]}")
                except Exception:
                    continue
            if snippets:
                used_tools.append("self_code")
                self_code_context = "\n\n".join(snippets)

        prefer_large = bool(attachments) or len(doc_context) > 6000 or len(self_code_context) > 4000
        token_budget = 60_000 if (self.router.gemini.enabled and (prefer_large or active_tier == "kun")) else 10_000

        recent_jobs = self.db.list_async_jobs(profile_id=profile_id, limit=6)
        system_manifest = render_manifest_prompt(router=self.router, async_jobs=recent_jobs)

        system_prompt = build_system_prompt(
            core_profile=core_profile,
            relevant_memories=relevant_memories,
            lessons=lessons,
            profile_meta=profile_meta,
            mode=clean_mode,
            tier=active_tier,
            location_label=active_location,
            rolling_summary=rolling_summary,
            system_manifest=system_manifest,
            doc_context=doc_context,
            web_context=web_context,
            academic_context=academic_context,
            market_context=market_context,
            resmi_gazete_context=resmi_gazete_context,
            python_context=python_context,
            self_code_context=self_code_context,
            self_code_denied=plan.self_code_denied,
            newly_saved_norm=newly_saved_norm,
            notebook_notes_context=notebook_notes_context,
            now=now,
        )

        history_msgs = _trim_history_for_budget(prev_msgs, max_tokens=token_budget)
        llm_messages: List[Dict[str, str]] = (
            [{"role": "system", "content": system_prompt}]
            + history_msgs
            + [{"role": "user", "content": clean_msg}]
        )

        model_used = ""
        full_reply_parts: List[str] = []
        full_thought_parts: List[str] = []

        if clean_mode == "council":
            used_tools.append("council")
            yield ("status", {"tool": "council", "label": "Konsey Aşama 1: Birincil analiz hazırlanıyor..."})
            draft_parts: List[str] = []
            primary_prov = "gemini"
            for ev, val in self.router.stream_smart(
                messages=llm_messages,
                mode="council",
                tier="kun",
                model_override=active_override or None,
                attachments=attachments,
                prefer_large_context=True,
                temperature=0.3,
            ):
                if ev == "model":
                    model_used = str(val)
                    primary_prov = model_used.split("/")[0]
                    yield ("model", f"Konsey ({model_used})")
                elif ev == "thought":
                    full_thought_parts.append(str(val))
                    yield ("thought", str(val))
                elif ev == "token":
                    draft_parts.append(str(val))
                elif ev == "fallback":
                    yield ("status", {"tool": "fallback", "label": str(val)})

            draft_text = "".join(draft_parts).strip()

            yield ("status", {"tool": "council", "label": "Konsey Aşama 2: İkinci yapay zekâ hakem denetliyor..."})
            critic_msgs = [
                {
                    "role": "system",
                    "content": (
                        "Sen Konsey Modu Bağımsız Hakemisin. Aşağıdaki birincil analizdeki mantıksal boşlukları, "
                        "eksik varsayımları, olası halüsinasyonları ve sahte referansları kısa, keskin ve TÜRKÇE maddelerle eleştir."
                    ),
                },
                {
                    "role": "user",
                    "content": f"SORU:\n{clean_msg}\n\nBİRİNCİL ANALİZ:\n{draft_text[:6000]}",
                },
            ]
            critic_model, critique = self.router.complete_second_opinion(critic_msgs, primary_provider=primary_prov)
            if critique:
                critic_block = f"\n\n[Hakem Denetimi — {critic_model}]\n{critique}\n"
                full_thought_parts.append(critic_block)
                yield ("thought", critic_block)

                yield ("status", {"tool": "council", "label": "Konsey Aşama 3: Hakem notlarıyla nihai sentez yazılıyor..."})
                synth_msgs = [
                    {"role": "system", "content": system_prompt},
                    {
                        "role": "user",
                        "content": (
                            f"Orijinal soru: {clean_msg}\n\n"
                            f"Birincil taslak:\n{draft_text}\n\n"
                            f"Bağımsız hakem eleştirileri:\n{critique}\n\n"
                            "Eleştirilerdeki tüm geçerli noktaları düzelterek, sahte referans üretmeden, "
                            "temiz ve eksiksiz nihai Türkçe yanıtı sun."
                        ),
                    },
                ]
                for ev, val in self.router.stream_smart(
                    messages=synth_msgs,
                    mode="fast",
                    tier="alaz",
                    prefer_large_context=False,
                    temperature=0.25,
                ):
                    if ev == "token":
                        full_reply_parts.append(str(val))
                        yield ("token", str(val))
            else:
                full_reply_parts.append(draft_text)
                yield ("token", draft_text)
        else:
            if clean_mode == "deep" or active_tier == "kun":
                used_tools.append("deep")
                yield ("status", {"tool": "deep", "label": "Gökbörü Kün: Derin analiz ve muhakeme yürütülüyor..."})
            elif clean_mode == "devil":
                used_tools.append("devil")
                yield ("status", {"tool": "devil", "label": "Şeytanın Avukatı: Varsayımlar stres testine alınıyor..."})

            for ev, val in self.router.stream_smart(
                messages=llm_messages,
                mode=clean_mode,
                tier=active_tier,
                model_override=active_override or None,
                attachments=attachments,
                prefer_large_context=prefer_large,
                temperature=0.35 if clean_mode != "devil" else 0.4,
            ):
                if ev == "model":
                    model_used = str(val)
                    yield ("model", model_used)
                elif ev == "thought":
                    full_thought_parts.append(str(val))
                    yield ("thought", str(val))
                elif ev == "token":
                    full_reply_parts.append(str(val))
                    yield ("token", str(val))
                elif ev == "fallback":
                    yield ("status", {"tool": "fallback", "label": str(val)})

        full_reply = "".join(full_reply_parts).strip() or "Yanıt üretilemedi."
        full_thought = "".join(full_thought_parts).strip()

        meta_obj = {
            "tools": used_tools,
            "sources": all_sources,
            "model": model_used,
            "mode": clean_mode,
            "tier": active_tier,
            "model_override": active_override or "auto",
            "plots": py_plots,
            "python_code": py_code,
            "thought": full_thought[:12000],
            "norm_saved": newly_saved_norm,
        }
        msg_id = self.db.add_message(chat_id, "assistant", full_reply, meta=meta_obj)

        if auto_extract_memory and full_reply != "Yanıt üretilemedi." and not newly_saved_norm:
            try:
                cog = self._post_turn_cognition(
                    chat_id=chat_id,
                    notebook_id=active_nb_id,
                    profile_id=profile_id,
                    user_message=user_message,
                    assistant_reply=full_reply,
                )
                if cog["memories"] or cog["lessons"] or cog["edges"] or cog["cards"] or cog["note_saved"]:
                    yield ("cognition_saved", cog)
            except Exception:
                pass

        yield ("done", {"message_id": msg_id, "user_message_id": user_msg_id, **meta_obj})


def generate_podcast_dialogue(
    router: ModelRouter,
    source_text: str,
    topic_title: str = "Gökbörü Ders Özeti",
    profile_name: str = "Yunus Emre Kuşdil",
) -> List[Tuple[str, str]]:
    prompt = [
        {
            "role": "system",
            "content": (
                "Sen iki sunuculu (AHMET ve EMEL) doğal, akıcı, akademik derinliği koruyan bir Türkçe podcast senaristisin. "
                "Her satıra mutlaka 'AHMET:' veya 'EMEL:' ile başla. Robotik başlıklar, madde işareti veya yıldız kullanma; "
                "tamamen doğal konuşma diliyle 10-14 satırlık yoğun bir tartışma yaz."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Konu: {topic_title}\nDinleyici: {profile_name}\n\n"
                f"KAYNAK METİN:\n{source_text[:10000]}"
            ),
        },
    ]
    raw = router.complete_background(prompt, temperature=0.55)
    turns: List[Tuple[str, str]] = []
    for line in (raw or "").splitlines():
        clean = line.strip()
        if not clean:
            continue
        low = turkish_lower(clean)
        if low.startswith("ahmet:"):
            turns.append(("ahmet", clean.split(":", 1)[1].strip()))
        elif low.startswith("emel:"):
            turns.append(("emel", clean.split(":", 1)[1].strip()))
    if not turns and raw.strip():
        turns.append(("ahmet", raw.strip()[:1200]))
    return turns


def run_async_research_job(
    db: DatabaseManager,
    router: ModelRouter,
    job_id: int,
    query: str,
    profile_id: str = DEFAULT_PROFILE_ID,
    notebook_id: Optional[int] = None,
) -> None:
    try:
        db.update_async_job(job_id, "running", "Akademik ve web kaynakları taranıyor...")
        ac_txt, _ = search_academic_papers(query, max_results=5)
        web_txt = ""
        if router.tavily_api_key:
            web_txt, _ = search_tavily_web(query, router.tavily_api_key, max_results=5, fetch_full_top_page=True)

        db.update_async_job(job_id, "running", "Kaynaklar sentezleniyor ve rapor yazılıyor...")
        synth_prompt = [
            {
                "role": "system",
                "content": (
                    "Sen Gökbörü Arka Plan Araştırma Analistisin. Yalnızca aşağıda verilen gerçek kaynaklara "
                    "dayanarak kapsamlı, yapılandırılmış bir Türkçe araştırma raporu yaz. Olmayan DOI/kaynak uydurma."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"ARAŞTIRMA KONUSU: {query}\n\n"
                    f"AKADEMİK KAYNAKLAR:\n{ac_txt or 'Yok'}\n\n"
                    f"WEB KAYNAKLARI:\n{web_txt or 'Yok'}"
                ),
            },
        ]
        report = router.complete_background(synth_prompt, temperature=0.25)
        if not report:
            report = f"# {query}\n\nKaynak taraması tamamlandı ancak özet üretilemedi.\n\n{ac_txt}\n\n{web_txt}"

        target_nb_id = notebook_id
        if target_nb_id is None:
            nbs = db.list_notebooks(profile_id=profile_id)
            if nbs:
                target_nb_id = int(nbs[0]["id"])
            else:
                target_nb_id = db.create_notebook("Uyurken Araştır Raporları", profile_id=profile_id)

        page_id = db.upsert_notebook_page(
            notebook_id=target_nb_id,
            title=f"Araştırma: {query[:70]}",
            content=report,
            profile_id=profile_id,
            auto_generated=True,
        )
        db.update_async_job(
            job_id,
            "done",
            "Rapor tamamlandı ve Not Defterine kaydedildi.",
            result_page_id=page_id,
        )
    except Exception as exc:
        db.update_async_job(job_id, "failed", "Görev hatayla durdu.", error_text=str(exc)[:500])


# =============================================================================
# TESTLER İÇİN SAHTE MODEL YÖNLENDİRİCİSİ VE BİRİM TESTLERİ (FAZ 4 — PART 2)
# =============================================================================

class _MockGemini:
    enabled = True


class _MockModelRouter:
    def __init__(self) -> None:
        self.keys = {
            "GEMINI_API_KEY": "test_gem",
            "GROQ_API_KEY": "test_groq",
            "OPENROUTER_API_KEY": "",
            "TAVILY_API_KEY": "",
        }
        self.gemini = _MockGemini()
        self.tavily_api_key = ""
        self.last_messages: List[Dict[str, str]] = []
        self.last_call_kwargs: Dict[str, Any] = {}

    def status_summary(self) -> Dict[str, Any]:
        return {
            "gemini": {"configured": True, "active_chain": ["gemini-2.5-pro"]},
            "groq": {"configured": True, "active_chain": ["openai/gpt-oss-120b"]},
            "openrouter": {"configured": False, "active_chain": []},
            "bilge": {"configured": False, "active_chain": []},
            "tavily": {"configured": False},
        }

    def list_available_models(self) -> List[Dict[str, Any]]:
        return [
            {"id": "auto", "provider": "auto", "label": "Otomatik Yönlendirici (Önerilen)", "badge": "Auto"},
            {"id": "gemini/gemini-2.5-pro", "provider": "gemini", "model": "gemini-2.5-pro", "label": "Gemini 2.5 Pro", "badge": "GEMINI"},
            {"id": "groq/openai/gpt-oss-120b", "provider": "groq", "model": "openai/gpt-oss-120b", "label": "Groq 120B", "badge": "GROQ"},
        ]

    def stream_smart(
        self,
        messages: List[Dict[str, str]],
        mode: str = "fast",
        attachments: Optional[Sequence[AttachmentPart]] = None,
        prefer_large_context: bool = False,
        temperature: float = 0.35,
        tier: Optional[str] = None,
        model_override: Optional[str] = None,
    ) -> Iterator[Tuple[str, Any]]:
        self.last_messages = list(messages)
        self.last_call_kwargs = {"mode": mode, "tier": tier, "model_override": model_override}
        chosen = model_override or ("gemini/gemini-2.5-pro" if tier == "kun" else "groq/openai/gpt-oss-120b")
        yield ("model", chosen)
        yield ("thought", "Türkçe muhakeme: Varsayımlar kontrol ediliyor.")
        yield ("token", "Gökbörü v3.0 analiz yanıtı hazırlandı.")

    def complete_second_opinion(
        self,
        messages: List[Dict[str, str]],
        primary_provider: str = "gemini",
        temperature: float = 0.25,
    ) -> Tuple[str, str]:
        return ("groq/openai/gpt-oss-120b", "Hakem notu: Varsayım sınırları netleştirildi.")

    def complete_background(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.15,
    ) -> str:
        sys_txt = messages[0].get("content", "") if messages else ""
        if "matplotlib" in turkish_lower(sys_txt):
            return (
                "```python\n"
                "import matplotlib.pyplot as plt\n"
                "plt.figure(figsize=(6, 4))\n"
                "plt.plot([0, 5, 8, 8], [2, 2, 5, 10], color='#38bdf8')\n"
                "plt.title('Keynesyen AS')\n"
                "```"
            )
        if "tek cümlelik" in turkish_lower(sys_txt):
            return "Gökbörü kaynak mimarisi inceleme notu kaydedildi."
        if "podcast" in turkish_lower(sys_txt):
            return "AHMET: Bugün makroekonomi notlarını inceliyoruz.\nEMEL: Özellikle içsel para arzı çok kritik."
        return json.dumps({"memories": [], "lessons": [], "edges": [], "study_cards": [], "notebook_note": None})


def _run_self_tests() -> None:
    db = DatabaseManager(":memory:")
    try:
        # 1. /yalin, /alaz, /kun slash komut ayrıştırma testi
        msg_k, mode_k, _, tier_k = parse_slash_command("/kun Phillips eğrisi derin analiz", "fast")
        assert mode_k == "deep" and tier_k == "kun" and "Phillips" in msg_k
        msg_a, mode_a, _, tier_a = parse_slash_command("/alaz TCMB faiz mekanizması", "fast")
        assert mode_a == "fast" and tier_a == "alaz" and "TCMB" in msg_a

        # 2. Alıntı + çoklu komut koruması
        multi_cmd = (
            '> "Evaluating agent_core.py and main.py architecture"\n\n'
            'önce bunu hafızana kaydet ve sonrada burada ne yazıyor çevir türkçeye'
        )
        extracted = extract_explicit_norm_rule(multi_cmd)
        assert extracted is not None and "çevir" not in extracted.lower() and "agent_core.py" in extracted

        # 3. Gerçek grafik çizimi + PNG üretim doğrulaması
        mock_router = _MockModelRouter()
        agent = GokboruAgent(db=db, router=mock_router)
        py_res = agent._run_python_for_query("Bana Keynesyen Toplam Arz (AS) eğrisini çiz.")
        assert py_res["ok"] and len(py_res["plots"]) == 1
        for p_url in py_res["plots"]:
            p_file = Path(__file__).resolve().parent.parent / p_url.lstrip("/")
            if p_file.is_file():
                p_file.unlink()

        # 4. Manuel model seçici (model_override) + Kün katmanı uçtan uca akış testi
        c_id = db.create_chat("Faz 4 Test", profile_id="yunus")
        events = list(
            agent.stream_reply(
                chat_id=c_id,
                user_message="IS-LM modelinde likidite tuzağını açıkla.",
                profile_id="yunus",
                mode="deep",
                tier="kun",
                model_override="groq/openai/gpt-oss-120b",
                auto_extract_memory=False,
            )
        )
        assert mock_router.last_call_kwargs["tier"] == "kun"
        assert mock_router.last_call_kwargs["model_override"] == "groq/openai/gpt-oss-120b"
        done_payload = [p for ev, p in events if ev == "done"][0]
        assert done_payload["tier"] == "kun" and done_payload["model_override"] == "groq/openai/gpt-oss-120b"
        assert "GÖKBÖRÜ KÜN" in mock_router.last_messages[0]["content"]

        # 5. 'konsey' kelimesi 'ons' altın tetiklememeli
        assert not decide_tools("Konsey modu nasıl çalışıyor?").use_market

        print("FAZ 4 — PART 2 (agent_core.py — YALIN/ALAZ/KÜN + AUTO/MANUEL YÖNLENDİRİCİ) TÜM TESTLER GEÇTİ (5/5)!")
    finally:
        db.close()


if __name__ == "__main__":
    _run_self_tests()