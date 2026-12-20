#!/usr/bin/env python3
"""CI: pytest -rA çıktısından 1 sayfalık Türkçe CEO Sağlık Özeti (Markdown) üretir."""
import re
import sys
from pathlib import Path

NAMES = {"01": "Ardışık 2 tur + 30 sn+ SSE", "02": "Grafik bütünlüğü + lightbox", "03": "PDF %PDF- + indirme",
         "04": "Atomik TTS iptali", "05": "Kesin mod izolasyonu + dürüst rozet", "06": "0 console.error/pageerror/CDN"}
raw = Path(sys.argv[1]).read_text(errors="ignore") if len(sys.argv) > 1 else ""
res = {m.group(1): m.group(2) for m in re.finditer(r"test_e2e_(\d\d)_\w+ (PASSED|FAILED|ERROR)", raw)}
ok = [k for k, v in res.items() if v == "PASSED"]
bad = [k for k in NAMES if res.get(k, "YOK") != "PASSED"]
prev = Path(sys.argv[2]).read_text().split() if len(sys.argv) > 2 and Path(sys.argv[2]).exists() else None
print("# GÖKBÖRÜ — CEO Sağlık Özeti\n")
print("## Ne Çalışıyor\n" + ("\n".join(f"- ✅ E2E-{k}: {NAMES[k]}" for k in sorted(ok)) or "- (hiçbiri)"))
print("\n## Ne Kırıldı\n" + ("\n".join(f"- ❌ E2E-{k}: {NAMES[k]} ({res.get(k, 'ÇALIŞMADI')})" for k in bad) or "- Kırık yok"))
print("\n## Regresyon Farkı")
if prev is None:
    print("- Önceki koşu kaydı yok; bu koşu referans alındı.")
else:
    newly = [k for k in bad if k not in prev]
    fixed = [k for k in prev if k not in bad]
    print(f"- Yeni kırılan: {', '.join('E2E-' + k for k in newly) or 'yok'}\n- Düzelen: {', '.join('E2E-' + k for k in fixed) or 'yok'}")
Path("e2e_failed.txt").write_text(" ".join(bad))
