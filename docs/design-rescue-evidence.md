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

## D12 / DESIGN-SHELL-DARK-01 — V01/V02 koyu görünüm (29 Aralık 2026)

Taban `c1bfdefb2d6871b7a4a8063f5081f09990a89b20`; açık mod görevi rev4'te korunan dalında duraklatıldı. Yeni iş yalnız V01/V02 koyu geometri ve ekleme menüsü kapsamına alındı. Kurucu referansı sohbet görseli, kalibrasyon yaklaşık; orijinal logo varlıkları ve gerçek uygulama durumları korunur.

Gerçek izole Chromium 1536×864, aynı fixture, aynı tarayıcı, önce/sonra:

| Ölçüm | Önce | Sonra | Referans yaklaşık |
|---|---:|---:|---:|
| Marka logosu kutu yüksekliği | 60 | 72 | Görünür marka genişliği ~132 |
| G varlık kutu genişliği | 260 | 264 | Görünür G ~164 |
| G görünür üst kenarı (95px alfa marjından) | 300.5 | 293.0 | 296 |
| Başlık kutusu x / yazı boyutu | 726.5 / 40 | 718.0 / 42 | 717 / ~42 |
| Navigasyon alt ayracı y | 353 | 344 | 344 |
| Mod bölümü alt ayracı y | 497.5 | 491.5 | 493 |
| Ayarlar bölüm sınırı y | 795 | 787 | 787 |
| Ekleme menüsü ikon genişliği | 17 | 22 | ~22 |
| Ekleme menüsü açıkken + köşe yarıçapı | 9999 | 10 | ~10 |

Tek aktif popover DOM durumu her iki temada kullanılmaktadır; koyuda #303034 nötr aktif yüzey, açıkta mevcut #edf0f3 yüzey. İkon ve iç odak çizgisi ortaklaştırıldı, koyu satır giriş boşluğu ayarlandı. 1024px altı ana ekran geometrisi korunur; dar ekranda 44px dokunma kontrolleri korunur. V01 menü kabuğu 164×247 ve mevcut beş işlev değişmedi; composer x531/y688.5/760×120 korunur. 1536×864 açık tema normal ve + açık durumunda ölçülen tüm 14 hedefin geometri + renk + radius/odak değerleri tam eşit, görsel piksel eşitliği iddia edilmez. Cache DESIGN-01 CSS 7.

İzole Chromium 1536×864, 768×1024, 390×844, 320×640 × iki tema = 8/8. Gerçek aç/kapat, hover'dan bağımsız aktif durum ve kapanış reseti, tüm ikon 22px, iç klavye odak çizgisi, dosya input olayı, arama/sohbetler, geliştirici paneli, dar ekranda panel izolasyonu, kontrast, taşmasızlık ve JS hata denetimi geçti. 1536'da koyu ve açık geometri beklentileri eklendi. Test fixture misafir Yalın modunda; referanstaki Alaz sahte biçimde seçilmedi. İşlevsel geliştirici paneli düğmesi erişilebilir kalır; 44px hedef boyutu korunur. Başlık/logo varlığı, bu düğme ve içerik durumu sebebiyle birebir piksel eşleşme/kurucu kabulü iddia edilmez. Firefox ve gerçek dış servis denemeleri bu fazda yok. V03–V05 açık; canlı dal yok.

## D12 / DESIGN-F09-A — ilk küçük paket: ekleme menüsü erişilebilirliği (29 Aralık 2026)

Taban `83f565d7b67336b1e9aa2bf03ce0efa06d94c2b8`; önceki V05 çalışması kendi dalında korunmuştur. Gerçek sayfada başlangıç deneyi: menü görünürken aria-expanded yoktu, odak açan düğmede kalıyor ve Escape menüyü kapatmıyordu. Tek menü durum fonksiyonu üzerinden görünürlük ve aria-expanded eşitlendi; açılışta ilk görünür seçeneğe odak, Escape ve seçenek çalıştırmada açan düğmeye dönüş, dış tıklama veya dış odağa geçişte kapanma sağlandı. Görünüm ve mevcut dosya girdi olayı korunur; Mevcut dış JS değiştirilmedi; odak iadesi ana sayfada mevcut callback ile sağlanır, önbellek sürümü korunur.

