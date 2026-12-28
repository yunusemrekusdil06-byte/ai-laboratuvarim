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

## D12 / DESIGN-SHELL-LIGHT-01 — açık ana sohbet yüzeyleri

Birleşik taban `c2772939cb58e90fb1bc92b33266b7435968b9b3` (üç çalışma alanı açık mod düzeltmesi). Önceki iki kurtarma dalı korunur. Gerçek `index.html` izole Chromium 158 ölçümünde açık composer gölgesi 0 10px 32px, + menüsü gölgesi 0 18px 48px, alt bölge gradyanı ve composer/menu blur bulundu. Kök çözüm: aktif DESIGN-01 tema tokenları ile düz opak açık yüzey, nötr #f4f5f7 ana/header ve beyaz sidebar/composer/menu, tema bazlı gölge/filtre; eski glass light gradient kuralları tek düz yüzey kuralına indirildi. Odak sınırı görünür. Dark değerler taşınmadı; asset cache sürümü glass 51, DESIGN-01 CSS 5.

- Gerçek sayfa 1536×864 ve 390×844 × açık/koyu: dört ölçüm, normal ve + açık durumları; açık mod `backgroundImage`, `boxShadow`, `backdropFilter` none, odak dahil; masaüstü dark öncesi/sonrası ölçülen tüm yüzey değerleri tam eşit. Açık katman seçim menüsü ayrıca gerçek tıklamada düz yüzey kontrolünü geçti.
- Gerçek tarayıcı `verify_real_page`: Chromium 1536×864, 768×1024, 390×844, 320×640; 2 tema = 8/8, gerçek + dosya girdi olayı, sol panel, arama, sohbet aç/yeni, modlar, taşmasızlık, kontrast ve JS hatası kontrolü. Eski header rengi beklentisi yeni açık renk tokenına güncellendi; test kapsamı korunup computed style koşulu eklendi. Firefox ikilisi bu ortamda bulunmadığı için bu fazda yeniden çalıştırılmadı; iki motorlu kabul komutu korunuyor. Google/Drive, gerçek PDF, model ve ayarlar gibi harici/ayrı faz kabulü yapılmadı. Kurucu referanslarıyla nihai görsel kabul açık. Canlı dal yok.
