# Gökbörü · buradan başla

İnceleme tabanı [RC3](https://github.com/yunusemrekusdil06-byte/ai-laboratuvarim/tree/0df3306548794d33252c79ded10511e785a3d43f). Yayın onayı bekliyor.

[İşleyiş](memory/README.md) · [Görevler](TASK_LEDGER.md) · [Ürün](PROJECT_CONTEXT.md) · [Testler](TEST_REGISTRY.md) · [Kararlar](DECISIONS.md) · [Riskler](KNOWN_ISSUES.md) · [Mimari](ARCHITECTURE.md) · [Sıra](ROADMAP.md)

Önce görev kaydını ve hedef dalın AGENTS.md dosyasını oku. Uzak kayıt sütunu yalnız doğrulanmış gönderimleri kapsar. Yerelde kalan iş görünmeyebilir.

| Görev | Durum / sahip | Sonraki işlem |
|---|---|---|
| [APP-02](memory/tasks/APP-02.json) | BLOCKED / — | Ayrı deneme hedefi doğrula |
| [APP-03](memory/tasks/APP-03.json) | BLOCKED / — | Test yetkisi ve maliyet sınırını doğrula |
| [APP-04](memory/tasks/APP-04.json) | BLOCKED / — | Önce APP-02, APP-03 · Ayrı verilerle üç katmanda HTTP ve tarayıcı kontrolü |
| [APP-05](memory/tasks/APP-05.json) | READY / — | Önce UI-MD-01 · Biçimli metin ve cihaz incelemesi |
| [APP-06](memory/tasks/APP-06.json) | BLOCKED / — | Önce APP-02 · İzole sürüm ve veri kopyası oluştur |
| [AUTO-01](memory/tasks/AUTO-01.json) | BLOCKED / — | Ayrı #40 onayını bekle |
| [DESIGN-01](memory/tasks/DESIGN-01.json) | BLOCKED / — | Ayrı faz onayı bekle |
| [MEM-PILOT](memory/tasks/MEM-PILOT.json) | REVIEW / dexter | Bağımsız kontrol |
| [RC4-PANEL](memory/tasks/RC4-PANEL.json) | INTERRUPTED / dexter | Önce eski dalı ve yerel farkı denetle |
| [RC4-STUDIO](memory/tasks/RC4-STUDIO.json) | CLAIMED / dexter | Canvas ortak temizleme sınırı; ayrı akademik dialog; yarış ve yetkilendirme testleri; bağımsız inceleme |
| [RC4-UI](memory/tasks/RC4-UI.json) | INTERRUPTED / dexter | Önce eski dalı ve yerel farkı denetle |
| [RELEASE-01](memory/tasks/RELEASE-01.json) | BLOCKED / — | Önce APP-02, APP-03, APP-04, APP-05, APP-06 · Kurucu kararını bekle |
| [UI-MD-01](memory/tasks/UI-MD-01.json) | READY / — | Qt ve Chromium ile aynı tabloyu karşılaştır |

Kayıt zamanı ve işlem geçmişi görev dosyalarında. Eşitleme bekleyen yerel işlemler için merkez bilgisayarındaki git status ve git log kontrol edilir.
