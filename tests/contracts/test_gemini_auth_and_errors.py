from __future__ import annotations

import io
import re
import sys
import urllib.error
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
GOKBORU_DIR = REPO_ROOT / "gokboru"
if str(GOKBORU_DIR) not in sys.path:
    sys.path.insert(0, str(GOKBORU_DIR))

from app.providers import (  # noqa: E402
    ApiKeyPool,
    GeminiProvider,
    ProviderError,
    classify_http_error,
)

_URL_KEY_LEAK_RE = re.compile(
    r"(generativelanguage\.googleapis\.com|GEMINI_API_BASE|streamGenerateContent|generateContent)[^\n]*[?&]key="
)


def test_no_gemini_url_query_key_leaks_anywhere_in_app():
    leaks: list[str] = []
    for py_file in sorted((GOKBORU_DIR / "app").glob("*.py")):
        text = py_file.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), start=1):
            if _URL_KEY_LEAK_RE.search(line):
                leaks.append(f"{py_file.name}:{lineno}: {line.strip()}")
    assert not leaks, f"Gemini URL query key sızıntısı tespit edildi: {leaks}"


def test_http_error_classification_separates_401_403_429_503():
    c401 = classify_http_error(401)
    c403 = classify_http_error(403)
    c429 = classify_http_error(429)
    c503 = classify_http_error(503)

    assert len({c401, c403, c429, c503}) == 4
    assert "kimlik" in c401.lower()
    assert "yetki" in c403.lower() or "erişim" in c403.lower()
    assert "kota" in c429.lower() or "hız" in c429.lower()
    assert "hizmet" in c503.lower() or "aşırı" in c503.lower()


def test_gemini_provider_sends_x_goog_api_key_header_and_classifies_401_403(monkeypatch):
    captured = {}

    def fake_urlopen(req, timeout=30):
        captured["url"] = req.full_url
        captured["headers"] = {k.lower(): v for k, v in req.header_items()}
        raise urllib.error.HTTPError(
            req.full_url, 403, "Forbidden", hdrs=None, fp=io.BytesIO(b'{"error":"denied"}')
        )

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    prov = GeminiProvider(key_pool=ApiKeyPool("fake-test-key-1234"))

    with pytest.raises(ProviderError) as exc_info:
        list(prov.stream_chat([{"role": "user", "content": "Merhaba"}], model="gemini-3-flash-preview"))

    assert "key=" not in captured["url"]
    assert captured["headers"].get("x-goog-api-key") == "fake-test-key-1234"
    assert exc_info.value.status_code == 403
    assert "yetki" in str(exc_info.value).lower() or "erişim" in str(exc_info.value).lower()
