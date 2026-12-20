#!/usr/bin/env python3
"""Holding ekibi: 0-kota dış API işçileri (opencode gerekmez).

Kullanım:
  .venv/bin/python scripts/holding_team.py <role> "<görev>" [dosya ...] [--chunk-size 4500]
  .venv/bin/python scripts/holding_team.py --role <role> --file <dosya> [--task "<görev>"] [--chunk-size 4500]

Mevcut roller:
  scanner  -> Groq (openai/gpt-oss-120b)
  coder    -> Groq (qwen/qwen3.8-27b)
  gemini   -> Gemini AI Studio (gemini-3.5-flash, yalnızca x-goog-api-key başlığı)
  reviewer -> OpenRouter (nvidia/nemotron-3.5-super-vl:free)
  redteam  -> Gemini AI Studio (gemini-3.5-flash, yalnızca x-goog-api-key başlığı)

- .env ve gokboru/.env otomatik okunur; anahtarlar asla yazdırılmaz.
- Groq: istek başına ~5.500 token TPM koruması (kayan 60 sn penceresi) + özel User-Agent.
- Büyük dosyalar --chunk-size (varsayılan 4500) karakterlik parçalara bölünür ve özetlenir.
- Emekli/kapalı sağlayıcılar (GitHub Models, Mistral, ElevenLabs) bilerek YOKTUR.
"""
from __future__ import annotations

import argparse
import json
import os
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
    "redteam": ("gemini", "gemini-3.5-flash"),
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
    for k, v in os.environ.items():
        if v:
            env.setdefault(k, v)
    return env


def est_tokens(text: str) -> int:
    return max(1, len(text) // 3)


def groq_throttle(tokens: int) -> None:
    if tokens > GROQ_TPM_LIMIT:
        raise ValueError(f"Groq istegi ~{tokens} token; TPM siniri {GROQ_TPM_LIMIT}. --chunk-size kucult.")
    while True:
        now = time.time()
        _groq_window[:] = [(t, n) for t, n in _groq_window if now - t < 60]
        if sum(n for _, n in _groq_window) + tokens <= GROQ_TPM_LIMIT:
            _groq_window.append((now, tokens))
            return
        time.sleep(max(1.0, 60 - (now - _groq_window[0][0])))


def _post(url: str, headers: dict, body: dict, timeout: int = 60) -> dict:
    req = urllib.request.Request(
        url,
        json.dumps(body).encode(),
        {"Content-Type": "application/json", "User-Agent": "gokboru-holding/1.0", **headers},
    )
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
    data = _post(
        url,
        {"Authorization": f"Bearer {key}"},
        {"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": 800},
    )
    return data["choices"][0]["message"].get("content") or ""


def split_chunks(text: str, chunk_size: int) -> list[str]:
    if len(text) <= chunk_size:
        return [text]
    lines = text.splitlines(keepends=True)
    chunks: list[str] = []
    cur: list[str] = []
    cur_len = 0
    for ln in lines:
        if cur_len + len(ln) > chunk_size and cur:
            chunks.append("".join(cur))
            cur, cur_len = [], 0
        cur.append(ln)
        cur_len += len(ln)
    if cur:
        chunks.append("".join(cur))
    return chunks


def analyze_file(worker: str, task: str, rel_path: str, chunk_size: int, env: dict[str, str]) -> str:
    raw = (ROOT / rel_path).read_text(encoding="utf-8")
    parts = split_chunks(raw, chunk_size)
    if len(parts) == 1:
        return run(worker, f"{task}\n\n--- {rel_path} (tam) ---\n{parts[0]}", env)
    notes: list[str] = []
    for idx, part in enumerate(parts, 1):
        p_prompt = (
            f"{task}\nNot: Bu dosya {len(parts)} parçaya bölündü; şu an {idx}/{len(parts)} parçasını okuyorsun. "
            f"Parça sınırındaki kesilmeleri SyntaxError sayma.\n\n--- {rel_path} [{idx}/{len(parts)}] ---\n{part}"
        )
        notes.append(f"[Parça {idx}/{len(parts)}]\n{run(worker, p_prompt, env)}")
    merge_prompt = (
        f"Aşağıdaki {len(parts)} parça incelemesini tekilleştirerek en kritik bulguları kısa Türkçe maddelerle birleştir "
        f"(gerçek bug yoksa sadece TEMİZ yaz):\n\n" + "\n\n".join(notes)
    )
    return run(worker, merge_prompt[: chunk_size * 2], env)


def parse_args(argv: list[str]) -> tuple[str, str, list[str], int]:
    p = argparse.ArgumentParser(add_help=True)
    p.add_argument("--role", dest="role_opt", choices=sorted(WORKERS.keys()))
    p.add_argument("--file", dest="files_opt", action="append", default=[])
    p.add_argument("--task", dest="task_opt", default="")
    p.add_argument("--chunk-size", type=int, default=4500)
    p.add_argument("pos", nargs="*")
    ns = p.parse_args(argv)

    pos = list(ns.pos)
    worker = ns.role_opt or (pos.pop(0) if pos and pos[0] in WORKERS else "")
    if not worker:
        print(f"Geçerli roller: {', '.join(sorted(WORKERS.keys()))}", file=sys.stderr)
        sys.exit(1)
    task = ns.task_opt or (pos.pop(0) if pos else "Bu dosyada yalnızca gerçek KRİTİK BUG veya gizli fallback varsa 3 kısa madde yaz; yoksa TEMİZ yaz.")
    files = list(ns.files_opt) + pos
    return worker, task, files, max(1000, ns.chunk_size)


def main() -> int:
    worker, task, files, chunk_size = parse_args(sys.argv[1:])
    env = load_env()
    if not files:
        out = run(worker, task, env)
        print(f"[{worker} -> {WORKERS[worker][1]}]\n{out}")
    else:
        for f in files:
            out = analyze_file(worker, task, f, chunk_size, env)
            print(f"[{worker} -> {WORKERS[worker][1]} | {f}]\n{out}\n")
    print(f"Mevcut --role adları: {', '.join(sorted(WORKERS.keys()))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