İzole Chromium: 1536×864, 768×1024, 390×844, 320×640 × açık/koyu, 8/8; gerçek Enter, Tab, Escape, Space, dış odak/tıklama, dosya input olayı, drawer/sohbet ve önceki geometri denetimleri. Hedefli mekanik sözleşmeler 4/4. Fiziksel cihaz dokunuşu, Firefox, gerçek Google bağlantısı ve kullanıcı dosyası yükleme/uçtan uca sağlayıcı işlemi bu deneyde yok. Dış ağ bloke, deneme API fixture'ı kullanıldı.

1536 masaüstü kontrol envanteri (görünür buton/role-button/link, işlevsel kabul sayısı değil): normal 20, ekleme açık 25, Ayarlar açık 26. Dokümanlar yerel genel dosya seçicisini çağırıyor; Google Docs gerçek bağlantısı F01 kapsamında ayrıca doğrulanmalı. Misafir Kitaplık erişimi bilinçli sınırlı; açık bildirim korunur. Kalan görünür kontrollerin işlevsel kabulü, Ayarlar ve Canvas ayrı paketlerdir; F09 tamamlandı iddiası yok. Kurucu ve bağımsız kabul açık; canlı dal yok.

## D12 / DESIGN-F09-A — ikinci küçük paket: yanıt katmanı seçicisi (29 Aralık 2026)

Taban `397c78d0264fcd3e3a5c3d8acf9af669c07c3f08`; önceki F09-A kod ve hafıza CI başarılı. Başlangıç Chromium deneyi: seçici görünürken aria-expanded yok, odak açan düğmede kalıyor, Escape ve dış odak menüyü kapatmıyor. 320 px genişlikte menü x=75, genişlik=270, sağ kenar=345 px. Tek görünürlük durum fonksiyonu aria-expanded, ok ve görünürlük eşitliğini sağlar; seçili izinli seçenek odaklanır; başarılı seçim/Escape odak iadesi, dış odak/tıklama kapanışı ve + menüsüyle karşılıklı kapanış korunur. Escape açık popover'a aittir, aynı olayın mobil drawer'ı da kapatması önlenir. 360 px ve altında menu composer sol kontrol grubuna bağlanır, viewport içine sığar. Görünmeyen eski mod seçicisinin kodu değişmedi; kota kuralları, API, model motorları ve gönderim mantığı değişmedi.

Gerçek izole Chromium 1536×864, 768×1024, 390×844, 320×640 × iki tema: 8/8. Enter/Space, seçili odak, Escape, Tab, izinli Alaz/Yalın seçimi ve yerel seçim kaydı, Kün kilitli fixture (katman değiştirilmez), dış odak/tıklama, + menüsü izolasyonu, popup viewport ölçümü; önceki ekleme menüsü, drawer, sohbet regresyonları ve JS hatası kontrolü. Hedefli statik sözleşmeler 7/7. Gerçek sağlayıcı, kota tüketimi, fiziksel cihaz ve Firefox test edilmedi; fixture gerçek hesap yetkisi anlamına gelmez. F09-A bir sonraki görünür kontrol paketi için açık; Ayarlar/Canvas ayrı görevler, kurucu ve bağımsız kabul açık. Canlı dal yok.

## D12 / DESIGN-F09-A — üçüncü küçük paket: Bildir düğmesi ve gönderim penceresi (29 Aralık 2026)

