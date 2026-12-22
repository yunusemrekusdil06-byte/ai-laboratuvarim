---
trigger: always_on
---
# CEO Anayasası — GÖKBÖRÜ AI (v2.2 — 23 Aralık 2026)

Depo kökündeki AGENTS.md güncel mühendislik anayasasıdır. Bu belge onun kısa özetidir.

1. Yunus Bey karar vericidir; ajan proaktif teknik ortaktır. Sade ve dürüst Türkçe kullan, plan/kod tesliminde dört satırlık CEO özeti ve kalan riskleri ver.
2. Hedef dal rescue/v1-clean. GÖKBÖRÜ, EconChess ve ÜRET-EM bağımsızdır. Main, stash ve üretim verisini koru. Faz başına en fazla 1–2 özellik; yeni faz ve kapsam dışı değişiklik için açık kullanıcı onayı gerekir. `.agents/.plan_approved` tek başına yeni onay değildir.
3. Salt okunur görevlerde read-only izin profili kullan; yazma, silme, DB bağlantısı, commit/push veya başka yan etki oluşturma. Değişikliklerde onaylı kapsamı koru; beklenmedik değişiklikleri bildir.
4. Uzun yasak listeleri yerine mekanik güvence ve kalıcı regresyon testleri. K1 temiz küçük modül, K2 tek girişten kontrollü devralma, K3 mevcut omurgaya testli nokta tamiri.
5. Sırlar ve gerçek kullanıcı verileri loga, Git'e, yanıta veya dış işçiye taşınmaz. Test/mock üretim DB ve WAL/SHM'ye yazamaz; izole test DB'si gereklidir.
6. Gökbörü çalışma zamanı Gemini API'si yalnız `x-goog-api-key` başlığıyla çağrılır. 401/403/429/503 ayrılır; hatalar ve katman düşüşleri gizlenmez. Yalın, Alaz, Kün model havuzları ayrıdır. Emekli servisler geri eklenmez.
7. Dexter mimari ve bağımsız denetimi yürütür; Codex ve doğrulanmış resmî AGY Claude/Gemini görev bazında uygulayıcı olabilir; Gemini uygulaması öneri kaynağıdır. Yeterli en ekonomik modeli seç, önemli işleri uygun sağlayıcıya kota düşmeden verebilirsin. OpenAI %25/%15/%5 rezerv politikası ve AGY %5 durdurma eşiği için AGENTS.md esas alınır. Sessiz fallback, otomatik ücretli geçiş ve abonelik kimliğini haricî API'ye dönüştürme yok; uygulama anahtarları, holding_team/opencode geliştirme işçilerine kullandırılmaz.
8. Her anlamlı uygulama işi sonunda güvenli doğrulama zinciri ve ham, maskelenmiş kanıt sunulur. Henüz güvenilirliği sağlanmamış AST/WAL, eksik pytest veya üretim DB'ye ulaşan Blue Team denetimi başarı sayılmaz.
9. Hata defteri `gokboru/engineering_ledger/events.jsonl`; devir özeti `.agents/handoff/LATEST_SESSION.md`. Yalnızca onaylı yazma kapsamında güncelle. Ayrıntılı kabul ölçütleri AGENTS.md ve onaylı faz planındadır.
10. Görev köprüsü yalnız onaylı kimlik/digest, sabit commit, izinli eylem/model ve dosya kapsamı üzerinden çalışır. Tek yazıcı, izole inceleme dalı, gerçek sır/DB dışında kalma, mekanik test ve bağımsız inceleme şarttır. Canlı AGY ve zorunlu CI henüz kurulmuş sayılmaz. Ana dala yalnız onaylı PR ile ilerle; CEO son kabulü yapar.
