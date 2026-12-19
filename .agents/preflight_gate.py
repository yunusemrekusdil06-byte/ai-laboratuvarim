#!/usr/bin/env python3
"""Ön-uçuş kapısı: kaynak dosya düzenlemesinden önce kontrol.

- Sır dosyalarına (.env) yazmayı ve `fix_*/upgrade_*` yama betiği oluşturmayı engeller.
- Çıkış kodu 2 = engelle, 0 = izin ver. Hedef yol argüman veya stdin JSON'dan okunur.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

BLOCK_NAME = re.compile(r"(^|/)(fix_|upgrade_)[^/]*\.py$")
SECRET = re.compile(r"(^|/)\.env($|\.)")


def target_path() -> str:
    if len(sys.argv) > 1:
        return sys.argv[1]
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        return ""
    ti = data.get("tool_input", data)
    return str(ti.get("file_path") or ti.get("path") or "")


def main() -> int:
    p = target_path().replace("\\", "/")
    if not p:
        return 0
    if BLOCK_NAME.search(p):
        print(f"[preflight] YASAK: yama betigi olusturulamaz: {p}", file=sys.stderr)
        return 2
    if SECRET.search(p) and (Path(__file__).parent / ".plan_approved").exists() is False:
        print(f"[preflight] .env duzenlemesi icin .agents/.plan_approved gerekir: {p}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
