# GÖKBÖRÜ AI — 7 Fazlı Güncelleme ve Geliştirme Yol Haritası

**Proje:** GÖKBÖRÜ AI (`/workspaces/ai-laboratuvarim/gokboru/`)
**Faz Geçiş Kuralı:** Bir faz tamamen bitip doğrulama (`blue_team_audit.py` + kullanıcının canlı web arayüzü onayı) geçmeden ve kullanıcı açıkça **"onaylıyorum, sonraki faza geç"** demeden sonraki faza geçilmez.

---

> **Faz A+B (19 Aralık 2026):** Yönetişim dosyaları + holding_team + CDN yerelleştirme + audit Kontrol 13 TAMAMLANDI (15/15 strict PASS); kullanıcı tarayıcı onayı bekliyor.

## Faz 1 — Çift Mesaj, Grafik v8.0 ve Denetim Kapanışı (`TAMAMLANDI — 12/12 Blue Team`)

- `test_chart_models.py`, `faz1_temizlik_ve_dogrulama.py` gibi geçici test dosyalarının temizlenmesi.
- Çift mesaj (duplicate message) hatasının kökünden çözülmesi.
- Grafik motorunun v8.0'a çıkarılması: hız limiti takılan ücretsiz Gemini bağımlılığının kaldırılıp canlı çalışan modellere bağlanması, 60/100 kalite kapısı, veri/açık fonksiyonlarda Matplotlib ve kavramsal iktisat diyagramlarında (Edgeworth kutusu, dalgalı farksızlık eğrileri vb.) vektör SVG (`chart_svg.py`) üretimi.
- `_tmp/` geçici yükleme klasörü, `.gitignore` koruması, `.agents/handoff/LATEST_SESSION.md` devir kaydı, `/home/codespace/.opencode/bin/opencode` tam yolu ve `blue_team_audit.py` 12/12 + `events.jsonl` kaydı.
- *Açık doğrulama notu:* `pdf_engine.py` `.svg` gömme ve referans fotoğraflı canlı E2E testi Faz 5'e kadar ayrıca takip edilir.

---

## Faz 2 — Ses Algılama ve Metne Dönüştürme (`voice_stt.py`) [`SUNUCU & CANLI E2E TAMAMLANDI — 12/12 Blue Team | Tarayıcı Onayı Bekliyor`]

- ~~15 saniye üzeri konuşmaların düşmesi / yazıya dökülmemesi sorununun giderilmesi.~~ *(Uygulandı: 1 sn chunked MediaRecorder + 32 kbps Opus + MIME/uzantı uyumu + 45 sn uyarlı timeout; ~29.5 sn canlı ses 0.27 sn'de, 22.5 sn Türkçe iktisat kaydı 0.81 sn'de eksiksiz çözüldü.)*
- ~~4 saniyelik sesin ~40 saniyede yazıya dökülmesi gibi ağır gecikmelerin ortadan kaldırılıp sürenin ciddi oranda kısaltılması.~~ *(Uygulandı: `voice_stt.py` + `stt_terms.py` + `stt_repair.py` koruyucu fonetik onarım + opsiyonel `stt_elevenlabs.py`; `Philips ayırsı / Eçvört` 439 ms içinde doğru terime onarıldı.)*
- ~~Yazıya dökme ve canlı işlem akışı sırasında net geri bildirim.~~ *(Uygulandı: `voice_wave.js?v=43` `#gbSttStatusRow` canlı durum bandı + `index.html` beyaz 8 kareli `.gb-sq8` tek-satır canlı işlem akışı.)*

---

## Faz 3 — Seslendirme (`voice_tts.py` — Bora ve Almilla) [`CARTESIA SONIC 3.6 BİRİNCİL + CANLI 8001 TAMAMLANDI — 12/12 Blue Team`]

