# Kararlar · 27 Aralık 2026

| Kimlik | Karar | Dayanak ve geri dönüş |
|---|---|---|
| D1 | Ortak hafıza ayrı inceleme dalında. | Kurucu kurulum talebi. Yazıcıyı durdur, son sağlam SHA'dan yeni düzeltme oluştur. |
| D2 | Tek koordinatör, her görev için ayrı dal ve revizyon. | Eşzamanlı yazma riski. Çakışmada sahipliği yeniden uzlaştır. |
| D3 | Otomatik kabul ve otomatik yayın kapalı. | Üretim dalı dağıtımı tetikleyebilir. Test, denetim ve kurucu kararı ayrıdır. |
| D4 | İki eski defteri koru. Yeni mühendislik dersleri uygulama altına. | Mevcut okuyucu bu yolu kullanır. Arşiv eşlemesi memory/legacy-index.json içinde. |
| D5 | Kurucu %100 kota; misafir 10 Yalın / 2 Alaz / Kün kilitli; kayıtlı kullanıcılar toplam ≤%35 kota (dolunca yalnızca Yalın + kilitli Alaz/Kün mesajları). | Kurucu kararı (28 Aralık 2026). |
| D6 | Geniş 15 sağlayıcılı model filosu (deploy/render-live 6.1.0-dalga1-clean) korunur; dar 2 sağlayıcılı RC3 havuzu iptal edildi. | Kurucu kararı (28 Aralık 2026). |
| D7 | Kurucu onayıyla RC4 adayı (d6a2ae0) canlı deploy/render-live dalına yayınlandı; geri dönüş etiketi rollback-pre-rc4-20261228. | Kurucu yayın onayı (28 Aralık 2026). |
| D8 | DESIGN-01 Faz 1 (review/design-01-faz1 @ aafa419) ve Faz 2 (review/design-01-faz2 @ 5834bf0) inceleme dallarına alındı; Veri ve Ekonomi, Eklentiler ve Not Defteri ayrı sayfalar (/veri-ekonomi, /eklentiler, /not-defteri) olarak kuruldu. deploy/render-live henüz değiştirilmedi. | Kurucu onayı (28 Aralık 2026) · 225 sözleşme testi yeşil (AST_GUARD_OK, node --check OK). |
| D9 | Kurucu onayıyla DESIGN-01 Faz 1 + Faz 2 (5834bf0) canlı deploy/render-live dalına yayınlandı; geri dönüş etiketi rollback-pre-design01-20261228 (d6a2ae0). | Kurucu tam yayın onayı (28 Aralık 2026). |
| D10 | Canlı doğrulamada yakalanan EVDS 3 uç adresi (evds3.tcmb.gov.tr/igmevdsms-dis) ve env anahtar strip hotfix'i (6c2b5d6) review/design-01-faz2 ve deploy/render-live dallarına alındı. | Canlı HTTP doğrulama bulgusu (28 Aralık 2026). |
| D11 | Kurucu canlı ekran görüntüsü geri bildirimi üzerine DESIGN-01 Faz 1 v2 düzeltmesi (data-theme=light tam desteği, tek telif satırı, kırpılmış büyük G amblemi, üst bar #gbModeSwitcherV3 temizliği, mobilde tek hamburger, tekil toast) deploy/render-live dalına yayınlandı. | Kurucu canlı görsel denetim bulgusu (28 Aralık 2026). |
| D12 | Kurucunun 28 Aralık 2026 tarihli kesin görsel ve işlevsel kabul şartları bağlayıcıdır; [şartname](memory/PRODUCT_ACCEPTANCE.md). D5/D6 korunur; tam ürün kabulü veya yayın izni değildir. | Açık kurucu onayı; kanıt, bağımsız denetim ve ayrı nihai kabul zorunlu. |
| D13 | Kurucu onayıyla model filosu 6.2.0-fleet-20261230 sürümüne yükseltilip (review/model-fleet-upgrade-20261230 @ dbdb372) canlı deploy/render-live dalına yayınlandı; geri dönüş etiketi rollback-pre-fleet-20261230 (d2b7507). Canlı HTTP 200 doğrulamalı Nemotron 3 Ultra 550B (NVIDIA+OpenRouter), Gemini 4 Helium, Gemma 4 31B, Qwen 4 35B, Particle-1 (DeepSeek-V4) ve GPT-OSS 20B/120B eklendi; 15 sağlayıcı (D6) korundu, bakiyesi bitmiş SambaNova (402/503) ve Novita (403) yeni aktif kimliklerle yedek sonuna alındı. | Kurucu doğrudan yayın talimatı (30 Aralık 2026) · 225 sözleşme testi yeşil (AST_GUARD_OK; headless Chrome testleri VM sınırlamasıyla hariç). |
