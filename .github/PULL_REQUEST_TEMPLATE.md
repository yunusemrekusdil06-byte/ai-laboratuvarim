## [CEO ÖZETİ]
- **Ne değişti:**
- **Doğrulama sonucu:**
- **Etki kapsamı:**
- **Kalan riskler:**

## [BLUE TEAM DENETİM RAPORU]
- **Göbek Bağı Haritası:** (Etkilenen içe aktarımlar, rotalar veya durum değişkenleri)
- **Çakışma / Mükerrerlik Kontrolü:** (Yeni eklenen fonksiyon/rota/değişken çakışması yok)
- **Sıfır Kırılgan Yama:** (Bağımsız modül veya testli nokta güncelleme)

## Zorunlu Mekanik Kapı Kontrol Listesi
- [ ] `python scripts/ast_guard.py` geçti (çıkış kodu 0)
- [ ] `python -m pytest tests/contracts/ -v --tb=short` geçti (0 hata, 0 skip)
- [ ] Üretim `gokboru.db` / WAL / SHM ve `.env` dosyalarına dokunulmadı
- [ ] Otomatik merge yok; PR yalnızca onaylı inceleme dalından açıldı