- ~~Konuşma başında geç başlama ve yeni paragrafa geçerken oluşan duraksamaların azaltılması.~~ *(Uygulandı: `voice_tts.py` Cartesia Sonic 3.6 birincil + ElevenLabs Flash v2.5 ikincil + Edge-TTS son acil yedek zinciri; ilk cümle <=138 krk akış + 2 paralel arka plan prefetch; Almilla TTFB=232 ms, Bora TTFB=136 ms, paragraf arası bekleme 0 sn.)*
- ~~"Rusça/yabancı aksan gibi konuşma" hissiyatının giderilip doğal, akıcı Türkçe tonlama ve okuma sağlanması.~~ *(Uygulandı: Cartesia Sonic 3.6 doğal Türkçe Leyla [Almilla] ve Kerem [Bora] sesleri birincil yapıldı; `[[GRAFIK_N]]`, `%` ve kısa satır içi LaTeX ifadeleri okunabilir Türkçeye çevrildi; `main.py` GET/POST `/api/voice/stream` + `/api/voice/speak` ve `voice_tts_ui.js?v=9` entegrasyonu tamamlandı.)*
- ~~2026 doğal Türkçe TTS motor kancaları.~~ *(Uygulandı: `CARTESIA_API_KEY` [`sonic-3.6` -> `sonic-3`], `ELEVENLABS_API_KEY` [`eleven_flash_v2_5`] ve HTTP 400/401/402/403 otomatik cooldown devre kesicisi aktif.)*

---

## Faz 4 — Türkçe Yanıt Kalitesi ve Bilge Entegrasyonu [`TAMAMLANDI — 12/12 Blue Team`]

- ~~Türkçe yanıtların yapay/çeviri kokan kalitesinin düzeltilip net ve tutarlı Türkçeye kavuşturulması.~~ *(Uygulandı: `turkish_quality.py` + `agent_core.py` 5. Anayasa ilkesi ile çeviri kalıpları yasaklandı, Türkçe iktisat terim disiplini [ödünleşim, dışlama etkisi, kararlı durum] ve kod/LaTeX-korumalı CJK/kalıp arındırıcısı devreye alındı.)*
- ~~Bilge'nin mevcut mimariye ve ajan akışına net biçimde bağlanması.~~ *(Uygulandı: TÜBİTAK BİLGEM açık ağırlıklı `bilge-gemma3-27b-it`, `bilge-gemma3-9b-it` ve `bilge-gemma3-27b-translate` modelleri `models.json`, `providers.py` (`model_override` + `BILGE_PRIMARY` + `BILGE_TRANSLATE_REWRITE`), `manifest_builder.py` ve `/api/health` akışına bağlandı.)*

---

## Faz 5 — Grafik, Görsel ve PDF Üretim Hattının Genişletilmesi [`KATMAN 1 (6 MODEL + MONOPOL) & PDF SIFIR-SIZINTI TAMAMLANDI — 12/12 Blue Team`]

