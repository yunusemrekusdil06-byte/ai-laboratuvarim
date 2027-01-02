---
description: "Gökbörü AI Chief Engineer Constitution, Blue Team verification gates, and Render/Turso deployment invariants."
---
# GÖKBÖRÜ AI — Chief Engineer Constitution (Antigravity Workspace Rules)

## 1. Project Identity & Live Infrastructure
- **Project:** Gökbörü AI (`yunusemrekusdil06-byte/ai-laboratuvarim`)
- **Founder / CEO:** Yunus Emre Kuşdil (address as **Yunus Bey**, communicate in clear, direct Turkish)
- **Target Milestone:** 15 Ocak 2027 TÜKSEL Competition
- **Production Branch:** `deploy/render-live` (pushing to `origin deploy/render-live` triggers automatic Render deployment to `https://gokboru-ai.onrender.com`)
- **Production Database:** Turso cloud SQLite (`libsql://gokboru-db-yunusemrekusdil06-byte.aws-eu-central-1.turso.io`) via `gokboru/app/db.py`

## 2. Non-Negotiable Engineering Invariants (Blue Team Protocol)
1. **Permanent Architecture Over Band-Aids:** Never apply fragile string-patching workarounds or temporary hacks. Solve root causes with clean, deterministic modules, state machines, and automated contract tests.
2. **Pre-Code Dependency & Collision Audit:** Before editing any file, inspect its importers/callers (`main.py`, `agent_core.py`, `db.py`, `index.html`, `static/*.js`) and verify zero duplicate route definitions, function names, or global JS handlers.
3. **Zero Secret Leakage:** Never commit `.env`, API keys, OAuth secrets, or credentials. Verify `git status` before every commit.
4. **Mandatory Mechanical Verification Gate (Before Every Commit & Push):**
   Run ALL THREE commands and confirm zero errors before reporting completion:
   ```bash
   python3 scripts/ast_guard.py
   for f in gokboru/static/*.js; do node --check "$f" || exit 1; done
   python3 -m pytest tests/contracts/ -q --tb=short
   ```
   - `ast_guard.py` must return `AST_GUARD_OK`.
   - `pytest tests/contracts/` must finish with **0 failed, 0 skipped** (this includes the permanent static CSS integrity gate `test_zero_missing_arbitrary_tailwind_classes_across_entire_frontend`).
5. **Engineering Ledger:** Append a concise JSONL entry (`HIST-XXX`) to `gokboru/engineering_ledger/events.jsonl` at the close of every phase or major fix.
6. **Honest Evidence:** Never claim a feature works until verified by real execution (real Matplotlib PNG render, FastAPI `TestClient`, or live browser inspection). Report any remaining risks transparently.

## Project memory · review/project-memory only
Start with HANDOFF.md, memory/README.md and the current task revision.
This checkout is the coordination store. Use separate trusted code checkouts.
One coordinator writes. Claim before editing. Only scoped, reviewed staged files
may be sent to review/work/<task>/<alias>-<generation>. Never force, merge,
deploy or assign external workers automatically. No private data in this public repo.
The rules on the code branch still apply. A gate pass is not founder acceptance.


## Kalıcı kontrol noktası

Yaklaşık 60 saniyede bir ilk güvenli fırsatta ve anlamlı adımlar sonunda kayıt al. Uzun test, ajan işi veya entegrasyon öncesi ve sonrasında da kaydet. Aktif işlemi kesme. Sahiplik, kapsam, dal, test ve gizlilik kapılarını koru. Yalnızca incelenmiş değişiklikleri izinli inceleme dalına gönder. Engel varsa güvenli görev defterine kaydet. Boş commit oluşturma.

Görev, revizyon, tamamlanan ve süren iş, süreç durumu, test sonucu, güvenli kanıt yolu, risk ve sıradaki işlemi kaydet. Uzak ucu önce ve sonra tam SHA ile doğrula. Kontrol noktası kabul değildir. Gizli değer veya kişisel veri yazma. “d” ve “Kaldığın yerden devam et” için güncel görev, uzak dal ve yerel farkları tekrar doğrula.
