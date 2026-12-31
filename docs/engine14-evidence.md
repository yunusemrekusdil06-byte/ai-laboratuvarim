# Paket 14 · Katmanlar, istek güvenilirliği ve canlı ilerleme

30 Aralık 2026 · ENGINE-F08-14 · dexter · D12 F08, F09, F10. Kod tabanı f906423, önceki ortak kayıt 482d5d1. D5 ve D6 korunuyor. Bu kayıt canlı model kabulü, bağımsız inceleme veya yayın kararı değildir.

## 14-A · Motor ve kullanım

| Katman | Çalışma ilkesi | Denetim |
| --- | --- | --- |
| Yalın | Önce sonuç, kısa destek | Düşük çaba, en çok iki model adayı |
| Alaz | Gerekçe, varsayım, önemli alternatif ve sayı kontrolü | Orta çaba, en çok üç aday |
| Kün | Kısıtlar, karşı örnek, senaryolar, kanıt ve belirsizlik | Yalnız açıkça uygun görülen modeller, yüksek çaba, en çok üç aday |

- Yapılandırma envanteri korunur. Kün isteğinde en fazla Alaz düzeyinde sınıflandırılan GPT-OSS 120B, Flash-Lite ve tanınmayan modeller çağrı öncesi elenir. Mevcut izinli Kün seçenekleri görev ve sağlayıcıya bağlıdır. Yalnız Groq bulunan ortamda Kün kullanılamaz. Manuel model, görev zinciri, sıralama ve son gönderim kontrol edilir. Açık seçim kota nedeniyle elenirse başkasına sessizce geçilmez.
- Gemini 3 için seviye gönderilir. Derinlik ayarını reddeden sağlayıcıda bu ayar kaldırılarak tekrar yapılmaz. Kün sırasında sağlayıcının bildirdiği farklı model reddedilir. Bildirilmeyen model sürümü bağımsız doğrulanmış sayılmaz. Aynı model iki katmanda farklı çaba ayarıyla kullanılabilir.
- Kün’de 300 saniye analiz sınırı ve 310 saniye okuma zaman aşımı var. Bunlar her isteğin toplam süresi için garanti değildir. Yapay bekleme yok. Başarılı Alaz ve Kün yanıtları sekiz saniyeyi aştığı için arızalı sayılmaz. Sanal saat ile üç ardışık 270 saniyelik Kün yanıtı denendi.
- İki akış adaptöründe eksik son işareti, süre aşımı, bozuk çerçeve, kota ve çıktı sınırı denetlendi. Parça geldikten sonra kesintide ikinci modelin metni eklenmez. Veritabanındaki taslak kesildi veya başarısız olarak kapanır. Başarısız girişim hemen tekrarlanabilir. Aynı başarılı mesaj tekrar engeline tabidir.
- Dakikalık ve günlük sağlayıcı hakkı her HTTP girişiminden önce aynı kilit altında ayrılır. Bildirilen toplamla dakika hesabı düzeltilir. Başarısız çağrılar da sağlayıcının kapasitesini harcayabilir. Çıktı üretmeyen istekte kullanıcının hakkı iade edilir. Beklemedeki anahtarlar sıraya alınmaz. Kapasite hesabında aynı sağlayıcıdaki anahtarlar günlük hakkı çoğaltmaz.
- Model bazlı tahmini dolar tutarı için GOKBORU_USD_PER_MILLION değişkeni sağlayıcı/model kimliğini input ve output birim fiyatlarıyla eşler. Fiyat veya ölçüm eksikse tutar bilinmiyor olarak kalır. Gemini düşünme sayısı ayrıca eklenir. OpenAI uyumlu toplam çıktının içindeki düşünme sayısı tekrar eklenmez. Fiyatlar bu çalışmada yapılandırılmadı. Yan çağrılar, önbellek indirimleri, eksik kullanım bildirimleri ve hatalı çağrı ücretleri dahil gerçek fatura doğrulanmadı. Sayaçlar süreç içindedir. Sunucu yeniden başlatma ve çoklu süreçte kalıcı bütçe garantisi yok.

## 14-B · Tek satır

