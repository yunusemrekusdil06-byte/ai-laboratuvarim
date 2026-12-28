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

## D12 / V01–V05 görsel uygunluk ön denetimi (28 Aralık 2026)

İnceleme tabanı b6e8be70b892a19cd1bfc2c7a1ad3c60ed292de4. Kurucunun sohbet içinde gösterdiği 1536×864 referanslar gözle karşılaştırıldı; kaynak görsel dosyaları piksel karşılaştırma için yerel olarak mevcut değil. Ölçüler yaklaşık görsel tespittir, piksel farkı yüzdesi iddia edilmez. Her ekran gerçek ürün HTML/CSS/JS'inden, dış ağ kapalı ve izole fixture ile yeniden görüntülendi. V03–V05 için gerçek FastAPI çalışma alanı rotaları; V03 ayrıca örnek not, iki görev, örnek kaynaklar ile dolduruldu. Kurucunun gerçek verisi ve referans görselleri depoya eklenmedi.

| Referans | Uyumlu yerleşim ve kimlik | Görsel sapma / sonraki görev |
|---|---|---|
| V01 — ekleme menüsü | Header 74, sidebar 286, composer 760, beş doğru satır; menü yaklaşık x536 y452, referans x537 y452 | Referans ikonları daha belirgin (yaklaşık 22px), açık + butonu köşeleri yuvarlatılmış kare; koyu sürümde 17px ikon ve kalıcı aktif yüzey eksik. Açık mod bu fazda düzeltilir, koyu mod görsel inceleme görevine ayrılır. |
| V02 — ana sohbet | Siyah zemin; metalik orijinal G; composer yaklaşık x531 y689 (referans x532 y690); sol navigasyon ve footer | G yaklaşık 160px görünür, referans 164px ve 5px yukarıda; başlık x728 y511 vs x717 y506; logo daha dar; sol satır ve ayracı 4–8px aşağı; üstte ayrı geliştirici paneli düğmesi mevcut, referansta yok. İşlevi kaldırmadan sonraki shell görevinde yerleşim/ikon/typography ele alınmalı. Misafir Yalın başlangıcı gerçek durum; Alaz referansını zorla seçme yok. |
| V03 — Not Defteri | Üç panel dış x48, orta x338, sağ x1115; başlık, görevler, etiketler ve kaynak sekmesi mevcut | Görev kutusu yaklaşık y307–430 vs referans y313–435; seçili metin araçları aşağıda sabit, referansta seçime yakın ve ikonlu; bağlantı metni düz textarea, referansta ayrı vurgulu bağlantı. Sabitlenmiş notlar/etiket satırı ve üst profil kontrolü farklı. Gerçek not sohbeti boş veya yerel fixture yanıtı; referanstaki diyalog canlı yanıt gibi oluşturulmaz. Yeni bağlantılı düzenleyici görevi gerekir. |
| V04 — Veri ve Ekonomi | 3 panel, 3 KPI, süre seçici, grafik, haberler, sağ analiz ve aktarım düğmeleri; KPI x365 y210 | Grafik çizim alanı referanstan dar (x407–1026 vs x388–1045), stil/çizgi kalınlıkları, haber görünümü, alt işlem düğmeleri ve üst profil kontrolü farklı. Fixture serisinin şekli referanstan farklı; referans sayıları canlı veri sayılmaz. Grafik veri doğruluğu bozulmadan yeni görsel görevde düzeltilmeli. |
| V05 — Eklentiler | 3×2 kartlar x365/605/845, üst y265, kategori/filtre/sağ ayrıntı | Kart yüksekliği yaklaşık 248 vs 254px, ikinci sıra y530 vs y537; simge ve başlık aralığı, anahtar şekli, detay başlık ve eylem konumu farklı (alt eylemler y657 vs y640); üst profil kontrolü eksik. Anahtar eksik/yerel tercih durumu bilinçli ve doğru, referans “Bağlı” olması canlı bağlantı kanıtı değildir. |

Bu görev DESIGN-SHELL-LIGHT-01 rev2 kapsamında yalnız açık moda ait V01 düzeltmesini uygular: popover görünürken + kontrolü kalıcı nötr aktif yüzeye ve 10px yuvarlatılmış köşeye geçer; ikon 22px ve okunaklı metin rengi, odak çizgisi kırpılmamak için içe alınır. Hover'dan bağımsız gerçek açık/kapalı DOM durumuna bağlıdır; ayrı bayrak veya işlev taklidi yok. Dark geometri/renk değişmez. D12'nin diğer görsel bulguları yukarıda ayrı yeni görev gereksinimi olarak açık tutulur; mevcut görev kapsamını aşan dosyalara müdahale yok. Gerçek bağlantı ve kurucu kabulü açık; Firefox mevcut değil.
