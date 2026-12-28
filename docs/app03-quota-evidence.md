# APP-03-QUOTA-POLICY (D5) Doğrulama Kanıtı

- **Dal:** `review/work/APP-03-QUOTA-POLICY/antigravity-1`
- **Taban Commit:** `c502dbbdd22683ba0b460ab02a032f3c9c0ec26e`
- **Karar:** `D5` (28 Aralık 2026)

## Politika Özeti
- **Kurucu / Admin:** Toplam kapasitenin %100'üne kadar sınırsız kullanım; %35 kayıtlı kullanıcı tavanına veya misafir sınırına takılmaz.
- **Misafir (`authenticated=False`):** 10 Yalın / 2 Alaz / 0 Kün (`Kün` her zaman kilitli: `"Kün modunu kullanmak için hesap oluşturun"`).
- **Kayıtlı kullanıcılar (`authenticated=True, is_admin=False`):** Tüm kayıtlı kullanıcıların toplam Alaz+Kün kullanımı sistem kapasitesinin %35'ine ulaştığında Alaz ve Kün kilitlenir, yalnızca Yalın açık kalır:
  - Alaz: `"Şu an Gökbörü'ye çok ilgi olduğundan geçici olarak Alaz modu kullanılamıyor"`
  - Kün: `"Şu an Gökbörü'ye çok ilgi olduğundan geçici olarak Kün modu kullanılamıyor"`

## Değiştirilen Onaylı Dosyalar
1. `gokboru/app/dynamic_quota.py` — D5 motoru, `_registered_used` ortak havuz sayacı, `locked` ve `lock_message` alanları, zenginleştirilmiş `/api/quota/status` yanıtı.
2. `gokboru/app/main.py` — misafir `alaz` isteğini kota motoruna yönlendirme (`2/gün`), misafir `kun` için 401 tam Türkçe mesaj ve 429 için `decision.lock_message`.
3. `gokboru/static/mode_switcher_v3.js` — `1.75px` monokrom SVG kilit ikonu (ham emoji yok), `applyQuotaStatus` / `syncQuotaStatus` / `isTierLocked` / `getLockMessage`.
4. `gokboru/static/glass_ui_v4.js` — ayarlar kota panelinde kilitli katmanlar için `1.75px` monokrom SVG kilit ikonu ve tam Türkçe mesaj.
5. `gokboru/static/glass_v4.css` — `.gb-tier-lock-slot`, `.gb-tier-lock-ico`, `.gb-tier-lock-msg`, `.is-locked` (OLED Dark + Light).
6. `gokboru/static/index.html` — `#tierDropdownMenu` SVG kilit alanları ve `selectTierFromMenu` / `setTier` kilit koruması (tıklanınca Yalın'da kalır).
7. `tests/contracts/test_app03_quota_policy.py` — backend + route + Node VM UI sözleşme testleri.
8. `docs/app03-quota-evidence.md` — bu kanıt belgesi.

## Kalan Riskler
- Eski `tests/contracts/test_rc3_workflows.py` testi D5 öncesi `70/30` bütçe bölüşümünü varsaydığından kurucu D5 sonrası o eski testin güncellenmesi ayrı bir takip adımıdır.
- Canlı sunucu + çoklu kullanıcı eşzamanlı yük testi ve gerçek tarayıcı görsel kontrolü bu izole VM kapsamı dışındadır.
