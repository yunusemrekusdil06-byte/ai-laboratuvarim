# GÖKBÖRÜ AI — Son Oturum Devir-Teslim Özeti (Handoff)

**Tarih:** 2026-12-18
**Depo:** `/workspaces/ai-laboratuvarim` (`gokboru/` projesi)
**Durum:** Faz 2, Faz 3, Faz 4 ve Faz 5 (Katman 1 `econ_templates.py` + SymPy & PDF Temizliği) tamamlandı; canlı 8001 E2E testleri ve `blue_team_audit.py` **12/12** geçti. Sunucu 8001 portunda güncel kodla ayakta bırakıldı.

---

## 1. Tamamlanan Çalışmalar

### Faz 2 — STT v2, Koruyucu Fonetik Onarım ve Beyaz 8 Kareli Tek-Satır Akış
- `voice_stt.py`, `stt_terms.py`, `stt_repair.py`, `stt_elevenlabs.py` ve `voice_wave.js` bağlantıları doğrulandı, tamamlanmış kod yeniden yazılmadı.
- `gokboru/static/index.html` içinde canlı işlem akışı `<details>` kutusunun Kün katmanında otomatik çok-satırlı açılmasını tetikleyen `open` özniteliği kaldırılıp beyaz 8 kareli (`.gb-sq8`) **tek-satır akış** varsayılan hale getirildi (tıklanınca açılır).
- Canlı 8001 testi: `"Philips ayırsı / Eçvört"` -> `"Phillips eğrisi / Edgeworth kutusu"` (`439 ms`), normal cümlede sıfır bozulma; 22.5 sn Türkçe ses `/api/voice/transcribe` üzerinde `groq/whisper-large-v3` ile **814 ms** içinde eksiksiz çözüldü.

### Faz 3 — Doğal Türkçe Seslendirme (`voice_tts.py` — Almilla & Bora)
- Kök neden: `providers.py` içinde İngilizce `en-US-EmmaMultilingualNeural` ve `en-US-BrianMultilingualNeural` seslerinin `+16%` hızla kullanılması yabancı/Rusça aksan hissiyatı yaratıyor, `voice_tts.py` temizleyicisi akışta hiç çağrılmıyordu.
- `gokboru/app/voice_tts.py` doğal Türkçe `tr-TR-EmelNeural` (**Almilla**) ve `tr-TR-AhmetNeural` (**Bora**) sinirsel seslerine, cümle bazlı ardışık ön-üretim (`split_tts_stream_chunks` + arka plan paralel prefetch -> konuşma başı hızlı başlangıç, paragraf arası 0 sn bekleme) mimarisine ve opsiyonel `ELEVENLABS_API_KEY` (Flash v2.5 TR) / `FREYA_TTS_API_URL` kancalarına yükseltildi.
- `providers.py` ve `voice_tts_ui.js?v=7` doğrudan `voice_tts.py` motoruna bağlandı; `[[GRAFIK_1]]`, `%` ve LaTeX ifadelerinin okunabilir Türkçeye çevrimi canlı `/api/voice/stream` ile doğrulandı (`Almilla TTFA=1086 ms`, `Bora TTFA=1278 ms`).

### Faz 4 — Türkçe Yanıt Kalitesi ve BİLGE AI Entegrasyonu
- `gokboru/app/turkish_quality.py` oluşturuldu: `build_system_prompt` içine 5. Anayasa ilkesi (İngilizce kalıp çevirisi yasağı, etken Türkçe sözdizimi, yerleşik Türkçe iktisat terimleri: *ödünleşim*, *dışlama etkisi*, *kararlı durum*, *farksızlık eğrisi*) eklendi; kod/LaTeX/URL/`[[GRAFIK_N]]` bloklarına dokunmayan CJK ve kalıp arındırıcısı devreye alındı.
- TÜBİTAK BİLGEM açık ağırlıklı BİLGE ailesi (`bilge-gemma3-27b-it`, `bilge-gemma3-9b-it`, `bilge-gemma3-27b-translate`) `config/models.json`, `providers.py` (`model_override` düzeltmesi + `BILGE_PRIMARY` + `BILGE_TRANSLATE_REWRITE`), `manifest_builder.py` ve `/api/health` akışına bağlandı. Self-hosted vLLM mock akışı ve canlı 8001 Türkçe sohbet testi geçti.

### Faz 5 — Katman 1 Deterministik İktisat Şablonları (`econ_templates.py` + SymPy) ve PDF Temizliği
- `gokboru/app/econ_templates.py` kuruldu ve `chart_studio.py` Katman 1 hattına bağlandı: **Phillips, IS-LM, AD-AS, Solow, Edgeworth** şablonları çizim öncesi **SymPy** ile cebirsel eğim/dışbükeylik/denge doğrulamasından (`dπ/du < 0`, `d²π/du² > 0` vb.) ve Matplotlib BBox geometri denetiminden (`0` çakışma, ~1.3–1.6 sn) geçirildi.
- `chart_studio.py` Matplotlib metinlerinde `$...$` dışı ham `\%` kaçışlarını `%` olarak temizleyen koruma eklendi.
- `pdf_engine.py`, `pdf_visuals.py` ve `pdf_studio.js?v=11` içinde:
  1. `[[GRAFIK_1]]` yer tutucuları ilgili grafiği tam paragraf arasına **satır içi** gömecek (ve eşleşmeyen yer tutucuları sızdırmayacak) biçimde çözüldü.
  2. Dahili dosya adı sızıntısı (`Şekil 1: agent_...`) temiz akademik şekil başlığına dönüştürüldü.
  3. Düz metin, tablo, başlık ve LaTeX içindeki ham `(\%)` / `\%` sızıntıları giderildi.
  4. Canlı 8001 üzerinde Phillips eğrisi sohbeti + `/api/reports/pdf` üretimi çalıştırılıp oluşan PDF hem metin hem 150 DPI sayfa görüntüsüyle gözle doğrulandı.

---

## 2. Doğrulama ve Kalan Riskler / Adımlar

- `gokboru/blue_team_audit.py`: **12 Geçti | 0 Uyarı | 0 Kritik Hata** (25 `app/*.py` modülü).
- `gokboru/engineering_ledger/events.jsonl`: `HIST-012` .. `HIST-015` eklendi (`LESSONS_SUMMARY.md` 15 kayıtla güncel).
- **Kalan / Sonraki Adımlar:**
  1. Kullanıcının tarayıcıda (`Ctrl+Shift+R`) mikrofon, Almilla/Bora ses, beyaz 8 kareli tek-satır akış ve Phillips PDF indirme testi.
  2. Faz 5'in opsiyonel ileri alt katmanları (Katman 2 ECharts/Plotly etkileşimli veri grafikleri, Katman 4 JSXGraph kaydırıcılı laboratuvar, Typst değerlendirmesi) ve Faz 6 (`artifact_studio.js` Canvas/Split-Screen) kullanıcı onayından sonra ele alınacaktır.
