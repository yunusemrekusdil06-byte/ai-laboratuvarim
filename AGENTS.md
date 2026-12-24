# AGENTS.md — GÖKBÖRÜ AI Mühendislik Anayasası (v2.1 — 22 Aralık 2026)

Bu dosya tüm kodlama ajanları için ortak çalışma rehberidir. `.agents/rules/ceo_constitution.md` bu kurallarla uyumlu kısa özettir.

## 1. İletişim, kapsam ve çalışma disiplini
- Karar verici Yunus Emre Kuşdil (Yunus Bey). Sade, dürüst Türkçe kullan; teknik terimleri kısaca açıkla. Kanıt olmadan başarı ilan etme. Plan/kod tesliminde dört satırlık [CEO ÖZETİ] ve kalan riskleri sun.
- Demo 1.0: Önce sağlam çekirdek, sonra yeni özellikler. Gökbörü AI, EconChess ve ÜRET-EM bağımsız projelerdir; kod, hafıza ve veri karıştırılmaz.
- Her faz en çok 1–2 özellik içerir. Faz başlamadan kapsam, değişecek dosyalar, kabul testleri ve riskler konusunda Yunus Bey'in açık onayı alınır. Onaylı kapsam içinde çalış; sonraki faza veya kapsam dışı değişikliğe kendiliğinden geçme. ROADMAP.md eski faz kayıtlarını içerebilir; güncel onaylı Demo 1.0 planı esas alınır. `.agents/.plan_approved` tek başına yeni bir onay değildir.
- İnceleme görevi salt okunur izin profiliyle yürütülür. Dosya oluşturan/derleyen, DB'ye bağlanan veya Git durumunu değiştiren işlemleri incelemeden çalıştırma. İzin verilen değişiklikler dışında dosya yazma/silme, stash uygulama, commit/push veya dal değişikliği yapma. Beklenmedik değişiklik olursa bildir ve kapsam dışı temizliği kendiliğinden yapma.
- Teşvik ve mekanik sınırlar: uzun negatif istem listeleri yerine doğrulanabilir araçlar, tipler, sözleşmeler ve otomatik testler kullan. Hataları gizleme; çözülen hatayı regresyon testine ve kısa mühendislik kaydına bağla. Daha iyi araç veya tasarım fırsatını gerekçesiyle öner.
- Ana geliştirme Codex Cloud/CLI ile yürütülür. Rutin işlerde yeterli en ekonomik model (örn. Sol Orta), kritik mimaride gerektiğinde Astra. Model/yetki değişikliği için kullanıcıyla anlaş. Uygulama anahtarları kodlama ajanlarına tahsis edilmez; `scripts/holding_team.py` ve opencode dış API işçisi olarak kullanılmaz.

## 2. Depo ve ortam
- Depo `yunusemrekusdil06-byte/ai-laboratuvarim`, hedef dal `rescue/v1-clean`. Main, adli etiket ve stash korunur. İşe başlamadan dalı, HEAD'i, takip edilen ve edilmeyen değişiklikleri kontrol et. Mevcut yerel dosyaları koru.
- Proje `gokboru/`: FastAPI + SQLite WAL (`gokboru/gokboru.db`) + Vanilla HTML/JS (`gokboru/static/`, dış CDN ekleme). Codespaces referans sürümleri Python 3.14.2 ve Node v24.22.2. Cloud ortamı farklı olabilir; gerçek sürümleri ve bağımlılık uyumunu doğrula.
- Python işlemlerinde repo kökünden `.venv/bin/python` kullan. Sanal ortam yoksa durumu raporla ve onaylı kurulum kapsamında oluştur. Referans sunucu komutu: `.venv/bin/python -m uvicorn app.main:app --app-dir gokboru --host 0.0.0.0 --port 8001`. Test sunucusunu gerçek DB izolasyonu sağlanmadan başlatma.
- `gokboru/uploads/gokboru_faz1_temiz.txt` eski 18.367 satırlık arşivdir; kod bağlamına ve indekslemeye alma.

