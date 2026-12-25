"""Faz 76 — Dışa Aktarım Bütünlüğü & Gizli Bilgi Maskeleme (gokboru/app/export_integrity_guard.py).

PDF, Markdown veya JSON sohbet dışa aktarımlarında sızabilecek API anahtarlarını,
Bearer belirteçlerini ve isteğe bağlı kişisel verileri maskeler; UTF-8 NFC
normalizasyonu ve SHA-256 bütünlük zarfı üretir.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass

_SECRET_PATTERNS = (
    re.compile(r"sk-or-v1-[A-Za-z0-9]{12,}"),
    re.compile(r"gsk_[A-Za-z0-9]{12,}"),
    re.compile(r"AIzaSy[A-Za-z0-9_\-]{16,}"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-]{16,}"),
)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")


@dataclass(frozen=True)
class ExportEnvelope:
    format_name: str
    content: str
    sha256: str
    byte_length: int
    redactions_applied: int


def sanitize_export_text(text: str, *, mask_emails: bool = False) -> tuple[str, int]:
    cleaned = unicodedata.normalize("NFC", text or "")
    count = 0
    for pat in _SECRET_PATTERNS:
        cleaned, n = pat.subn("[GIZLI_ANAHTAR_MASKELENDI]", cleaned)
        count += n
    if mask_emails:
        cleaned, n = _EMAIL_RE.subn("[EPOSTA_MASKELENDI]", cleaned)
        count += n
    return cleaned, count


def build_export_envelope(text: str, *, format_name: str = "markdown", mask_emails: bool = False) -> ExportEnvelope:
    sanitized, redactions = sanitize_export_text(text, mask_emails=mask_emails)
    encoded = sanitized.encode("utf-8")
    digest = hashlib.sha256(encoded).hexdigest()
    return ExportEnvelope(
        format_name=(format_name or "markdown").strip().lower(),
        content=sanitized,
        sha256=digest,
        byte_length=len(encoded),
        redactions_applied=redactions,
    )
