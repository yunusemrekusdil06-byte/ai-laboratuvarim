# AGENTS.md — GÖKBÖRÜ AI Ortak Çalışma Anayasası

Tüm kodlama ajanları (agy / Antigravity, opencode vb.) için zorunlu rehber. Ayrıntılı kurallar: `.agents/rules/ceo_constitution.md`.

## 1. İletişim
- Kullanıcı: Yunus Emre Kuşdil. Dil: sade, dürüst Türkçe.
- Canlı test çıktısı görmeden "halloldu / %100" deme; kalan riskleri açık yaz.
- Büyük/riskli işte kısa plan sun; küçükte hedefli diff uygula. Dev dosyaları (index.html) baştan yazma.

## 2. Proje ve İzolasyon
- Konum: `gokboru/` — FastAPI + SQLite (`gokboru/gokboru.db`) + Vanilla HTML/JS (`gokboru/static/`).
- Çalıştırma: `.venv/bin/python -m uvicorn app.main:app --app-dir gokboru --host 0.0.0.0 --port 8001` (repo kökünden).
- Python: her zaman `.venv/bin/python`.
- GÖKBÖRÜ AI, EconChess ve ÜRET-EM bağımsızdır; kod/hafıza/veri karıştırılmaz.

## 3. Güvenlik ve Mühendislik
- `.env` / `gokboru/.env` içeriğini yazdırma, koda gömme, Git'e ekleme. `gokboru.db` ve `uploads/` Git'e girmez.
- Gemini çağrılarında anahtar yalnızca `x-goog-api-key` HTTP başlığıyla gider (`?key=` YASAK).
- `fix_*.py` / `upgrade_*.py` tek seferlik yama betiği YASAK; kaynağı doğrudan düzenle (modül ≤ 300 satır).
- Dosya değiştirirken onu import eden/çağıran dosyaları kontrol et.
- Değiştirilen statik JS/CSS için `index.html` içindeki `?v=` sürümünü artır.
- Her anlamlı değişiklikten sonra: `.venv/bin/python gokboru/blue_team_audit.py --strict`.
- Önemli hata ve kalıcı dersleri `gokboru/engineering_ledger/events.jsonl` içine işle (`ledger.py` özeti yeniler).
- Fallback maskeleme yasak: bir sağlayıcı başarısız olduysa bunu gizleme, raporla.

## 4. Çalışma Disiplini
- Faz kilidi: `ROADMAP.md`'deki faz, kullanıcı "onaylıyorum" demeden başlamaz.
- Oturum sonu: `.agents/handoff/LATEST_SESSION.md` güncelle.
- Rutin tarama/test işlerini `scripts/holding_team.py` ile dış API işçilerine (Groq / Gemini / OpenRouter) devret; raporun sonunda neyin kime devredildiğini 1 satır yaz.
- Emekli/kapalı: GitHub Models ve Mistral kullanılmaz. NVIDIA chat, ElevenLabs şu an anahtar/hesap hatalıdır.
- `_tmp/` içindeki kullanıcı medyası iş bitince silinir (`.gitkeep` kalır); kullanıcıya hatırlat.

## 5. Mevcut Altyapı
- `blue_team_audit.py` (yerel kontroller; üçüncü taraf API sağlığını ölçmez), `engineering_ledger/`, `app/decision_gate.py`, `config/models.json`, `app/providers.py`, `app/agent_core.py`, `app/chart_studio.py`, `app/google_tools.py`, `app/voice_tts.py`.
