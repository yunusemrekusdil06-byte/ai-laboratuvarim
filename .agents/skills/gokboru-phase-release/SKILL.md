---
name: gokboru-phase-release
description: "End-to-end Gökbörü engineering phase execution, Blue Team verification, engineering ledger update, and live Render deployment on deploy/render-live."
---
# Gökbörü Phase Release Workflow

Follow this exact sequence whenever executing an engineering phase or feature upgrade in Gökbörü AI:

1. **Sync & Inspect:**
   - Confirm active branch is `deploy/render-live` (or fast-forward merge into `deploy/render-live`) and run `git status -sb`.
   - Read the last 3 entries of `gokboru/engineering_ledger/events.jsonl` to avoid repeating past regressions.
2. **Implement Cleanly:**
   - Map all dependent files before editing.
   - Keep changes modular and permanent (no band-aid hacks, no uncompiled Tailwind classes).
   - Bump `?v=` query parameters in `gokboru/static/index.html` if any CSS or JS file was modified.
3. **Write Contract Tests:**
   - Add or update tests under `tests/contracts/` exercising real code paths (real Matplotlib renders, FastAPI `TestClient`, real SQLite/DB operations).
4. **Run Mandatory Mechanical Gates:**
   ```bash
   python3 scripts/ast_guard.py
   for f in gokboru/static/*.js; do node --check "$f" || exit 1; done
   python3 -m pytest tests/contracts/ -q --tb=short
   ```
   - All gates must pass with `0 failed, 0 skipped`.
5. **Update Ledger, Commit & Auto-Deploy to Render:**
   - Remove any temporary test plots (`rm -f gokboru/static/generated_plots/agent_*.png`).
   - Append a new `HIST-XXX` JSONL record to `gokboru/engineering_ledger/events.jsonl`.
   - Commit with a clear conventional message (`feat(fazXX): ...` or `fix(...): ...`) and run `git push origin deploy/render-live`.
   - Report the concise Turkish `[BLUE TEAM DENETİM RAPORU]`, 3-row impact table, and `[CEO ÖZETİ]`.
