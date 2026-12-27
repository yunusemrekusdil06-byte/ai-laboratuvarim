# Test kaydı

| Kimlik | Kontrol | Kabul |
|---|---|---|
| RC3 | [Geçmiş Actions](https://github.com/yunusemrekusdil06-byte/ai-laboratuvarim/actions/runs/52066338877) | 207 test, 29 alt test. Bu sonuç yalnız RC3 içindir. |
| MEM | python3 scripts/project_memory.py check | MEMORY_OK, olay zinciri, görünümler, eski satırların özeti |
| CODE | AGENTS.md üç zorunlu komut | AST_GUARD_OK, tüm JS, sıfır başarısız veya atlanan test |
| SYNC | tests/contracts/test_project_memory.py | sahiplik, geç kalan yazıcı, kapsam, kanıt ve kurtarma |
| EXT | APP-02/03/04/06 | ayrı servis testleri, izole veri ve geri okuma. CI bunların yerine geçmez. |

Otomatik yerel ölçümler memory/runs altında. GitHub Actions sonucunu aynı commit üzerinden ayrıca doğrula. Kanıt yoksa sonuç bilinmiyor.

[Pilot dalının başarılı GitHub koşusu](https://github.com/yunusemrekusdil06-byte/ai-laboratuvarim/actions/runs/52155808733) · Sentetik belge, uygulama kabulünden ayrı.

## 28 Aralık · Dexter merkez kurtarma denetimi

- Taban: 87b2d9566d337a8dd7052c7ae6ee4eab1e58a2ad ([önceki CI](https://github.com/yunusemrekusdil06-byte/ai-laboratuvarim/actions/runs/52172256622)).
- Negatif prova: mevcut sürümde 4 yeni test başarısız, 9 geçti (merkez push öncesi ve sonrası kesinti, eski işçi gönderimi, retry kilidi).
- Düzeltme: 15 merkez testi geçti; tüm sözleşmeler 222 geçti, 29 alt test geçti, 0 başarısız, 0 atlanan; AST_GUARD_OK (120 Python), tüm üst düzey statik JS sözdizimi geçti, MEMORY_OK. Yerel Python 3.12, Node 24; 5 bağımlılık uyarısı. GitHub Actions ayrıca doğrulanmalı.
- Canlı servis, gerçek anahtar, üretim DB ve dağıtım kullanılmadı.

- Dexter düzeltmesinin [GitHub Actions koşusu 52179821445](https://github.com/yunusemrekusdil06-byte/ai-laboratuvarim/actions/runs/52179821445) success; log 222 + 29 alt test, AST 120 ve secret kontrolü doğrulandı.
- [28 Aralık ilk yedi iş ve RC4 kanıt fişi](memory/evidence/2026-12-28-dexter.md): gerçek SQLite/sentetik Turso iki yazıcı ve kesinti deneyi; Qt ayrıştırma sorunu; bağımsız servis ve gerçek tarayıcı kabulü açık.
