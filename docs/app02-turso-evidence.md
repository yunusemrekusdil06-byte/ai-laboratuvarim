# APP-02-TURSO İzole Yedek ve Senkronizasyon Prova Kanıtı

- **Dal:** `review/work/APP-02-TURSO/antigravity-1`
- **Taban Commit:** `c502dbbdd22683ba0b460ab02a032f3c9c0ec26e`
- **Tarih:** 2026-12-28
- **Ortam:** `GOKBORU_TEST_MODE=1 GOKBORU_DB_GUARD=1`, yerel `127.0.0.1:0` in-process sahte Turso Hrana HTTP v2 sunucusu (`ThreadingHTTPServer` + `:memory:` SQLite), yalnızca `tmp_path` veritabanları. Dış ağ ve üretim Turso bağlantısı yok.

## Doğrulanan Senaryolar
1. **İki eşzamanlı yazıcı (`test_app02_two_writers_cas_conflict_and_previous_archive`):** Aynı boş uzak tabana `threading.Barrier(2)` ile aynı anda yazan iki bağımsız DB'den tam olarak biri kazandı; diğeri CAS çatışması (`affected_row_count != 1`) ile güvenle reddedildi. Kazananın ikinci güncellemesinde `gokboru_keep_previous` tetikleyicisi önceki sürümü `gokboru_previous` tablosunda sakladı.
2. **Ağ kesintisi / HTTP 503 ve yeniden deneme (`test_app02_outage_503_retry_flush_pending_and_clean_restart`):** Doğrudan yazmada HTTP 503 `HTTPError` olarak yakalandı (`last_push_ok=False`), ardından `schedule_push()` arka plan işçisi 503 sonrası üstel beklemeyle yeniden deneyip veriyi kaybetmeden gönderdi.
3. **Kapanışta `flush_pending()` tamamlaması:** Ardışık 3 `schedule_push()` kuyruk kaydı `flush_pending(timeout=8.0)` ile `pending == 0` olana kadar boşaltıldı.
4. **Temiz yeniden başlatma ve geri okuma:** Yeni bir yola `pull_if_missing()` ile tüm 3 hafıza kaydı sıfır veri kaybıyla geri okundu; bozulmuş SHA-256 özeti durumunda `RuntimeError` ile fail-closed davranıp yarım DB dosyası oluşturulmadı.

## Kapsam Dışı / Sonraki Adım
- `gokboru/app/turso_sync.py` üzerinde üretim davranışı değiştiren ek yama gerekmedi.
- **Canlı Turso bulut testi** (gerçek Render/Turso ağ gecikmesi ve kimlik bilgileriyle uçtan uca doğrulama) kurucu onaylı ayrı bir kabul kapısıdır.
