AGENTS.md — GÖKBÖRÜ AI Ortak Çalışma Anayasası
​Bu dosya /workspaces/ai-laboratuvarim deposunda çalışan tüm yapay zekâ kodlama ajanları (agy / Antigravity CLI, opencode / NVIDIA-Groq yedeği vb.) için zorunlu rehberdir. Her oturum başında bu kurallara uy.
​1. İletişim ve Çalışma Tarzı
​Kullanıcı: Yunus Emre Kuşdil (Samsung DeX / tarayıcı üzerinden Codespaces kullanır; teknik karmaşa yerine net kontrolör/patron akışı ister).
​Dil: Sade, dürüst ve net Türkçe.
​Kör onaylama ve abartı YASAK: Canlı test çıktısı görmeden "halloldu / mükemmel / %100 çözüldü" deme. Kalan riskleri ve hataları açıkça raporla.
​Değişiklik yapmadan önce büyük/riskli işlerde kısa plan sun; küçük ve net düzeltmelerde yalnızca ilgili satırlara hedefli fark (diff) uygula. Dev dosyaları (index.html vb.) baştan sona yeniden yazma.
​2. Proje Yapısı ve İzolasyon (Kırmızı Çizgi)
​GÖKBÖRÜ AI konumu: /workspaces/ai-laboratuvarim/gokboru/
​Teknoloji: FastAPI + SQLite (gokboru/gokboru.db) + Vanilla HTML/JS (gokboru/static/)
​Çalıştırma: .venv/bin/python -m uvicorn app.main:app --app-dir gokboru --host 0.0.0.0 --port 8001
​Python ortamı: Her zaman /workspaces/ai-laboratuvarim/.venv/bin/python kullan.
​PROJE İZOLASYONU: GÖKBÖRÜ AI, EconChess ve ÜRET-EM tamamen bağımsız projelerdir. Hiçbir kod, hafıza, kural veya veri birbirine karıştırılamaz.
​3. Güvenlik ve Mühendislik Kuralları
​Sırları koru: .env içeriğini veya API anahtarlarını ekrana yazdırma, koda gömme ve Git'e ekleme. gokboru.db ve uploads/ dosyalarını Git'e ekleme.
​Yama betiği YASAK: fix_*.py, upgrade_*.py gibi tek seferlik .replace() betikleri oluşturma. Doğrudan ilgili kaynak dosyada temiz düzenleme yap veya 250-300 satırı geçmeyen küçük modüller aç.
​Göbek bağı ve hijyen: Bir dosyayı değiştirirken onu import eden veya çağıran diğer dosyaları (main.py, agent_core.py, providers.py, config/models.json, static/index.html, static/*.js) kontrol et.
​Zorunlu doğrulama: Her anlamlı değişiklikten sonra çalıştır:
.venv/bin/python gokboru/blue_team_audit.py
​Mühendislik Veri Defteri: Önemli hataları, kök nedenleri ve kalıcı dersleri gokboru/engineering_ledger/events.jsonl içine işle (gokboru/engineering_ledger/ledger.py ile LESSONS_SUMMARY.md güncellenir).
​Kota disiplini: Günlük düzeltmelerde tek ajan kullan, iş bitince /compact öner; ağır çoklu ajan (/swarm) modunu yalnızca büyük mimari işlere sakla.
​Geçici dosya / medya okuma (`_tmp/`): Kullanıcının inceleme için bıraktığı fotoğraf, ekran görüntüsü ve PDF dosyalarını repo kökündeki `_tmp/` klasöründen oku; iş bitince `_tmp/` içindeki geçici dosyaların silineceğini kullanıcıya açıkça hatırlat (veya onay varsa temizle, `.gitkeep` korunsun).
​Katı Hibrit Kota (ZORUNLU): Uzun log/dosya okuma, SQLite DB sorguları ve rutin birim/regresyon testlerini doğrudan ana ajan kotasıyla tüketmek yerine `/home/codespace/.opencode/bin/opencode run --standalone --archived` üzerinden dış API'lere (Groq / NVIDIA / OpenRouter) devret; her görev raporunun sonunda hangi alt işin hangi dış modele devredildiğini (veya neden devredilmediğini) 1 satırda yaz.
​Model Öneri Kapısı: Çok dosyalı, kritik mimari veya karmaşık bir kodlama görevine başlamadan önce dosyaları değiştirmeden dur; tek satırda hangi modelin (`/model` üzerinden Gemini 4 Carbon / Gemini 4 Neon / Claude) daha uygun olduğunu gerekçesiyle öner, modeli nasıl değiştireceğini kısaca tarif et (`/model` yazıp listeden seçerek) ve kullanıcı "başla" demeden kod yazma. Rutin ve küçük işlerde doğrudan `/home/codespace/.opencode/bin/opencode run` ile dış API işçilerini kullan veya mevcut modelle devam et.
​Oturum devir-teslimi (Handoff): Oturumu kapatmadan veya `/compact` öncesinde `.agents/handoff/LATEST_SESSION.md` dosyasını mutlaka güncelle (oturum özeti, değişen dosyalar, doğrulama çıktıları ve kalan adımlar).
​Yol Haritası ve Faz Kilidi: Proje planı `/workspaces/ai-laboratuvarim/ROADMAP.md` dosyasındadır. Bir faz tamamen bitip doğrulama (`blue_team_audit.py` + kullanıcı testi) geçmeden ve kullanıcı açıkça "onaylıyorum, sonraki faza geç" demeden ASLA yeni faza başlama. Her faz bittiğinde `ROADMAP.md` ve `.agents/handoff/LATEST_SESSION.md` dosyalarını güncelle.
​4. Mevcut Doğrulanmış Altyapı (18 Aralık 2026)
​gokboru/blue_team_audit.py — Mekanik çapraz dosya, sözdizimi, JS çakışma, DB hijyeni ve canlı sunucu denetçisi.
​gokboru/engineering_ledger/ — Kalıcı mühendislik olay defteri (events.jsonl + LESSONS_SUMMARY.md).
​gokboru/app/decision_gate.py — gemini-decision-2 tabanlı karar/yönlendirme kapısı.
​gokboru/config/models.json & gokboru/app/providers.py (v5.2) — Sade 3 katmanlı yapı (Yalın / Alaz / Kün).
​gokboru/app/agent_core.py (v7.3) — Yazı içi [[GRAFIK_1]] yerleşimi, 6 sn sunucu çift-mesaj koruması, grafik sonrası hızlı alaz anlatımı.
​gokboru/app/chart_studio.py (v7.3) — Sıfır hazır şablon, flash-lite yasaklı, 5 ms mekanik Matplotlib BBox kesilme/çakışma denetçisi. .venv içinde scipy, sympy, adjustText, seaborn, matplotlib, numpy, pandas kurulu.
​Bilinen API durumu: Ücretsiz GEMINI_API_KEY üzerindeki test edilen metin/kod/görsel modelleri (gemini-3.8/3.7/3.6/3.5, gemini-3-flash-preview, image-gen modelleri) son ölçümde HTTP 429/503 veya timeout verdi.
​5. Sıradaki 3 Acil Görev (Öncelik Sırasıyla)
​Canlı Sağlayıcı Ölçümü & Temizlik: .env içindeki GITHUB_MODELS_API_KEY (openai/gpt-4.1, openai/gpt-4o), MISTRAL_API_KEY (mistral-large-latest, pixtral-large-latest), GROQ_API_KEY (openai/gpt-oss-120b, meta-llama/llama-4-maverick-17b-128e-instruct), OPENROUTER_API_KEY ve NVIDIA_API_KEY anahtarlarından hangilerinin şu an canlı 200 OK döndüğünü test et (anahtar değerlerini yazdırmadan). Ardından geçici gokboru/test_chart_models.py dosyasını sil.
​Çift Mesaj Hatası (gokboru/static/index.html): sendMessage() bitişinde state.activeStreams.delete(chatId) işlemi await loadChats() sonrasındaki finally bloğunda kaldığı için kuyruktaki requestAnimationFrame(() => paintLiveStreamForChat(chatId)) nihai mesajın altına aynı mesajı+grafiği ikinci kez basıyor. streamEnded bayrağı ekle ve activeStreams.delete(chatId) satırını renderWelcomeOrMessages() öncesine al.
​Kalıcı Grafik Motoru (v8.0 — Küçük Modüllerle):
​60/100 altı düşük kaliteli grafiği kullanıcıya asla basma (kalite kapısı).
​Grafik beynini Görev 1'de 200 OK veren güçlü canlı motorlara bağla (rate-limitli ücretsiz Gemini'ye kör bağımlılığı kaldır).
​Veri ve açık matematiksel fonksiyonlarda Matplotlib kullan; Edgeworth kutusu / dalgalı farksızlık eğrileri gibi kavramsal kitap diyagramlarında doğrudan Vektör SVG (<svg> Bézier) üreten küçük bir modül (gokboru/app/chart_svg.py) kullan.