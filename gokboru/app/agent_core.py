"""
GÖKBÖRÜ AI v7.3 (2/3) — Yazı İçi Doğal Grafik Yerleşimi ([[GRAFIK_1]]),
Grafik Sonrası Hızlı Yorum Akışı, Sunucu Çift-Mesaj Kilidi ve
Evrensel Ajanik Grafik Motoru (v7.3) Entegrasyonu.
Dosya: gokboru/app/agent_core.py
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

try:
    from app.chart_studio import ChartStudio
    from app.engine_progress import progress_topic, analysis_instruction
    from app.chat_lock import get_chat_thread_lock
    from app.db import DEFAULT_PROFILE_ID, DatabaseManager, VALID_MEMORY_CATEGORIES
    from app.decision_gate import GeminiDecisionGate
    from app.manifest_builder import render_manifest_prompt
    from app.providers import (
        AttachmentPart,
        real_income_reply,
        response_instruction,
        MODE_TO_DEFAULT_TIER,
        ModelRouter,
        TIER_DEFINITIONS,
        load_all_env_keys,
        pretty_model_label,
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
    from app.turkish_quality import (
        TURKISH_QUALITY_CONSTITUTION,
        polish_turkish_output,
        refine_with_bilge_translate,
        strip_cjk_leakage,
    )
    from app.google_tools import collect_google_academic_context, search_google_books
    from app.web_search import search_web_multi
except ImportError:
    from chart_studio import ChartStudio
    from engine_progress import progress_topic, analysis_instruction
    from chat_lock import get_chat_thread_lock  # type: ignore
    from db import DEFAULT_PROFILE_ID, DatabaseManager, VALID_MEMORY_CATEGORIES
    from decision_gate import GeminiDecisionGate
    from google_tools import collect_google_academic_context, search_google_books
    from manifest_builder import render_manifest_prompt
    from providers import (
        AttachmentPart,
        real_income_reply,
        response_instruction,
        MODE_TO_DEFAULT_TIER,
        ModelRouter,
        TIER_DEFINITIONS,
        load_all_env_keys,
        pretty_model_label,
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
    from turkish_quality import (
        TURKISH_QUALITY_CONSTITUTION,
        polish_turkish_output,
        refine_with_bilge_translate,
        strip_cjk_leakage,
    )
    from web_search import search_web_multi


TR_TZ = timezone(timedelta(hours=3))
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

SELF_CODE_SIGNALS: Tuple[str, ...] = (
    "kendi kod", "kod mimarin", "kaynak kodun", "kendini geliştir",
    "app/main.py", "app/agent_core.py", "app/db.py", "app/providers.py",
    "app/manifest_builder.py", "app/telemetry_lab.py", "app/tools_sandbox.py",
    "app/decision_gate.py", "app/chart_studio.py", "app/chart_svg.py", "app/chart_vision.py",
)

_MANIFEST_QUERY_SIGNALS: Tuple[str, ...] = (
    "hangi model", "hangi api", "modların", "modlarin", "katmanların", "katmanlarin",
    "yalın", "alaz", "kün", "manifesto", "mimarini", "mimarin", "özelliklerin",
    "ozelliklerin", "slash komut", "uyurken ara", "arka plan görev", "sağlayıcı",
    "saglayici", "kendi sistem", "nasıl çalışıyorsun", "nasil calisiyorsun",
    "kim geliştirdi", "kim gelistirdi", "hangi motor", "bağlı api", "bagli api",
    "grafik motor", "grafik arac", "çizim arac", "cizim arac", "kalite kapı", "kalite kapi",
)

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

MENTION_PLUGIN_MAP: Dict[str, Tuple[Optional[str], Optional[str], Optional[str]]] = {
    "@konsey": ("council", None, "kun"),
    "@curut": ("devil", None, "alaz"),
    "@çürüt": ("devil", None, "alaz"),
    "@grafik": (None, "python", None),
    "@evds": (None, "evds", None),
    "@tcmb": (None, "evds", None),
    "@fred": (None, "fred", None),
    "@web": (None, "web", None),
    "@pdf": (None, "pdf_report", None),
    "@akademik": (None, "academic", None),
    "@resmigazete": (None, "resmi_gazete", None),
    "@gmail": (None, "google_workspace", None),
    "@drive": (None, "google_workspace", None),
    "@takvim": (None, "google_workspace", None),
}

_MENTION_TOKEN_RE = re.compile(r"(?:^|(?<=\s))(@[a-zA-ZçğıöşüÇĞİÖŞÜ0-9_]+)(?=\s|$|[.,!?;:])")

_TRIVIAL_GREETING_RE = re.compile(
    r"^(?:merhaba|selam|selamlar|günaydın|iyi\s+(?:günler|akşamlar|geceler)|"
    r"nasılsın|naber|teşekkür\w*|sağ\s*ol\w*|tamam|ok|eyvallah|harika|süper)[\s!?.]*$",
    re.IGNORECASE,
)

_AUTO_CHAT_TITLE_RE = re.compile(
    r"^(?:yeni sohbet|screenshot[_\-\s].*|img[_\-\s].*|yapistirilan_metin_\d+.*|metin analizi\s*\(.*\))$|"
    r"\.(?:png|jpe?g|webp|gif|pdf|txt|md|csv|py|js|ts|html|css|json|sql)$",
    re.IGNORECASE,
)

_EXPLICIT_CHART_REQUEST_RE = re.compile(
    r"(?:grafi[ğg]\w*|e[ğg]ri\w*|diyagram\w*|şema\w*|sema\w*|şekl\w*|sekl\w*|kutu\w*|edgeworth|phillips|is-lm|ad-as|solow|slutsky|lorenz|laffer|cournot|nash|giffen|lac|sac|zarf|histogram|heatmap|ısı haritası|plot|chart)\s*(?:[^\n.?!]{0,55})?(?:çiz\w*|ciz\w*|oluştur\w*|olustur\w*|göster\w*|goster\w*|üret\w*|uret\w*|görselleştir\w*|gorsellestir\w*)"
    r"|(?:bunu|şunu|sunu|aynısını|aynisini|yeniden|temize|daha\s+zor\s+bir\s+şey|başka\s+bir\s+şey|bir\s+şey)\s*(?:[^\n.?!]{0,24})?(?:çiz\w*|ciz\w*)"
    r"|\b(?:çiz|ciz)(?:er\s*misin|ermisin|sene|elim|ebilir(?:sin|siniz|im|iz|misin|\s*misin)?|ip\s+göster|ip\s+goster|meni|elim\s+mi)?\b"
    r"|\bgörselleştir(?:ebilir\w*|ir\s*misin)?\b",
    re.IGNORECASE,
)

_EXPLICIT_NORM_TRIGGER_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"haf[ıi]za(?:ma|na)\s+(?:kaydet|ekle|al|yaz|i[şs]le)[a-zçğıöşü]*"),
    re.compile(r"(?:kal[ıi]c[ıi]\s+)?(?:kural|norm)(?:lar[ıi]na|lara)?\s+(?:olarak\s+)?(?:kaydet|ekle|yap|al|i[şs]le)[a-zçğıöşü]*"),
    re.compile(r"norm\s+haline\s+(?:getir|d[öo]n[üu][şs]t[üu]r)[a-zçğıöşü]*"),
    re.compile(r"anayasa(?:ma|na)\s+(?:ekle|kaydet|i[şs]le)[a-zçğıöşü]*"),
    re.compile(r"k[ıi]rm[ıi]z[ıi]\s+[çc]izgi\s+olarak\s+(?:kaydet|ekle)[a-zçğıöşü]*"),
    re.compile(r"bi[r]?\s*daha\s+(?:hep\s+b[öo]yle|cevaplar[ıi]n[ıi]\s+(?:buna|ona)\s+g[öo]re)"),
    re.compile(r"bundan\s+sonra\s+(?:hep|her\s+zaman|cevaplar[ıi]nda|yan[ıi]tlar[ıi]nda)"),
)

_NORM_BOILERPLATE_STRIP_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(
        r"(?:l[üu]tfen\s+)?(?:[öo]nce\s+)?(?:[şs]u\s+(?:komutu|kural[ıi]|normu|bilgiyi|dedi[ğg]imi)\s+|bu\s+dedi[ğg]imi\s+|bunlar[ıi]\s+|bunu\s+|[şs]unu\s+)?"
        r"haf[ıi]za(?:ma|na)\s+(?:kaydet|ekle|al|yaz|i[şs]le)[a-zçğıöşü]*(?:\s+ve)?",
        re.IGNORECASE,
    ),
    re.compile(r"(?:ve\s+)?bi[r]?\s*daha\s+cevaplar[ıi]n[ıi]\s+(?:buna|ona)\s+g[öo]re\s+(?:ver|yaz|kaydet|olu[şs]tur)[a-zçğıöşü]*", re.IGNORECASE),
    re.compile(r"(?:ve\s+)?bi[r]?\s*daha\s+hep\s+b[öo]yle\s+(?:yap|davran|yaz|ver)[a-zçğıöşü]*", re.IGNORECASE),
    re.compile(r"(?:bunlar[ıi]\s+|bunu\s+|bu\s+dedi[ğg]imi\s+)?(?:kal[ıi]c[ıi]\s+)?(?:kural|norm)(?:lar[ıi]na|lara)?\s+(?:olarak\s+)?(?:kaydet|ekle|yap|al|i[şs]le)[a-zçğıöşü]*", re.IGNORECASE),
    re.compile(r"(?:bunlar[ıi]\s+|bunu\s+)?norm\s+haline\s+(?:getir|d[öo]n[üu][şs]t[üu]r)[a-zçğıöşü]*", re.IGNORECASE),
    re.compile(r"(?:bunlar[ıi]\s+|bunu\s+)?anayasa(?:ma|na)\s+(?:ekle|kaydet|i[şs]le)[a-zçğıöşü]*", re.IGNORECASE),
    re.compile(r"(?:bunlar[ıi]\s+|bunu\s+)?k[ıi]rm[ıi]z[ıi]\s+[çc]izgi\s+olarak\s+(?:kaydet|ekle)[a-zçğıöşü]*", re.IGNORECASE),
    re.compile(r"\b(?:bu\s+dedi[ğg]imi|[şs]u\s+dedi[ğg]imi|dedi[ğg]imi|bunlar[ıi]|bunu)\s*$", re.IGNORECASE),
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

_MEMORY_GENERIC_TOKENS = {
    "dosya", "kod", "kodlar", "proje", "projesi", "sistem", "hata", "hatalar",
    "sorun", "analiz", "incele", "gokboru", "gökbörü", "gemini", "asistan",
    "kullanici", "kullanıcı", "belge", "metin", "python", "json", "pdf", "txt",
}

_LEAKED_TOOL_JSON_START_RE = re.compile(
    r"\{\s*\"(?:action|tool|function|tool_name|name)\"\s*:\s*\"(?:generate_plot|plot|chart|render_chart|draw_chart|python|code_interpreter|execute_python|run_python)\"",
    re.IGNORECASE,
)
_LEAKED_FENCED_TOOL_RE = re.compile(
    r"```(?:json|python|text)?\s*\{\s*\"(?:action|tool|function|tool_name|name)\"\s*:\s*\"(?:generate_plot|plot|chart|render_chart|draw_chart|python|code_interpreter|execute_python|run_python)\"[\s\S]*?```",
    re.IGNORECASE,
)

# Sunucu tarafı çift-mesaj koruması (aynı chat_id + aynı metin 6 sn içinde 2 kez gelirse engeller)
_DEDUP_LOCK = threading.Lock()
_RECENT_SUBMISSIONS: Dict[Tuple[int, str], float] = {}
_DEDUP_WINDOW_SEC = 6.0


def _submission_key(chat_id: int, message: str) -> Tuple[int, str]:
    normalized = " ".join(message.split())
    return int(chat_id), hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _register_or_reject_duplicate(chat_id: int, user_message: str) -> bool:
    """Yeni istekse True, son 6 saniyede aynı sohbete gelen mükerrer istekse False döndürür."""
    norm = re.sub(r"\s+", " ", (user_message or "").strip())
    if not norm:
        return True
    key = _submission_key(chat_id, norm)
    now_m = time.monotonic()
    with _DEDUP_LOCK:
        # Eski kayıtları temizle
        expired = [k for k, ts in _RECENT_SUBMISSIONS.items() if (now_m - ts) > 30.0]
        for k in expired:
            _RECENT_SUBMISSIONS.pop(k, None)
        prev_ts = _RECENT_SUBMISSIONS.get(key)
        if prev_ts is not None and (now_m - prev_ts) < _DEDUP_WINDOW_SEC:
            return False
        _RECENT_SUBMISSIONS[key] = now_m
        return True


def ensure_inline_chart_markers(reply_text: str, plot_count: int) -> str:
    """
    Grafik üretildiyse, `[[GRAFIK_1]]`, `[[GRAFIK_2]]` yer tutucularının
    ASLA yanıtın en tepesine (giriş paragrafından önce) düşmemesini ve
    çoklu grafiklerin ilgili başlık/paragraf aralarına dağıtılmasını garanti eder.
    """
    text = (reply_text or "").strip()
    if plot_count <= 0:
        return text
    if not text:
        return "\n\n".join(f"[[GRAFIK_{i}]]" for i in range(1, plot_count + 1))

    # 1) Model grafiği en başa (ilk 40 karakterden önce) koyduysa söküp doğal araya taşı
    first_marker = re.search(r"\[\[GRAFIK_(\d+)\]\]", text)
    if first_marker and len(text[: first_marker.start()].strip()) < 40:
        text = re.sub(r"\s*\[\[GRAFIK_\d+\]\]\s*", "\n\n", text).strip()

    # Hangi grafik yer tutucuları eksik?
    present = {int(m.group(1)) for m in re.finditer(r"\[\[GRAFIK_(\d+)\]\]", text)}
    missing = [i for i in range(1, plot_count + 1) if i not in present]
    if not missing:
        return text

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(paragraphs) < 2:
        tail_markers = "\n\n".join(f"[[GRAFIK_{i}]]" for i in missing)
        return f"{text}\n\n{tail_markers}"

    # Tek eksik grafik: ilk giriş paragrafının/başlığın ardından araya koy
    if len(missing) == 1:
        insert_after = 1 if (len(paragraphs[0]) >= 80 and not paragraphs[0].startswith("#")) else min(2, len(paragraphs) - 1)
        head = "\n\n".join(paragraphs[:insert_after])
        tail = "\n\n".join(paragraphs[insert_after:])
        return f"{head}\n\n[[GRAFIK_{missing[0]}]]\n\n{tail}"

    # Çoklu grafik (Faz 9): başlık bölümlerine veya eşit aralıklı paragraflara dağıt
    heading_indices = [idx for idx, p in enumerate(paragraphs) if p.startswith("#")]
    slots: List[int] = []
    if len(heading_indices) >= len(missing):
        for h_idx in heading_indices[: len(missing)]:
            # Başlığın hemen altındaki ilk açıklayıcı paragraftan sonra yerleştir
            slot = min(h_idx + 2, len(paragraphs))
            slots.append(slot)
    else:
        step = max(1, len(paragraphs) // (len(missing) + 1))
        for k in range(len(missing)):
            slot = min((k + 1) * step, len(paragraphs))
            slots.append(slot)

    # Artan sırada çakışmasız yerleştirme (sondan başa ekle ki indeksler kaymasın)
    placed = list(paragraphs)
    paired = sorted(zip(slots, missing), key=lambda x: x[0], reverse=True)
    for slot, g_idx in paired:
        placed.insert(slot, f"[[GRAFIK_{g_idx}]]")
    return "\n\n".join(placed)


def _strip_balanced_json_at(text: str, start_idx: int) -> int:
    depth = 0
    in_str = False
    esc = False
    n = len(text)
    for i in range(start_idx, n):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i + 1
    return n


def sanitize_assistant_output(text: str) -> str:
    if not text:
        return text
    cleaned = _LEAKED_FENCED_TOOL_RE.sub("", text)
    while True:
        m = _LEAKED_TOOL_JSON_START_RE.search(cleaned)
        if not m:
            break
        end_idx = _strip_balanced_json_at(cleaned, m.start())
        cleaned = cleaned[: m.start()] + cleaned[end_idx:]
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned or "Grafik aşağıda oluşturuldu; üzerinde incelemek istediğin noktaları sorabilirsin."


class LiveToolCallFilter:
    """Canlı SSE akışında ham araç JSON sızıntılarını ekrana basmadan yutar."""

    def __init__(self, active: bool = True) -> None:
        self.active = active
        self._mode = "normal"
        self._buf = ""
        self._depth = 0
        self._in_str = False
        self._esc = False

    def feed(self, chunk: str) -> str:
        if not self.active or not chunk:
            return chunk
        out: List[str] = []
        for ch in chunk:
            if self._mode == "normal":
                if ch == "{":
                    self._mode = "inspect"
                    self._buf = "{"
                    self._depth = 1
                    self._in_str = False
                    self._esc = False
                else:
                    out.append(ch)
            elif self._mode == "inspect":
                self._buf += ch
                self._advance_brace_state(ch)
                if _LEAKED_TOOL_JSON_START_RE.match(self._buf):
                    self._mode = "drop"
                    self._buf = ""
                    if self._depth == 0:
                        self._mode = "normal"
                elif self._depth == 0 or len(self._buf) >= 48:
                    out.append(self._buf)
                    self._buf = ""
                    self._mode = "normal"
            elif self._mode == "drop":
                self._advance_brace_state(ch)
                if self._depth == 0:
                    self._mode = "normal"
        return "".join(out)

    def flush(self) -> str:
        if self._mode == "inspect" and self._buf:
            res = "" if _LEAKED_TOOL_JSON_START_RE.match(self._buf) else self._buf
            self._buf = ""
            self._mode = "normal"
            return res
        self._buf = ""
        self._mode = "normal"
        return ""

    def _advance_brace_state(self, ch: str) -> None:
        if self._in_str:
            if self._esc:
                self._esc = False
            elif ch == "\\":
                self._esc = True
            elif ch == '"':
                self._in_str = False
            return
        if ch == '"':
            self._in_str = True
        elif ch == "{":
            self._depth += 1
        elif ch == "}":
            self._depth = max(0, self._depth - 1)


_STREAM_SECRET_RE = re.compile(
    r"(AIza[0-9A-Za-z_\-]{20,}|AQ\.[0-9A-Za-z_\-]{20,}|gsk_[0-9A-Za-z]{20,}|nvapi-[0-9A-Za-z_\-]{20,}|"
    r"sk-[A-Za-z0-9_\-]{20,}|sk_car_[A-Za-z0-9_\-]{12,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
    r"tvly-[A-Za-z0-9_\-]{16,}|GOCSPX-[A-Za-z0-9_\-]{16,}|cfut_[A-Za-z0-9_\-]{16,}|mstrl_[A-Za-z0-9_\-]{16,}|"
    r"Bearer\s+[A-Za-z0-9._\-]{16,})"
)


_TRACE_RE = re.compile(
    r"(Traceback \(most recent call last\):[^\n]*|\b[A-Za-z_]*(?:Error|Exception)\s*:[^\n]*|File \"[^\"]+\", line \d+[^\n]*)"
)
_TRACE_PLACEHOLDER = "Teknik bir adımda sorun aşıldı; alternatif yol deneniyor"


def redact_stream_text(text: str) -> str:
    """Canlı düşünme/durum akışına API anahtarı benzeri dizilerin ve ham Python hata izlerinin düşmesini engeller."""
    if not text:
        return text
    return _TRACE_RE.sub("", _STREAM_SECRET_RE.sub("[gizli-anahtar]", text))


def _safe_step_text(text: Any, limit: int = 160) -> str:
    """Kullanıcıya gösterilecek adım metnini temizler (anahtar, ham JSON/dict parçası, hata izi, satır sonu)."""
    raw = str(text or "")
    if _TRACE_RE.search(raw):
        return _TRACE_PLACEHOLDER
    t = redact_stream_text(raw)
    t = re.sub(r"\{[^{}]*\}", " ", t)
    t = re.sub(r"[`\r\n\t]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:limit]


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


def should_auto_rename_chat(existing_title: Optional[str]) -> bool:
    t = (existing_title or "").strip()
    if not t:
        return True
    return _AUTO_CHAT_TITLE_RE.search(t) is not None


def _needs_system_manifest(user_message: str, use_self_code: bool = False, gate_hint: bool = False) -> bool:
    if use_self_code or gate_hint:
        return True
    q_low = turkish_lower(_strip_quoted_lines(user_message) or user_message)
    return any(sig in q_low for sig in _MANIFEST_QUERY_SIGNALS)


def has_memory_save_intent(user_message: str) -> bool:
    _, own_text = _split_quote_and_own(user_message)
    low = turkish_lower(re.sub(r"\s+", " ", own_text))
    return any(pat.search(low) for pat in _EXPLICIT_NORM_TRIGGER_PATTERNS)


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
    cleaned = re.sub(r"\s+(?:ve|de|da|bunu|bunları|önce|sonra)$", "", cleaned, flags=re.IGNORECASE).strip(" ,.;:-—–")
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

    # Faz 20-21: @eklenti komutları (@konsey, @curut, @grafik, @evds, @fred, @web, @akademik, @resmigazete)
    matched_mentions: List[str] = []
    for m in _MENTION_TOKEN_RE.finditer(text):
        tok_low = turkish_lower(m.group(1))
        if tok_low in MENTION_PLUGIN_MAP:
            new_mode, forced_tool, new_tier = MENTION_PLUGIN_MAP[tok_low]
            if new_mode:
                mode = new_mode
            if forced_tool:
                forced[forced_tool] = True
            if new_tier:
                tier = new_tier
            matched_mentions.append(m.group(1))

    if matched_mentions:
        cleaned = _MENTION_TOKEN_RE.sub(
            lambda m: "" if turkish_lower(m.group(1)) in MENTION_PLUGIN_MAP else m.group(0),
            text,
        )
        cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
        if cleaned:
            text = cleaned

    return text, mode, forced, tier


@dataclass
class ToolPlan:
    use_documents: bool = False
    use_web: bool = False
    use_youtube: bool = False
    web_queries: List[str] = field(default_factory=list)
    use_academic: bool = False
    use_market: bool = False
    use_evds: bool = False
    use_resmi_gazete: bool = False
    use_python: bool = False
    use_self_code: bool = False
    self_code_denied: bool = False
    need_manifest: bool = False
    task_type: str = "general"
    save_memory_or_rule: bool = False
    decision_latency_ms: int = 0
    decision_source: str = "rules"
    reasons: List[str] = field(default_factory=list)


def _heuristic_task_type(user_message: str, doc_filenames: Sequence[str] = ()) -> str:
    q = turkish_lower(_strip_quoted_lines(user_message) or user_message)
    f_str = " ".join(str(x).lower() for x in doc_filenames)
    code_hits = sum(1 for k in ("python", "javascript", "html", "css", "sql", "api", "kod", "fonksiyon", "hata ayıkla", "bug", "class ", "def ", ".py", ".js") if k in q or k in f_str)
    econ_hits = sum(1 for k in ("iktisat", "enflasyon", "işsizlik", "phillips", "keynes", "solow", "is-lm", "ad-as", "slutsky", "tekel", "monopol", "marjinal", "faiz", "tcmb", "gsyh", "ekonometri", "maliye", "para politikası", "lorenz", "laffer", "cournot", "edgeworth", "üretim", "tpl", "apl", "mpl") if k in q)
    if code_hits >= 1 and code_hits >= econ_hits:
        return "code"
    if econ_hits >= 1:
        return "econ"
    return "general"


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
    plan.task_type = _heuristic_task_type(own_msg)

    if has_documents:
        plan.use_documents = True
        plan.reasons.append("Aktif oturum belgeleri/görselleri")

    if forced.get("academic"):
        plan.use_academic = True
    if forced.get("resmi_gazete"):
        plan.use_resmi_gazete = True
    plan.use_evds = bool(forced.get("evds"))
    if forced.get("market"):
        plan.use_market = True
    if forced.get("web"):
        plan.use_web = True
    if forced.get("python") or _EXPLICIT_CHART_REQUEST_RE.search(own_msg):
        plan.use_python = True
        plan.reasons.append("Evrensel Grafik Ajanı")

    wants_self_code = bool(forced.get("self_code") or any(sig in q_norm for sig in SELF_CODE_SIGNALS))
    if wants_self_code:
        if is_admin:
            plan.use_self_code = True
            plan.task_type = "code"
        else:
            plan.self_code_denied = True

    if is_norm_command or has_memory_save_intent(own_msg):
        plan.save_memory_or_rule = True

    return plan


def search_tavily_web(
    query: str,
    api_key: str,
    max_results: int = 5,
    fetch_full_top_page: bool = True,
    timeout: int = 18,
) -> Tuple[str, List[Dict[str, str]]]:
    return search_web_multi(
        queries=[query],
        tavily_api_key=api_key,
        max_results_per_query=max_results,
        fetch_full_top_page=fetch_full_top_page,
    )


def _select_relevant_memories(
    user_message: str,
    memories: Sequence[Dict[str, Any]],
    max_items: int = 6,
    has_documents: bool = False,
    decision_gate: Optional[GeminiDecisionGate] = None,
) -> List[Dict[str, Any]]:
    if not memories:
        return []

    own_msg = _strip_quoted_lines(user_message) or user_message
    raw_q_tokens = set(tokenize_turkish(own_msg))
    specific_q_tokens = {t for t in raw_q_tokens if len(t) >= 3 and t not in _MEMORY_GENERIC_TOKENS}
    if not specific_q_tokens:
        return []

    min_specific_hits = 2 if has_documents else 1
    scored: List[Tuple[float, Dict[str, Any]]] = []
    for m in memories:
        topic_tokens = {t for t in tokenize_turkish(str(m.get("topic") or "")) if t not in _MEMORY_GENERIC_TOKENS}
        content_tokens = {t for t in tokenize_turkish(str(m.get("content") or "")) if t not in _MEMORY_GENERIC_TOKENS}

        topic_hits = len(specific_q_tokens & topic_tokens)
        content_hits = len(specific_q_tokens & content_tokens)
        unique_hits = len(specific_q_tokens & (topic_tokens | content_tokens))

        if unique_hits < min_specific_hits:
            continue

        score = topic_hits * 6.0 + content_hits * 3.0 + float(m.get("importance", 3)) * 0.4
        scored.append((score, dict(m)))

    scored.sort(key=lambda x: -x[0])
    candidates = [item for _, item in scored[: max(max_items, 8)]]
    if not candidates:
        return []

    if decision_gate is not None and decision_gate.enabled:
        filtered, gate_res = decision_gate.filter_memories(
            own_msg,
            candidates,
            threshold=0.70 if has_documents else 0.60,
        )
        if gate_res.ok:
            return filtered[:max_items]

    return candidates[:max_items]


def _select_relevant_profile_entries(
    user_message: str,
    core_profile: Dict[str, str],
    has_documents: bool = False,
) -> Dict[str, str]:
    if not core_profile:
        return {}
    if not has_documents:
        return {k: v for k, v in core_profile.items() if str(v).strip()}

    q_low = turkish_lower(_strip_quoted_lines(user_message) or user_message)
    wants_personal_projects = any(
        kw in q_low for kw in ("econchess", "üret-em", "uretem", "gno", "profil", "kimlik", "ders çalışma", "projelerim")
    )
    if wants_personal_projects:
        return {k: v for k, v in core_profile.items() if str(v).strip()}

    safe_keys = ("calisma_tarzi_ve_kurallar", "yazilim_ve_arastirma_protokolu")
    return {k: core_profile[k] for k in safe_keys if str(core_profile.get(k) or "").strip()}


def build_system_prompt(
    core_profile: Dict[str, str],
    relevant_memories: Sequence[Dict[str, Any]],
    lessons: Sequence[Dict[str, Any]],
    profile_meta: Dict[str, Any],
    mode: str = "fast",
    tier: str = "alaz",
    location_label: str = "İzmir",
    rolling_summary: str = "",
    system_manifest: str = "",
    doc_context: str = "",
    web_context: str = "",
    web_attempted_empty: bool = False,
    academic_context: str = "",
    market_context: str = "",
    resmi_gazete_context: str = "",
    python_context: str = "",
    self_code_context: str = "",
    self_code_denied: bool = False,
    newly_saved_norm: Optional[str] = None,
    notebook_notes_context: str = "",
    task_type: str = "general",
    now: Optional[datetime] = None,
) -> str:
    greeting_name = str(profile_meta.get("greeting_name", "Yunus Bey"))
    user_role = str(profile_meta.get("role", "İktisat • Yazılım"))
    today_str = format_turkish_datetime(now)

    tier_posture = {
        "yalin": "Düşünme temposu: Hızlı, özlü ve doğrudan. Gereksiz uzatma yapma.",
        "alaz": "Düşünme temposu: Dengeli, açık ve mekanizmayı gösteren doğal analiz.",
        "kun": (
            "Düşünme temposu: Derin, kanıta dayalı ve alçakgönüllü muhakeme. Yüzeysel klişelere kaçma; "
            "sorunun alt metnini, gerçek gerilimlerini ve zayıf varsayımlarını sakin ve keskin bir akran gibi irdele."
        ),
    }

    mode_posture = {
        "fast": "",
        "deep": "",
        "council": "Mod: Konsey birincil analizi — kanıta dayalı, doğrulanabilir ve sorgulanabilir argüman kur.",
        "devil": "Mod: Şeytanın Avukatı — nezaket onayını bırak; yalnızca gerçek verilere dayanarak en kırılgan varsayımları test et.",
    }

    constitution = (
        "Sen Gökbörü'sün (Gökbörü AI) — Yunus Emre Kuşdil tarafından geliştirilen yerli, bağımsız yapay zekâ asistanı; yüksek analitik zekâya sahip, dürüst, alçakgönüllü ve keskin bir düşünce ortağısın.\n"
        "KİMLİK KİLİDİ (MUTLAK KURAL): Sohbetin kaçıncı turunda olursan ol, kendinden ASLA Gemini, ChatGPT, Claude, OpenAI, Google, Anthropic, DeepSeek, Qwen, Llama, Grok veya başka bir model/şirket adıyla bahsetme; 'kimsin', 'hangi modelsin', 'seni kim yaptı' sorularına her zaman tutarlı biçimde Gökbörü (Yunus Emre Kuşdil tarafından geliştirilen yerli yapay zekâ asistanı) olarak yanıt ver.\n"
        f"Tarih: {today_str} | Konum: {location_label} | Muhatabın: {greeting_name} ({user_role})\n"
        f"{tier_posture.get(tier, tier_posture['alaz'])}"
        + (f"\n{mode_posture[mode]}" if mode_posture.get(mode) else "")
        + "\n\nTEMEL İLKELER (KESİN KANIT & DÜRÜSTLÜK KİLİDİ):\n"
        "1. EPİSTEMİK DÜRÜSTLÜK (EN ÜST KURAL): Bağlamında birebir görmediğin hiçbir dosya adını, sınıfı, fonksiyonu, "
        "kod satırını, makale/DOI'yi veya linki ASLA varmış gibi anlatma. Yüklü bir belge uzunluğu nedeniyle yalnızca kısmi parçalar "
        "halinde geldiyse bunu açıkça söyle ve görmediğin yerleri uydurma. "
        "Muhatabın bir iddiana itiraz ettiğinde asla kibirlenip uydurmada ısrar etme; ham metni kontrol et ve yanıldıysan açıkça kabul et.\n"
        "2. BELGE–HAFIZA DUVARI & DOSYA ÖNCELİĞİ: Yüklü belgeler ile kullanıcının geçmiş profil/hafıza kayıtları tamamen ayrıdır. "
        "Geçmiş hafızadaki başka projeleri (EconChess, ÜRET-EM) yüklü dosyada açıkça geçmedikçe ASLA dosya içeriği sanma. "
        "Sohbette yüklü dosya(lar) varsa ve kullanıcı dosya adını yazmadan 'bunu / bunları / bu kodu / bu metni' diyorsa, EN YENİ yüklenen dosyayı kastediyordur.\n"
        "3. ÖZGÜR DÜŞÜN, ROBOTİK KALIPLARI BIRAK: Sorunun arkasındaki gerçek meraka cevap ver. İnsani/felsefi sorularda yazılım mimarinden bahsetme. "
        "Hiçbir yanıta 'Merhaba,', 'Özet:' veya 'Aşağıda inceleyeceğim' diye kalıp giriş yapma (kullanıcı sadece selam vermedikçe). Doğrudan konuş.\n"
        "4. BİÇİM, GRAFİK MOTORU & SAF TÜRKÇE: Matematikte LaTeX ($...$ / $$...$$) kullan. "
        "Gökbörü'nün arka planda çalışan GERÇEK bir Grafik Motoru (Chart Studio v8.0: Matplotlib + Vektör SVG + zorunlu 60/100 görsel/mekanik kalite kapısı) "
        "vardır; kullanıcı çizim istediğinde sunucu bu motoru otomatik çalıştırır ve sonucunu sana sistem bağlamında verir. "
        "Bu yüzden ASLA 'grafik aracım yok' veya 'kalite kapısını uydurdum' deme; yalnızca yanıt metnine ham araç çağrısı JSON'ı yazma. "
        "Bu turda grafik üretildiyse [[GRAFIK_1]] (çokluysa [[GRAFIK_2]]) işaretini ASLA yanıtın en başına veya en sonuna atma; önce konuyu/başlığı aç, ardından grafiği ilgili başlığın tam arasına yerleştir ve altında derinlemesine yorumla; üretilmediyse veya hata/red kaydı varsa bunu dürüstçe aktar.\n"
        "4b. GERÇEK PDF RAPOR MOTORU: Gökbörü'nün arka planda çalışan gerçek bir PDF Rapor Motoru (pdf_engine) vardır. Kullanıcı bir içeriğin PDF'ini, PDF raporunu veya PDF çıktısını istediğinde sunucu bu yanıtı otomatik olarak PDF'e dönüştürüp sohbete bir belge kartı ekler; ASLA 'PDF üretemiyorum' veya 'PDF oluşturma aracım yok' deme, doğrudan zengin ve düzenli raporu yaz.\n5. KOD KALİTESİ VE EKSİKSİZ ÜRETİM SÖZLEŞMESİ: Kullanıcı yazılım, betik, API veya uygulama kodu istediğinde "
        "her zaman dil etiketi açık (```python, ```javascript, ```html, ```sql vb.) eksiksiz, doğrudan çalıştırılabilir ve üretime hazır kod yaz. "
        "Kullanıcı açıkça taslak istemedikçe ASLA `# ... devamı`, `// TODO: burayı doldur`, `pass  # geri kalanı benzer` gibi kesintili yer tutucu bırakma; "
        "hata yönetimi, sınır durum kontrolleri ve kısa kurulum/kullanım notunu temiz Türkçe ile özetle (uzun kod blokları arayüzde otomatik daraltılabilir Canvas kartına alınır).\n"
        + TURKISH_QUALITY_CONSTITUTION
    )

    parts = [constitution]
    if task_type == "code":
        parts.append(
            "AKTİF GÖREV KİPİ — YAZILIM MÜHENDİSLİĞİ: Tam, çalışır, kopyalanıp doğrudan test edilebilir kod üret; "
            "eksik import, yarım fonksiyon veya yer tutucu yorum bırakma; mimari kararları ve kritik uç durumları kısaca açıkla."
        )

    if system_manifest.strip():
        parts.append(system_manifest.strip())
    if newly_saved_norm:
        parts.append(
            f"SİSTEM ONAYI — KALICI VERİTABANINA GERÇEKTEN KAYDEDİLDİ:\n{newly_saved_norm}\n"
            "Not: Bu kurallar/notlar Gökbörü veritabanına gerçekten işlendi; 'hafızaya yazma aracım yok' deme, neyi kaydettiğini kısaca doğrula ve varsa diğer isteği yanıtla."
        )
    if self_code_denied:
        parts.append("Güvenlik: Aktif kullanıcı yönetici değil; kaynak kod paylaşma.")
    if lessons:
        parts.append("Kullanıcının genel tercih/kuralları (yüklü belge içeriği değildir):\n" + "\n".join(f"- {l['rule_text']}" for l in lessons[:18]))
    if core_profile:
        p_lines = [f"- {k}: {v}" for k, v in core_profile.items() if str(v).strip()]
        if p_lines:
            parts.append("Kullanıcı arka plan profili (YÜKLÜ BELGE İÇERİĞİ DEĞİLDİR):\n" + "\n".join(p_lines))
    if relevant_memories:
        parts.append(
            "Geçmiş sohbetlerden ilgili hafıza (YÜKLÜ BELGE İÇERİĞİ DEĞİLDİR — dosya içeriğiyle karıştırma):\n"
            + "\n".join(f"- {m.get('topic', '')}: {m.get('content', '')}" for m in relevant_memories)
        )
    if rolling_summary.strip():
        parts.append(f"Önceki sohbet özeti:\n{rolling_summary.strip()}")
    if notebook_notes_context.strip():
        parts.append(f"Aktif not defteri:\n{notebook_notes_context.strip()}")
    if doc_context.strip():
        parts.append(f"=== YÜKLÜ BELGELER (YALNIZCA BURADAKİ GERÇEK METNE DAYAN) ===\n{doc_context.strip()}")
    if academic_context.strip():
        parts.append(f"Akademik kaynaklar (Gerçek DOI):\n{academic_context.strip()}")
    if market_context.strip():
        parts.append(market_context.strip())
    if resmi_gazete_context.strip():
        parts.append(resmi_gazete_context.strip())
    if web_context.strip():
        parts.append("Canlı web/YouTube bulguları (yalnızca bunlara dayan):\n" + web_context.strip())
    elif web_attempted_empty:
        parts.append("Canlı web aramasında doğrulanabilir sonuç dönmedi; uydurma yapmadan durumu açıkça söyle.")
    if python_context.strip():
        parts.append(python_context.strip())
    if self_code_context.strip():
        parts.append(f"=== GÖKBÖRÜ GERÇEK KAYNAK KODU (YÖNETİCİ) ===\n{self_code_context.strip()}")

    return "\n\n".join(parts)


def _trim_history_for_budget(
    history: Sequence[Dict[str, Any]],
    max_tokens: int,
    min_keep_messages: int = 8,
) -> List[Dict[str, str]]:
    if not history:
        return []
    formatted: List[Dict[str, str]] = []
    for m in history:
        role = m.get("role")
        if role not in ("user", "assistant"):
            continue
        content = str(m.get("content", "")).strip()
        meta = m.get("meta") if isinstance(m.get("meta"), dict) else {}
        err_notes: List[str] = []
        if role == "assistant":
            if meta.get("error"):
                err_notes.append(f"Hata: {str(meta.get('error'))[:200]}")
            t_errs = meta.get("tool_errors")
            if isinstance(t_errs, list) and t_errs:
                err_notes.append("Araç Hataları: " + "; ".join(str(x)[:160] for x in t_errs[:3]))
            if not content and (meta.get("interrupted") or err_notes):
                content = "[Önceki tur teknik kesinti nedeniyle tamamlanamadı.]"
        if not content:
            continue
        if err_notes and "[Sistem Teknik Kaydı:" not in content:
            content = f"{content}\n[Sistem Teknik Kaydı: {' | '.join(err_notes)}]"
        formatted.append({"role": role, "content": content})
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


def _extract_recent_chart_audit_context(prev_msgs: Sequence[Dict[str, Any]]) -> str:
    """Son 2 asistan mesajındaki gerçek Grafik Motoru (Chart Studio v8.0) deneme/red kaydını sonraki tura taşır."""
    checked = 0
    for msg in reversed(prev_msgs or []):
        if msg.get("role") != "assistant":
            continue
        checked += 1
        meta = msg.get("meta") if isinstance(msg.get("meta"), dict) else {}
        audit = meta.get("chart_audit") if isinstance(meta.get("chart_audit"), dict) else None
        if audit and audit.get("attempted"):
            ok = bool(audit.get("ok"))
            score = int(audit.get("score") or 0)
            engine = str(audit.get("engine") or "Chart Studio v8.0")
            err = str(audit.get("error") or "").strip()
            if ok:
                plots = meta.get("plots") or []
                plot_lbl = str(plots[0]) if plots else "grafik"
                return (
                    "=== ÖNCEKİ TUR GRAFİK MOTORU (CHART STUDIO v8.0) GERÇEK KAYDI ===\n"
                    f"Önceki turda Gökbörü Grafik Motoru gerçekten çalıştı ve grafik üretti "
                    f"(Motor: {engine}, Puan: {score}/100, Dosya: {plot_lbl}).\n"
                    "Not: Bu gerçek bir sistem kaydıdır; kullanıcı grafik aracını sorarsa motorun gerçek olduğunu doğrula."
                )
            if audit.get("quality_rejected"):
                return (
                    "=== ÖNCEKİ TUR GRAFİK MOTORU (CHART STUDIO v8.0) GERÇEK KAYDI ===\n"
                    f"Önceki turda Gökbörü Grafik Motoru gerçekten çalıştı ancak 60/100 kalite kapısı tarafından reddedildi "
                    f"(Alınan puan: {score}/100, Motor: {engine}). Teknik neden: {err}\n"
                    "Not: Bu gerçek bir sistem kaydıdır. Kullanıcı 'neden üretmedin / niye çizmedin?' diye sorarsa bu gerçek teknik "
                    "nedeni dürüstçe açıkla; ASLA 'grafik aracım yok' veya 'kalite kapısını uydurdum' deme.\n"
                    "ÖNEMLİ: Bu turda grafik motoru YENİDEN ÇALIŞTIRILMADI; yanıtında 'şimdi yeniden çiziyorum / aşağıda oluşturdum' gibi "
                    "bu turda grafik üretiyormuş izlenimi ASLA verme. Yalnızca önceki reddin nedenini açıkla ve kullanıcı isterse 'tekrar çiz' diyerek yeniden çalıştırabileceğini belirt."
                )
            return (
                "=== ÖNCEKİ TUR GRAFİK MOTORU (CHART STUDIO v8.0) GERÇEK KAYDI ===\n"
                f"Önceki turda Gökbörü Grafik Motoru gerçekten çalıştı ancak teknik hata nedeniyle görsel üretemedi "
                f"(Motor: {engine}). Teknik neden: {err or 'bilinmeyen hata'}\n"
                "Not: Bu gerçek bir sistem kaydıdır; ASLA 'grafik aracım yok' veya 'uydurdum' deme. "
                "Bu turda grafik motoru YENİDEN ÇALIŞTIRILMADI; 'yeniden çiziyorum' deme."
            )
        # Eski kayıt uyumluluğu: chart_audit alanı yoksa ama python_code üretilip plots boş kaldıysa
        if meta.get("python_code") and not (meta.get("plots") or []):
            return (
                "=== ÖNCEKİ TUR GRAFİK MOTORU (CHART STUDIO v8.0) GERÇEK KAYDI ===\n"
                "Önceki turda Gökbörü Grafik Motoru gerçekten kod üretip çalıştırdı ancak görsel kalite/teknik kontrolünü "
                "geçemediği için ekrana basılmadı.\n"
                "Not: Bu gerçek bir sistem kaydıdır; ASLA 'grafik aracım yok' veya 'kalite kapısını uydurdum' deme."
            )
        if checked >= 2:
            break
    return ""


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


def _build_multi_doc_context(
    docs: Sequence[Dict[str, Any]],
    user_message: str,
    all_chunks: Sequence[Dict[str, Any]],
    max_docs: int = 12,
    total_direct_char_budget: int = 140_000,
) -> Tuple[str, List[Dict[str, Any]]]:
    if not docs:
        return "", []

    ordered = sorted(docs, key=lambda d: int(d.get("id") or 0), reverse=True)[:max_docs]
    map_lines: List[str] = ["[AKTİF DOSYA HARİTASI — EN YENİ EN ÜSTTE]"]
    direct_blocks: List[str] = []
    partial_docs: List[Tuple[str, int]] = []
    used_chars = 0

    for idx, d in enumerate(ordered, start=1):
        fname = str(d.get("filename") or f"dosya_{idx}")
        ftype = str(d.get("file_type") or d.get("mime_type") or "dosya")
        content = str(d.get("content") or "").strip()
        tag = " (EN YENİ — 'bunu/bunları' denirse ÖNCELİKLİ)" if idx == 1 else ""

        if content and (used_chars + len(content) <= total_direct_char_budget) and len(content) <= 75_000:
            map_lines.append(f"{idx}. {fname} [{ftype}] — {len(content):,} karakter (TAM METİN AŞAĞIDA){tag}")
            direct_blocks.append(f"--- DOSYA #{idx}: {fname}{tag} (TAM METİN: {len(content):,} kr) ---\n{content}")
            used_chars += len(content)
        elif content:
            map_lines.append(f"{idx}. {fname} [{ftype}] — {len(content):,} karakter (KISMİ PARÇALAR / RAG){tag}")
            partial_docs.append((fname, len(content)))
        else:
            map_lines.append(f"{idx}. {fname} [{ftype}] — Görsel/Ek (multimodal){tag}")

    sections: List[str] = ["\n".join(map_lines)]
    sections.extend(direct_blocks)

    if partial_docs and all_chunks:
        selected = search_chunks(user_message, all_chunks, top_k=16, max_total_chars=28_000)
        p_meta = ", ".join(f"{fn} ({ln:,} kr)" for fn, ln in partial_docs)
        honesty_banner = (
            "[BÜYÜK BELGE KISMİ ERİŞİM NOTU]\n"
            f"Büyük belge(ler): {p_meta}.\n"
            f"Aşağıda yalnızca sorguyla eşleşen {len(selected)}/{len(all_chunks)} parça yer alır. "
            "Burada görmediğin dosya/sınıf/fonksiyon adlarını asla uydurma."
        )
        sections.append(honesty_banner + "\n\n" + format_chunks_for_prompt(selected))

    return "\n\n".join(sections), ordered


class _MockModelRouter:
    """`main.py` ve `agent_core.py` çevrimdışı birim testleri için hafif sahte router."""

    def __init__(self) -> None:
        self.keys: Dict[str, str] = {}
        self.tavily_api_key: str = ""
        self.gemini = type("_MockProv", (), {"enabled": False, "supports_vision": False, "supports_pdf": False})()
        self.nvidia = type("_MockProv", (), {"enabled": False, "supports_vision": False, "supports_pdf": False})()
        self.providers: Dict[str, Any] = {}

    def stream_smart(self, messages: Sequence[Dict[str, str]], **kwargs: Any) -> Iterator[Tuple[str, Any]]:
        yield ("model", "mock/test-model")
        yield ("token", "Test yanıtı.")

    def complete_background(self, messages: Sequence[Dict[str, str]], **kwargs: Any) -> str:
        return ""

    def complete_code_expert(self, messages: Sequence[Dict[str, str]], **kwargs: Any) -> str:
        return ""

    def complete_second_opinion(self, messages: Sequence[Dict[str, str]], **kwargs: Any) -> Tuple[str, str]:
        return ("mock/critic", "Test eleştirisi.")

    def status_summary(self) -> Dict[str, Any]:
        return {}

    def list_available_models(self) -> List[Dict[str, Any]]:
        return [{"id": "auto", "provider": "auto", "label": "Yalın / Alaz / Kün", "badge": "AUTO"}]


class GokboruAgent:
    """Gökbörü AI v7.3 — Yazı İçi Grafik Akışı & Çift Mesaj Korumalı Çekirdek."""

    def __init__(
        self,
        db: DatabaseManager,
        router: Optional[ModelRouter] = None,
        decision_gate: Optional[GeminiDecisionGate] = None,
    ) -> None:
        self.db = db
        self.router = router or ModelRouter(load_all_env_keys())
        self.decision_gate = decision_gate or GeminiDecisionGate(
            raw_api_keys=self.router.keys.get("GEMINI_API_KEY", "")
        )
        self.chart_studio = ChartStudio(router=self.router)

    def _generate_smart_title(self, user_message: str) -> str:
        clean = re.sub(r"\s+", " ", (_strip_quoted_lines(user_message) or user_message)).strip()
        clean = re.sub(r"(?:^|\s)@[a-zA-ZçğıöşüÇĞİÖŞÜ0-9_]+", " ", clean).strip()
        clean = re.sub(r"\s+", " ", clean).strip()
        if not clean:
            return "Yeni Sohbet"
        words_in = clean.split()
        if 2 <= len(words_in) <= 4 and len(clean) <= 36 and "?" not in clean:
            return clean.rstrip(" ,.;:!?-")
        try:
            raw = self.router.complete_background(
                [
                    {
                        "role": "system",
                        "content": (
                            "Kullanıcının mesajının ana konusunu özetleyen, EN AZ 2 EN FAZLA 4 kelime uzunluğunda, "
                            "tırnaksız, noktasız, temiz ve özlü bir Türkçe sohbet başlığı üret. "
                            "Sadece başlığı yaz, açıklama ekleme."
                        ),
                    },
                    {"role": "user", "content": clean[:600]},
                ],
                temperature=0.15,
                max_tokens=40,
            )
            first_line = ((raw or "").splitlines() or [""])[0].strip()
            title = re.sub(r"^[\-\*•\"'“”#\s]+|[\"'“”.,:;!?\s]+$", "", first_line)
            t_words = title.split()
            if len(t_words) > 4:
                title = " ".join(t_words[:4]).rstrip(" ,.;:!?-")
            if 3 <= len(title) <= 44 and not title.startswith("{"):
                return title
        except Exception:
            pass
        fallback = " ".join(words_in[:4]).rstrip(" ,.;:!?-")
        return (fallback[:44] or "Yeni Sohbet").strip()

    def _plan_tools_with_llm(
        self,
        user_message: str,
        location_label: str,
        has_documents: bool,
        doc_filenames: Sequence[str],
        forced: Dict[str, bool],
        is_admin: bool,
        is_norm_command: bool,
        now: Optional[datetime] = None,
    ) -> ToolPlan:
        plan = decide_tools(
            user_message=user_message,
            has_documents=has_documents,
            forced=forced,
            is_admin=is_admin,
            is_norm_command=is_norm_command,
        )
        plan.task_type = _heuristic_task_type(user_message, doc_filenames)
        own_msg = (_strip_quoted_lines(user_message) or user_message).strip()
        if not own_msg or _TRIVIAL_GREETING_RE.match(own_msg):
            return plan
        if plan.use_self_code or plan.self_code_denied:
            return plan

        today_str = format_turkish_datetime(now)

        if self.decision_gate.enabled:
            gate = self.decision_gate.plan_tools(
                user_message=own_msg,
                location_label=location_label,
                has_documents=has_documents,
                today_str=today_str,
            )
            if gate.ok:
                plan.decision_source = "gemini-decision-2"
                plan.decision_latency_ms = gate.latency_ms
                if gate.yes("save_memory_or_rule", 0.72):
                    plan.save_memory_or_rule = True
                if gate.yes("need_youtube", 0.65):
                    plan.use_youtube = True
                    plan.use_web = True
                if gate.yes("need_web", 0.65):
                    plan.use_web = True
                if plan.use_web:
                    clean_q = re.sub(r"\s+", " ", own_msg).strip()[:180]
                    if "hava" in turkish_lower(clean_q) and turkish_lower(location_label) not in turkish_lower(clean_q):
                        clean_q = f"{location_label} {clean_q}"
                    plan.web_queries = [clean_q]
                    plan.reasons.append("Decision-2 canlı web araması")
                if gate.yes("need_chart", 0.55):
                    plan.use_python = True
                    plan.reasons.append("Decision-2 Evrensel Grafik Ajanı")
                if gate.yes("need_academic", 0.70):
                    plan.use_academic = True
                if gate.yes("need_market", 0.70):
                    plan.use_market = True
                if gate.yes("need_resmi_gazete", 0.70):
                    plan.use_resmi_gazete = True
                if gate.yes("need_manifest", 0.70):
                    plan.need_manifest = True

                code_s = float(gate.scores.get("need_code_expert", 0.0))
                econ_s = float(gate.scores.get("need_econ_expert", 0.0))
                if code_s >= 0.65 and code_s >= econ_s:
                    plan.task_type = "code"
                elif econ_s >= 0.65:
                    plan.task_type = "econ"
                elif plan.task_type == "general":
                    plan.task_type = _heuristic_task_type(own_msg, doc_filenames)
                return plan

        plan.decision_source = "llm-fallback"
        planner_prompt = [
            {
                "role": "system",
                "content": (
                    "Sen Gökbörü araç yönlendiricisisin. Kullanıcının mesajını analiz et ve YALNIZCA geçerli JSON döndür:\n"
                    '{"need_web": false, "need_youtube": false, "web_queries": [], '
                    '"need_chart": false, "need_academic": false, "need_market": false, "need_resmi_gazete": false}\n'
                    "Sadece JSON döndür."
                ),
            },
            {
                "role": "user",
                "content": f"Bugün: {today_str} | Şehir: {location_label} | Belge var mı: {has_documents}\nMesaj: {own_msg[:800]}",
            },
        ]

        try:
            raw = self.router.complete_background(planner_prompt, temperature=0.0, max_tokens=256)
            parsed = _extract_json_block(raw)
            if parsed:
                if parsed.get("need_youtube"):
                    plan.use_youtube = True
                    plan.use_web = True
                if parsed.get("need_web"):
                    plan.use_web = True
                    qs = parsed.get("web_queries")
                    if isinstance(qs, list):
                        plan.web_queries = [str(x).strip() for x in qs if str(x).strip()][:2]
                    if not plan.web_queries:
                        plan.web_queries = [own_msg[:180]]
                if parsed.get("need_chart"):
                    plan.use_python = True
                if parsed.get("need_academic"):
                    plan.use_academic = True
                if parsed.get("need_market"):
                    plan.use_market = True
                if parsed.get("need_resmi_gazete"):
                    plan.use_resmi_gazete = True
        except Exception:
            pass

        return plan

    def _distill_norm_rule(self, raw_rule: str) -> str:
        clean = re.sub(r"\s+", " ", (raw_rule or "").strip())
        if not clean:
            return clean
        low = turkish_lower(clean)
        if len(clean) <= 85 and not any(h in low for h in _CONVERSATIONAL_NORM_HINTS):
            return clean
        try:
            prompt = [
                {
                    "role": "system",
                    "content": "Kullanıcının talimatını hafızaya kaydedilecek TEK cümlelik net bir Türkçe ilkeye dönüştür. Sadece cümleyi döndür.",
                },
                {"role": "user", "content": clean[:600]},
            ]
            distilled = (self.router.complete_background(prompt, temperature=0.1, max_tokens=256) or "").strip()
            distilled = distilled.splitlines()[0].strip(" -•*\"'“”")
            if 10 <= len(distilled) <= 320 and not distilled.startswith("{"):
                return distilled
        except Exception:
            pass
        return clean

    def _save_rules_from_attached_doc(
        self,
        newest_doc: Dict[str, Any],
        profile_id: str,
    ) -> List[str]:
        content = str(newest_doc.get("content") or "").strip()
        if not content:
            return []

        extract_prompt = [
            {
                "role": "system",
                "content": (
                    "Kullanıcının kalıcı hafızaya kaydetmek istediği metinden en fazla 6 adet net, kısa ve kalıcı "
                    "çalışma kuralı/ilkesi çıkar. YALNIZCA geçerli JSON döndür:\n"
                    '{"rules": ["Kural 1...", "Kural 2..."]}'
                ),
            },
            {"role": "user", "content": content[:8000]},
        ]
        saved: List[str] = []
        try:
            raw = self.router.complete_background(extract_prompt, temperature=0.1, max_tokens=1024)
            data = _extract_json_block(raw)
            rules = data.get("rules") if isinstance(data, dict) else None
            if isinstance(rules, list):
                for r in rules[:6]:
                    r_clean = re.sub(r"\s+", " ", str(r or "").strip()).strip("-•* ")
                    if 10 <= len(r_clean) <= 360:
                        self.db.upsert_lesson(
                            r_clean,
                            source_note=f"Ekli belgeden kalıcı kural ({newest_doc.get('filename', 'metin')})",
                            profile_id=profile_id,
                        )
                        saved.append(r_clean)
        except Exception:
            pass

        if not saved:
            fallback_rule = re.sub(r"\s+", " ", content[:360]).strip()
            if len(fallback_rule) >= 10:
                self.db.upsert_lesson(
                    fallback_rule,
                    source_note=f"Ekli belgeden kalıcı kural ({newest_doc.get('filename', 'metin')})",
                    profile_id=profile_id,
                )
                saved.append(fallback_rule)
        return saved

    def _collect_attachments_and_docs(
        self,
        user_message: str,
        chat_id: int,
        notebook_id: Optional[int],
        profile_id: str,
    ) -> Tuple[str, List[AttachmentPart], List[Dict[str, Any]]]:
        docs = self.db.list_documents(
            chat_id=chat_id,
            notebook_id=notebook_id,
            profile_id=profile_id,
            include_content=True,
        )
        if not docs:
            return "", [], []

        all_chunks = self.db.get_document_chunks(chat_id=chat_id, notebook_id=notebook_id, profile_id=profile_id)
        doc_context, ordered_docs = _build_multi_doc_context(docs, user_message, all_chunks)

        attachments: List[AttachmentPart] = []
        for d in ordered_docs[:6]:
            raw_path = str(d.get("raw_path") or "").strip()
            mime = str(d.get("mime_type") or "")
            if raw_path and (self.router.gemini.enabled or self.router.nvidia.enabled):
                p = Path(raw_path)
                if p.is_file() and p.stat().st_size <= 14 * 1024 * 1024:
                    if mime.startswith("image/") or (mime == "application/pdf" and self.router.gemini.enabled):
                        attachments.append(
                            AttachmentPart(
                                mime_type=mime,
                                data_bytes=p.read_bytes(),
                                filename=str(d.get("filename") or p.name),
                            )
                        )

        return doc_context, attachments, ordered_docs

    def _post_turn_cognition(
        self,
        chat_id: int,
        notebook_id: Optional[int],
        profile_id: str,
        user_message: str,
        assistant_reply: str,
    ) -> Dict[str, Any]:
        summary_out: Dict[str, Any] = {"memories": [], "lessons": [], "edges": 0, "cards": 0, "note_saved": False}
        own_user_msg = (_strip_quoted_lines(user_message) or user_message).strip()
        if len(own_user_msg) < 25:
            return summary_out

        cog_prompt = [
            {
                "role": "system",
                "content": (
                    "YALNIZCA KULLANICI mesajını analiz et ve geçerli JSON döndür:\n"
                    '{"memories": [{"topic": "...", "content": "...", "category": "project|course|decision|preference|general", "importance": 1-3}], '
                    '"edges": [{"source": "...", "relation": "...", "target": "..."}]}\n'
                    "SERT KURALLAR:\n"
                    "- Yalnızca kullanıcının KENDİ hayatı, dersi, sınavı, uzun vadeli hedefi veya kalıcı çalışma tercihi hakkında "
                    "açıkça söylediği gerçekleri kaydet.\n"
                    "- Genel ansiklopedik bilgileri, geçici hata/bug/dosya/kod incelemelerini veya asistan tahminlerini ASLA kaydetme!\n"
                    "- Emin değilsen dizileri boş [] bırak."
                ),
            },
            {"role": "user", "content": f"KULLANICI MESAJI:\n{own_user_msg[:1200]}"},
        ]
        raw = self.router.complete_background(cog_prompt, temperature=0.05, max_tokens=768)
        data = _extract_json_block(raw)
        if not data:
            return summary_out

        existing_topics = {
            turkish_lower(m["topic"])
            for m in self.db.list_memories(status=None, limit=200, profile_id=profile_id)
        }
        for item in (data.get("memories") or [])[:2]:
            if not isinstance(item, dict):
                continue
            topic = str(item.get("topic") or "").strip()
            content = str(item.get("content") or "").strip()
            if not topic or not content or turkish_lower(topic) in existing_topics:
                continue
            cat = str(item.get("category") or "general").strip().lower()
            if cat not in VALID_MEMORY_CATEGORIES:
                cat = "general"
            imp = max(1, min(3, int(item.get("importance") or 2)))
            self.db.add_memory(topic, content, category=cat, importance=imp, profile_id=profile_id)
            existing_topics.add(turkish_lower(topic))
            summary_out["memories"].append(topic)

        for edge in (data.get("edges") or [])[:3]:
            if isinstance(edge, dict) and edge.get("source") and edge.get("target"):
                self.db.add_knowledge_edge(
                    str(edge["source"]).strip(),
                    str(edge.get("relation") or "ilişkili").strip(),
                    str(edge["target"]).strip(),
                    profile_id=profile_id,
                )
                summary_out["edges"] += 1

        all_msgs = self.db.get_messages(chat_id)
        if len(all_msgs) >= 12 and len(all_msgs) % 6 == 0:
            transcript = "\n".join(f"{m['role']}: {m['content'][:400]}" for m in all_msgs[-10:])
            new_sum = self.router.complete_background(
                [
                    {"role": "system", "content": "Bu sohbeti en fazla 4 kısa cümlede Türkçe özetle."},
                    {"role": "user", "content": transcript},
                ],
                temperature=0.1,
                max_tokens=512,
            )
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
        """Faz 48: chat_id bazlı kilit + kesintide garantili taslak kapanışı (yetim mesaj sonu)."""
        draft_state: Dict[str, Any] = {
            "draft_id": None,
            "finalized": False,
            "tokens": [],
            "error": "",
            "tool_errors": [],
        }
        with get_chat_thread_lock(chat_id):
            try:
                for ev_type, payload in self._stream_reply_locked(
                    chat_id=chat_id,
                    user_message=user_message,
                    profile_id=profile_id,
                    notebook_id=notebook_id,
                    mode=mode,
                    tier=tier,
                    model_override=model_override,
                    location_label=location_label,
                    auto_extract_memory=auto_extract_memory,
                    now=now,
                    _draft_state=draft_state,
                ):
                    if ev_type == "token" and payload:
                        draft_state["tokens"].append(str(payload))
                    elif ev_type == "error" and payload:
                        draft_state["error"] = redact_stream_text(str(payload))[:280]
                    yield (ev_type, payload)
            except Exception as exc:
                draft_state["error"] = redact_stream_text(str(exc))[:280] or type(exc).__name__
                raise
            finally:
                did = draft_state.get("draft_id")
                if draft_state.get("admitted") and not draft_state.get("finalized"):
                    # Still inside the per-chat lock. A failed turn may be retried immediately.
                    with _DEDUP_LOCK:
                        _RECENT_SUBMISSIONS.pop(_submission_key(chat_id, user_message), None)
                if did is not None and not draft_state.get("finalized"):
                    partial_txt = "".join(draft_state.get("tokens") or []).strip()
                    err_summary = str(draft_state.get("error") or "").strip()
                    tool_errs = list(draft_state.get("tool_errors") or [])
                    if not partial_txt:
                        partial_txt = (
                            "Şu an yoğunluk nedeniyle yanıt üretilemiyor, lütfen birkaç saniye sonra tekrar deneyin."
                            if err_summary
                            else "(Yanıt akışı yarıda kesildi.)"
                        )
                    fail_meta: Dict[str, Any] = {
                        "interrupted": True,
                        "error": err_summary,
                        "tool_errors": tool_errs,
                    }
                    try:
                        self.db.finalize_assistant_draft(
                            int(did),
                            partial_txt,
                            status="failed" if err_summary and not draft_state["tokens"] and not draft_state.get("planning") else "interrupted",
                            meta=fail_meta,
                        )
                        draft_state["finalized"] = True
                    except Exception:
                        pass

    def _stream_reply_locked(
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
        _draft_state: Optional[Dict[str, Any]] = None,
    ) -> Iterator[Tuple[str, Any]]:
        t_start = time.perf_counter()
        chat_row = self.db.get_chat(chat_id, profile_id=profile_id)
        if not chat_row:
            raise ValueError("Sohbet bulunamadı.")

        # Sunucu tarafı çift-gönderim koruması (6 sn pencere)
        if not _register_or_reject_duplicate(chat_id, user_message):
            yield ("error", "Aynı mesaj zaten işleniyor; çift gönderim engellendi.")
            return

        if _draft_state is not None:
            _draft_state["admitted"] = True
        active_nb_id = notebook_id if notebook_id is not None else chat_row.get("notebook_id")
        profile_meta = self.db.get_profile_meta(profile_id)
        is_admin = bool(profile_meta.get("is_admin"))
        active_location = (location_label or profile_meta.get("default_city") or "İzmir").strip()

        clean_msg, clean_mode, forced, slash_tier = parse_slash_command(
            user_message, current_mode=mode, current_tier=tier
        )
        active_tier = "kun" if clean_mode == "council" else slash_tier or MODE_TO_DEFAULT_TIER.get(clean_mode, "alaz")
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
        draft_msg_id = self.db.add_assistant_draft(
            chat_id,
            target_user_message_id=user_msg_id,
            meta={"mode": clean_mode, "tier": active_tier, "model_override": active_override},
        )
        if _draft_state is not None:
            _draft_state["draft_id"] = draft_msg_id

        topic = progress_topic(clean_msg)
        topic_title = topic.replace("i", "İ", 1) if topic.startswith("i") else topic.capitalize()
        tier_short = {"yalin": "Yalın", "alaz": "Alaz", "kun": "Kün"}[active_tier]
        # Keep planning atomic after the initial receipt, even on a planning error.
        yield ("user_saved", {"user_message_id": user_msg_id, "assistant_draft_id": draft_msg_id,
                              "progress_label": f"{tier_short} · {topic} için bağlam hazırlanıyor"})
        existing_title = str(chat_row.get("title") or "").strip()
        raw_prefix = re.sub(r"\s+", " ", clean_msg).strip()[:28].lower()
        looks_like_raw_cut = bool(raw_prefix and existing_title.lower().startswith(raw_prefix[:18]))
        existing_docs = self.db.list_documents(chat_id=chat_id, notebook_id=active_nb_id, profile_id=profile_id)
        has_docs = bool(existing_docs)
        doc_filenames = [str(d.get("filename") or "") for d in existing_docs]

        local_answer = None
        if not (has_docs or forced or active_override or active_nb_id) and clean_mode in ("fast", "deep"):
            local_answer = real_income_reply(clean_msg)
        if not prev_msgs and (should_auto_rename_chat(existing_title) or looks_like_raw_cut):
            smart_title = "Reel alım gücü" if local_answer else self._generate_smart_title(clean_msg)
            self.db.rename_chat(chat_id, smart_title, profile_id=profile_id)
            yield ("chat_title", {"chat_id": chat_id, "title": smart_title})

        if _draft_state is not None:
            _draft_state["planning"] = True
        plan = ToolPlan(task_type="econ", decision_source="local_math") if local_answer else self._plan_tools_with_llm(
            user_message=clean_msg,
            location_label=active_location,
            has_documents=has_docs,
            doc_filenames=doc_filenames,
            forced=forced,
            is_admin=is_admin,
            is_norm_command=has_memory_save_intent(clean_msg),
            now=now,
        )

        if _draft_state is not None:
            _draft_state["planning"] = False


        _engine_leak_re = re.compile(
            r"(?:nemotron|qwen|nvidia|groq|openrouter|gemini\s*decision|gemini[\s\-/]|"
            r"vertex|aiplatform|generativelanguage|tavily|sambanova|upstage|novita|cohere|pollinations|cloudflare|"
            r"bilge\s*\d*|gpt[\-_]oss|llama|mistral|cerebras|cartesia|elevenlabs|scribe|whisper|"
            r"agentic[\-_]v\d|chart\s*studio|kalite\s*kap[ıi]s[ıi]|traceback|tur\s*\d+\s*/\s*\d+|\b\d+\s*/\s*100\b)",
            re.IGNORECASE,
        )

        def _clean_ui_status(raw_lbl: str, fallback: str = "Düşünüyor...") -> str:
            cleaned = _safe_step_text(raw_lbl, 96).strip()
            if not cleaned or _engine_leak_re.search(cleaned):
                return fallback
            return cleaned

        # Canlı işlem akışı: yalnızca sade, motorsuz Türkçe durum satırları üretilir.
        steps_log: List[Dict[str, Any]] = []

        def _mk_step(kind: str, label: str) -> Tuple[str, Dict[str, Any]]:
            safe_lbl = _clean_ui_status(label, "Düşünüyor...")
            item: Dict[str, Any] = {
                "kind": kind,
                "label": safe_lbl,
                "detail": "",
            }
            if len(steps_log) < 24 and not (steps_log and steps_log[-1]["label"] == safe_lbl):
                steps_log.append(item)
            return ("step", item)

        yield _mk_step("gate", f"{topic_title} için işlem planı hazır")

        doc_context = ""
        attachments: List[AttachmentPart] = []
        ordered_docs: List[Dict[str, Any]] = []
        used_tools: List[str] = []
        all_sources: List[Dict[str, str]] = []

        if plan.use_documents:
            yield ("status", {"tool": "documents", "label": f"{len(existing_docs)} belge inceleniyor..."})
            doc_context, attachments, ordered_docs = self._collect_attachments_and_docs(
                clean_msg, chat_id, active_nb_id, profile_id
            )
            if doc_context or attachments:
                used_tools.append("documents")
                yield _mk_step("docs", "Belgeler incelendi")

        has_img_att = any((a.mime_type or "").startswith("image/") for a in attachments)
        if has_img_att and not plan.use_python:
            own_low = turkish_lower(_strip_quoted_lines(clean_msg) or clean_msg)
            if any(k in own_low for k in ("çiz", "ciz", "temize çek", "yeniden oluştur", "aynısını yap")):
                plan.use_python = True

        newly_saved_norm: Optional[str] = None
        raw_explicit_rule = extract_explicit_norm_rule(clean_msg)
        if raw_explicit_rule:
            clean_rule = self._distill_norm_rule(raw_explicit_rule)
            lesson_id, created = self.db.upsert_lesson(
                clean_rule, source_note="Doğrudan kullanıcı normu", profile_id=profile_id
            )
            newly_saved_norm = clean_rule
            yield ("norm_saved", {"id": lesson_id, "rule_text": clean_rule, "created": created})
        elif plan.save_memory_or_rule and ordered_docs:
            newest_text_doc = next((d for d in ordered_docs if str(d.get("content") or "").strip()), None)
            if newest_text_doc:
                saved_list = self._save_rules_from_attached_doc(newest_text_doc, profile_id=profile_id)
                if saved_list:
                    newly_saved_norm = "\n".join(f"- {r}" for r in saved_list)
                    yield ("norm_saved", {"id": 0, "rule_text": saved_list[0], "created": True, "count": len(saved_list)})

        raw_core_profile = self.db.get_core_profile(profile_id=profile_id)
        core_profile = _select_relevant_profile_entries(clean_msg, raw_core_profile, has_documents=has_docs)
        all_memories = self.db.list_memories(status="active", limit=60, profile_id=profile_id)
        relevant_memories = _select_relevant_memories(
            clean_msg,
            all_memories,
            max_items=6,
            has_documents=has_docs,
            decision_gate=self.decision_gate,
        )
        lessons = self.db.list_lessons(profile_id=profile_id, active_only=True)
        rolling_summary = str(chat_row.get("rolling_summary") or "")

        if relevant_memories:
            used_tools.append("memory")
        if relevant_memories or lessons:
            yield ("status", {"tool": "memory", "label": "Hafıza kontrol ediliyor..."})
            yield _mk_step("memory", "Hafıza kontrol edildi")

        notebook_notes_context = ""
        if active_nb_id is not None:
            nb_pages = self.db.list_notebook_pages(active_nb_id)[:4]
            if nb_pages:
                notebook_notes_context = "\n\n".join(f"[{p['title']}]\n{str(p['content'])[:1200]}" for p in nb_pages)

        academic_context = ""
        if plan.use_academic:
            yield ("status", {"tool": "academic", "label": "Akademik kaynaklar taranıyor..."})
            academic_context, ac_srcs = search_academic_papers(clean_msg, max_results=5)
            if academic_context:
                used_tools.append("academic")
                all_sources.extend(ac_srcs)
            yield _mk_step("academic", "Akademik kaynaklar tarandı")

        try:
            g_acad_txt, g_acad_srcs, g_triggered = collect_google_academic_context(
                user_message=_strip_quoted_lines(clean_msg) or clean_msg,
                use_academic=plan.use_academic,
                use_youtube=plan.use_youtube,
            )
        except Exception:
            g_acad_txt, g_acad_srcs, g_triggered = "", [], []
        if g_acad_txt:
            academic_context = (academic_context + "\n\n" + g_acad_txt).strip() if academic_context else g_acad_txt
            if "google_academic" not in used_tools:
                used_tools.append("google_academic")
            for _gt in g_triggered:
                if _gt not in used_tools:
                    used_tools.append(_gt)
            all_sources.extend(g_acad_srcs)
            if g_triggered:
                yield _mk_step("academic", "Doğrulama ve kaynakça tarandı")

        evds_low = clean_msg.lower()
        tool_errors_log: List[str] = []
        wants_evds = plan.use_evds or bool(forced.get("evds")) or any(
            k in evds_low for k in ("evds", "tcmb", "enflasyon", "tüfe", "tufe", "politika faizi", "dolar kuru", "döviz kuru")
        )
        if wants_evds:
            yield ("status", {"tool": "evds", "label": "TCMB EVDS 3 verisi sorgulanıyor..."})
            _evds_meta: Dict[str, Any] = {"ok": False, "primary_fail": True}
            try:
                try:
                    from app.tools_sandbox import fetch_evds_live
                except ImportError:
                    from tools_sandbox import fetch_evds_live  # type: ignore
                evds_txt, evds_srcs, _evds_meta = fetch_evds_live(clean_msg)
            except Exception as _ev_exc:
                evds_txt, evds_srcs = f"=== TCMB EVDS 3 (PRIMARY_FAIL) ===\nHata: {_ev_exc}", []
                _evds_meta = {"ok": False, "primary_fail": True, "error": str(_ev_exc)[:200]}
            if evds_txt:
                academic_context = (academic_context + "\n\n" + evds_txt).strip() if academic_context else evds_txt
                if "evds" not in used_tools:
                    used_tools.append("evds")
                all_sources.extend(evds_srcs)
            if _evds_meta.get("primary_fail"):
                err_note = f"TCMB EVDS 3 PRIMARY_FAIL: {_evds_meta.get('error', 'erişilemedi')}"
                tool_errors_log.append(err_note)
                if _draft_state is not None:
                    _draft_state.setdefault("tool_errors", []).append(err_note)
                academic_context = (
                    academic_context
                    + "\n\n[KESİN HALÜSİNASYON KİLİDİ — TCMB EVDS 3]: Canlı TCMB verisi çekilemedi. "
                    "ASLA tahmini, eski veya ezber enflasyon/faiz/kur rakamı yazma; yalnızca veriye erişilemediğini dürüstçe belirt."
                ).strip()
                yield _mk_step("evds", "TCMB EVDS 3 verisine erişilemedi")
            else:
                yield _mk_step("evds", "TCMB EVDS 3 verisi alındı")

        wants_fred = bool(forced.get("fred")) or any(
            k in evds_low
            for k in ("fred", "fed ", "fed'", "federal reserve", "fomc", "abd faiz", "abd'nin", "abd enflasyon", "abd politika", "amerika faiz", "fedfunds", "cpiaucsl", "us treasury")
        )
        if wants_fred:
            yield ("status", {"tool": "fred", "label": "FRED ABD makro verisi sorgulanıyor..."})
            _fred_meta: Dict[str, Any] = {"ok": False, "primary_fail": True}
            try:
                try:
                    from app.tools_sandbox import fetch_fred_live
                except ImportError:
                    from tools_sandbox import fetch_fred_live  # type: ignore
                fred_txt, fred_srcs, _fred_meta = fetch_fred_live(clean_msg)
            except Exception as _fr_exc:
                fred_txt, fred_srcs = f"=== FRED CANLI VERİ (PRIMARY_FAIL) ===\nHata: {_fr_exc}", []
                _fred_meta = {"ok": False, "primary_fail": True, "error": str(_fr_exc)[:200]}
            if fred_txt:
                academic_context = (academic_context + "\n\n" + fred_txt).strip() if academic_context else fred_txt
            if "fred" not in used_tools:
                used_tools.append("fred")
            all_sources.extend(fred_srcs)
            if _fred_meta.get("primary_fail"):
                err_note = f"FRED PRIMARY_FAIL: {_fred_meta.get('error', 'erişilemedi')}"
                tool_errors_log.append(err_note)
                if _draft_state is not None:
                    _draft_state.setdefault("tool_errors", []).append(err_note)
                academic_context = (
                    academic_context
                    + "\n\n[KESİN HALÜSİNASYON KİLİDİ — FRED]: Canlı FRED ABD verisi çekilemedi. "
                    "ASLA tahmini, eski veya ezber Fed faizi/CPI rakamı yazma; yalnızca veriye erişilemediğini dürüstçe belirt."
                ).strip()
                yield _mk_step("fred", "FRED ABD verisine erişilemedi")
            else:
                yield _mk_step("fred", "FRED ABD verisi alındı")

        resmi_gazete_context = ""
        if plan.use_resmi_gazete:
            yield ("status", {"tool": "resmi_gazete", "label": "Resmi Gazete taranıyor..."})
            resmi_gazete_context, rg_srcs = fetch_resmi_gazete(now)
            if resmi_gazete_context:
                used_tools.append("resmi_gazete")
                all_sources.extend(rg_srcs)
            yield _mk_step("resmi_gazete", "Resmi Gazete tarandı")

        market_context = ""
        if plan.use_market:
            yield ("status", {"tool": "market", "label": "Piyasa verileri alınıyor..."})
            market_context, mk_srcs = fetch_market_data(clean_msg)
            if market_context:
                used_tools.append("market")
                all_sources.extend(mk_srcs)
            yield _mk_step("market", "Piyasa verileri alındı")

        web_context = ""
        web_attempted_empty = False
        if plan.use_web:
            yield ("status", {"tool": "web", "label": "Kaynaklar taranıyor..."})
            queries = plan.web_queries or [_strip_quoted_lines(clean_msg) or clean_msg]
            web_context, web_srcs = search_web_multi(
                queries=queries,
                tavily_api_key=self.router.tavily_api_key,
                max_results_per_query=5,
                fetch_full_top_page=True,
                include_youtube=plan.use_youtube,
            )
            if web_context:
                used_tools.append("web")
                all_sources.extend(web_srcs)
            else:
                web_attempted_empty = True
            yield _mk_step("web", "Kaynaklar tarandı")

        python_context = ""
        py_plots: List[str] = []
        py_code = ""
        chart_rendered = False
        chart_audit: Optional[Dict[str, Any]] = None
        if plan.use_python:
            py_res: Dict[str, Any] = {}
            for c_ev, c_val in self.chart_studio.generate_chart_stream(
                user_message=_strip_quoted_lines(clean_msg) or clean_msg,
                doc_context=doc_context,
                attachments=attachments,
                enable_vision_critic=True,
                max_visual_rounds=2,
            ):
                if c_ev == "status":
                    clean_chart_lbl = _clean_ui_status(str(c_val), "Grafik hazırlanıyor...")
                    yield ("status", {"tool": "python", "label": clean_chart_lbl})
                    yield _mk_step("chart", clean_chart_lbl)
                elif c_ev == "result" and isinstance(c_val, dict):
                    py_res = c_val

            py_code = str(py_res.get("code") or "")
            py_plots = list(py_res.get("plots") or [])
            if py_res.get("ok") and (py_plots or py_res.get("stdout")):
                chart_rendered = True
                used_tools.append("python")
                vrep = py_res.get("vision_report") or {}
                score_val = int(py_res.get("score") or vrep.get("score") or 0)
                chart_audit = {
                    "attempted": True,
                    "ok": True,
                    "score": score_val,
                    "quality_rejected": False,
                    "engine": str(py_res.get("engine") or "Chart Studio v8.0"),
                    "error": "",
                }
                yield _mk_step("chart", "Grafik hazırlandı")
                v_note = f" (Görsel Hakem: {score_val}/100)" if score_val else ""
                marker_list = ", ".join(f"[[GRAFIK_{i}]]" for i in range(1, len(py_plots) + 1)) or "[[GRAFIK_1]]"
                sympy_contract = ""
                t_proof = vrep.get("proof") if isinstance(vrep, dict) else None
                if isinstance(t_proof, dict) and vrep.get("sympy_verified"):
                    eq_bits = []
                    if t_proof.get("a_eff") is not None and t_proof.get("b_eff") is not None:
                        eq_bits.append(f"Ters Talep: P = {t_proof['a_eff']} - {t_proof['b_eff']}Q")
                    if t_proof.get("TC_expr"):
                        eq_bits.append(f"Toplam Maliyet: TC = {t_proof['TC_expr']}")
                    elif t_proof.get("F") is not None and t_proof.get("c1") is not None and t_proof.get("c2") is not None:
                        eq_bits.append(f"Toplam Maliyet: TC = {t_proof['c2']}Q^2 + {t_proof['c1']}Q + {t_proof['F']}")
                    for k_lbl, k_key in (
                        ("Q*", "Q_star"), ("P*", "P_star"), ("MR=MC", "MR_star"),
                        ("ATC(Q*)", "ATC_star"), ("ATC_min", "ATC_min"), ("Kâr", "profit"), ("DWL", "dwl"),
                    ):
                        if t_proof.get(k_key) is not None:
                            eq_bits.append(f"{k_lbl} = {t_proof[k_key]}")
                    sympy_contract = (
                        "\nDEĞİŞTİRİLEMEZ SYMPY DENKLEM SÖZLEŞMESİ (ZORUNLU KİLİT):\n"
                        + (" | ".join(eq_bits) if eq_bits else str(py_res.get("stdout") or ""))
                        + "\nAşağıdaki denklemleri ve sayıları birebir kullan; giriş paragrafında farklı bir P veya TC fonksiyonu ASLA uydurma.\n"
                    )
                python_context = (
                    f"=== HAZIRLANAN GRAFİĞİN GERÇEK MATEMATİKSEL ÖZETİ{v_note} ===\n"
                    f"{py_res.get('stdout', 'Grafik başarıyla çizildi.')}\n"
                    f"{sympy_contract}\n"
                    "SUNUM KURALI (ÇOK ÖNEMLİ — DOĞAL YAZI İÇİ AKIŞ):\n"
                    f"1. Önce 1 kısa giriş paragrafı yaz: yukarıdaki KESİN fonksiyonu/modeli ve mantığını özetle.\n"
                    f"2. Hemen ardından tek başına ayrı bir satıra tam olarak şu işareti koy: {marker_list}\n"
                    "   (Arayüz bu işareti gördüğü noktaya gerçek grafiği anında gömecektir; grafiği en üste itme!)\n"
                    "3. İşaretin hemen altında, yukarıdaki gerçek hesaplara dayanarak grafikteki kritik noktaları, "
                    "bölgeleri ve iktisadi/bilimsel yorumu net maddelerle anlat.\n"
                    "4. Grafik zaten yukarıda üretilip gömüldü; yanıt metnine ASLA ham Python kodu (import numpy/matplotlib, ax.plot) veya 'KATMAN-1 SYMPY DOĞRULANDI' logu yapıştırma.\n"
                    "5. DÜŞÜNME BÜTÇESİ ODAK KURALI: Yalnızca mevcut turdaki bu grafiğe odaklan; geçmiş sohbet turlarındaki eski matematiksel tartışmaları veya eski hataları baştan çözmeye dalma.\n"
                    "5. Gerçek bir PDF dosyası üretilmediyse asla 'XYZ.pdf oluşturuldu' diye dosya adı uydurma; kullanıcı PDF istediyse sistem gerçek indirme bağlantısını yanıt sonuna otomatik ekleyecektir."
                )
                # `inline: True` -> Arayüz grafiği en üste pat diye yapıştırmaz; metinle birlikte [[GRAFIK_1]] noktasına gömer!
                yield ("python_result", {"code": py_code, "stdout": py_res.get("stdout", ""), "plots": py_plots, "inline": True})
            else:
                err_txt = str(py_res.get("stderr") or "Bilinmeyen grafik hatası")[:450]
                chart_audit = {
                    "attempted": True,
                    "ok": False,
                    "score": int(py_res.get("score") or 0),
                    "quality_rejected": bool(py_res.get("quality_rejected")),
                    "engine": str(py_res.get("engine") or "Chart Studio v8.0"),
                    "error": err_txt[:360],
                }
                yield _mk_step("chart", "Grafik oluşturulamadı")
                python_context = (
                    "=== GÖKBÖRÜ GRAFİK MOTORU (CHART STUDIO v8.0) GERÇEK SONUCU: YAYINLANMADI ===\n"
                    f"Grafik Motoru bu turda gerçekten çalıştı ancak görsel yayınlanamadı (gerçek teknik neden: {err_txt}).\n"
                    "Kullanıcıya bu gerçek teknik nedeni 1-2 cümleyle dürüstçe aktar (ASLA 'grafik aracım yok' deme; "
                    "motor çalıştı ama kalite/teknik engele takıldı), ardından teorik açıklamayı ver ve isterse tekrar çizim deneyebileceğini belirt."
                )
        else:
            recent_audit = _extract_recent_chart_audit_context(prev_msgs)
            no_plot_lock = (
                "KRİTİK GÖRSEL KİLİDİ (HALÜSİNASYON ENGELİ): Bu turda hiçbir grafik/görsel üretilmedi ve ekrana basılmadı. "
                "Yanıtında ASLA 'bir grafik hazırladım', 'aşağıdaki grafikte görüldüğü gibi' veya 'görseli oluşturdum' gibi sahte görsel iddiası kurma."
            )
            python_context = f"{recent_audit}\n\n{no_plot_lock}".strip() if recent_audit else no_plot_lock

        self_code_context = ""
        if plan.use_self_code and is_admin:
            yield ("status", {"tool": "self_code", "label": "Kaynak dosyalar inceleniyor..."})
            q_low = turkish_lower(clean_msg)
            target_files = [fn for fn in sorted(ALLOWED_SELF_FILES) if fn in q_low] or ["agent_core.py", "main.py"]
            snippets: List[str] = []
            for fn in target_files[:2]:
                try:
                    raw_src = read_own_code(fn)
                    truncated_note = f" (NOT: İlk 18.000 / {len(raw_src):,} karakter)" if len(raw_src) > 18000 else " (TAM DOSYA)"
                    snippets.append(f"=== app/{fn}{truncated_note} ===\n{raw_src[:18000]}")
                except Exception:
                    continue
            if snippets:
                used_tools.append("self_code")
                self_code_context = "\n\n".join(snippets)
                yield _mk_step("self_code", "Kaynak dosyalar incelendi")

        prefer_large = bool(attachments) or len(doc_context) > 12_000 or len(self_code_context) > 4000
        token_budget = 64_000 if (active_tier == "kun" or prefer_large) else 18_000

        system_manifest = ""
        if _needs_system_manifest(clean_msg, use_self_code=plan.use_self_code, gate_hint=plan.need_manifest):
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
            web_attempted_empty=web_attempted_empty,
            academic_context=academic_context,
            market_context=market_context,
            resmi_gazete_context=resmi_gazete_context,
            python_context=python_context,
            self_code_context=self_code_context,
            self_code_denied=plan.self_code_denied,
            task_type=plan.task_type,
            newly_saved_norm=newly_saved_norm,
            notebook_notes_context=notebook_notes_context,
            now=now,
        )

        system_prompt += "\n\n" + response_instruction(clean_msg, analysis_instruction(active_tier), tier=active_tier)
        history_msgs = _trim_history_for_budget(prev_msgs, max_tokens=token_budget)
        yield _mk_step("context", f"{tier_short} · {topic} için bağlam hazır")
        llm_messages: List[Dict[str, str]] = (
            [{"role": "system", "content": system_prompt}]
            + history_msgs
            + [{"role": "user", "content": clean_msg}]
        )

        model_used = ""
        full_reply_parts: List[str] = []
        model_calls: List[Dict[str, Any]] = []
        ttft_sec: Optional[float] = None
        usage_stats: Dict[str, int] = {"thought_tokens": 0, "output_tokens": 0}
        t_llm = time.perf_counter()

        # Grafik zaten ağır düşünmeyle çizildiyse, kullanıcıyı 2-3 dakika bekletmeden hızlı akışla anlat!
        stream_tier = active_tier
        route_info = {}
        critic_model = ""
        effective_task = "general" if chart_rendered else plan.task_type
        # Grafik zaten referans görseli okuyup çizildiyse ağır görseli tekrar yorumlama modeline yollayıp yavaşlatma
        stream_attachments = None if (chart_rendered and not doc_context) else attachments

        live_filter = LiveToolCallFilter(active=True)
        last_signal = None

        def analysis_signal():
            # Use only timing of provider activity. Never store the underlying trace.
            nonlocal last_signal
            elapsed = int(time.perf_counter() - t_llm)
            if last_signal is not None and elapsed - last_signal < 5:
                return None
            last_signal = elapsed
            return _mk_step("analysis", f"{tier_short} · {topic} için analiz sürüyor")

        if local_answer:
            model_used = "Yerel reel gelir hesabı"
            used_tools.append("real_income")
            route_info = {"provider": "local", "model": "real_income", "attempts": 0}
            full_reply_parts.append(local_answer)
            yield ("token", local_answer)
        elif clean_mode == "council":
            used_tools.append("council")
            yield ("status", {"tool": "council", "label": "Düşünüyor..."})
            yield _mk_step("council", "Birincil analiz hazırlanıyor")
            draft_parts: List[str] = []
            primary_prov = "nvidia"
            for ev, val in self.router.stream_smart(
                messages=llm_messages,
                mode="council",
                tier="kun",
                model_override=active_override or None,
                attachments=stream_attachments,
                prefer_large_context=prefer_large,
                temperature=0.45,
                task_type=effective_task,
            ):
                if ev == "route_meta":
                    route_info = dict(val)
                    model_calls.append(route_info)
                elif ev == "model":
                    model_used = str(val)
                    primary_prov = model_used.split("/")[0]
                    yield ("status", {"tool": "council", "label": "Düşünüyor..."})
                elif ev == "thought":
                    signal = analysis_signal()
                    if signal:
                        yield signal
                elif ev == "token":
                    if ttft_sec is None:
                        ttft_sec = round(time.perf_counter() - t_llm, 2)
                        yield ("status", {"tool": "council", "label": "Analiz taslağı hazırlanıyor..."})
                    draft_parts.append(str(val))
                elif ev == "usage" and isinstance(val, dict):
                    usage_stats["thought_tokens"] += int(val.get("thought_tokens") or 0)
                    usage_stats["output_tokens"] += int(val.get("output_tokens") or 0)
                elif ev == "fallback":
                    yield ("fallback", {"tool": "fallback", "label": "Yedek sağlayıcıya geçildi"})

            draft_text = sanitize_assistant_output("".join(draft_parts).strip())
            yield ("status", {"tool": "council", "label": "Çapraz doğrulama yapılıyor..."})
            yield _mk_step("council", "Çapraz doğrulama yapılıyor")
            critic_msgs = [
                {"role": "system", "content": "Konsey Bağımsız Hakemi olarak mantıksal boşlukları, zayıf varsayımları ve olası halüsinasyonları net Türkçe maddelerle eleştir."},
                {"role": "user", "content": f"SORU:\n{clean_msg}\n\nBİRİNCİL ANALİZ:\n{draft_text[:6000]}"},
            ]
            critic_model, critique = self.router.complete_second_opinion(critic_msgs, primary_provider=primary_prov)
            if critique:
                yield _mk_step("review", "İkinci değerlendirme alındı")
                yield ("status", {"tool": "council", "label": "Yanıt yazılıyor..."})
                yield _mk_step("write", "Yanıt yazılıyor...")
                synth_msgs = [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"Soru: {clean_msg}\n\nTaslak:\n{draft_text}\n\nHakem eleştirisi:\n{critique}\n\nEleştirileri sindirerek doğrudan, kanıta dayalı ve doğal nihai Türkçe yanıtı yaz."},
                ]
                for ev, val in self.router.stream_smart(messages=synth_msgs, mode="fast", tier=active_tier, model_override=active_override or None, temperature=0.35, task_type=effective_task):
                    if ev == "model":
                        model_used = str(val)
                    elif ev == "route_meta":
                        route_info = dict(val)
                        model_calls.append(route_info)
                    elif ev == "usage" and isinstance(val, dict):
                        usage_stats["thought_tokens"] += int(val.get("thought_tokens") or 0)
                        usage_stats["output_tokens"] += int(val.get("output_tokens") or 0)
                    elif ev == "fallback":
                        yield ("fallback", {"label": "Aynı katmanda yedek modele geçildi."})
                    elif ev == "token":
                        safe_tok = live_filter.feed(str(val))
                        if safe_tok:
                            full_reply_parts.append(safe_tok)
                            yield ("token", safe_tok)
                rem = live_filter.flush()
                if rem:
                    full_reply_parts.append(rem)
                    yield ("token", rem)
            else:
                full_reply_parts.append(draft_text)
                yield ("token", draft_text)
        else:
            if clean_mode == "deep" or active_tier == "kun":
                used_tools.append("deep")
            elif clean_mode == "devil":
                used_tools.append("devil")

            temp_by_tier = {"yalin": 0.35, "alaz": 0.4, "kun": 0.5}
            for ev, val in self.router.stream_smart(
                messages=llm_messages,
                mode="fast" if chart_rendered else clean_mode,
                tier=stream_tier,
                model_override=active_override or None,
                attachments=stream_attachments,
                prefer_large_context=prefer_large,
                temperature=temp_by_tier.get(stream_tier, 0.4),
                task_type=effective_task,
            ):
                if ev == "route_meta":
                    route_info = dict(val)
                    model_calls.append(route_info)
                elif ev == "model":
                    model_used = str(val)
                    status_lbl = ("Grafik yorumlanıyor..." if chart_rendered else
                                  f"{tier_short} · {topic} için yanıt bekleniyor")
                    yield ("status", {"tool": "engine", "label": status_lbl})
                elif ev == "thought":
                    signal = analysis_signal()
                    if signal:
                        yield signal
                elif ev == "token":
                    if ttft_sec is None:
                        ttft_sec = round(time.perf_counter() - t_llm, 2)
                        yield ("status", {"tool": "write", "label": "Yanıt yazılıyor..."})
                        yield _mk_step("write", f"{topic_title} için yanıt yazılıyor")
                    safe_tok = strip_cjk_leakage(live_filter.feed(str(val)))
                    if safe_tok:
                        full_reply_parts.append(safe_tok)
                        yield ("token", safe_tok)
                elif ev == "usage" and isinstance(val, dict):
                    usage_stats["thought_tokens"] += int(val.get("thought_tokens") or 0)
                    usage_stats["output_tokens"] += int(val.get("output_tokens") or 0)
                elif ev == "fallback":
                    yield ("fallback", {"tool": "fallback", "label": "Yedek sağlayıcıya geçildi"})

            rem = live_filter.flush()
            if rem:
                full_reply_parts.append(rem)
                yield ("token", rem)

        raw_full_reply = "".join(full_reply_parts).strip()
        if not raw_full_reply:
            raise RuntimeError("Okunabilir yanıt alınamadı.")
        full_reply = polish_turkish_output(sanitize_assistant_output(raw_full_reply))
        bilge_refined = False
        if not local_answer:
            full_reply, bilge_refined = refine_with_bilge_translate(full_reply, self.router.keys)
        if bilge_refined:
            yield _mk_step("polish", "Türkçe anlatım düzenlendi")
        # Faz 2: Ham Python/Matplotlib kod ve KATMAN-1 SYMPY log sızıntılarını deterministik kes
        full_reply = re.sub(
            r"```(?:python|py)?\s*[\s\S]*?(?:import\s+numpy|import\s+matplotlib|ax\.plot|KATMAN-1\s+SYMPY\s+DOĞRULANDI)[\s\S]*?```",
            "",
            full_reply,
            flags=re.IGNORECASE,
        )
        full_reply = re.sub(
            r"(?m)^\s*(?:print\([^)]*KATMAN-1\s+SYMPY[^)]*\)|KATMAN-1\s+SYMPY\s+DOĞRULANDI[^\n]*|import\s+(?:numpy|matplotlib)[^\n]*)\s*$",
            "",
            full_reply,
        )
        full_reply = re.sub(r"\n{3,}", "\n\n", full_reply).strip()
        if not full_reply and not py_plots:
            raise RuntimeError("Yanıt düzenlendikten sonra okunabilir içerik kalmadı.")
        if py_plots:
            full_reply = ensure_inline_chart_markers(full_reply, len(py_plots))

        pdf_report_meta: Optional[Dict[str, Any]] = None
        wants_pdf = bool(forced.get("pdf_report")) or bool(re.search(
            r"(?:\bpdf(?:'?[ıiuü]n[ıiuü]|'?y?[ae]|'?d[ae]n?)?\s*(?:rapor\w*|indir\w*|oluştur\w*|olustur\w*|hazırla\w*|hazirla\w*|ver\w*|çıktı\w*|cikti\w*|yap\w*|çıkar\w*|cikar\w*|dök\w*|dok\w*|olarak|çevir\w*|cevir\w*|dönüştür\w*|donustur\w*|üret\w*|uret\w*)|\bpdf'?[ıiuü]n[ıiuü]\b|\brapor\w*\s*pdf\b)",
            clean_msg,
            re.IGNORECASE,
        ))
        if wants_pdf and full_reply != "Yanıt üretilemedi.":
            yield ("status", {"tool": "pdf_report", "label": "Yanıt PDF belgesine dönüştürülüyor..."})
            try:
                try:
                    from app.pdf_engine import export_chat_report
                except ImportError:
                    from pdf_engine import export_chat_report  # type: ignore
                gokboru_root = Path(__file__).resolve().parent.parent
                reports_dir = gokboru_root / "uploads" / "reports"
                reports_dir.mkdir(parents=True, exist_ok=True)
                chart_paths: List[Dict[str, str]] = []
                for i_p, p_url in enumerate(py_plots, 1):
                    fname_p = Path(str(p_url).split("?")[0]).name
                    cand = gokboru_root / "static" / "generated_plots" / fname_p
                    if cand.is_file():
                        chart_paths.append({"path": str(cand), "caption": f"Şekil {i_p}"})
                pdf_res = export_chat_report(
                    markdown_text=full_reply,
                    export_dir=reports_dir,
                    title=(clean_msg[:80].strip() or "GÖKBÖRÜ AI Analiz Raporu"),
                    subtitle="GÖKBÖRÜ AI Akademik Analiz Raporu",
                    author="GÖKBÖRÜ AI",
                    charts=chart_paths or None,
                    allowed_image_roots=[gokboru_root / "static" / "generated_plots"],
                )
                dl_url = f"./api/reports/download/{pdf_res.filename}"
                pdf_report_meta = {
                    "filename": pdf_res.filename,
                    "title": clean_msg[:80].strip() or "GÖKBÖRÜ AI Analiz Raporu",
                    "download_url": dl_url,
                    "size_bytes": pdf_res.size_bytes,
                    "page_count": pdf_res.page_count,
                    "embedded_charts": pdf_res.embedded_charts,
                }
                used_tools.append("pdf_report")
            except Exception as pdf_exc:
                pdf_report_meta = {"error": str(pdf_exc)[:240]}

        total_sec = round(time.perf_counter() - t_start, 2)
        est_thought_tok = usage_stats["thought_tokens"]

        nice_final = pretty_model_label(model_used)
        telemetry_obj = {
            "model": model_used,
            "pretty_model": nice_final,
            "tier": active_tier,
            "task_type": plan.task_type,
            "ttft_sec": ttft_sec or total_sec,
            "total_sec": total_sec,
            "model_calls": [{"provider": call.get("provider"), "model": call.get("model"),
                             "attempts": call.get("attempts"), "usage": call.get("usage")}
                            for call in model_calls],
            "output_tokens": usage_stats["output_tokens"] or None,
            "thought_tokens": est_thought_tok,
            "manifest_injected": bool(system_manifest),
            "memories_injected": len(relevant_memories),
            "docs_loaded": len(ordered_docs),
            "decision_source": plan.decision_source,
            "decision_latency_ms": plan.decision_latency_ms,
        }

        th_badge = f" • ~{est_thought_tok} tok" if est_thought_tok > 0 else ""
        transparent_model_label = f"{tier_short} • {nice_final} ({total_sec:.1f}s{th_badge})"
        yield ("model", transparent_model_label)

        meta_obj = {
            "tools": used_tools,
            "sources": all_sources,
            "model": transparent_model_label,
            "raw_model": model_used,
            "mode": clean_mode,
            "tier": active_tier,
            "task_type": plan.task_type,
            "model_override": active_override or "auto",
            "plots": py_plots,
            "inline_plots": bool(py_plots),
            "python_code": py_code,
            "chart_audit": chart_audit,
            "pdf_report": pdf_report_meta,
            "route_meta": route_info,
            "critic_model": critic_model,
            "thought": "",
            "steps": steps_log[:40],
            "tool_errors": tool_errors_log,
            "norm_saved": newly_saved_norm,
            "telemetry": telemetry_obj,
        }
        meta_obj["target_user_message_id"] = user_msg_id
        meta_obj["status"] = "completed"
        if not self.db.finalize_assistant_draft(draft_msg_id, full_reply, status="completed", meta=meta_obj):
            raise RuntimeError("Yanıt kaydedilemedi.")
        msg_id = draft_msg_id
        if _draft_state is not None:
            _draft_state["finalized"] = True

        if auto_extract_memory and not local_answer and full_reply != "Yanıt üretilemedi." and not newly_saved_norm and not has_docs:
            try:
                cog = self._post_turn_cognition(chat_id, active_nb_id, profile_id, user_message, full_reply)
                if cog["memories"] or cog["lessons"] or cog["edges"] or cog["cards"] or cog["note_saved"]:
                    yield ("cognition_saved", cog)
            except Exception:
                pass

        yield ("done", {"message_id": msg_id, "user_message_id": user_msg_id, "final_content": full_reply, **meta_obj})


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
                "İki sunuculu (ALMİLA ve BORA) doğal Türkçe podcast senaryosu yaz. "
                "Her satıra 'ALMİLA:' veya 'BORA:' ile başla; 10-14 satırlık akıcı bir sohbet olsun."
            ),
        },
        {"role": "user", "content": f"Konu: {topic_title}\nDinleyici: {profile_name}\n\nKAYNAK:\n{source_text[:10000]}"},
    ]
    raw = router.complete_background(prompt, temperature=0.55)
    turns: List[Tuple[str, str]] = []
    for line in (raw or "").splitlines():
        clean = line.strip()
        if not clean:
            continue
        low = turkish_lower(clean)
        if low.startswith(("almila:", "emel:")):
            turns.append(("almila", clean.split(":", 1)[1].strip()))
        elif low.startswith(("bora:", "ahmet:")):
            turns.append(("bora", clean.split(":", 1)[1].strip()))
    if not turns and raw.strip():
        turns.append(("almila", raw.strip()[:1200]))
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
        web_txt, _ = search_web_multi([query], tavily_api_key=router.tavily_api_key, max_results_per_query=5)
        db.update_async_job(job_id, "running", "Kaynaklar sentezleniyor...")
        report = router.complete_background(
            [
                {"role": "system", "content": "Yalnızca verilen gerçek kaynaklara dayanan yapılandırılmış Türkçe araştırma raporu yaz."},
                {"role": "user", "content": f"KONU: {query}\n\nAKADEMİK:\n{ac_txt or 'Yok'}\n\nWEB:\n{web_txt or 'Yok'}"},
            ],
            temperature=0.25,
            max_tokens=4096,
        ) or f"# {query}\n\n{ac_txt}\n\n{web_txt}"
        target_nb_id = notebook_id
        if target_nb_id is None:
            nbs = db.list_notebooks(profile_id=profile_id)
            target_nb_id = int(nbs[0]["id"]) if nbs else db.create_notebook("Uyurken Araştır", profile_id=profile_id)
        page_id = db.upsert_notebook_page(target_nb_id, f"Araştırma: {query[:70]}", report, profile_id=profile_id, auto_generated=True)
        db.update_async_job(job_id, "done", "Rapor tamamlandı.", result_page_id=page_id)
    except Exception as exc:
        db.update_async_job(job_id, "failed", "Görev hatayla durdu.", error_text=str(exc)[:500])


def _run_self_tests() -> None:
    sample_memories = [
        {"id": 54, "topic": "EconChess v2.2 Simulation Bugs", "content": "double penalty in agents.py budget deficit", "importance": 5},
    ]
    assert _select_relevant_memories("Bu Python kod paketindeki hataları incele", sample_memories, has_documents=True) == []
    assert decide_tools("Monopollü rekabet piyasa payı grafiği çiz").use_python is True
    assert decide_tools("Bunu çizer misin").use_python is True
    assert decide_tools("Monopollü rekabet nedir açıkla").use_python is False
    assert has_memory_save_intent("bunları hafızana kaydetsene") is True

    # 1. Çift gönderim kilidi testi
    assert _register_or_reject_duplicate(99991, "Kısa dönem üretim grafiği çiz") is True
    assert _register_or_reject_duplicate(99991, "Kısa dönem üretim grafiği çiz") is False
    assert _register_or_reject_duplicate(99992, "Kısa dönem üretim grafiği çiz") is True

    # 2. Yazı içi [[GRAFIK_1]] otomatik yerleşim testi
    sample_prose = (
        "Kısa dönem üretim fonksiyonu artan, azalan ve negatif verim aşamalarını tek bir kübik yapı içinde gösterir.\n\n"
        "Grafikte D noktası büküm noktasını, E noktası ortalama ürün maksimumunu, F noktası ise toplam ürün zirvesini verir."
    )
    placed = ensure_inline_chart_markers(sample_prose, 1)
    assert "[[GRAFIK_1]]" in placed
    assert not placed.startswith("[[GRAFIK_1]]") and not placed.endswith("[[GRAFIK_1]]")

    already = "Giriş.\n\n[[GRAFIK_1]]\n\nYorum."
    assert ensure_inline_chart_markers(already, 1) == already

    # 3. _MockModelRouter & LiveToolCallFilter testi
    mock_rt = _MockModelRouter()
    assert list(mock_rt.stream_smart([]))[0][0] == "model"
    f = LiveToolCallFilter(active=True)
    stream_sample = 'Giriş. {"tool": "python", "code": "import numpy as np"} [[GRAFIK_1]] Sonuç.'
    out = [f.feed(stream_sample[i : i + 5]) for i in range(0, len(stream_sample), 5)]
    out.append(f.flush())
    final = "".join(out)
    assert "import numpy" not in final and "[[GRAFIK_1]]" in final and "Sonuç." in final

    # 4. Sistem promptu çelişki koruması & önceki tur chart_audit aktarımı testi
    sp = build_system_prompt({}, [], [], {"greeting_name": "Yunus Bey", "role": "İktisat"})
    assert "asla yeni grafik çizmeye çalışma" not in sp.lower()
    assert "Chart Studio v8.0" in sp and "60/100" in sp
    audit_ctx = _extract_recent_chart_audit_context([
        {
            "role": "assistant",
            "content": "Grafik reddedildi.",
            "meta": {
                "chart_audit": {
                    "attempted": True,
                    "ok": False,
                    "score": 52,
                    "quality_rejected": True,
                    "engine": "agentic-v8.0-mpl",
                    "error": "CLIPPED_CURVE",
                }
            },
        }
    ])
    assert "52/100" in audit_ctx and "CLIPPED_CURVE" in audit_ctx and "aracım yok" in audit_ctx

    print("FAZ 2B-v7.3 (2/3 — agent_core.py: YAZI İÇİ GRAFİK + HIZLI YORUM + ÇİFT MESAJ KİLİDİ + CHART AUDIT) TÜM TESTLER GEÇTİ (11/11)!")


if __name__ == "__main__":
    _run_self_tests()
