# Gökbörü AI — Kurucu nihai ürün kabul şartnamesi

Karar: 28 Aralık 2026, kurucu onayı. Bu belge bağlayıcı kabul ölçütüdür; tamamlanmış özellik, bağımsız kabul veya yayın izni değildir. Önceki görevlerin kapsam ve geçmişi korunur. Yeni kapsam ayrı bağlantılı görevler ve mevcut görev sahipliği protokolü ile işlenir.

## Görsel kabul (V01–V05)

Kurucunun paylaştığı beş 1536 × 864 tasarım kesin referanstır: V01 ana ekran açık dosya ekleme menüsü (Fotoğraflar, Kamera, Dosyalar, Drive, Dokümanlar); V02 ana ekran normal durumu (sol menü, Genel/Geliştirici modu, son sohbetler, Alaz seçimi, metalik G, üst bar); V03 Not Defteri (arama/etiketler, düzenleyici, görev listesi, seçili metin araçları, kaynaklar/notla sohbet); V04 Veri ve Ekonomi (gösterge kartları, zaman seçimi, grafik, haberler, AI yorum/sorgu); V05 Eklentiler (kategori/filtre, kartlar, ayrıntı/ayarlar, bağlantı testi). Görseller kurucuya ait kabul girdileridir; kamusal depoya izinsiz özel dosya kopyalama yok. Görsel karşılaştırma için kurucudan erişilebilir orijinaller istenir veya mevcut yetkili dosyalar kullanılır.

- Masaüstü 1536 × 864'te her referansın bileşen hiyerarşisi, konum, oran, renk, tipografi, logo, ikon ve durumları ayrı ekran görüntüsüyle karşılaştırılır. Önemli görsel sapmalar açıklanır ve düzeltilir; birebir kabul kurucunundur. Tablet ve telefon düzenleri ayrıca gerçek tarayıcı, dokunma, klavye ve taşma testlerinden geçer.
- Açık mod: temiz okunaklı yüzey, gereksiz gölge, parlama ve anlamsız gradyan yok; koyu mod: referanslardaki premium kurumsal görünüm. Kontrast, odak, menüler ve modal durumları iki temada test edilir.
- GÖKBÖRÜ metalik marka kimliği, doğru logolar, profesyonel giriş animasyonu, azaltılmış hareket tercihi ve tutarlı bileşenler. Ayarlar: kurumsal, şık, anlaşılır; ChatGPT seviyesinde kullanım kolaylığı, GÖKBÖRÜ'nün özgün arayüzü.

## İşlevsel kabul (F01–F10)

| Kimlik | Zorunlu kanıt |
|---|---|
| F01 | Google hesabı giriş/kayıt/oturum, çıkış, izin reddi ve oturum yenileme; Drive dosya seçme/okuma; Docs belge okuma ve yalnız onaylı izin kapsamındaki işlemler. Ayrı test hesabı; gerçek bağlantı ve izin kontrolü. |
| F02 | Kod Canvas: açılabilir şık kod kartları, okunabilir kod, kopyalama, hata durumu ve yeniden açma. PDF Canvas: şık açılabilir kart, ön izleme, indirme, doğru çok sayfalı rapor ve hata durumları. |
| F03 | Grafik: sayısal veri ile eksen/seri/etiket doğruluğu, gerçek PNG/uygun görsel çıktı, paylaşım/rapor aktarımı; PDF gerçek dosya açma, Türkçe karakter, tablo/grafik ve sayfa düzeni doğrulaması. |
| F04 | Not Defteri: oluşturma, düzenleme, kaydetme/yeniden açma, arama, etiket, kaynak ve notla sohbet; durumlar gerçek API/veri ile sınanır. |
| F05 | Kitaplık: yükleme, listeleme, erişim, indirme, düzenleme, sahiplik ve hata durumları. |
| F06 | Veri ve Ekonomi: TCMB EVDS/FRED ve yapılandırılmış kaynaklar; doğru seri, zaman aralığı, kaynak/tazelik, eksik/hatalı veri, grafik, not/PDF aktarımı. Örnek veri canlı veri gibi sunulmaz. |
| F07 | Eklentiler: etkin/pasif durum, kategori, bağlantı testi, izin ve hata yönetimi; gerçek bağlı servis testi ayrı. |
| F08 | Yalın, Alaz, Kün bağımsız açılır ve doğru yönlendirilir; D6 model filosu korunur; sessiz katman geçişi yok. Gerçek model yanıtı, akış, kesinti, zaman aşımı, hata ve yeniden deneme; dış sağlayıcı kesintisinde uygulama çökmez/veri kaybetmez. |
| F09 | Ses ve mikrofon, dosya ekleme, giriş animasyonu, ayarlar seçenekleri, tüm görünür etkileşimler: her buton gerçek işlev veya gerekçeli devre dışı durum; yetim buton yok. |
| F10 | D5 kota kararı korunur: kurucu %100 proje kotası (harici servis sınırları ayrı); misafir 10 Yalın/2 Alaz/Kün kilitli; kayıtlı kullanıcılar toplam ≤%35 kota (dolunca yalnız Yalın, Alaz/Kün kilit mesajı). Sunucu tarafında kimlik ve kota, eşzamanlılık, yenileme, aşım, hata ve kullanıcı izolasyonu doğrulanır. Kurucu ayrı yetkili hesap; sıradan kota uygulanmaz. |

## Yayın ve kabul kapıları

1. Tüm değişiklikler yetkili görev dalında, ayrı kopyada, kapsam ve revizyon ile; ana ve üretim dallarına doğrudan müdahale yok. Faz başına sınırlı kapsam ve bağımlılık denetimi.
2. AST_GUARD_OK, tüm JS node --check, tüm sözleşme testleri 0 failed/0 skipped; merkez için MEMORY_OK. Mekanik testler işlev veya görsel kabulü tek başına kanıtlamaz.
3. Gerçek izole tarayıcı ekran/etkileşim makbuzu; entegrasyonlar için ayrı test hedefi ve bütçe/izin; canlı bağlantı yoksa BLOCKED, sahte başarı yok. Üretimde veya gerçek kullanıcı verisinde deneme yok.
4. Bağımsız denetçi kesin SHA üzerinde kontrol eder; kurucu ekranları ve ürün işlevlerini ayrı onaylar. Yayın için ayrıca açık kurucu kararı. Eski kayıtlar ve kanıtlar korunur. 15 Ocak 2027 TÜKSEL hedefi kalite kapılarını kaldırmaz.

Durum: bu belge şartları kaydeder; bütün F/V maddeleri kanıtlanana kadar nihai ürün kabulü açık kalır. Var olan D5/D6 kararlarını değiştirmez.