Gerçek olaylar konu hazırlama, araç seçimi, hafıza, kaynaklar, sağlayıcı etkinliği, yedek adayı ve yanıt yazımını bildirir. Gecikme göstergesi ayrıdır. Kalp atışı yorumları yeni iş gibi gösterilmez. Sınırlı Türkçe konu sözlüğü en çok iki etiketi seçer. Özel isim veya mesajın tamamı etikete kopyalanmaz. Eşleşme yoksa genel ifade kullanılır. Ham muhakeme alanları akışa, yeni mesaj kaydına veya arayüze yazılmaz. Geçmişte kayıtlı metin silinmedi. Yeni durum sinyali yoksa ekranda sahte adımlar üretilmez. Misafir Alaz hakkını kullanabilir, kota güncellemesi seçimi zorla değiştirmez.

## Kanıtlar ve açık kabul

- Hedefli testler 112 geçti, ayrıca 30 alt deneme. Yalıtılmış HTTP akışı, FastAPI TestClient, geçici SQLite, JSON/SSE, 15 katman-görev eşleşmesi, 64 istekli yarış, eksik akış, anahtar bekleme, maliyet ve kullanıcı hakkı denendi. Harici sağlayıcı yanıtları kontrollü test verisidir.
- python tests/contracts/test_engine14_ui.py ile Chromium üzerinde 1536×864, 768×1024, 390×844 ve 320×640, iki tema, 8/8. Akış parçaları gerçek tarayıcıya yerel ReadableStream ile verildi. Misafir Alaz, kota kilidi, tek satır, kapanış ve gizlilik kontrol edildi. Ana ekran geniş regresyonu 8/8. İlk paralel koşuda bir koyu masaüstü yeniden adlandırma kontrolü bekleyen istek sayısında durdu. Koyu seri aynı kodla ayrı çalıştırılınca geçti. Bu kesintinin nedeni doğrulanmadı.
- scripts/verify_live_models.py --dry-run bağlı anahtar bulamadı. scripts/verify_engine14.py ağsız denemesi üç yapılandırmayı seçti. Ayrı GEMINI deneme anahtarı olmadan canlı mod çağrı yapmadan durdu. Canlı dış servis, gerçek gecikme, maliyet ve uzman değerlendirmesi açık.
- Sonraki kabul için ayrı ortam ve onaylı bütçe ile GOKBORU_TEST_GEMINI_API_KEY üzerinden python scripts/verify_engine14.py --live kullanılabilir. Bu sınırlı prova yalnız Gemini içindir. Sonraki aşamada etkin diğer sağlayıcılar da ayrı sınanmalıdır. Anahtar ve ham yanıtlar depoya yazılmaz.
- Ortak iktisat sorusunun beklenen sonucu %10 gelir ve %20 fiyat artışında yaklaşık −%8,33 reel değişim, %8 fiyat artışında +%1,85. Yalın’da doğru kısa sonuç, Alaz’da basit farkın neden farklı olduğu, Kün’de ayrıca kişisel sepet varsayımı ve duyarlılık incelenmeli. Gerçek ürün kabulü için başka sorularla da kör değerlendirme gerekir.

## Kesinti sonrası doğrulama

İlk tam testte Faz 48 planlama hatası deneyi ikinci olayda taslağı hâlâ açık gördü. İlk ilerleme etiketi kayıt bildirimi ile birlikte üretiliyor ve HTTP katmanı bunu durum olayına çeviriyor. Böylece ilk kayıttan sonra planlama öncesine yeni bir duraklama eklenmiyor. Faz 46–50 ve Paket 14 testleri birlikte 86/86 geçti.

Ortak hafıza kayıt sırasında D13 kararıyla cef6db1 sürümüne ilerledi. Bu görev f906423 inceleme tabanında, 6.1.0 yapılandırmasında sınandı. D13 kapsamındaki dbdb372 model filosu ayrı daldadır. Bu çalışmadaki eski yapılandırma yeni filonun üzerine yazılmamalı. Birleştirme ve yeni filoyla canlı kabul yapılmadı.

## D13 uyumu · ENGINE-F08-14-D13 · 30 Aralık 2026

Önceki 6.1.0 sonuçları yukarıda korunuyor. Bu inceleme 800bea9 üzerine dbdb3726d6f6177203d3644ff87393c59e3d79fd listesini uygular. 6.2.0 sürümündeki 15 sağlayıcı ve 3 × 5 görev zinciri kaynak ile eşleşiyor. Paket 14 katman açıklamaları ve Kün için 300 saniye düşünme, 310 saniye okuma sınırı korundu. Bu süreler kalite veya tamamlanma süresi garantisi vermez.

