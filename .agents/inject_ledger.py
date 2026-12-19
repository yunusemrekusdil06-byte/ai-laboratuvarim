#!/usr/bin/env python3
"""Oturum başında son dersleri ajanın bağlamına enjekte eder.

Tek kaynak: gokboru/engineering_ledger/events.jsonl (ikinci defter açılmaz).
Çıktı stdout'a yazılır (hook bağlamı olarak okunur).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

LEDGER = Path(__file__).resolve().parent.parent / "gokboru" / "engineering_ledger" / "events.jsonl"


def main(limit: int = 6) -> int:
    if not LEDGER.is_file():
        print("[ledger] events.jsonl bulunamadi")
        return 0
    events = []
    for line in LEDGER.read_text(encoding="utf-8").splitlines():
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and obj.get("permanent_rule"):
            events.append(obj)
    print("[ledger] Son kalici dersler (events.jsonl):")
    for ev in events[-limit:]:
        print(f"- {ev.get('event_id', '?')}: {str(ev['permanent_rule'])[:300]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
