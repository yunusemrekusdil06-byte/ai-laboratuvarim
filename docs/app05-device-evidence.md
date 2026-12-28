# APP-05-SCREENS Cihaz ve Tema Doğrulama Kanıtı

- **Dal:** `review/work/APP-05-SCREENS/antigravity-1`
- **Taban Commit:** `c502dbbdd22683ba0b460ab02a032f3c9c0ec26e` (`RC4-STUDIO`)
- **Tarih:** 2026-12-28
- **Test Ortamı:** Gerçek headless Google Chrome (`--headless=new --disable-background-networking`), yerel `file://` fixture (`GOKBORU_TEST_MODE=1 GOKBORU_DB_GUARD=1`), gerçek `gokboru/static/glass_v4.css` ve `gokboru/static/studio.js`.

## 4 Boyut × 2 Tema (8 Görünüm) Doğrulama Matrisi

| Boyut | Çözünürlük | Dark OLED | Light | Yatay Taşma | Hata | Dokunma (≥44×44) | Klavye / Dialog / Tema |
|---|---|---:|---:|---:|---:|---:|---:|
| Mobil | 390×844 | ✓ | ✓ | `scrollWidth <= innerWidth + 1` | 0 | ✓ | ✓ |
| Tablet | 768×1024 | ✓ | ✓ | `scrollWidth <= innerWidth + 1` | 0 | ✓ | ✓ |
| Dizüstü | 1280×800 | ✓ | ✓ | `scrollWidth <= innerWidth + 1` | 0 | ✓ | ✓ |
| Masaüstü | 1440×900 | ✓ | ✓ | `scrollWidth <= innerWidth + 1` | 0 | ✓ | ✓ |

## Kapsam Sınırları ve Dürüst Notlar
- Dış ağ erişimi, canlı Render sunucusu ve üretim Turso veritabanı bu test kapsamı dışındadır.
- Doğrulama izole headless Chrome üzerinde yürütülmüştür; fiziksel iOS/Android dokunmatik cihaz testi ve Qt WebEngine doğrulaması ayrı kabul adımıdır.