Taban `975246e57642c2b544f110c1f7b5c5dd55936d6d`; önceki kod ve hafıza CI başarılı. Başlangıç izole Chromium: Escape pencereyi kapatmıyor; arkadaki messageInput odaklanabiliyor; aynı olay döngüsünde iki gönderim çağrısı iki POST üretiyor. Native dialog ile gerçek modal odak izolasyonu, Escape, kapat ve odak iadesi (320 px yan menü kapalıysa hamburger); mevcut kategori ve metin alanlarına erişilebilir ad, açık temada düz gölgesiz/blur'suz yüzey. 3–2000 karakter sunucu sözleşmesi istemcide de açıklanır. Eşzamanlı tek gönderim koruması, işlem sırasında düğme ve düzenleme kilidi, hata durumunda metin korunarak yeniden deneme, gerçek HTTP başarısında kapanış ve bildirim. İstek sürerken pencere kapatılırsa yeniden açma tamamlanana kadar engellenir; bu istemci koruması sunucu tarafında idempotency garantisi değildir. API ve veri katmanı değiştirilmedi.

İzole gerçek Chromium 1536×864, 768×1024, 390×844, 320×640 × açık/koyu 8/8. Başlık düğmesi ve 320 px yan menü girişleri, Escape/kapat/odak iadesi, arka plan odak engeli, panel sınırı, açık mod gölge/blur, geçersiz kısa/uzun metin sıfır istek, aynı anda iki çağrı tek POST, doğru kategori/metin/bağlam, 503 hata fixture'ı sonrası metin korunumu ve yeniden deneme, 200 başarı fixture'ı. Önceki +, katman, drawer ve sohbet regresyonları geçti. Hedefli test 8/8. Canlı geri bildirim veritabanı ve gerçek ağ denenmedi; Firefox ve fiziksel cihaz yok. F09-A açık; diğer görünür düğmeler, Ayarlar/Canvas, bağımsız ve kurucu kabulü bekler. Ana/üretim yok.

## D12 / DESIGN-F09-A — dördüncü küçük paket: silme onayı (29 Aralık 2026)

Taban `5307109a0b90837a4198bf440fb975156c5c6016`, ortak hafıza `8be166e5898d4656bd63bd9581078dcc1a2d7618`. Başlangıç izole Chromium: sohbet silme onayı açıkken :modal false, arka plan messageInput odaklanabiliyor, Escape sonrası pencere açık. Tek paylaşılan native dialog, erişilebilir ad/açıklama, varsayılan Vazgeç odağı, Escape/iptal ve odak iadesi, görünür tek işlem durumu. Onay callback'i yalnız bir kez tüketilir; açık onayın hedefi ikinci açma ile değişmez. İşlem sırasında kapatma işlemi iptal etmez; sonuç belirsizse otomatik tekrar yok, liste kontrolü istenir. Ağ veya liste yenileme hatası başarı olarak gösterilmez. API, kimlik/kota ve veri katmanı değişmedi; istemci koruması sunucu idempotency garantisi değildir.

İzole gerçek Chromium (1536×864, 768×1024, 390×844, 320×640 × iki tema) 8/8; hedefli statik sözleşmeler 7/7. Gerçek sohbet satırı silme düğmesi, odak izolasyonu, Escape ve Vazgeç sıfır DELETE, açık hedefin değişmemesi, çift tetik tek DELETE, 503 fixture'ında hata ve satırın korunması, yeni açık işlemde 200 fixture'ı ve liste yenileme sonrası satırın kaldırılması, odak iadesi, panel sınırları ve düz açık tema. Önceki +, katman, geri bildirim, drawer ve sohbet regresyonları 8/8. Paylaşılan onay penceresinin diğer çağırıcıları (defter/hafıza) ayrı gerçek veri senaryolarında denenmedi; Firefox, fiziksel cihaz ve gerçek ağ/DB yok. F09-A açık; diğer görünür kontroller, Ayarlar/Canvas ve bağımsız/kurucu kabulü bekler. Ana/üretim yok.

## D12 / DESIGN-F09-A — Paket 5, sohbet sabitleme (29–30 Aralık 2026)