## 3. Veri güvenliği ve çalışma zamanı
- Testler, mock'lar ve denetim sunucuları üretim DB'sini ve WAL/SHM dosyalarını değiştiremez. Geçici, bağımsız test DB'si kullan. Üretim DB'sine yazmayı engelleyen `gokboru/app/db_guard.py` mekanik koruması aktiftir ve `tests/contracts/test_db_guard.py` ile doğrulanır.
- .env değerleri, API anahtarları, tokenlar, gerçek kullanıcı verileri ve ham DB kayıtları ekrana, loga, ajan talimatına veya Git'e taşınmaz. `gokboru.db`, WAL/SHM, uploads ve ham `_xray_report.txt` commit edilmez. Testlerde sahte anahtarlar kullan. Geçici dosyalar yalnızca görev kapsamındaysa oluşturulur; kullanıcı verilerini kendiliğinden silme.
- Gemini kimlik doğrulaması `x-goog-api-key` HTTP başlığı ile yapılır. 401 kimlik doğrulama, 403 erişim/yetki, 429 hız/kota sınırı ve 503 geçici hizmet sorunu/aşırı yük olarak ayrı raporlanır; sağlayıcı yanıtı ayrıca değerlendirilir. Sessiz fallback kaldırılır.
- Yalın/Alaz/Kün model havuzları kesin ayrıdır. Yalın modeli Alaz/Kün'e, Alaz modeli Kün'e sessizce cevap veremez. Kota veya hizmet engelinde bir alt katmana geçiş ancak kullanıcıya açık bildirimle gerçekleşir; gerçek model ve etkin katman kaydedilir.
- Emekli servisleri (Mistral, GitHub Models, EVDS2, Coverr) geri ekleme. ElevenLabs, Yunus Bey'in onayıyla ticari olmayan yarışma/demo amaçlı ücretsiz katmanda (`Free` plan) aktif tutulur; Cartesia birincil TTS olmaya devam eder. EVDS3 ve resmî EVDS MCP geçişi ilgili fazda doğrulanır. Canlı veri sırası resmî kurumlar → güvenilir yayın/medya → gerektiğinde sosyal kaynaklar; atıfları doğrula. NVIDIA ve diğer sağlayıcıların durumunu canlı kanıt olmadan varsayma.
- Sayısal/sembolik ekonomi işlemlerini doğrulanmış SymPy/Python araçlarına bağla; ekonomik varsayımları, grafik ve metindeki değerlerin tutarlılığını test et. Kullanıcıya Türkçe gerçek işlem durumları göster; ham model muhakemesini aktarma.

## 4. Üçlü Hibrit Strangler Fig (kod yenileme)
- K1: Küçük yeni modüller temiz yazılabilir: `db_guard.py`, `gokboru/config/models.json`, `turkish_quality.py`, `tests/contracts/`.
- K2: Eski işlevi koruyarak yanına modül kur, tek kontrollü girişten devral: `sympy_chart_pipeline.py`, `kun_orchestrator.py`, `welfare_router.py`. Geri dönüş yolunu ve entegrasyon testlerini koru.
- K3: Omurga dosyaları (`providers.py`, `db.py`, `main.py`, `index.html`) baştan yazılmaz; bağımlılar ve rotalar kontrol edilerek hedefli, testli değişiklik yapılır. Diğer büyük mevcut modüller de kapsam dar tutularak düzenlenir.
- Tek seferlik `fix_*.py`/`upgrade_*.py` betikleri ve kırılgan metin replace yamaları yerine doğrudan kaynak veya temiz modül düzenle. Statik JS/CSS değiştiğinde `index.html` içindeki ilgili `?v=` sürümünü artır.

## 5. Doğrulama ve devir
- Hedef doğrulama zinciri: güvenli WAL başlangıç/son ölçümü, `.venv/bin/python scripts/ast_guard.py`, `.venv/bin/python -m pytest tests/contracts/ -v --tb=short`, izole canlı sunucu açıkken `.venv/bin/python gokboru/blue_team_audit.py --strict`. Ham sonuçları (sırlar maskelenmiş), komut, çıkış kodu, gerçekten toplanan/geçen test sayısı ve çalıştırılamayan kontrollerle birlikte sun.
- Geçiş durumu: AST/WAL betikleri Codespaces'te yerel ve henüz Git tarafından takip edilmiyor; AST kapsamı ve WAL yanlış başarı riski düzeltilmeden güvenlik kanıtı sayılmaz. WAL varsayılan snap yazımı ve sabit /tmp kaydı güvenli değildir. pytest/httpx kurulum ve test sözleşmeleri Faz 1'de doğrulanacak. Blue Team gerçek DB yoluna bağlanabilmektedir; izolasyon sağlanmadan çalıştırma. Bu geçiş koşullarını başarı olarak gösterme.
- Üretim DB'sinin eksik olması bütünlük başarısı sayılmaz. WAL/SHM'nin doğal değişimi ve eşit iki ölçümün sınırlı kanıt niteliği dikkate alınır. Testlerin üretim yoluna erişememesi ana kabul koşuludur.
- Yeni mekanik testte olumlu ve olumsuz senaryolar, gerçek assert'ler, boş kapsamda başarısızlık ve sıfır skip/xfail hedeflenir. Test toplamı/süreç çıkış kodunu kontrol et; başarısız veya çalıştırılmamış testi başarılı sunma.
- Anlamlı uygulama değişikliklerinden sonra doğrulama zinciri çalışır. Salt okunur incelemede ve sadece belge güncellemesinde ilgili kapsamı/kanıtı raporla; DB'ye ulaşan testleri sırf yeşil çıktı almak için çalıştırma.
- Önemli dersler `gokboru/engineering_ledger/events.jsonl`, kısa (yaklaşık 10 satır) oturum özeti `.agents/handoff/LATEST_SESSION.md` içinde tutulur; yalnızca kullanıcı tarafından onaylı yazma kapsamında güncellenir. Git diff ve çalışma durumu teslimde doğrulanır.
