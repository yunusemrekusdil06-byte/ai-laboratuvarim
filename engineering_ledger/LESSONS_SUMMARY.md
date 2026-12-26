# Gökbörü AI — Mühendislik Dersleri ve Aktif Önleyici Kurallar

Bu tek sayfalık yaşayan özet, `engineering_ledger/events.jsonl` kayıtlarından süzülen yüksek etkili aktif mühendislik kurallarını toplar.

1. **Asenkron Ağ ve Akış Bütünlüğü (Blok I, Faz 46–50):** Üretimde tekil havuzlu `httpx` istemcisi kullanılır; eski testlerin `urllib.request.urlopen` monkeypatch'leri `_is_urlopen_monkeypatched()` ile korunur. Her SSE yanıtı `Cache-Control: no-cache, no-transform` ve `X-Accel-Buffering: no` taşır; kopan akışlar `finally` içinde `interrupted` olarak kaydedilir.
2. **Sabit Model Kimliği, Kota ve Dürüst Katman Şeffaflığı (Blok I, Faz 51–53):** Rastgele `openrouter/free` ve 2× kota yakan paralel hedging yasaktır. Tüm yönlendirme `<1 ms` gölge-fiyatlı $U(m,k)$ + Circuit Breaker (`60s OPEN -> HALF_OPEN`) + dürüst `requested_tier`/`resolved_tier` rozetiyle yapılır.
3. **512 MB Sıfır-OOM İstemci Grafik & XSS PDF Köprüsü (Blok II, Faz 54–63):** Sunucu yalnızca `chart-spec-v2` JSON doğrulaması yapar; istemci JS motorlarında `eval`/`new Function`/`expr-eval` yasaktır. PDF köprüsüne giren her SVG `<script>`, `on*=`, `javascript:` ve `<foreignObject>` temizliğinden geçer.
4. **Sıfır-LLM Yönlendirme, ≤450 Token İstem ve Türkçe FTS5 Kalkanı (Blok III, Faz 64–69):** Ön-yönlendirme ve başlık üretiminde LLM çağrılmaz; sistem istemi ≤450 token tavanını aşmaz. Türkçe regex kurallarında çekim ekleri (`grafi[kğ]\w*`) ve `\(` sonrası `\b` tuzakları sözleşme testleriyle doğrulanır; bellek adayları `tr_fold()` ve `REJECT_POISON` kapısından geçer.
5. **Canvas CSP, Mekanik Blue Team Kapıları ve WCAG AA Mobil UX (Blok IV–V, Faz 74–94):** Etkileşimli Canvas çıktıları katı CSP + yalnızca `allow-scripts` sandbox kullanır. Yeni arayüz CSS/JS dosyaları `%100` yerel Vanilla, WCAG AA (`>= 4.5:1`), `100dvh`, `44px` dokunma hedefi ve `node --check` + Node çalışma zamanı testiyle doğrulanır.
6. **Canlı Kanarya ve 14 Ocak Vitrin İzolasyonu (Dalga 2, Faz 79–80):** Her sürüm öncesi `ast_guard.py`, `blue_team_gate_v2.py`, `canary_check.py` (512 MB RSS / TTFT bütçesi) ve `release_freeze.py` %100 yeşil olmadan teslim edilmez; kamuya açık vitrin belgeleri gizli verilerden ve diğer projelerden kesin biçimde izole tutulur.
7. **Hafif Telemetri, SHA-256 Kurtarma ve 100. Faz Sertifikasyonu (Blok VI, Faz 95–100):** Gözlemlenebilirlik sabit boyutlu halka tamponda (`maxlen=512`) tutulur; yedekler SHA-256 manifestosuyla doğrulanır ve her sürüm kapanışı `certify_faz100_master_plan()` ile mühürlenir.
- **Faz 101–110 Kurumsal OLED Kuralı:** Tüm arayüz saf OLED (`#000000/#0a0a0b/#161618/#1c1c1f`) ve `1.75px` monokrom SVG ikonlarda kalır; ham emoji, mavimsi zemin ve `allow-same-origin` + `allow-scripts` birleşimi yasaktır; her UI fazı gerçek Chromium ekran görüntüsüyle doğrulanmadan kapanmaz.
- **Faz 1–12 (Aralık 2026):** 15 sağlayıcılı rota + dinamik matematiksel kota (`dynamic_quota.py`), anonim `/api/self-code` 403 kilidi, 8 katmanlı gerçek piksel WebP açılış + kurt gözü kırpma ve gerçek Chromium (`1440×900` + `390×844`) görsel denetimi kalıcı standart oldu.

- **Part 3 + Part 4 (Faz 13–24)**: `resolve_verified_admin_profile` `PermissionError` fırlattığı için router katmanında HTTP 403'e çevrilir; `window.state = state` köprüsüyle V4 mesaj temizleyici ve Canvas kartları canlı akışa bağlanır; her görsel/PDF değişikliği gerçek Chromium + `pdftoppm` çıktısıyla gözle doğrulanır.

- **Part 5 (Faz 25–30)**: Yönetici e-postası (`yunusemrekusdil06@gmail.com`), GitHub repo yolu (`yunusemrekusdil06-byte/ai-laboratuvarim`) ve PWA manifest ikonları (`icon-192.png` / `icon-512.png`, sıfır `/icon.svg`) sözleşme testleriyle kilitlendi; 6 eşzamanlı kullanıcı izolasyon ve 4 görünüm Chromium duman testleri 0 hata ile doğrulandı.

