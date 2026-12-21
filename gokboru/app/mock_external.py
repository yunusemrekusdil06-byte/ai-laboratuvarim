"""GOKBORU_MOCK_EXTERNAL_AI=1 iken YALNIZCA en dış AI/TTS HTTP çıkışını stub'lar.

Yalnızca `urllib.request.urlopen` seviyesinde, host bazlı çalışır; FastAPI, SQLite,
SymPy, Matplotlib, PDF ve statik dosyalar gerçek kalır. Bayrak yoksa hiçbir şey yapmaz.
Diğer (AI/TTS olmayan) dış hostlar için gerçek ağa çıkılmaz, URLError atılır (maskeleme yok).
"""
from __future__ import annotations

import io
import json
import os
import re
import time
import urllib.error
import urllib.request

_AI_HOSTS = (
    "generativelanguage.googleapis.com", "api.groq.com", "openrouter.ai",
    "api.cloudflare.com",
)
_TTS_HOSTS = ("api.cartesia.ai", "api.elevenlabs.io")
# Geçerli (çok kısa) MP3 çerçeveleri: sessizlik.
_MP3 = (bytes.fromhex("fffb9064") + b"\x00" * 413) * 230  # ~6 sn geçerli MP3 sessizliği
_CALLS: list[str] = []


class _Resp(io.BytesIO):
    status = 200

    def __init__(self, data: bytes, ctype: str, chunks=None, delay: float = 0.0):
        super().__init__(data)
        self.headers = {"Content-Type": ctype}
        self._chunks, self._delay = chunks, delay

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    def getcode(self):
        return 200

    def __iter__(self):
        if self._chunks is None:
            yield from super().__iter__()
            return
        for c in self._chunks:
            if self._delay:
                time.sleep(self._delay)
            yield c


_CHART_CODE = """```python
import numpy as np
import matplotlib.pyplot as plt
q = np.linspace(0, 10, 100)
fig, ax = plt.subplots(figsize=(6, 4))
ax.plot(q, 10 - q, label="Talep (D)")
ax.plot(q, q, label="Arz (S)")
ax.scatter([5], [5], color="black", zorder=3)
ax.annotate("E (5, 5)", (5, 5), textcoords="offset points", xytext=(8, 8))
ax.set_xlabel("Miktar (Q)")
ax.set_ylabel("Fiyat (P)")
ax.set_xlim(0, 10)
ax.set_ylim(0, 11)
ax.legend(loc="upper center")
fig.tight_layout()
```"""
_CRITIC_JSON = json.dumps({
    "score": 95, "pass": True, "point_curve_mismatch": False, "theory_or_data_error": False,
    "text_overlap": False, "legend_collision": False, "clipped_or_empty": False,
    "bad_contrast": False, "fix_instructions": ""})


def _reply_text(body: str) -> tuple[str, int]:
    """(metin, süre_sn): `[MOCK:SLOW]` içeren istek akış çağrı başına ~17 sn sürer (pipeline 2 çağrı yapar, toplam 30 sn+)."""
    if "hakemi olarak incele" in body:
        return _CRITIC_JSON, 0
    if "GRAFİK İSTEĞİ" in body:
        return _CHART_CODE, 0
    if "[MOCK:LONG]" in body:
        return " ".join(f"Bu {i}. sahte cümledir ve ses kuyruğu testi içindir." for i in range(1, 9)), 0
    if "[MOCK:SLOW]" in body:
        return "Yavaş sahte yanıt. " * 8, 17
    m_cite = re.search(r"\[s\.\s*(\d+)\]", body, flags=re.IGNORECASE)
    if m_cite:
        p = m_cite.group(1)
        return f"Sahte yanıt: Belgedeki kanıta göre [s. {p}] bu analiz doğrulanmıştır.", 0
    return "Sahte yanıt: deterministik test cevabı.", 0


def _llm(url: str, body: str) -> _Resp:
    try:  # \uXXXX kaçışlarını aç: işaretçi metinleri doğrudan aransın
        body = json.dumps(json.loads(body), ensure_ascii=False)
    except ValueError:
        pass
    text, secs = _reply_text(body)
    words = text.split(" ")
    n = max(len(words), 1)
    delay = (secs / n) if secs else 0.0
    if "generativelanguage" in url:
        chunks = [("data: " + json.dumps({"candidates": [{"content": {"parts": [{"text": w + " "}]}}]})
                   + "\n\n").encode() for w in words]
        if "streamGenerateContent" not in url:
            one = json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}]}).encode()
            return _Resp(one, "application/json")
    else:
        if '"stream": true' not in body and '"stream":true' not in body:
            one = json.dumps({"choices": [{"message": {"role": "assistant", "content": text}}]}).encode()
            return _Resp(one, "application/json")
        chunks = [("data: " + json.dumps({"choices": [{"delta": {"content": w + " "}}]}) + "\n\n").encode()
                  for w in words]
        chunks.append(b"data: [DONE]\n\n")
    return _Resp(b"".join(chunks), "text/event-stream", chunks, delay)


def install() -> bool:
    if os.environ.get("GOKBORU_MOCK_EXTERNAL_AI") != "1":
        return False
    real = urllib.request.urlopen
    if getattr(real, "_gb_mock", False):
        return True

    def fake(req, *a, **kw):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        host = url.split("/")[2] if "://" in url else ""
        _CALLS.append(host)
        if host in _TTS_HOSTS:
            return _Resp(_MP3, "audio/mpeg", [_MP3[i:i + 8192] for i in range(0, len(_MP3), 8192)], 0.15)
        if host in _AI_HOSTS:
            data = getattr(req, "data", None) or b""
            return _llm(url, data.decode("utf-8", "ignore"))
        raise urllib.error.URLError(f"GOKBORU_MOCK_EXTERNAL_AI: dış host engellendi: {host}")

    fake._gb_mock = True  # type: ignore[attr-defined]
    urllib.request.urlopen = fake
    return True
