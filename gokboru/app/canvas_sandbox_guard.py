"""Faz 74 — Güvenli HTML/JS Canvas Koruması (gokboru/app/canvas_sandbox_guard.py).

Etkileşimli HTML/JS Canvas çıktılarında veri sızdırma (exfiltration), XSS,
üst pencereye (parent/top) erişim ve harici CDN enjeksiyonunu önler:
- Zorunlu iframe sandbox sözleşmesi: yalnızca `allow-scripts` (asla `allow-same-origin`).
- Katı CSP meta etiketi (`connect-src 'none'`, `default-src 'none'`, `form-action 'none'`).
- Statik güvenlik tarayıcı (`audit_canvas_html`) ve güvenli sarmalayıcı (`wrap_safe_canvas_document`).
"""

from __future__ import annotations

import html as html_lib
import re
from dataclasses import dataclass
from typing import List, Tuple

STRICT_CANVAS_SANDBOX_ATTR = "allow-scripts"
FORBIDDEN_SANDBOX_TOKENS = frozenset({
    "allow-same-origin",
    "allow-top-navigation",
    "allow-top-navigation-by-user-activation",
    "allow-popups",
    "allow-forms",
    "allow-modals",
})

STRICT_CANVAS_CSP = (
    "default-src 'none'; "
    "script-src 'unsafe-inline'; "
    "style-src 'unsafe-inline'; "
    "img-src data: blob:; "
    "font-src data:; "
    "connect-src 'none'; "
    "form-action 'none'; "
    "frame-ancestors 'none'; "
    "base-uri 'none'"
)

_DANGEROUS_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("cookie_access", re.compile(r"\bdocument\s*\.\s*cookie\b", re.IGNORECASE)),
    ("parent_escape", re.compile(r"\b(?:window\s*\.\s*)?(?:parent|top)\s*\.", re.IGNORECASE)),
    ("storage_access", re.compile(r"\b(?:localStorage|sessionStorage|indexedDB)\b", re.IGNORECASE)),
    ("network_exfil", re.compile(r"\b(?:fetch\s*\(|XMLHttpRequest\b|WebSocket\b|sendBeacon\b|EventSource\b)", re.IGNORECASE)),
    ("dynamic_code_exec", re.compile(r"\b(?:eval\s*\(|new\s+Function\s*\()", re.IGNORECASE)),
    ("external_script_src", re.compile(r"<\s*script\b[^>]*\bsrc\s*=", re.IGNORECASE)),
    ("external_stylesheet", re.compile(r"<\s*link\b[^>]*\bhref\s*=\s*[\"']?https?:", re.IGNORECASE)),
    ("javascript_uri", re.compile(r"javascript\s*:", re.IGNORECASE)),
    ("sandbox_same_origin", re.compile(r"\ballow-same-origin\b", re.IGNORECASE)),
)

_EXTERNAL_SCRIPT_RE = re.compile(r"<\s*script\b[^>]*\bsrc\s*=[^>]*>.*?</\s*script\s*>", re.IGNORECASE | re.DOTALL)
_EXTERNAL_LINK_RE = re.compile(r"<\s*link\b[^>]*\bhref\s*=\s*[\"']?https?:[^>]*>", re.IGNORECASE)
_BASE_TAG_RE = re.compile(r"<\s*base\b[^>]*>", re.IGNORECASE)
_META_CSP_RE = re.compile(r"<\s*meta\b[^>]*http-equiv\s*=\s*[\"']?Content-Security-Policy[\"']?[^>]*>", re.IGNORECASE)


@dataclass(frozen=True)
class CanvasSecurityReport:
    safe: bool
    violations: Tuple[str, ...]
    sandbox_attr: str = STRICT_CANVAS_SANDBOX_ATTR
    csp: str = STRICT_CANVAS_CSP


def validate_iframe_sandbox(sandbox_attr: str) -> bool:
    tokens = {t.strip().lower() for t in (sandbox_attr or "").split() if t.strip()}
    if not tokens:
        return False
    if tokens & FORBIDDEN_SANDBOX_TOKENS:
        return False
    return tokens == {STRICT_CANVAS_SANDBOX_ATTR}


def audit_canvas_html(raw_html: str) -> CanvasSecurityReport:
    text = raw_html or ""
    found: List[str] = []
    for code, pat in _DANGEROUS_PATTERNS:
        if pat.search(text):
            found.append(code)
    return CanvasSecurityReport(safe=(len(found) == 0), violations=tuple(found))


def wrap_safe_canvas_document(raw_html: str, title: str = "Gökbörü Canvas") -> str:
    """Harici betik/bağlantı etiketlerini temizler ve katı CSP meta etiketiyle sarmalar."""
    cleaned = _EXTERNAL_SCRIPT_RE.sub("", raw_html or "")
    cleaned = _EXTERNAL_LINK_RE.sub("", cleaned)
    cleaned = _BASE_TAG_RE.sub("", cleaned)
    cleaned = _META_CSP_RE.sub("", cleaned)

    csp_meta = f'&lt;meta http-equiv=&quot;Content-Security-Policy&quot; content=&quot;{STRICT_CANVAS_CSP}&quot;&gt;'
    safe_title = html_lib.escape((title or "Gökbörü Canvas").strip()[:80])

    if re.search(r"<\s*head\b[^>]*>", cleaned, re.IGNORECASE):
        return re.sub(r"(<\s*head\b[^>]*>)", rf"\1\n{csp_meta}", cleaned, count=1, flags=re.IGNORECASE)

    return (
        "<!DOCTYPE html>\n"
        '<html lang="tr">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        f"{csp_meta}\n"
        f"<title>{safe_title}</title>\n"
        "</head>\n"
        "<body>\n"
        f"{cleaned}\n"
        "</body>\n"
        "</html>\n"
    )
