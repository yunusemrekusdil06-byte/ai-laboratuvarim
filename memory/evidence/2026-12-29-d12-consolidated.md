# D12 — birleşik V01–V05 kabul denetimi · 29 Aralık 2026

**Kapsam:** Kullanıcı tarafından verilen beş 1536×864 referans ile kesin tek kod ağacı `83f565d7b67336b1e9aa2bf03ce0efa06d94c2b8`; merkez başlangıcı `5b5d6dfc30bf37d6695d564542e70d582f4884c9`. GitHub ref, blob, tree ve commit kimlikleri ayrı yerel kopyaya alınarak birebir doğrulandı. Önceki yerel dizinler ve görev sahiplikleri korunmuştur. Her iki başlangıç commit'inin GitHub Actions sonucu success; V05 kayıtlı mekanik fişi 234/234, 37 JS, 0 fail/skip. Bu belge geliştirici denetimidir; bağımsız denetçi veya kurucu kabulü değildir. Üretim verisi ve canlı API kullanılmadı.

## Yeni birleşik gerçek Chromium kanıtı

- V01/V02: 1536×864, 768×1024, 390×844, 320×640 × açık/koyu = 8 bağlam; her bağlam iki durum (normal, menü açık). Dosya seçicinin çağrılması, menü beş seçenek, aktif/kapalı durum, klavye odağı, görünürlük/taşma, arama, sohbet açma, genel/geliştirici geçişi ve temiz açık tema. Misafir testinde Yalın görünür; referans Alaz seçimi zorlanmadı.
- V03/V04/V05: 1536×864 ve 390×844 × iki tema × 3 sayfa = 12 senaryo; mevcut gerçek FastAPI izole fixture ile seçim, kayıt, etiket, görev, kaynak, grafik zaman aralığı, aktarım ve eklenti filtre/tercih/test durumları. Sağlayıcı geçişleri simüle; gerçek dış bağlantı kanıtı değildir.
- Toplam 20 tarayıcı bağlam/senaryo başarılı, 10 masaüstü görseli (beş ekran iki tema) ayrı incelendi. Açık temanın düz yüzeyleri korunur. V04 gerçek tarayıcı yazdırma PDF'si A4, 1 sayfa, 36.089 bayt; pdftotext Türkçe ve örnek veri uyarısı görüldü. Firefox, fiziksel dokunmatik, gerçek kullanıcı ve canlı OAuth/sağlayıcılar bu koşuda yok. Referans sohbet görselleri, yaklaşık görsel karşılaştırma; otomatik piksel eşik testi yapılmadı.
- Test kaynakları: `tests/contracts/test_design_rescue_ui.py`, `tests/contracts/test_design_workspaces_ui.py`. Taşınabilir Chromium tek süreç kısıtı için viewport/tema başına ayrı browser; workspace scriptinin ekstra cold-context kısmı bu koşuda çalıştırılmadı. Test betiklerinin repository sürümü değiştirilmedi.

## Görsel/işlevsel kabul tablosu

| V | Gözlem | Kalan / öncelik |
|---|---|---|
| V01 | Beş seçenekli menü, 22px ikon, aktif artı, kutu ve marka yaklaşık uyum; focus görünür. | P2: ikon/menü tipografisi ve çerçevenin referansla ince uyumu; P0: Google Drive/Docs gerçek izin ve dosya seçimi F01; kamera fiziksel test F09. |
| V02 | Metalik G, başlık, sol gezinme, sohbet kutusu ve alt telif oranları referansa yakın. | P2: marka/başlık birkaç piksel, üstte ekstra işlevli geliştirici düğmesi, ikon ve yazı ayrıntısı. Misafir Yalın farkı güvenilir durumdur; Alaz gerçek yetkili hesapta test. P0: model/kota F08/F10; P1: ayarlar, animasyon, bütün butonlar F09. |
| V03 | Üç kolon, görev kartı, not seçimi, araç çubuğu, sabitleme ve kaynaklar; yerel kayıt ve kural tabanlı not sohbeti sınandı. | P1: editörün tümünü çevreleyen mavi odak çizgisi ve seçili metin üstündeki araç çubuğu görsel farkı; klavye erişilebilirliğini koruyarak düzelt. Sayfa başlığı/metadata, sol not grupları, sağ sohbet ve wiki bağlantı işleme ayrıntıları. Hesaba bağlı sunucu eşitlemesi ve gerçek model sohbeti F04/F08 açık. |
| V04 | Üç kolon, KPI/grafik/tooltip/legend, haber ve hızlı analiz; dönem/klavye/aktarım sınandı. | P1: grafik çizgisi ve sayısal eksen gerçek örnek seriden gelir, görsel uğruna değiştirilmez. Tooltip, sağ panel aksiyon ve ikon aralıkları ince ayar. P0: EVDS/FRED gerçek seri ve tarih/tazelik F06; P1: gerçek çok sayfalı PDF Canvas ve PNG F02/F03. |
| V05 | Izgara 6 kart; 255px min yükseklik ve 46×26 anahtar; detay, filtre, yerel tercih ve hata durumları sınandı. | P1: ikon/aktif kart kenarı/ayrıntı paneli tipografisi ince ayar. P0: F07 gerçek bağlantı ve izinler; yerel anahtar sunucu yetkisi değil. Anahtar eksik ve örnek durumları referansın canlı görünümüne uydurulmaz. Özel eklenti/webhook desteklenmiyor, gerekçeli bildirim var. |

