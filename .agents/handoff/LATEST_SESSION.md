# GÖKBÖRÜ AI — Son Oturum Devir-Teslim (2026-12-19, Faz A + Faz B)

**Dal:** `codespace-ominous-tribble-775w459x7r7ghpq76`

## Yapılanlar
- Faz A: `AGENTS.md` (2.5 KB), `.agents/rules/ceo_constitution.md`, `.agents/hooks.json`, `.agents/preflight_gate.py`, `.agents/inject_ledger.py` (events.jsonl okur), `scripts/holding_team.py` (Groq/Gemini/OpenRouter işçileri; Groq 5.500 TPM koruması; Gemini yalnız `x-goog-api-key`; GitHub Models/Mistral yok). Canlı `scanner` testi (Groq gpt-oss-120b) başarılı.
- Faz B: CDN bağımlılığı sıfırlandı (`static/vendor_tailwind.css`, `static/vendor/*`); SVG width/height; `gb_utils.js` ile `esc()` tekilleşti; `gbCancelAllVoiceTasks` tek kaynak `voice_wave.js`; GitHub Models + Mistral `providers.py`/`manifest_builder.py`/`main.py`/`turkish_quality.py`'dan çıkarıldı; `blue_team_audit.py` Kontrol 13 + `--strict`.
- `gokboru/patch_ui.py` zaten yoktu (silinecek dosya bulunamadı).
- Faz 1 devamı: `gokboru/app/media_pipeline.py` içindeki tüm Gemini API çağrılarından `?key=` query parametresi kaldırıldı; anahtar artık yalnızca `x-goog-api-key` HTTP başlığında gider (4 çağrı: generateContent, Files upload başlatma, dosya durum sorgusu, DELETE temizliği). `providers.py:561` zaten uygun; `voice_tts_ui.js` ve `index.html ?v=12` dokunulmadı.

## Doğrulama
`blue_team_audit.py --strict`: 15 Geçti | 0 Uyarı | 0 Hata. Tüm statik dosyalar 200 + doğru Content-Type.
`gokboru/app/media_pipeline.py`: `python3 -m py_compile` OK, kendi mock testi 5/5 geçti.
`GOKBORU_MOCK_EXTERNAL_AI=1 pytest tests/e2e/test_gokboru_e2e.py -v`: 6/6 PASS (99.5 sn).

## Açık riskler
- `GOOGLE_CLOUD_API_KEY` `7i8006` düzeltmesinden sonra da Google "API key not valid" (400) döndürüyor; anahtarda başka karakter hatası olabilir veya iptal edilmiş. Console'dan yeniden kopyalanmalı.
- Side Panel'de görsel doğrulama kullanıcı tarafından yapılmalı (Ctrl+Shift+R).
- Tailwind derlemesi sabit: yeni yardımcı sınıf eklenirse CSS yeniden derlenmeli (tailwindcss 3.4 CLI, içerik: index.html, static/*.js, app/*.py).
- NVIDIA chat 403, ElevenLabs 400 hâlâ anahtar/hesap kaynaklı.

## Faz 2 & Faz 3 Kapanışı (2026-12-21)
- **Dal:** `auto/gun-03-faz3-rag-kun`
- **Faz 2 (`3fe5c8c`):** Kalan Gemini `?key=` -> `x-goog-api-key`, `Kün` mod kilidi, SQLite WAL+busy_timeout, genel grafik PNG doğrulama, PDF sızıntı kalkanı, STT track/400 koruması, `pdf_studio.js?v=15` ve `voice_wave.js?v=45` (`index.html`).
- **Faz 3:** `gokboru/app/pdf_rag.py` (`tr_fold`, SQLite FTS5 BM25+LIKE, `validate_page_citations`), `db.py` FTS5 şema/trigger, `main.py` PDF upload kancası, `agent_core.py` RAG enjeksiyonu + `[s. X]` sayfa kilidi + `plan_kun_v2_steps` (2/3 adım), `providers.py` `HybridQuotaGuard` (Groq TPM >5500 + 429/503/402 cooldown), `mock_external.py` `[s. X]` yankısı, `tests/unit/test_faz3_rag_kun.py` (5/5) ve `E2E-07`.
- **Doğrulama:** `test_faz2_stability.py` + `test_faz3_rag_kun.py` + `test_gokboru_e2e.py` (7/7) + `blue_team_audit.py --strict` (15/0/0) çalıştırılıyor.