Taban 577fbbb4d821f974f8139880ec701469b04692eb, merkez f9973dedd859ced236b2e0560a83ac0be41b4fe0. Önceki izole Chromium deneyinde aynı sohbete iki PATCH, etkin kalan düğme, iki yakalanmamış hata ve boş bildirim görüldü. Profil ve sohbet bazında bekleyen istek korunuyor. Tek parametreli çağrıda hedef durum kayıtlı sohbetten türetiliyor. Liste yanıtı sıra, profil ve defter denetiminden geçiyor.

Hedefli 8 test geçti. Chromium 1536×864, 768×1024, 390×844, 320×640 × açık/koyu 8/8 sabitleme kontrolü. Enter ve Space, yeniden çizim sırasında tek istek, 503 sonrası yıldızın değişmemesi, onay sonrası sıralama ve odak, sabitlemeyi kaldırırken liste yenileme hatasında kaydın korunması ve ayrı uyarı. Önceki dört kontrol grubu ve sohbet/menü adımları da günlükte 8/8. Sentetik HTTP, gerçek servis veya fiziksel cihaz kabulü yok. F09-A açık. Mikrofon, gönder/durdur ve ayrı ekranların işlevsel kabulü bu paket kapsamında tamamlanmadı.

### Paket 5 ek kontrol — sohbet işlem menüsü, 30 Aralık 2026

c7d3c425 sürümünde yıldızın sağ tık menüsündeki Sabitle, sıfır PATCH ve değişmeyen yıldızla başarı mesajı veriyordu. Menü iki satır düğmesinde de data-chat-id arıyor. Her iki düğme artık kimliği iletiyor. Tek argümanlı Sabitle açıkça sabitleme ister, zaten sabitse istek göndermez. Kaldırma yıldızın açık false çağrısıyla yapılır. Önceki tek parametreli davranışın yerini bu kural aldı.

Gerçek izole Chromium, önceki dört ekran boyutu ve iki tema, 8/8. Masaüstünde sağ tık, dar ekranlarda sentetik touchstart/touchend, menüden doğru sohbet için tek PATCH, yinelenen Sabitle ile yıldız korunumu ve önceki etkileşimler geçti. Gerçek dokunmatik donanım ve servis sınanmadı. glass_ui_v4.js kapsam dışında. Menüde paylaşma ve yeniden adlandırma yolları statik incelemede yalnız bildirim üretiyor, silme yolu window.deleteChat bekliyor. Bunlar ayrı işlem gerektiriyor.

## D12 / DESIGN-F09-A — Paket 6, sohbet işlem menüsü (30 Aralık 2026)

Kod tabanı 19b9a678, merkez 57c05ef3. V4 yeniden adlandırmayı bildirimle geçiştiriyor, silme için tanımsız bir çağırıcı bekliyordu. Yeni menü son kenar çubuğu oluşturulduğunda bağlanır. İlk 320 px denemesinde önceki listeye bağlanan dinleyici kaybolmuştu. Satırda sağ tık veya uzun basma aynı yerel iletişim kutusunu açar. Sil mevcut onaya gider. Yeni başlık en çok 120 karakter, profil ve sohbet hedefli PATCH ile kaydedilir. Yanıt kimliği ve yenilenen başlık kontrol edilir. Paylaşım ve deftere aktarım için çalışan uçtan uca bağlantı bulunmadı. İki seçenek gerekçeli pasif, işlevsel kabul açık.

10 hedefli test geçti. İzole Chromium 1536×864, 768×1024, 390×844, 320×640 açık ve koyu 8/8. Menüden silme onayı ve iptal, pasif seçenekler, Escape, boş başlık, 503 sonrası eski adın korunması, 200 sonrası listede yeni ad, önceki sabitleme ve doğrudan silme testleri geçti. Sentetik dokunma ve HTTP yanıtları kullanıldı. Fiziksel cihaz, gerçek ağ ve veritabanı doğrulaması yok. Mikrofon (voice_wave.js) ve gönder/durdur (handleSendOrStop) çağrıları kodda mevcut, davranış testi bekliyor. F09-A ve beş ekranın görsel kabulü açık. Ana ve üretim değişmedi.

