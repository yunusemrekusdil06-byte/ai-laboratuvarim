#!/usr/bin/env python3
"""Holding ekibi: 0-kota dış API işçileri (opencode gerekmez).

Kullanım:  .venv/bin/python scripts/holding_team.py <worker> "<görev>" [dosya ...]
İşçiler:   scanner (Groq gpt-oss-120b), coder (Groq qwen3.8-27b),
           gemini (Gemini, yalnızca x-goog-api-key başlığı), reviewer (OpenRouter nemotron free)
- .env ve gokboru/.env otomatik okunur; anahtarlar asla yazdırılmaz.
- Groq: istek başına ~5.500 token TPM koruması (kayan 60 sn penceresi).
- GitHub Models ve Mistral bilerek YOK (emekli/kapalı).
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GROQ_TPM_LIMIT = 5500
_groq_window: list[tuple[float, int]] = []

WORKERS = {
    "scanner": ("groq", "openai/gpt-oss-120b"),
    "coder": ("groq", "qwen/qwen3.8-27b"),
    "gemini": ("gemini", "gemini-3.5-flash"),
    "reviewer": ("openrouter", "nvidia/nemotron-3.5-super-vl:free"),
}


def load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    for p in (ROOT / ".env", ROOT / "gokboru" / ".env"):
        if not p.is_file():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    return env


def est_tokens(text: str) -> int:
    return max(1, len(text) // 3)


def groq_throttle(tokens: int) -> None:
    if tokens > GROQ_TPM_LIMIT:
        raise ValueError(f"Groq istegi ~{tokens} token; TPM siniri {GROQ_TPM_LIMIT}. Gorevi kucult.")
    while True:
        now = time.time()
        _groq_window[:] = [(t, n) for t, n in _groq_window if now - t < 60]
        if sum(n for _, n in _groq_window) + tokens <= GROQ_TPM_LIMIT:
            _groq_window.append((now, tokens))
            return
        time.sleep(max(1.0, 60 - (now - _groq_window[0][0])))


def _post(url: str, headers: dict, body: dict, timeout: int = 60) -> dict:
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", "User-Agent": "gokboru-holding/1.0", **headers})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=timeout).read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code} ({url.split('/')[2]})") from None


def run(worker: str, prompt: str, env: dict[str, str]) -> str:
    provider, model = WORKERS[worker]
    if provider == "gemini":
        data = _post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            {"x-goog-api-key": env["GEMINI_API_KEY"]},
            {"contents": [{"parts": [{"text": prompt}]}]},
        )
        return data["candidates"][0]["content"]["parts"][0].get("text", "")
    if provider == "groq":
        groq_throttle(est_tokens(prompt) + 800)
        url, key = "https://api.groq.com/openai/v1/chat/completions", env["GROQ_API_KEY"]
    else:
        url, key = "https://openrouter.ai/api/v1/chat/completions", env["OPENROUTER_API_KEY"]
    data = _post(url, {"Authorization": f"Bearer {key}"},
                 {"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": 800})
    return data["choices"][0]["message"].get("content") or ""


def main() -> int:
    if len(sys.argv) < 3 or sys.argv[1] not in WORKERS:
        print(__doc__)
        return 1
    worker, task, files = sys.argv[1], sys.argv[2], sys.argv[3:]
    ctx = "".join(f"\n--- {f} ---\n{(ROOT / f).read_text(encoding='utf-8')[:6000]}" for f in files)
    out = run(worker, task + ctx, load_env())
    print(f"[{worker} -> {WORKERS[worker][1]}]\n{out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
