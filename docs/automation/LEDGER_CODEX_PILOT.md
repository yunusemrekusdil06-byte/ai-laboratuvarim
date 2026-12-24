# Ledger destekli Codex pilotu — kabul kaydı

Taban: `review/dispatch-ledger-gate` / `5ec92d9831b521bff75f4346a7703610de59de6f`.
Durum: yerel sentetik entegrasyon ve mekanik kontrat kabulü; canlı sağlayıcı ve kod yazma kabulü yok.

## Akış
1. Güvenilir operatörden ayrı onay digest'i alınır. Açık GitHub issue gövdesi kanonik iş JSON'u olmalı; model yalnız `gpt-6.2-sol`, yazma yolları boş, işlem sentetik toplam.
2. Tek host kilidi ve sabit kullanıcı defteri (`~/.local/state/gokboru-bridge`, 0700, önceden kurulmuş) kullanılır. Issue tekrarları ve nonce tekrarları engellenir. Eski CLI bu dalda kapanmıştır; tarihsel commit'ler ve Python yardımcı fonksiyonları değişmez.
3. STARTED kaydı doğrulanmadan çalışan başlatılmaz. Codex kota RPC'si yeniden ölçülür, temiz checkout HEAD'i doğrulanır, kalıcı ledger işi rezerve eder. Normal kota eşikleri kalıcı olarak geçerlidir; önceki sohbet istisnası depoya taşınmadı.
4. Codex adaptörü yalnız sentetik JSON'u geçici dizine koyar; sabit salt okunur CLI komutu, filtreli ortam, kapalı stdin/log, en fazla 180 saniye ve iş son tarihi sınırı. İşlem grubuna SIGKILL, bekleme, grup yokluğu kontrolü. Sonuç boyutu, normal dosya/link kontrolü, giriş dosyası bütünlüğü ve doğru yanıt doğrulanır. Belirsiz çıkış rezervasyonu açık bırakır.

## Ölçülmüş test kanıtı
- İzole scratch kopyası, Python 3.12.16 / pytest 8.4.2: `python -B -m pytest -q tests/contracts --tb=short` (yalnız otomasyon modüllerinin test dizini): **134 passed**, exit 0.
- Blue Team/WAL/DB Guard: ayrı izole kopyada `python -B -m pytest -q tests/contracts/test_wal_blue_team.py tests/contracts/test_db_guard.py --tb=short`: **38 passed**, exit 0. İlgili iki test dosyası, wal_guard, db_guard ve Blue Team denetçisi tabandaki Git blob SHA'larıyla eşleşti.
- Mutasyon 1: gerçek HEAD yerine onaylı işin tabanını koşulsuz geçmek → `test_wrong_base` kırıldı (1 failed, exit 1).
- Mutasyon 2: girdi dosyası bütünlük kontrolünü iptal etmek → `test_adapter_detects_input_mutation` kırıldı (1 failed, exit 1). Mutasyonlar geçici kopyalarda kaldı.
- Gerçek yerel Python alt süreci için normal çıkış ve 0.1 saniye zaman aşımı testi çalıştırıldı. Sağlayıcı çağrıları ve GitHub issue taşıması testlerde taklit edildi.

## Açık kabul şartları
- Gerçek Codex CLI model cevabı, canlı issue receipt, hesap kullanımı ve gerçek sandbox kapsamı bu yeni akışta çalıştırılmadı. Canlı test için güvenilir temiz checkout ve sır/üretim DB erişimi olmayan ayrı ortam gerekir. Salt okunur sandbox kendi başına tüm dosyaların okunmasını engelleyen güvenlik sınırı değildir; süreç grubu dışına kaçan alt süreçleri de bu kod kanıtlayamaz.
- Çok host eşzamanlılığı desteklenmez; defter kaybı/rezervasyon kurtarma otomatik yapılmaz. Eski komutun tarihsel sürümlerinden iş başlatılmamalı.
- Blue Team tam uygulama `--strict`, tüm uygulama testleri, canlı HTTP ve model sağlayıcısı kabulü yapılmadı. Buradaki izole kopya tam Git checkout değildir.
- AGY, web sağlayıcıları, sürekli zamanlayıcı, kod yazma işçisi, zorunlu CI ve bağımsız inceleme hazır kabul edilmez. Main/rescue birleştirmesi yok.

İlk sonraki adım: yeni pilotu gerçek Codespace'te sır ve üretim DB erişimi bulunmayan ayrık ortamda çalıştırmadan önce mekanik izolasyon kabulü; sonra güncel kota ile tek onaylı sentetik işin canlı uçtan uca kabulü. Testlerin sonucu ve issue receipt ayrı kaydedilmeli.