## D12 / DESIGN-F09-A — Paket 7, bildirimler ve yanıtı durdurma (30 Aralık 2026)

Kod 60787089, merkez 3e3552f9. 1536×864 izole Chromium'da mikrofon izin reddi ve misafir Kitaplık bildirimi aynı anda açıkken Gönder düğmesinin merkezinde bildirim vardı. Tıklama 3500 ms içinde tamamlanamadı. İşlemsiz bildirimler üst çubuk altına taşındı ve işaretçi olaylarını tutmuyor. Aynı senaryoda düğme merkezine erişim doğrulandı. Ek masaüstü kontrolünde boş metin yazma isteği üretmedi, misafir Kitaplık bilgilendirmesi ve Ayarlar paneli açıldı. Kitaplık misafir erişimi halen sınırlı.

İzole Chromium 1536×864, 768×1024, 390×844, 320×640 açık ve koyu 8/8. Mikrofona izin verilmediği taklit edildi. İki bildirim görünürken düğmenin tıklanabilirliği ve Durdur ile etkin deneme akışının AbortController sinyali doğrulandı. Gerçek mikrofon, ses çözümleme, model veya ağ akışı test edilmedi. Sonraki kapsam mesaj gönderme, kesinti ve yeniden deneme, ardından Ayarlar ve Canvas. F09-A açık.

## D12 / DESIGN-F09-A — Paket 8, yeni sohbet taslağı (30 Aralık 2026)

Kod 04242276, merkez 47ea7b2a. Önceki sürümde yeni sohbet POST 503 sonucunda yazı alanı ve __new__ taslağı siliniyordu. 1536×864 izole Chromium'da tek istekle tekrarlandı. Artık yeni sohbet açılana kadar metin ve alıntı korunur. Açma hatasından sonra kullanıcı beklemeden tekrar deneyebilir. Otomatik tekrar yapılmaz. Kimlik alındıktan sonra liste yenilenemezse gönderilmemiş metin yeni sohbete bağlanır ve kullanıcıya bilgi verilir.

İzole Chromium 1536×864, 768×1024, 390×844, 320×640 açık ve koyu 8/8. 503, alıntı, hemen yeniden deneme, beklerken düzenleme, sohbet açılıp liste yenilenemediğinde metnin yeni kimlikte korunması ve önceki kontroller geçti. Ayrı masaüstü denemesinde başarılı oluşturma ve tek akış isteği ile metnin iletildiği ve taslağın temizlendiği gözlendi. HTTP yanıtları sentetik. Sunucunun kaydı oluşturduktan sonra yanıtın kaybolduğu durumda ikinci boş sohbet olasılığı sürer. Yanıt akışı başladıktan sonraki kopmalar ve gerçek motorlar ayrıca sınanmalı. F09-A açık.

## D12 / DESIGN-F09-A — Paket 9 ve 10 (30 Aralık 2026)

Kod tabanı 89963c8d, ortak hafıza e50e7bfe. Tek kontrol noktası, iki ayrı bulgu grubu.

### Paket 9 — yanıt akışı ve tekrar
Önceki sürümde tamamlanma olayından sonra liste GET 503 döndüğünde Chromium'da aynı yanıt ikinci defa “Yanıt kesildi” ekiyle gösterildi. Liste hatası artık ayrı uyarı verir. Kesilen akışta gelen metin korunur. LF ve CRLF ayraçları okunur. Önceki tekrar ve düzenleme kodları gönderimden önce hedef mesajdan itibaren geçmişi siliyordu. Artık kullanıcı açıkça tekrar sorduğunda veya yeni metin gönderdiğinde aynı sohbetin sonuna eklenir. Önceki içerik model bağlamında kalabilir. Otomatik tekrar yok. Aynı tıklamanın tekrarı ile ayrı kullanıcı eylemi ayrılır. İlk 300 karakteri ortak iki uzun metin ayrıştırılır. İstemci koruması sunucuda tek işlem garantisi vermez.

