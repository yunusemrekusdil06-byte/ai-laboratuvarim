"""Faz 75 — Oturum, CSRF, Kayan Pencere Hız Sınırı & Yükleme Güvenlik Kapısı (gokboru/app/rate_session_guard.py).

512 MB Render tek-worker ortamında bellek sızıntısı yapmayan sınırlı bellekli
kayan pencere hız sınırlayıcı, sabit zamanlı CSRF doğrulayıcı ve dosya yükleme
(path traversal / boyut / uzantı) güvenlik kapısı.
"""

from __future__ import annotations

import hmac
import re
from collections import OrderedDict, deque
from dataclasses import dataclass
from typing import Deque, FrozenSet, Tuple

ALLOWED_UPLOAD_EXTENSIONS: FrozenSet[str] = frozenset({
    ".pdf", ".txt", ".md", ".csv", ".json", ".xlsx", ".docx", ".png", ".jpg", ".jpeg", ".webp",
})
MAX_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MB

_SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9çğıöşüÇĞİÖŞÜ._\- ]+$")


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    remaining: int
    retry_after_sec: float


class SlidingWindowLimiter:
    """Sınırlı bellekli (LRU tahliyeli) kayan pencere hız sınırlayıcı."""

    def __init__(self, max_requests: int = 30, window_sec: float = 60.0, max_keys: int = 4096) -> None:
        self.max_requests = max(1, int(max_requests))
        self.window_sec = max(1.0, float(window_sec))
        self.max_keys = max(16, int(max_keys))
        self._buckets: OrderedDict[str, Deque[float]] = OrderedDict()

    def check(self, key: str, now_ts: float) -> RateLimitDecision:
        k = (key or "anon").strip()[:128]
        q = self._buckets.get(k)
        if q is None:
            if len(self._buckets) >= self.max_keys:
                self._buckets.popitem(last=False)
            q = deque()
            self._buckets[k] = q
        else:
            self._buckets.move_to_end(k)

        cutoff = now_ts - self.window_sec
        while q and q[0] <= cutoff:
            q.popleft()

        if len(q) >= self.max_requests:
            retry = max(0.1, round((q[0] + self.window_sec) - now_ts, 2))
            return RateLimitDecision(allowed=False, remaining=0, retry_after_sec=retry)

        q.append(now_ts)
        return RateLimitDecision(allowed=True, remaining=self.max_requests - len(q), retry_after_sec=0.0)


def verify_csrf_token(expected_token: str, provided_token: str) -> bool:
    if not expected_token or not provided_token:
        return False
    return hmac.compare_digest(expected_token.encode("utf-8"), provided_token.encode("utf-8"))


def validate_upload_metadata(filename: str, size_bytes: int) -> Tuple[bool, str]:
    name = (filename or "").strip()
    if not name or "\x00" in name or "/" in name or "\\" in name or ".." in name:
        return False, "geçersiz veya tehlikeli dosya yolu"
    if not _SAFE_FILENAME_RE.match(name):
        return False, "izin verilmeyen dosya adı karakteri"
    dot = name.rfind(".")
    ext = name[dot:].lower() if dot >= 0 else ""
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        return False, f"desteklenmeyen dosya uzantısı: {ext or 'yok'}"
    if size_bytes <= 0 or size_bytes > MAX_UPLOAD_BYTES:
        return False, f"dosya boyutu sınır dışı ({size_bytes} bayt)"
    return True, "ok"
