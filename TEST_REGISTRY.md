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