### Paket 10 — mesaj düğmeleri
Düzenleme gönderimi eski metni ve ayrı taslağı korur. Mesaj düğmeleri metni satırdaki veriden okur. Kesme işareti içeren metinle kopyalama ve sağa kaydırarak alıntılama denendi. Önceki sürümde tarayıcı kopyalama komutu false döndüğünde başarı bildiriyordu. Şimdi pano yazma ve yedek komutun sonucuna göre bildirim verilir. Sesli okuma motoru sınanmadı.

### Birleşik doğrulama
İzole Chromium 1536×864, 768×1024, 390×844, 320×640 açık/koyu 8/8. Eksik akış, tekrar sırasında ikinci çağrı, liste hatası, eski mesajlar, düzenleme, alıntı, pano onayı/reddi, iki uzun soru, aynı sorunun hızlı tekrarı ve önceki kontroller geçti. HTTP, dokunma ve pano davranışı taklit edildi.
Ek masaüstü deneyinde Chromium istekleri FastAPI TestClient ve geçici SQLite üzerinden işlendi. Deneme ajanı ve kota nesnesi ile 2 başlangıç mesajı, tekrar ve düzenleme sonrası 6 mesaj. Yeniden açılan ekran ve veritabanı birebir eşleşti. İki akış POST, sıfır DELETE. Gerçek model, gerçek kota, fiziksel cihaz ve üretim kullanılmadı. F09-A açık. Ayarlar, Canvas, ses, paylaşım, deftere aktarım ve bağımsız görsel kabul bekliyor.

## D12 / DESIGN-F09-B — Paket 11 ve 12 arayüzü (30 Aralık 2026)

Taban f5c444cb, merkez f7d29332. Ayarlar daha önce sunucu hatasını başarı gösteriyor ve mod değiştirince metin siliniyordu. Yeni akışta misafir yalnız cihazda saklar. Aktif hesapla eşleşen profil için /api/profile tek gb_style_v4 alanı günceller. Yanıt profil, değer ve kayıt sayısı ile doğrulanır. Yerel bekleyen kayıt, ses seçimi, hata sonrası yeniden deneme ve çift kayıt engeli sınandı. Eski ders kayıtları silinmedi. Eski ortak tarayıcı ayarı misafir için tutuldu. Aktif profil yüklenirken alınan tercihler yeni oturumda okunur. Canlı hesap ve eşzamanlı cihaz birleştirme kabulü yok.

Canvas boş yanıtta yanlış 1 KB başarı bildiriyor, Escape ile kapanmıyor ve kod kopyası reddedilse de başarı gösteriyordu. Artık PDF yanıtı, içerik türü ve dosya başlangıç/bitişi kontrol ediliyor. Tek belge indirme ve destekleyen tarayıcıda PDF görünümü için kullanılıyor. Metin görünümü, hata sonrası tekrar, kapatma, tekrar açma ve kod kopyalama/indirme sınandı.

Chromium 1536×864, 768×1024, 390×844, 320×640 × açık/koyu 8/8. Kontrollü pano ve HTTP yanıtları, gerçek tarayıcı indirmeleri. Python kodu ve üç sayfalık örnek PDF kaynak baytlarıyla aynı. Ayrı doğrulamada geçici SQLite, FastAPI create_app ve uygulamanın V4 yönlendiricisi, iki temiz tarayıcı oturumu ile doğru profil GET/PUT/GET ve kalıcı metin/mod. PDF POST ve GET 200, indirilen dosya sunucudaki dosyayla aynı. Gerçek ReportLab yedek motorunda Türkçe harf ve uzun satır kaybı tekrarlandı. Ayrı motor düzeltmesi gerekli. Google aktarımı, ses motoru ve fiziksel cihaz sınanmadı.

## D12 / DESIGN-F09-C — Paket 12-B ve 13 (30 Aralık 2026)

Kod tabanı e17bd06, önceki ortak kayıt 6fd8817. Ayarlar ve Canvas için önceki kanıt korundu.

### 12-B · PDF içeriği