- Salt liste ve D13 kurtarma testleri aktarıldığında 5 kontrol başarısızdı. Eski tek model varsayımı deneme aracını da durdurdu. Yeni testler NVIDIA kapasitesini, Kün dışındaki hafif modelleri, GLM yedeğini ve ayrı yüksek analiz isteklerini sınar. Gemma için bu bağdaştırıcı düşünme seviyesi gönderemediğinden üst sınır Alaz. Hız puanı ölçülmüş süre değildir.
- Google belgelerindeki gemini-helium API kimliği, D13 içindeki gemini-4-helium etiketi için kullanılır. Maliyet tarifesi API kimliğini kullanır. Kün yüksek analiz düzeyini ister. OpenRouter analiz düzeyini alır, özel muhakeme metni istenmez. Kaynaklar [Google](https://aistudio.google.com/docs/whats-new-gemini-helium) ve [OpenRouter](https://openrouter.ai/docs/guides/best-practices/reasoning-tokens).
- python3 scripts/verify_engine14.py --provider gemini varsayılan olarak ağsız çalışır. nvidia, openrouter ve groq da desteklenir. --tier kun ile tek katman seçilebilir. Groq bu provada yalnız Yalın ve Alaz için tanımlı. Ayrı test ortamında --live yalnız GOKBORU_TEST_<SAĞLAYICI>_API_KEY ile çalışır. Katman başına tek model, tek deneme ve sırasıyla 256, 1024, 4096 çıktı token sınırı uygulanır. Eksik veya tutarsız model kimliğinde sonraki çağrı durur. Parasal tavan uygulanmaz. Tarife veya sayaç yoksa ücret bilinmez.
- Hedefli 113 test ve 30 alt deneme geçti. Dört sağlayıcının toplam 11 deneme rotası kontrollü yanıtlarla doğrulandı. Chromium tek satır testi iki tema ve dört genişlikte 8/8 geçti. Dış API çağrısı yapılmadı. Gerçek kimlik, gecikme, fatura ve kör yanıt kalitesi kabulü açık. Üretim veya birleştirme işlemi yok.

## 30 Aralık 2026 · Paket 14 canlı karşılaştırması

8e21e4c üzerinde ayrı Codespaces kopyası, tek iktisat sorusu, rota başına tek deneme. Yalnızca son iki çağrıda deneme tavanı bellekte değiştirildi. Aşağıdaki sonuçlar aktarım ve model kimliği içindir. Yanıt kalitesi, fatura ve tekrarlanabilirlik henüz değerlendirilmedi.

| Sağlayıcı | Katman | Tavan | HTTP | Kimlik | Sonuç |
|---|---|---:|---:|---|---|
| Gemini | Yalın | 256 | 403 | yok | Erişim reddi, nedeni belirsiz |
| NVIDIA | Yalın | 256 | 200 | eşleşti | Uzunluk sınırı |
| Groq | Alaz | 1024 | 200 | eşleşti | Uzunluk sınırı |
| NVIDIA | Kün | 4096 | 200 | eşleşti | Normal bitiş |
| Groq | Yalın | 256 | 200 | eşleşti | Uzunluk sınırı |
| NVIDIA | Alaz | 1024 | 200 | eşleşti | Metin ve bitiş doğrulanamadı |
| Groq | Yalın | 1024 | 200 | eşleşti | Normal bitiş |
| Groq | Alaz | 2048 | 200 | eşleşti | Normal bitiş |

Bu sürümde sadece Groq deneme tavanları değişti. Diğer denemelerde eski tavanlar geçerlidir. Ürün sınırları değişmedi. Test paketi harici HTTPX aktarımı kapatılarak çalıştırıldı. İlk iki tam koşu beklenmedik OpenRouter bağlantı girişimi nedeniyle durduruldu. Bu girişimin kaynağı ayrıca incelenmeli.

## 30 Aralık 2026 · Rota ve süre denetimi

3527b6d tabanında bağımsız Codespaces kopyası. Kontrollü değişkenler yalnızca deneme işleminde değiştirildi. Aynı iktisat sorusu kullanıldı. Tek başarılı ölçüm sürekli erişilebilirlik veya içerik kalitesi kanıtı değildir.

| Rota | Çıktı tavanı | Sonuç |
|---|---:|---|
| Gemini Yalın, Vertex | 256 | 403 SERVICE_DISABLED |
| NVIDIA Alaz | 2048 | HTTP 200, model eşleşti, 22 saniyede yerel 499 |
| NVIDIA Yalın | 1024 | Normal bitiş, 10,6 s |
| Gemini Yalın, standart | 256 | 503 |
| NVIDIA Alaz, kısa cevap isteği | 2048 | 22 saniyede yerel 499 |
| Gemini Yalın, standart | 1024 | Normal bitiş, 1,1 s |
| NVIDIA Alaz, 50 s düşünme sınırı | 2048 | Uzunluk sınırı, 36,1 s |
| NVIDIA Alaz, 50 s düşünme sınırı | 4096 | Normal bitiş, toplam 71,2 s |

GEMINI_API_KEY ile standart servis önce gelir. GOOGLE_CLOUD_API_KEY için önceki sıra korunur. 503 ile çıktı tavanı arasında nedensellik kurulamaz. NVIDIA ve Gemini Yalın denemeleri 1024 token kullanır. Uzatılmış seçenek sadece --provider nvidia --tier alaz --extended ile çalışır. Normal Alaz sınırları değişmedi. Düşünme sınırı toplam yanıt süresini kapsamaz.

Beklenmedik OpenRouter girişimi test_tier_pool_isolation.py içindeki yedek yönlendirme testine kadar izlendi. Gerçek aktarımı engelleyen HTTPX denetimiyle tekrarlandı. Ayrı inceleme kaydı be3f310b8c3ba843e68d2a1e3af014ed9181f7fd üzerinde tüm sağlayıcılar taklit edildiğinde girişim gözlenmedi. Bu düzeltme ana görev dalına henüz alınmadı.

## 30 Aralık 2026 · Sayısal işaret ve süre ölçümü

214c3db üzerinde ayrı Codespaces kopyasında sekiz tekil çağrı yapıldı. İlk altı çağrı iki tur, son ikisi ayrı Yalın denemesidir. Otomatik yedek geçiş ölçülmedi. Ham yanıtlar saklanmadı. Bu sürümde aynı işaretler scripts/verify_engine14.py betiğinin --metrics-only seçeneğiyle alınabilir.

Referans hesap (1,10 / 1,20 − 1) × 100 = −%8,33. Basit fark −10 yüzde puandır. Kişisel sepette (1,10 / 1,08 − 1) × 100 = +%1,85.

| Katman ve sağlayıcı | Tur | İlk metin (s) | Toplam (s) | Karakter | İşaretler |
|---|---:|---:|---:|---:|---|
| Yalın Gemini | 1 | 5,29 | 6,02 | 576 | 111111 |
| Alaz Groq | 1 | 0,94 | 2,85 | 3271 | 111111 |
| Kün NVIDIA | 1 | 1,12 | 6,64 | 2847 | 111111 |
| Yalın Gemini | 2 | — | 0,271 | — | HTTP 503 |
| Alaz Groq | 2 | 1,06 | 2,90 | 3208 | 111111 |
| Kün NVIDIA | 2 | 1,70 | 7,79 | 3176 | 111101 |
| Yalın Groq | ek | — | 2,282 | — | HTTP 200, çıktı sınırı |
| Yalın NVIDIA | ek | 0,29 | 10,69 | 547 | 001100 |

Sırasıyla 8,33 ve 1,85 büyüklükleri, kayıp, kazanç, basit fark ve oran kalıpları arandı. 1 eşleşmedir. İşaretler sayılarla yönleri ilişkilendirmez. Başka yazım biçimleri gözden kaçabilir. Tamamlanan 6 yanıttan 5'inde iki sayı da bulundu. İçeriğin bütünü ve kararlılık için kabul verilmedi.

Test izolasyonu ile 214c3db birlikte c82ca62aa9aeb085ef40e0dc2ee56c3a1173284d inceleme kaydında doğrulandı. Test dosyası görev kapsamı dışında olduğundan ayrı dalda tutuldu. Çalışma dalında dış HTTP aktarımı kapalı tutulmalıdır.

## Paket 14 · Yalın yedek seçimi ve kota teşhisi

321081a tabanında dış API kullanmadan ilk beş senaryo başarısız oldu. İki Gemini modeli art arda yer aldığında ilk modelden gelen 429 veya 503 sonrası aynı anahtar havuzuna bağlı ikinci model iki denemelik sınırı tüketebiliyordu. Tüm denemeler 429 döndürdüğünde son hata da 503 olarak aktarılıyordu.

Yeni seçim yetkili ve uygun modeller arasından yapılır. Yalın için ilk seçim korunur. Otomatik seçimde tüm anahtarları beklemede olan havuzlar atlanır. İlk yedek için farklı, kullanılabilir bir sağlayıcı tercih edilir. Bu, ayrı bir kota garantisi değildir. İkinci denemeden önce havuz tekrar kontrol edilir. Kısmi metinden sonra model değiştirilmez. Bütün girişimler 429 ise yönlendirici 429 bildirir. Karışık başarısızlıklar 503 olarak kalır.

Sekiz çevrimdışı senaryo geçti. 429 ve 503, beklemede olan veya kullanılabilir yedek, ortak havuzun beklemeye geçmesi, iki kota reddi, karışık hata ve yarım yanıt sınandı. Önceki tekil canlı ölçümün 503 kodu doğrudan HTTP katmanından alındı. EconChess ile kota ortaklığı ve o hatanın nedeni bu deneyle doğrulanamaz. Yeni sağlayıcı çağrısı yapılmadı.

## Paket 14 · Gerçek yedeklerle kontrollü geçiş

220e5da sürümünün ayrı Codespaces kopyasında Yalın ekonomi zinciri iki Gemini modeli ve bir gerçek yedekle sınırlandı. Birincil Gemini Flash Lite seçildi. Aday başına tek deneme ve 1536 çıktı token tavanı kullanıldı. İlk dört yedek ölçümünde birincil sağlayıcının hata durumu yerel olarak üretildi. Birincil başarı kontrolünde Gemini gerçekti. İlk Groq komutunun çıktısı doğrulanamadığından sadece sonucu okunan tekrar sayıldı.

| Birincil | Gerçek yanıt | Geçiş | Süre | Aranan ifade |
|---|---|---:|---:|---|
| Simüle 503 | NVIDIA 200 | 1 | 1,39 s | 8,33 bulunmadı |
| Simüle 429 | Groq 200 | 1 | 0,25 s | 8,33 bulundu |
| Gerçek Gemini 200 | Gemini 200 | 0 | 0,53 s | 8,33 bulundu |
| Simüle 503 | NVIDIA 200 | 1 | 0,55 s | Negatif 8,33 eşleşmedi |
| Simüle 503 | Groq 200 | 1 | 1,24 s | Negatif 8,33 eşleşti |

Soru gelirde %10 ve fiyatlarda %20 artış için reel değişimdi. Son iki ölçüm yalnız işaretli yüzde istedi. Her doğrulanmış koşuda katman, seçilen sağlayıcı, deneme sayısı, bildirilen kimliğin varlığı ve geçiş sayısı kontrol edildi. Doğal kesinti ve genel başarı oranı ölçülmedi. Ham metin saklanmadığı için eşleşmeyen yanıtların matematiksel doğruluğu belirsiz.

Yeni --metrics-only çıktısında signs alanı açık işaretleri iki sepet için ayrı sınıflandırır. match beklenen, opposite ters, conflict iki yön bir arada, unknown ise açık işaret bulunmadı anlamındadır. İfade eşleşmesi bağlamın doğruluğunu garanti etmez.

## Paket 14 · Sepete göre sayısal doğrulama

Yeni isteğe bağlı --econ-case denetimi --tier ile tek katman kullanır. Varsayılan çalışma ağsızdır. Örnek komut `python scripts/verify_engine14.py --tier yalin --provider gemini --econ-case student`. Gerçek model çağrısı ayrıca --live ve ayrı deneme anahtarı gerektirir. Bir koşuda bir vaka vardır. Mevcut normal sohbet akışı değişmez.

Referans reel değişim yüzde olarak 100 × (gelir değişimi − fiyat değişimi) / (100 + fiyat değişimi) formülüyle iki ondalığa yuvarlanır. Basit fark gelir ve genel fiyat değişim oranlarının yüzde puan farkıdır.

| Vaka | Gelir | Genel fiyat | Kişisel fiyat | Genel reel | Kişisel reel | Basit fark |
|---|---:|---:|---:|---:|---:|---:|
| student | %10 | %20 | %8 | −%8,33 | +%1,85 | −10,00 |
| equal | %12 | %12 | %25 | %0,00 | −%10,40 | 0,00 |
| deflation | %0 | −%4 | %5 | +%4,17 | −%4,76 | +4,00 |

JSON alanları genel, kisisel ve fark olarak sabittir. Açık işaretli iki ondalık değerler karşılaştırılır. pass üç alanın da doğru olduğunu, wrong biçime uygun en az bir yanlış değeri, format ise değerlendirilemeyen yapıyı gösterir. Son iki durumda çıkış kodu 2 olur. Taşıma hatası ayrı değerlendirilir. Ham metin ve kullanım gövdesi yazdırılmaz.

19 yeni çevrimdışı testte doğru sonuçlar, yer değiştiren sepetler, ters işaret, eksik veya yinelenen alanlar ve taklit akışlar sınandı. Önceki serbest yanıtlar bu biçimle geriye dönük puanlanmadı. Bu sonuçlar model doğruluğu ölçümü değildir.

### Rev 10 — Yerel reel gelir hesabı
Örnek istek “Reel alım gücünü hesapla: gelir %12, genel sepet %12, kişisel sepet %25”.
Aynı dönem için genel değişim %0,00 ve kişisel değişim −%10,40 olmalı.
Oranlar ayrı hesaplanır ve sonuç iki basamağa yuvarlanır. Eksik ve ek görevli
istekler normal akışa bırakılır. Sağlayıcı ölçümleri doğrudan yönlendiriciyi
çağırır. Yerel sonuçlar canlı model başarısı sayılmaz.
Sohbet bağlantısı yalnız entegrasyon dalında, otomatik modelle hızlı veya derin
modda, belgesiz ve deftersiz istekte etkin. Yerel hesap için otomatik başlık
sabit ve otomatik hafıza çıkarımı kapalıdır. Standart sohbet kaydı korunur.

### Rev 11 — Yapılandırılmış yanıt deneyi
Önceki denemede sistem açıklama isterken kullanıcı yalnız JSON istiyordu.
structured-v2 açık JSON taleplerinde anlatım yönergesini değiştirir.
İki sepetli reel gelir sorusunda formül verilir, referans sonuç verilmez.
Vaka girdileri ve katı puanlama aynı kaldı. Önceki sürümle fark hem yönerge
hem soru anlatımı içerir. Bu deney yardımsız model aritmetiğini ölçmez.

### Rev 11 ek doğrulama — 31 Aralık 2026
Canlı entegrasyon 1bb9319a9d35197f7b7133c18de88cc08c9cdcf9. Her hücre tek
çağrı. Sıra eşitlik, öğrenci, deflasyon. 429 sonrasında Gemini durdu.
Yedekler aynı katmanda ayrı çalıştırıldı, otomatik geçiş sınanmadı.

| Katman | Sağlayıcı | Eşitlik | Öğrenci | Deflasyon |
|---|---|---|---|---|
| Yalın | Gemini | HTTP 429 | — | — |
| Yalın | Groq | format | wrong 101 | format |
| Yalın | NVIDIA | wrong 000 | wrong 000 | format |
| Alaz | Groq | pass | pass | pass |
| Kün | NVIDIA | pass | pass | pass |

101 yalnız kişisel alan yanlış, 000 üç alan yanlış. Biçim reddinde aritmetik
puanlanmadı. Tek tur genelleme için yeterli değil. Kota sebebi bilinmiyor.
Ardından yerel hesap için sabit JSON seçeneği eklendi. Örnek istek
“JSON: Reel alım gücünü hesapla: gelir %12, genel sepet %12, kişisel sepet %25”.
genel ve kisisel reel yüzde, fark genel sepet için yüzde puan. Kişisel oran
yoksa kisisel atlanır. Geçersiz endeksler invalid_rate hatası verir.
Bu kısa komut çevrimdışı sınandı. Canlı deneme metni yerel hesaba yönlenmez.

### Rev 12 — Yalın yedek geçişi
`python scripts/verify_engine14.py --tier yalin --yalin-fallback --econ-case growth`
ağsız ön kontrol yapar. --live ile Gemini ilk adaydır. Gerçek yönlendirici
gerekirse Groq'a geçebilir. İki hizmette de yalnız Yalın modeli ve tek anahtar
kullanılır. Başarı ölçütleri ayrı tutulur. primary geçiş gerekmediğini, backup
ikinci modelin kimliği ve akış sonunun doğrulandığını belirtir. economics üç alanı
ayrıca sınar. Yanlış içerik yedek çağrısı başlatmaz. Bu deney varsayılan sıralamayı
ve sınırsız sağlayıcı havuzunu ölçmez. Her çalışma yeni süreç kullanır.
Yeni vakalar growth (26,20,5) ve contraction (-10,-20,0) için beklenen üçlüler
(+5.00,+20.00,+6.00) ve (+12.50,-10.00,+10.00).

Canlı 4339a5794962421c3051a92a730f7f57e509a448 sürümünde growth için
Gemini 429 sonrası Groq otomatik seçildi. Yalın katmanında kalındı. Sadece
basit fark doğruydu (001). Gemini yeniden çağrılmadı. Alaz Groq ve Kün NVIDIA
iki vakada da 111 aldı. Altı sağlayıcı çağrısı ve beş soru ölçümü yapıldı.
Sonrasında doğal dilde her oranın yönünü ayrı okuyan yerel yol genişletildi.
Örnek soru “Gelirim %10 düştü, fiyatlar %20 azaldı, kişisel sepetim değişmedi.
Alım gücüm nasıl değişti?” Genel sonuç +%12,50, kişisel sonuç −%10,00.
Bu yolun testi çevrimdışıdır. Serbest biçimli model doğruluğu ayrı tutulur.

### Rev 13 — Genel görevlerde kısa tarama
`python scripts/verify_engine14.py --general-form a --tier yalin --provider groq`
ağsız ön kontrol yapar. --live tek sağlayıcıya tek istek gönderir. a ve b
formlarında mantık, Türkçe yazım, Python çıktısı ve araştırma yorumu sırasıyla
puanlanır. Yanıt dört harften oluşan bir JSON dizisidir. Biçim reddi ayrı
kaydedilir, ham metin yazılmaz. Her alanda iki çoktan seçmeli madde vardır.
Bu tarama serbest metin, program üretimi veya genel akademik yeterlilik ölçmez.

### Rev 14 — Açık uçlu görevler
--open-case reasoning genel görev zincirini kullanır. Değerlendirmede burs
durumunun belirlenememesi, kayıtlı bir burssuz öğrenci örneği, anketten
nedensellik çıkarılamaması, alternatif açıklama ve dört cümle sınırı ayrı
incelenir. --metrics-only yanıtı gizler. Serbest metne otomatik geçer puan verilmez.
--open-case code kod zincirinde tek aritmetik ifade ister. İfade çalıştırılmadan
sınırlı sözdizimi ağacıyla 20 bilet hesabı kontrol edilir. Bu test genel programlama
becerisini kanıtlamaz. Her deneme tek katman ve tek sağlayıcı kullanır.
Entegrasyonda Yalın'ın serbest metin talimatına karşı örnek kontrolü eklendi.
Önceki JSON seçmeli formuyla doğrudan öncesi ve sonrası karşılaştırması yapılamaz.

### Rev 15 — Kün araştırma yorumu
Önceki üç denemede gözlemsel bulgunun sınırlılığı açıklanıp son cümlede
desteksiz bir hüküm kurulmuştu. Tanınan araştırma sorularında Kün'ün genel
öneri talimatı yerine araştırma tasarımına göre sonuç kurma talimatı kullanılır.
Yalın, Alaz ve açık JSON taleplerinin davranışı korunur.
--tier kun --provider nvidia --open-case commute komutuna --baseline eklenince
eski talimat kullanılır. Canlı çağrı ayrıca --live gerektirir. reasoning eski
soru, commute ve tutoring yeni gözlemsel örnekler, trial rastgele atamalı
kontroldür. Gözlemsel sorularda desteksiz yön veya sıfır etki iddiası,
deneyde +6 puanlık tahminin atlanması veya kesinlik iddiası başarısızlıktır.
İstenen örnek ve cümle sınırı ayrıca değerlendirilir. Tekrar sayısı bir olduğundan
sonuçlar genel başarı oranı olarak kullanılamaz.

### Rev 16 — Sohbet geçmişinde düzeltmeler
--open-case context sentetik geçmişle tek çağrı yapar. İzmir ve Mavi korunmalı,
cuma ve Çınar kullanılmalı. Yarım yanıtın yanlış değerleri aktarılmamalı.
Entegrasyon testinde gerçek sohbet hazırlığı ve taklit taşıma, canlı ölçümde
aynı geçmiş işlevi ve gerçek taşıma kullanılır. Üretim verisi kullanılmaz.
Geçmiş bütçesi önceki yaklaşık üç karakter ölçüsüne dayanır. Sınırı aşan bir
iletinin başı ve sonu saklanır. Orta kısım ve eski turlar kaybolabilir.