Beş görselin durumu **KISMİ UYUM; BİREBİR / NİHAİ KABUL YOK**. D12 şartnamesi bütün maddeler kanıtlanana kadar açık kalır.

## İşlevsel kabul öncelikleri

- P0 — sürüm engeli / ayrı izole test hesabı, ortam ve bütçe gerekli: F01 gerçek Google OAuth, Drive, Docs; F08 üç katmanda gerçek model akışı, kesinti/timeout/yeniden deneme ve D6 filosu; F10 D5 rol/kota ve eşzamanlılık; F06 gerçek EVDS/FRED kaynak ve tazelik; F07 gerçek servis ve izin testi. F04/F05 kullanıcıya bağlı not ve kitaplık kalıcılığı/izolasyonu; yerel veri gerçek hesap eşitlemesi değildir. Önce mevcut APP-02/03/04/06 görevleri ve tamamlanan APP-02-TURSO / APP-03-QUOTA-POLICY kayıtları uzlaştırılır; mükerrer geliştirme ya da otomatik yayın yok.
- P1 — F02 açılabilir kod/PDF Canvas, gerçek çok sayfalı rapor ve yeniden açma; F03 gerçek grafik PNG, Türkçe PDF, tablo/grafik sayfa düzeni; F04 not sohbeti/kalıcılık ve F05 kitaplık yükleme/listeleme/indirme/düzenleme; F09 ayarlar, ses/mikrofon, giriş animasyonu ve yetim buton envanteri. Görsel iyileştirme V03 odak/araç çubuğu, V04/V05 ayrıntılar; fiziksel cihaz ve Firefox regresyonu.
- P2 — V01/V02 ince logo/ikon/menü hizası, kalan panel tipografi ve kurucu görsel karşılaştırması. Referanstaki gerçek veri/hesap durumları sahte biçimde çizilmez.
- Önerilen sonraki küçük paket: F09 görünür buton envanteri ve ayarlar/Canvas girişlerinin salt-okunur denetimi, ardından ayrı yetkili iş dalı; P0 entegrasyonlar için izole gerçek hedef ve bütçe temin edilmeden başarı veya üretim testi iddiası yok. Bağımsız denetçinin kesin SHA'yı incelemesi ve kurucu kararı ayrı koşuldur.

Görev durumları değiştirilmedi; DESIGN-PLUGINS-01 IN_PROGRESS rev2, diğer geçmiş görevler korunur. Ana ve üretim ref'leri başlangıçta sırasıyla `6fc74e97cdd59495a9a1a399214c3d479baa058b`, `d2b7507bd2a1748b7c63fafcc217f0efc14bc584`; yalnız ortak hafızaya bu denetim kaydı önerilir.

## Masaüstü kanıt dosyalarının SHA-256 kimlikleri (yerel; görseller depoya yüklenmedi)

- dba38eb0446e0c23f2fe8047020689409f83bbc7a6450a16c0dd091ba131ca25  d12-shell-browser/chromium-1536-dark.png
- e0242261e7b021accfecf3f1c34ec83c25fd0e0d6c6d1520fe686c99919d7bd0  d12-shell-browser/chromium-1536-dark-plus.png
- 65633064c9e9a385882862e44cf3ec951fd18045ee19be7b0c7284ced1f8506e  d12-shell-browser/chromium-1536-light.png
- 17fabd773db5c0f7d4a663d6e365b347798beb5747c22af6ab59bc00b875bbe0  d12-shell-browser/chromium-1536-light-plus.png
- eeb8e6beb5b662045122796d51c27013c417819069f6fb641cd4afc5a80aef0b  d12-audit-1536-dark/not-defteri-selected-dark.png
- 36170b49869e927ece615ba7ad6ce5e0a21c79a96a2d6c963e6e8e5dd9d410b7  d12-audit-1536-dark/economy-chart-dark.png
- 82ab1db9fd40eda8a1b667e566b9b5b7c19abb9050fb8036f13b234828bba759  d12-audit-1536-dark/plugins-dark.png
- 46ca24bd1d674787c7cc1b9ea7099c2e2717bbd4eccb76178b853e037b1f38c8  d12-audit-1536-light/not-defteri-selected-light.png
- 2e4d530f92633225daa8f27df43663da57ef148cb5df55846a50348d8f63f4ea  d12-audit-1536-light/economy-chart-light.png
- ae59f3b9e06f8aab73ffe1248d99a1f1d23e60c9c3b79cecd4bc896e5eb1f621  d12-audit-1536-light/plugins-light.png

Yeni mekanik koşu: AST_GUARD_OK (130 Python), tüm 37 JS node --check, 234 passed, 11 warnings, 30 subtests passed, 0 fail/skip (81,95 saniye). Ayrı deneme kopyasındaki üretilen test verisi GitHub gönderimine dahil edilmedi.