- `chart_studio.py`, `chart_svg.py`, `pdf_visuals.py` ve `pdf_engine.py` hata payının düşürülmesi; `.svg` gömme doğruluğu, eksen/etiket/ölçek bozukluğu olmayan iktisadi analiz ve sunum standartlarına uygun çıktılar.
- Büyük belgelerde/PDF'lerde performans ve güvenilirliğin artırılması.
- **4 Katmanlı Sıfır-Hata Grafik Mimarisi:**
  - ~~**Katman 1 — Deterministik Parametrik İktisat Şablon Motoru (`econ_templates.py` + SymPy):**~~ *(6 temel model [Phillips, IS-LM, AD-AS, Solow, Edgeworth, Tekel / Monopol & Monopolcü Rekabet Kısa/Uzun Dönem] + SymPy cebirsel türev/dışbükeylik/rant dikdörtgeni/teğet denge doğrulaması + dinamik eksen ölçekleme + 0 BBox çakışma [96/100] uygulandı ve `chart_studio.py` Katman 1'e bağlandı.)*
  - **Katman 2 — Etkileşimli Veri Grafikleri:** TCMB, FRED, World Bank, DBnomics serileri ve bar/çizgi/pasta/ısı haritaları için Apache ECharts / Plotly.js (veya AntV GPT-Vis) ile JSON şema tabanlı, hover'lı ve yakınlaştırılabilir canlı grafikler.
  - **Katman 3 — Vektörel Özel Diyagramlar & PaperBanana Doğrulaması:** Şablon dışı özel teorik diyagramlarda vektörel SVG (`chart_svg.py`) + PaperBanana mimarisi (Planlayıcı -> Çizici -> VLM Görsel Eleştirmen) + SymPy matematik tutarlılık denetimi.
  - **Katman 4 — Etkileşimli İktisat Laboratuvarı (JSXGraph):** Tarayıcıda parametre kaydırıcıları (slider) ve sürüklenebilir noktalarla eğrileri canlı oynatma (ör. `u_n` veya `\pi^e` değişince Phillips eğrisinin anlık kayması).
- ~~**PDF Üretim Hattı Temizliği:** PDF içindeki `[[GRAFIK_1]]` yer tutucu kaçaklarının, dahili dosya adı (`Şekil 1: agent_...`) sızıntılarının, ham LaTeX (`(\%)` / `\%`) kalıntılarının (rapor başlığı, altbaşlık ve şekil başlığı dahil) kökünden temizlenmesi~~ *(Uygulandı; Monopol grafiği + PyMuPDF metin/görsel denetimi ve canlı 8001 `/api/reports/pdf` testiyle sıfır sızıntı doğrulandı)*.

---

## Faz 6 — Uzun Kod Stüdyosu (`[Aç] [Kopyala] [İndir]`) ve Sohbet Akışı

- Uzun kod bloklarının sohbeti boğmadan ayrıştırılması ve ayrı/düzenli bir panelden (`artifact_studio.js`) açılıp kopyalanabilmesi veya indirilebilmesi (Google Docs / Gmail / PDF aktarımlı).
- Sohbet arayüzünün akıcılığının ve hata yönetiminin sağlamlaştırılması.
- **Gemini Canvas Benzeri Evrensel Çalışma Alanı (`artifact_studio.js`):** Yalnızca uzun kod blokları değil; detaylı analiz raporları, iktisat makaleleri, çalışma notları, tablolar ve interaktif grafikler de sohbeti aşağıya doğru şişirmeden sohbet içinde kompakt bir Canvas Kartı (tür ikonu + başlık + tür etiketi + [Aç] butonu) olarak sunulur.
- **[Aç] Bölünmüş Ekran (Split-Screen):** Karttaki [Aç] butonuna basınca sağ tarafta çalışma paneli açılır; canlı önizleme, doğrudan düzenleme ve tek tıkla [Kopyala], [İndir], [PDF'ye Dönüştür] ile [Google Docs / Gmail] aktarımı sağlanır.
- **Composer İçi Akıllı Ek Kartları (`composer_attachments.js`):**
  - Uzun yapıştırılan metinler (400+ karakter veya 10+ satır) yazma kutusunu boğmadan doğrudan "Gökbörü'ye sor" alanı içinde profesyonel bir `.txt` ek kartına (Yapıştırılan Metin • X satır • .txt) dönüşür.
  - Yüklenen PDF ve görseller de ekranın tepesinde değil aynı yazma kutusu içi ek şeridinde yer alır; görseller gerçek küçük önizleme (thumbnail) olarak görünür.
  - Tüm eklerin (.txt, PDF, görsel) üstünde/yanında [Kalem / Düzenle] ve [× / Kaldır] butonları bulunur.
  - **.txt Kod/Metin Düzenleyici Modalı:** .txt kartındaki kalem butonu temiz bir kod/metin okuma ve düzenleme penceresi açar; değişiklik kaydedilebilir.
- **HTML5 Canvas Görsel Düzenleyici (`image_editor.js`):** Görsel kartındaki kalem butonu hafif, bağımsız HTML5 Canvas düzenleyici açar — fotoğrafı kırpma (crop), serbest kalemle işaretleme (draw), metin yazma (text), geri al (undo) ve kaydet/iptal işlevleri.
- **Gönderim Sonrası Mesaj Üstü Ek Yerleşimi:** Gönderilen görsel (küçük önizleme olarak), PDF ve .txt kartları ekranın en üstündeki sabit çubukta değil, doğrudan gönderilen ilgili kullanıcı mesaj balonunun hemen üstünde görünür.
- **Mimari Kural:** `index.html` şişirilmeyecek; tüm bu katmanlar modüler JS dosyaları (`artifact_studio.js`, `composer_attachments.js`, `image_editor.js`) olarak geliştirilecek.

---

## Faz 7 — RAG İzolasyonu, Hafıza, Canlı İktisat Verileri ve 3 Ana Eksende Derinleşme

- Belgelerin birbirine karışmasının önlenmesi ve anlamsal arama/bağlam kalitesinin yükseltilmesi.
- Kalıcı hafıza ile bağlam yönetiminin gereksiz şişme olmadan tutarlı çalışması.
- TCMB EVDS (`EVDS_API_KEY` canlı HTTP 200), FRED (`FRED_API_KEY` canlı HTTP 200), DBnomics (IMF, OECD, Eurostat, ECB, BIS), World Bank ve akademik/iktisat API'lerinden (OpenAlex, Semantic Scholar, arXiv vb.) canlı veri çekip analiz ve grafiklere entegre etme (`econ_data.py`).
- Codespaces açık olmadan telefon veya tabletten 7/24 erişilebilir kalıcı çalışma/yayın kurgusunun (ör. Firebase Spark / Google Cloud Run / Hugging Face Spaces + SQLite/Firestore senkronizasyonu) oluşturulması.
- **Standart MCP (Model Context Protocol) araç katmanı:** Yeni veri ve grafik araçlarının `agent_core.py` içine spagetti kodla değil, standart MCP araç katmanı olarak bağlanması.
- **Kişisel Hafıza <-> STT Dinamik Terim Köprüsü:** Kullanıcının sık kullandığı özel terimlerin ve ses düzeltmelerinin küçük bir JSON sözlükte birikerek her STT çağrısında otomatik olarak prompt içine beslenmesi.
- GÖKBÖRÜ'yü şu 3 temel konuda aşırı derinleştirmek için internetten detaylı araştırmaların yapılıp ekstra uygun API/araçların entegre edilmesi:
  1. Ekonomi / İktisat,
  2. Kodlama yapmak ve uygulama geliştirmek,
  3. Aşırı analiz yeteneği — kullanıcıyı çok iyi analiz etme, sürekli öğrenme ve isteklerini/beklentilerini çok iyi anlama.

---

## Bonus Paket 7 — Google Cloud Akademik & Güvenlik Araçları (`gokboru/app/google_tools.py`) [`TAMAMLANDI — ANAHTAR BAZLI, OAUTH'SUZ`]

- `search_knowledge_graph(query)` — Google Knowledge Graph Search API (+ Wikidata açık varlık yedeği, `<= 8 sn` timeout).
- `search_google_books(query)` — Google Books API v1 akademik kitap, yazar, ISBN kaynakçası (+ OpenLibrary açık yedeği, `<= 8 sn` timeout).
- `check_fact_claims(query)` — Google Fact Check Tools API v1alpha1 iddia/haber doğrulama (+ güvenilir doğrulama alan adları yedeği, `<= 8 sn` timeout).
- `check_url_safety(url)` — Google Safe Browsing API v4 + yerel oltalama/homograf/IPv4 denetimi (`tools_sandbox.read_webpage_jina` önünde aktif kalkan).
- `search_youtube_videos(query)` — YouTube Data API v3 ders/analiz videosu arama (+ `web_search.search_youtube_live` / Tavily YouTube yedeği).
- *Not:* Mevcut `GOOGLE_CLOUD_API_KEY` Google tarafında `HTTP 400 (API key not valid)` döndüğü için tüm fonksiyonlar anahtarı birincil dener ve açık akademik/güvenlik yedekleriyle sıfır kesintiyle çalışır; GCP konsolundan geçerli anahtar girildiğinde kod değişikliği gerekmeden doğrudan `google_cloud` birincil yanıtına geçer.

---

## Hazır `.env` Envanteri (Sonraki Fazlar İçin Bekleyen — Henüz Kod Yazılmayacak Kaynaklar)

- **Google Workspace OAuth 2.0 (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`):** Yerel `.env` (git-ignored) içinde hazır bekliyor; Faz 6+ kullanıcı onayından sonra Google Drive, Google Docs aktarım, Gmail ve Calendar OAuth giriş akışında devreye alınacak.
- **Firebase Spark (Ücretsiz Katman):** Kalıcı kimlik doğrulama, çapraz cihaz oturum/hafıza senkronizasyonu ve 7/24 bulut erişimi fazında değerlendirilmek üzere yol haritası envanterine kaydedildi.
- **Stüdyo & Görsel/Video Üretim Anahtarları (`PIXABAY_API_KEY`, `COVERR_API_KEY`, `UNSPLASH_ACCESS_KEY`, `CLOUDFLARE_API_TOKEN` / `CF_AI_TOKEN` + `CLOUDFLARE_ACCOUNT_ID` / `CF_ACCOUNT_ID` — Cloudflare Workers AI FLUX):** Yerel `.env` içinde hazır bekliyor; Faz 6+ Medya/Sunum Stüdyosu onaylandığında aktif kodlaması yapılacak.