## Dalga 1 (Çekirdek Motor, API Filosu, Web/EVDS 3, Kimlik ve Hata Hafızası)
- **Render Environment Group:** `render.yaml` içine `fromGroup: gokboru` eklendi; 13 pasif sağlayıcının canlı ortamda görünmesi için Render Dashboard grup bağlantısı doğrulama kapısına alındı.
- **Gemini `AQ.` Anahtarları:** `AQ.` önekli anahtarlar Vertex AI Express Mode (`aiplatform.googleapis.com/v1/publishers/google/models`) uç noktasına yönlendirildi; HTTP 401/403/404 yanıtları anında devre kesiciye bağlandı.
- **Tavily & EVDS 3:** `web_search.py` içinde Tavily anahtarı varsa birincil arama motoru yapıldı (`decision_gate.py` dinamik yıl aralığı). `tools_sandbox.py` yalnızca EVDS 3 (`evds3.tcmb.gov.tr/igmevdsms-dis`) + HTTP `key` header kullanacak şekilde güncellendi; `@tcmb` ve `@fred` eklentileri ayrıştırıldı.
- **Kimlik, Hata Hafızası ve Sakin UI:** Çok turlu Gökbörü kimlik kilidi eklendi, kesilen/hatalı turlar Turso `prev_msgs` kaydına yazıldı ve `index.html`'deki ham kırmızı geliştirici toast'ı kaldırıldı.

## Dalga 2 (PDF, Chart Studio Bellek Güvenliği, Canvas & Sohbet Akışı)
- **Türkçe PDF Algılama:** `wants_pdf` regex'i `pdfini`, `pdf'ini`, `pdf olarak`, `pdf yap/çıkar/dök` ve `@pdf` kalıplarını yakalayacak şekilde genişletildi; sistem istemine gerçek PDF motoru yetkinliği eklendi.
- **Chart Studio 512 MB RAM Güvenliği:** `chart_studio.py` içindeki ölü 404 ve yavaş zaman aşımı yapan modeller çıkarıldı; `plt.close('all')` sonrası alt süreç ve ana süreçte `gc.collect()` eklendi.
- **Canvas & Taslak İzolasyonu:** `canvas_cards_v4.js` içindeki sahte Drive/Docs toastları kaldırılıp gerçek İndir + Panoya Kopyala bırakıldı. `index.html` içinde `gb_drafts_by_chat` haritası ve kenar çubuğu `✎` taslak göstergesi eklendi; sohbet başlıkları 2–4 kelimeye sıkılaştırıldı.

## Dalga 3 (OAuth, Drive Picker, Fotoğraf/Kamera ve `+` Menüsü)
- **CASA Uyumlu Drive (`drive.file`):** `google_auth.py` içindeki geniş `drive.readonly` kapsamı kaldırılıp `drive.file` kapsamına geçildi; `/api/google/picker-config` ve `/api/google/drive/import` uç noktaları eklendi.
- **Ek Tepsisi, Fotoğraf & Gerçek Kamera:** Üst `#attachedDocsBar` şeridi kaldırılarak mesaj kutusu içine `#composerAttachmentTray` taşındı; `accept='image/*'` fotoğraf seçici ve gerçek `getUserMedia` yarım ekran kamera modalı eklendi.
- **Eklentiler Bloğu:** `+` menüsüne çerçeveli `@grafik`, `@tcmb`, `@fred`, `@web`, `@pdf` hızlı ekleme düğmeleri yerleştirildi.

## Dalga 4 (UI, Light Mode, Mobil/Tablet UX, Yedekleme ve PWA)
- **Yazım & Kota Temizliği:** Tüm `Yunus Emre Kuşdili` yazımları `Yunus Emre Kuşdil` olarak düzeltildi; `dynamic_quota.py` içindeki sabit `samet` varsayılanı kaldırıldı.
- **Light Mode & Mobil UX:** `glass_v4.css` içine Light Mode Markdown tablo/kod kontrast kuralları, `#messageInput` `overscroll-behavior: contain` scroll izolasyonu, nötr aktif sohbet vurgusu, tablet Ayarlar genişliği ve `390px` başlık sıkılaştırması eklendi. `index.html` içine Android `24px < startX < 80px` güvenli çekmece kaydırma ve okunmamış mavi nokta eklendi (`★`/`×` kalabalığı kaldırıldı).
- **Gerçek Backend Bağlantıları & PWA:** `Yedekle ve Aktar` gerçek JSON okuyup geri yükler hale getirildi; `Özelleştir` `/api/lessons`'a, Not Defterleri gerçek `/api/notebooks`'a bağlandı; `Genel` modu 'Genel sohbet, araştırma ve analiz' + monokrom pusula ikonu aldı; `icon-512.png` ve `icon-192.png` W3C %56.6 güvenli alanla yeniden üretildi.

## Faz 5 (`4.5.0-faz5`) — Geliştirme Modu & Yerel PBKDF2 Auth
- `/api/admin/code/*` uç noktalarında `resolve_effective_requester_profile` + `DEFAULT_PROFILE_ID` varsayılanı ciddi bir RBAC açığı oluşturuyordu; tümü `resolve_verified_admin_profile(..., 'guest')` ile kilitlendi.
- `local_auth_accounts` ve `google_oauth_accounts` yazımlarında Render geçici disk riskine karşı anında `turso_sync.schedule_push` tetiklendi; `/auth/login` ve `/auth/register` için kayan pencere hız sınırı (`HTTP 429`) ve `/auth/change-password` eklendi.
- `google_auth_ui.js` içindeki ölü misafir RBAC bloğu düzeltildi; `glass_ui_v4.js` ve `canvas_cards_v4.js` Geliştirme Paneli sekme çakışması giderilerek çoklu HTML/CSS/JS birleştiren katı `sandbox="allow-scripts"` önizleme ve yönetici kod köprüsü bağlandı.
