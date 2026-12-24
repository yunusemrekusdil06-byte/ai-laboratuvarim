# Gökbörü Çoklu Ajan Otomasyon Mimarisi — Pilot Durumu

**Durum:** Tasarım ve sentetik görev pilotu; üretim kodu yazdırma kapalı.  
**Kapsam:** Gökbörü deposunda kontrollü geliştirme işleri. EconChess ve ÜRET-EM bu akışa katılmaz.

## Amaç

Codex ve resmî Antigravity CLI gibi doğrulanmış araçlara sınırlı görev vermek; her işi sabit bir inceleme dalında yürütmek; sağlayıcının “başarılı” mesajı yerine diff, test ve bağımsız inceleme kanıtı aramak. Son kabul Yunus Bey'dedir.

## Görev akışı

1. CEO onaylı görev kaydı; sabit taban commit'i, model kimliği, eylem, izinli yollar, kabul testleri, süre ve digest içerir.
2. Köprü issue durumunu ve gövde digest'ini doğrular; görev kilidini alır ve tekrar oynatmayı reddeder.
3. Kota ölçümü taze ve eksiksiz olmalıdır. İki pencerenin düşük olanı kullanılır. Ölçüm yoksa, süresi geçmişse, model/bucket eşleşmiyorsa veya ücretli ek kredi ayarı doğrulanmamışsa işçi başlamaz.
4. Kalıcı defter tek işi rezerve eder. Görev sabit commit'ten oluşturulan izole inceleme çalışma alanında çalışır. Üretim anahtarı, gerçek DB, WAL/SHM, stash ve kullanıcının takip dışı dosyaları bu alana girmez.
5. Sağlayıcı adaptörü sabit komut/argüman, asgari ortam değişkeni, stdin kapalı, çıktı boyutu sınırı, zaman aşımı ve süreç grubu sonlandırması uygular. Issue metni shell komutuna çevrilmez.
6. İşçi tamamlandığını bildirdiğinde süreç çıkışı doğrulanır. Yanıt şeması ve değişen yol allowlist'i denetlenir. Testler ayrı izole ortamda çalıştırılır. Sağlayıcı öz değerlendirmesi test/inceleme kanıtı sayılmaz.
7. Ayrı denetleyici diff ve test kanıtını inceler. Sonuç yalnızca yeni PR olarak sunulur. Zorunlu CI ve CEO kabulü gelmeden ana dala alınmaz.

## Kayıt durumları

\`pending → reserved → passed/failed/blocked\` sentetik pilotun mevcut durumlarıdır. Gerçek kod görevi için ayrıca \`worker_exited\`, \`tests_passed\`, \`review_passed\` ve \`awaiting_ceo\` kayıtları gerekir. Süreç çıkışından emin olunamıyorsa kayıt \`reserved\` kalır; ikinci işçi başlatılmaz ve otomatik retry yapılmaz.

## Şu an doğrulananlar

- \`task_budget.py\`: taze kota snapshot'ı, model grubu eşleştirmesi ve rezerv eşikleri için fail-closed karar.
- \`task_controller.py\` + \`task_ledger.py\`: onay digest'i, sabit taban, tek rezervasyon ve yeniden oynatma engeli.
- \`synthetic_task_runner.py\`: model veya ağ kullanmadan örnek görevin deterministik tamamlanması.
- \`approved_task_dispatch.py\`: defter rezervasyonundan worker arayüzüne sentetik JSON aktarımı ve yanıt doğrulaması. Gerçek sağlayıcı adaptörü değildir.
- \`task_bridge.py\`: GitHub issue onayı/receipt ve izole Codex okuma smoke'u. Bu dalda mevcut; yeni gate ile henüz birleştirilmiş değildir.

## Üretim işçisine açılmadan önce gerekenler

- Codex ve AGY için gerçek sağlayıcı adapter'larının ayrı ayrı sınırlandırılmış çalışma alanında süreç ömrü, timeout, çıktı maskesi, ağ/erişim kapsamı ve Git diff allowlist testleri.
- Issue onayının görev kapsamı, model, taban SHA, dosyalar ve test komutlarını kapsaması; yalnız digest onayının yeterli sayılmaması.
- Kalıcı defter ile \`task_bridge.py\` ve \`quota_probe.py\` arasında taze ölçümden rezervasyona kadar tek yürütme yolu.
- Bilinmeyen/yarıda kesilmiş worker süreci için çıkış kanıtına bağlı güvenli kurtarma işlemi.
- Gerçek sağlayıcıyla yalnız sentetik okuma smoke'u; ardından kasıtlı olumsuz testler ve bağımsız inceleme.
- CI zorunlu kontrollerinin kurulup dal korumasında etkinleştirilmesi.

## Sağlayıcı ve kota kuralları

- ChatGPT Plus/Pro aboneliği kendi başına OpenAI API kredisi veya limitsiz API erişimi değildir. OpenAI işleri yalnızca resmi Codex CLI/oturum arayüzü ve ölçülebilen kotayla yürütülür.
- Gemini/Claude için yalnızca resmi Antigravity CLI'da kanıtlanan özellikler kullanılır. Gemini Görevler arayüzü veya Claude web uygulaması için doğrulanmış otomasyon yolu yoksa, bunlar canlı worker sayılmaz.
- Gemini ve Claude/GPT kota havuzları ayrı izlenir; her bir sağlayıcı için haftalık ve beş saatlik pencerenin düşük değeri geçerli olur. Bu dalda görülen son ölçüm Gemini haftalık %3, Claude/GPT haftalık %0 idi; bu ölçüm zamanı dışında geçerli kabul edilmez.
- Bu oturumda Yunus Bey OpenAI rezerv frenini bir defaya mahsus kaldırdı. Bu istisna AGY kotasını değiştirmez ve depo politikasını kalıcı olarak değiştirmez.
- API anahtarlarını ve abonelik oturumlarını başka sağlayıcıya aktarma, tarayıcı profili/şifre paylaşımı veya gizli kimlik bilgisi çıkarımı yapılmaz.

## Geri alma ve kabul

Bu inceleme dalını kullanmayı bırakmak için yalnızca dalı kapatmak yeterlidir; \`main\` ve \`rescue/v1-clean\` değiştirilmedi. Birleştirme öncesi inceleyici şu kanıtları ister: sabit commit, tam değişen dosya listesi, test komutu/çıkış kodu, olumsuz senaryolar, süreç çıkış kanıtı, sır tarama sonucu ve bağımsız inceleme. Başarı iddiası yalnızca ölçülen kapsam için yazılır.
