# Ortak hafıza · işletim rehberi

**Başlangıç** · [HANDOFF](../HANDOFF.md) → [Görevler](../TASK_LEDGER.md) → görev JSON'u → hedef dalın AGENTS.md dosyası. Tek koordinatör güvenilen ayrı bir merkez kopyasında çalışır. Diğer ajanlar sonuçlarını bu koordinatöre verir. Bir görevin READY olması uygulama yetkisi vermez. Kod tabanı görevdeki base değeridir. İki farklı dizin ve ayrı Git geçmişi kullan. Çalışan uygulama, kullanıcı verisi ve üretim bağlantıları bu dizinlere taşınmaz.

## Kurulum ve önkoşullar

Git yazma yetkisi bulunan, Linux üzerinde çalışan bir koordinatör gerekir. origin yalnız bu projenin GitHub HTTPS veya SSH adresidir. Her iki kopyada Python 3.12, requirements.txt, pytest, PyYAML, reportlab, Node 22 ve gerekirse ortamın HTTP taşıma bağımlılıkları kurulu olmalı. Git kimliği ve erişim işletim ortamından sağlanır. Yalnız güvenilen kod, temiz test ortamı ve kamuya uygun dosyalar kullanılabilir. Bu yardımcı çalıştığı kullanıcının yetkilerine sahiptir, bir işlem izolasyonu hizmeti değildir.

Aşağıdaki örnek yalnız ayrıca yetki verilen UI-MD-01 deneyi içindir. Önce iki temiz kopya hazırla. Merkez kopyasında komutları çalıştır. Çıktıdaki ve uzaktaki gerçek revizyonlara göre sonraki sayıları güncelle.

```bash
git clone --branch review/project-memory --single-branch https://github.com/yunusemrekusdil06-byte/ai-laboratuvarim.git hub
git clone --branch review/gokboru-rc3-dec27 https://github.com/yunusemrekusdil06-byte/ai-laboratuvarim.git worker
cd hub
python3 scripts/project_memory.py check
python3 scripts/project_memory.py claim UI-MD-01 --actor dexter --rev 0
git -C ../worker switch -c review/work/UI-MD-01/dexter-1 0df3306548794d33252c79ded10511e785a3d43f
python3 scripts/project_memory.py checkpoint UI-MD-01 --actor dexter --rev 1 --work ../worker --watch
```

İşçi yalnız onaylı dosyanın farkını inceler ve tam yoluyla git add yapar. İzleyici hemen ve ardından 300 saniye arayla kontrol eder. Hazırlanmamış farklarda bekler. Önemli adımda beklemeden göndermek için izleyiciyi durdur ve aynı checkpoint komutunu güncel revizyonla --watch olmadan çalıştır. Değişiklik yoksa yeni kayıt üretilmez. Oturum kapanırsa bağımsız çalışan bir sunucu yoktur. Codespace durunca izleyici de durur. Yalnız uzak SHA başka bilgisayarda garantilidir.

## Durumlar ve devir

