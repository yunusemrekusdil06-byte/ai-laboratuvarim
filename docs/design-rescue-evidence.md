# DESIGN-RESCUE-01 — Ana ekranın referansa göre kurtarılması

Base: `d2b7507bd2a1748b7c63fafcc217f0efc14bc584` (DESIGN-01 Faz 1 v2, aynı zamanda bu oturumun gözlenen canlı ucu).
Yalnız inceleme dalı; canlı dağıtım, veri taşıma ve harici model çağrısı yok.

## Kök neden ve değişiklik

- Tasarım v2 mevcut kare metalik `gokboru_shape_transparent.webp` yerine yuvarlak `design01_g_emblem.webp` kullanıyordu; gerçek 1536x864 ekranda sol panel kapalıydı ve iki hamburger vardı.
- Üç ayrı karşılama metni üreticisi ve iki hamburger kontrolü kaldırıldı: index sohbet/karşılama durumunu üretir, V4 tek panel durum makinesini ve telifi yönetir, DESIGN-01 yalnız yerleşimi düzenler.
- 1536x864 referans ölçüleri: 74 px global üst bar, 286 px açık sol menü, 760 px genişliğinde mesaj kutusu; özgün kare amblem, 40 px karşılama başlığı, 164 px ve beş satırlı ekleme menüsü.
- Masaüstünde sohbet açma ve yeni sohbet sol paneli kapatmaz; 1024 px altı iki panel aynı anda açılmaz. Kapalı menü inert; Escape kapatır. Kullanıcı kimliği eşitleme mevcut düğümü gereksiz yere yeniden oluşturmaz.
- Açık/koyu yüzeylerin eski OLED ID seçicileriyle çakışması giderildi; gerçek computed renklerle arama, navigasyon ve seçili mod yazısı için kontrast ≥4.5:1 kontrolü eklendi. Mobil dokunma alanları düzenlendi. 320 px'de Bildir sol menüden erişilir.
- Eski Kitaplık düğmesi geliştirici panelini açmaya çalışıyordu. Doğrulanmış yönetici için gerçek akademik rapor alanına yönlendirilir; misafir kişisel arşiv için açık bir erişim-denetimi bekleme bildirimi alır. Sunucuda rapor sahipliği ayrıca çözülmelidir. Öz-geliştir/beta düğümleri doğrulanmış oturumu gerektirir (istemci kısıtı sunucu yetkilendirmesi değildir).
- Misafir Alaz/Kün kilitleri değiştirilmedi. Kullanıcının gerçek sohbet verisi, örnek ekran içerikleri ve API anahtarları eklenmedi.

## Kanıt ve tekrarlama

Eski APP-05-SCREENS bağımsız bir sahte HTML'i ölçer ve bu nedenle ürünün referansa benzediğini ispatlamaz. Yeni `tests/contracts/test_design_rescue_ui.py` gerçek `index.html`, CSS, JS, amblem ve uygulama olaylarını çalıştırır. Dış ağ istekleri bloke ve sadece yerel deneme API yanıtları sağlanır. Ekran görüntüsü ve ölçü JSON'u yerel dizinde üretilir:
```bash
python -m pip install playwright
python -m playwright install chromium firefox
python tests/contracts/test_design_rescue_ui.py /tmp/design-rescue
```
Chromium ve Firefox, 1536x864, 768x1024, 390x844, 320x640; her biri koyu/açık. Menü açma/kapatma, gerçek girdi olayına bağlanan dosya seçici (native OS iletişim kutusu açılmaz), sohbet filtreleme/açma/yeni sohbet, mod geçişleri, dar ekranda panel izolasyonu, taşma, telif, logo ve misafir yönetici kontrolü. Bu ayrı tarayıcı kabul komutu henüz GitHub Actions'a otomatik bağlanmamıştır. Eski Chromium CLI'nın ortamda ikilisi yoktu; eski iki sözleşme için gerçek Chromium Headless Shell ile Playwright üzerinden aynı fixture DOM'unu döndüren yerel CLI adaptörü kullanıldı. Testler değiştirilmeden gerçek tarayıcıda çalıştı.

## Kabul sınırı

Bu kurtarma ana sohbet kabuğu ve + menüsüdür; Not Defteri, Eklentiler, Veri ve Ekonomi üç panelinin kurucu tasarımlarına görsel uyumu henüz kanıtlanmadı. API, Turso, gerçek kamera/Drive, sağlayıcı fallback, gerçek PDF çıktısının chat kartına bağlanması ve mevcut rapor uçlarının sahiplik kontrolü bu testte doğrulanmadı. Kurucunun görsel kabulü, bağımsız denetim ve ayrı canlı yayın kararı zorunlu. Sekizinci görev açılmadı.
