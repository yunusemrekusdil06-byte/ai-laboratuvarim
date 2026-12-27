# RC4-STUDIO Doğrulama Kanıtı

- **Dal:** `review/work/RC4-STUDIO/antigravity-2`
- **Taban Commit:** `efb36c0d940a87a3e3328c81d86b4a8fe1f1b85b` (`origin/review/work/RC4-PANEL/dexter-1`)
- **Tarih:** 2026-12-28

## Kapsam (Onaylı 9 Dosya)
1. `gokboru/static/studio.js` — ortak `escapeHtml`, `renderSafeMarkdownHtml` (fail-closed + `FORBID_TAGS`), `createRequestGuard` ve `canAccessAcademicTab` yardımcıları.
2. `gokboru/static/canvas_cards_v4.js` — `renderEditorialPreviewHtml` fail-open açığı kapatıldı; `GokboruStudio.renderSafeMarkdownHtml` ve fail-closed düz metin yedeğine bağlandı.
3. `gokboru/static/index.html` — `renderSafeMarkdownHtml` ortak yardımcıya delege edildi (satır içi fail-closed yedek korundu); `openWorkspace` ayrı `gbAcademicDialog` arayüzüne yönlendirildi; `notes` sekmesi açılışındaki otomatik `POST /api/notebooks` kaldırıldı (no-write); `workspaceRequestSeq` yarışı engellendi.
4. `gokboru/static/glass_ui_v4.js` — `state.devPanelOpen` ve `#workspaceDrawer` durumundan bağımsız `gbAcademicDialog` (`role="dialog"`, `aria-modal="true"`) eklendi; `requestSeq`, misafir RBAC ve no-write açılış uygulandı.
5. `gokboru/static/glass_v4.css` — `.gb-academic-overlay`, `.gb-academic-panel`, `.gb-academic-tabs`, `.gb-academic-tab` stilleri eklendi.
6. `gokboru/static/workspace_reports.js` — artan `reportsRequestSeq` ile eski `/api/reports/list` yanıtlarının aktif görünümü ezmesi engellendi; `switchWorkspaceTab` içinde misafir RBAC eklendi.
7. `tests/contracts/test_rc4_studio.py` — 4 mekanik sözleşme testi eklendi.
8. `gokboru/engineering_ledger/events.jsonl` — `HIST-046-RC4-STUDIO` kaydı eklendi.
9. `docs/rc4-studio-evidence.md` — bu kanıt belgesi.

## Kalan Riskler
- İki gerçek tarayıcı motorunda (Chromium + Qt WebEngine) canlı görsel / DOM kabul testi bu izole VM'de henüz koşulmadı.
- `review/project-memory` hub'ındaki `RC4-STUDIO` kaydı şu anda `owner: "dexter"` olarak `CLAIMED` durumundadır; `pause`/`claim` geçişi bağımsız sahip eşleşmesi gerektirdiğinden hub devri kurucu/dexter onayıyla tamamlanmalıdır.