- claim yalnız READY veya INTERRUPTED görevleri ayırır. Eski işçiyi önce durdur, eski dalı ve yerel farkları uzlaştır. Koordinatör önceki neslin uzak dal ucunu kayıtlı SHA ile karşılaştırır; kayıt dışı gönderim varsa yeni nesli ayırmaz. Yerel/uzak işlem yarışını önlemek için eski işçinin gerçekten durdurulması zorunludur. Yeni nesil önceki uzak SHA'dan başlar. Dosya/arayüz çakışması veya tamamlanmamış bağımlılık işlemi durdurur.
- checkpoint izinli, hazırlanmış metin dosyalarını kontrol eder. Silme ve kapsam dışı dosya göndermez. Kod ve merkez için ayrı kapılar çalışır. Yeni dal veya normal hızlı ileri gönderim yapılır. CI sonucunu GitHub üzerinde ayrıca incele.
- pause ile sahibin yetkili devri başlar. review ile iş incelemeye alınır. Sahip henüz VERIFIED olmamış REVIEW adayını yeni hata/ek çalışma nedeniyle `withdraw` ile geri çekebilir (REVIEW → INTERRUPTED); uzak uç kayıtlı yeşil SHA ile aynı olmalı, eski kanıt ve olaylar korunur, inceleyen atanmaz, kabul verilmez. Geri çekme gönderim kesintisinde aynı revizyon/aktör ile kurtarılır ve uzak uç yeniden doğrulanır. Yeniden aday için claim veya bağlantılı görev gerekir. verify için farklı bir denetçi ve aynı SHA'da temiz --work kopyası gerekir. reopen yeniden çalışma ister. Her işlem görev, --actor ve --rev alır. Takma ad kimlik doğrulaması sağlamaz. Yetkiyi koordinatör ve GitHub sorumlusu denetler. Kurucu kabulü ve yayın komutu yoktur.
- Yeni iş için onaylı koordinatör ayrı incelemede tasks ve events altındaki 00000 başlangıç kaydını birlikte ekler, views(tasks()) ile görünümleri yeniler ve tüm kapıları çalıştırır. BLOCKED durumunun açılması, kapsam ve kabul değişikliği ayrıca incelenir. Geçmiş olayları değiştirme. Mevcut sürüm kapsam değişikliğini yeni bağlantılı görevle takip eder.
- Geçmiş 70 satır legacy-index.json ile kaynak ve sıra numarasına bağlanır. original boşsa ref kullanılır. HIST-038-RC2-LOCAL iki kaynakta korunur. Yeni ders için yalnız gokboru/engineering_ledger/events.jsonl kullanılır.

## Kesinti ve hata

Geçici ağ hatasında izleyici kilidi bırakarak 15, 30, 60, 120 saniye ve en çok 300 saniye aralıkla tekrar dener. Kalıcı doğrulama/çatışma hatasında durur. Aynı yerel kopyayı sakla. Kod gitmiş, merkez temiz kalmışsa aynı revizyonla checkpoint çağrısını tekrarla. Tek ebeveyn, mesaj, yollar ve uzak uç uyuşursa yeniden ölçüm yapar, yeni kod commit'i üretmez. Gönderilmemiş yerel commit için ayrıca aynı kopyadaki doğrulama işareti gerekir.

Merkez gönderimi kesilirse aynı komutu, aynı aktör ve eski revizyon ile tekrar çağır. Yalnız aynı yerel doğrulama işareti, tek ebeveyn, tam olay kimliği, izinli yollar ve uzak uç eşleşirse eksik gönderim tekrar ölçülerek tamamlanır; uzak zaten aynı SHA ise aynı revizyon döner, yeni olay yazılmaz. Diğer talepler veya uzak çatışma reddedilir. Merkez kirliyse otomatik yeniden yazım durur. Önce git status, git log, git diff --cached ve git ls-remote ile karşılaştır. Yalnız eksik merkez gönderiminde son uzak ucun yerel commit'in doğrudan ebeveyni olduğunu doğrula, check ve AGENTS.md kontrollerini tekrarla. Sonra sadece review/project-memory dalına normal gönderim yap. Çatışmada eski kopyayı koru, temiz bir kopyada iş kimliğini uzlaştır. Zorla gönderme, sıfırlama veya otomatik birleştirme yok.

Yerel doğrulama için python3 -m pytest tests/contracts/test_project_memory.py -q komutu geçici yerel Git depolarında merkez gönderimi öncesi/sonrası kesinti, eski nesil gönderimi ve bekleme kilidi dahil senaryolar çalıştırır. İç içe test döngüsünü önlemek için yalnız iç test kapısı ve geçici uzak adres kontrolü testte taklit edilir. Tam uygulama kontrolü ayrıca koşar.