Eski yedek üretici Helvetica ile bazı Türkçe harfleri kutu olarak basıyordu. Başlık 85, gövde satırı 96 karakterde kesiliyor ve alt başlık atlanıyordu. WeasyPrint önceliği korunuyor. Bu ortamda çalışan yedek üretici, projenin PyMuPDF ve Matplotlib bağımlılıklarıyla DejaVu Sans yazı tiplerini gömüyor. Sözcük ve gerekirse karakter genişliğine göre satır kırıyor. Yedek yol düz metin üretir. WeasyPrint düzeni burada çalıştırılmadı.

- tests/contracts/test_canvas_pdf_unicode.py içinde uzun başlık, alt başlık, 145 satır, 410 bitişik W ve bitiş işareti pypdf ile geri okundu. Boşluklar dışındaki metin kaynakla aynı. PyMuPDF metin kutuları sayfa sınırları içinde. FastAPI ön izleme ve indirme baytları saklanan dosyayla aynı.
- Ayrı Chromium denemesinde Canvas → FastAPI TestClient → geçici dosya → tarayıcı indirmesi. 6.250 karakterlik girdi, 4 sayfa ve 69.345 bayt. İndirilen dosya birebir eşleşti, metin geri okundu.
- Üst sınır denemesinde 250.000 karakterlik bitişik Türkçe metin 70 sayfaya bölündü. Satır geçişleri kaldırılınca başlık ve metnin tamamı eşleşti.

### 13 · Beş ekranın karşılaştırması

1536 × 864 Chromium kayıtları konuşmadaki beş referansla görsel olarak karşılaştırıldı. Orijinaller ve ekran görüntüleri depoya eklenmedi. Piksel eşitliği ölçülmedi. Kurucu kabulü açık.

| Görünüm | Doğrulama ve kalan fark |
| --- | --- |
| V01 | Alaz seçiliyken artı menüsünde beş seçenek doğru sırada. Menü ve mesaj kutusu birlikte görünüyor. Sistem dosya seçimi ile Google bağlantısı ayrıca sınanmalı. |
| V02 | 74 px üst çubuk, 286 px yan menü, 760 px yazma alanı, koyu temada 42 px başlık ve metalik G. Alaz alevi eklendi, Yalın seçilince gizleniyor. Ek panel düğmesi, üst marka çizimi ve denetim boyutlarında fark var. |
| V03 | Not başlığı, görevler, seçili metin araçları ve soru birlikte görünüyor. Sağdaki yanıt kural tabanlı. Not sabitleme ve görev düzenleme kontrolleri korundu. |
| V04 | Üç gösterge, grafik, haber ve yorum alanları denetlendi. Örnek veri etiketi, eksen ve örnek seri şekli referanstan farklı. Haberler panel içinde kayıyor. |
| V05 | Altı kart, seçili kart vurgusu, ayrıntı ve bağlantı denetimi. Yerel etkinleştirme ile doğrulanmış bağlantı ayrı gösteriliyor. |

Üç çalışma alanında koyu panel renkleri, kenar ayrımı ve masaüstü yazı boyutları güncellendi. Açık temada gölge ve gradyan kontrolleri geçti. Üç panelin x/y/genişlik/yüksekliği 1536 × 864 hedeflerinden 3 px altında sapmayla sınandı. Ortak üst çubukta referanstaki profil simgesi yok.

Chromium üzerinde ana ekran 1536×864, 768×1024, 390×844, 320×640 boyutlarında açık ve koyu temada 8/8 geçti. Not Defteri, Ekonomi ve Eklentiler 1536×864, 1280×800, 800×1000, 390×844 boyutlarında iki temada 24/24 geçti. tests/contracts/test_design_rescue_ui.py ve test_design_workspaces_ui.py ile yalıtılmış deneme verisi kullanıldı. Çalışma alanlarının ayrı soğuk başlangıç senaryosu bu sayılara dahil değil. Canlı model, ücretli API, fiziksel cihaz, Firefox ve üretim testi yapılmadı.
