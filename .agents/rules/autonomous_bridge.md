---
trigger: model_decision
description: "Gökbörü AI otonom mühendislik köprüsü ve dal yönetim protokolü."
---
# GÖKBÖRÜ AI — Otonom Mühendislik Köprüsü Protokolü (v1.0)

**Amaç:** Yunus Bey sınav haftasındayken veya Codespaces kapalıyken dahi Gökbörü AI (`yunusemrekusdil06-byte/ai-laboratuvarim`) deposunda sıfır ek ücretle, güvenli ve mekanik denetimli otonom geliştirme yürütmek.

## 1. Üç Katmanlı Sıfır Maliyetli Mimari

| Katman | Rol | Araçlar | Yetki Sınırı |
| :--- | :--- | :--- | :--- |
| **Katman 1 — Beyin & Mimari** | Faz planı, mimari denetim, `[TASK BRIDGE]` Issue yazımı, PR incelemesi | Gemini Pro (24–29 Aralık geçici baş mühendis) + ChatGPT/Codex (29 Aralık sonrası eş-mimar) | Doğrudan üretim dalına merge yapmaz; tüm görevleri sözleşmeli Issue olarak tanımlar |
| **Katman 2 — Asenkron Kod İşçisi** | Codespaces kapalıyken Issue'dan görev alıp kod/test üretmek ve inceleme dalına PR açmak | Google Jules (Ücretsiz Katman — yalnız `ai-laboratuvarim` deposuna sınırlı) | Otomatik merge KAPALI; `main` ve `rescue/v1-clean` dallarına doğrudan push YASAK |
| **Katman 3 — Mekanik Güvenlik Kapısı** | Her PR'da otomatik sözdizimi, gizli anahtar, DB izolasyonu ve sözleşme testi çalıştırmak | GitHub Actions (`.github/workflows/gokboru-gate.yml`) + `scripts/ast_guard.py` + `gokboru/app/db_guard.py` | Test veya güvenlik kapısı kırmızıysa PR birleştirilemez |

## 2. Gemini + ChatGPT Çakışmasız Çalışma Kuralı (29 Aralık Sonrası)
1. **Tek gerçek kaynak GitHub'dır:** Hangi yapay zekâ çalışırsa çalışsın mevcut durumu önce `AGENTS.md`, `.agents/handoff/LATEST_SESSION.md` ve açık `[TASK BRIDGE]` Issue'larından okur.
2. **Aynı dosyaya paralel yazma yasağı:** Her `[TASK BRIDGE]` Issue'sunda `İzin Verilen Dosyalar` alanı açıkça yazılır; aynı anda açık iki görev aynı dosyayı düzenleyemez.
3. **Sıfır gizli anahtar sızıntısı:** Uygulama `.env` anahtarları hiçbir zaman Issue'ya, PR'a, CI loguna veya harici işçiye verilmez. Tüm otonom testler `GOKBORU_TEST_MODE=1` ve sahte anahtarlarla koşar.

## 3. Güvenli İlk Jules Görevi (Doğrulama İçin)
Jules bağlandığında verilecek ilk görev kod mantığını değiştirmeyen küçük bir doğrulama görevi olmalıdır:
- `gokboru/blue_team_audit.py` içine `GOKBORU_DB_PATH` ortam değişkeni desteği ekleyip üretim `gokboru.db` yoluna sabit bağımlılığı kaldırmak + `tests/contracts/` altında regresyon testi yazıp `review/jules-audit-db-path` dalından PR açmak.
