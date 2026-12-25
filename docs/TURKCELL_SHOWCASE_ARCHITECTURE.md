# Gökbörü AI — Sistem Mimarisi ve Mühendislik Özeti

**Hedef Platform:** Render Free Tier (512 MB RAM, tek worker) + Turso Bulut SQLite + FastAPI + %100 Yerel Vanilla HTML/JS/CSS (sıfır harici CDN, sıfır derleme aracı).

## 1. Çekirdek Güvenilirlik ve Kota Ekonomisi (Blok I)

- **Asenkron Ağ ve Havuzlama (`http_client.py`):** FastAPI `lifespan` yönetiminde tekil `httpx.AsyncClient` ve senkron havuzlu `httpx.Client` katmanı; SSE akışlarında `Cache-Control: no-cache, no-transform` ve `X-Accel-Buffering: no` anti-tamponlama koruması.
- **Atomik Akış ve Kısmi Yanıt Koruması (`chat_lock.py`, `db.py`, `agent_core.py`):** Sohbet başına kilitleme ve `finally` bloğunda garantili `interrupted` kesinleştirme ile kopan akışlarda veri kaybının sıfırlanması.
- **Gölge-Fiyatlı Yönlendirici ve Devre Kesici (`quota_guard.py`, `router_welfare.py`):** Sabit `:free` model kimlikleri, RPM+TPM+RPD çift eksenli kova, 2× hata veya `TTFT > 8s` durumunda 60 saniyelik `OPEN -> HALF_OPEN` devre kesici, `<1 ms` sıfır-LLM gölge-fiyatlı $U(m,k)$ yönlendirme ve dürüst `requested_tier` / `resolved_tier` şeffaflığı.

## 2. Sıfır-OOM Hibrit İstemci Grafik Motoru (Blok II)

- **Sunucuda Sıfır Çizim Yükü (`chart_spec_v2.py`):** Sunucu 512 MB RAM üzerinde Matplotlib/SymPy yerine yalnızca Pydantic v2 `ChartSpecV2` JSON şartnamesi ve 1 turlu onarım çalıştırır.
- **Güvenli Yerel İstemci Motorları (`math_safe.js`, `theory_solver.js`, `theory_engine_v2.js`, `data_chart_v2.js`, `label_layout.js`, `diagram_and_3d_v2.js`, `math_svg_v2.js`):** Dinamik kod yürütme olmadan özyinelemeli matematik değerlendirici, evrensel 1B kesişim/türev çözücü, etkileşimli parametre sürgüleri, 8 yönlü AABB etiket çakışma önleyici, tembel yüklenen 3B motor ve MathJax v4 SVG desteği.
- **XSS Korumalı PDF Grafik Köprüsü (`pdf_chart_bridge.py`):** İstemcide çizilen vektör SVG/2× PNG çıktıları `<script>`, `on*=`, `javascript:` ve `<foreignObject>` temizliğinden geçirilerek PDF raporlara aktarılır.

## 3. Çekirdek Zekâ, Türkçe FTS5 ve Bellek Kalkanı (Blok III)

- **Sıfır-LLM `<1 ms` Yönlendirme & ≤450 Token İstem (`fast_router_v2.py`, `prompt_builder_v2.py`):** Ön-LLM karar maliyeti sıfırlanır; modüler sistem istemi Context Rot'u önlemek için ≤450 token tavanında tutulur.
- **Sağlayıcı Kalibrasyonu & Fiziksel Modlar (`reasoning_calibration.py`, `mode_pipelines.py`):** Sağlayıcıya özel HTTP 400 / 0-token kesilmelerini önleyen kalibrasyon ve fiziksel olarak ayrılmış `yalin` / `alaz` / `kun` yürütme boru hatları.
- **Akademik Alaka Kapısı & Türkçe FTS5 (`academic_gate.py`, `turkish_fts_shield.py`):** OpenAlex `title_and_abstract.search` + `score >= 0.70` ve `>= %40` anahtar kelime örtüşmesi; `tr_fold()` Türkçe harf katlama ve `ADD/UPDATE/NOOP/CONFLICT/REJECT_POISON` bellek zehirlenmesi kalkanı.

## 4. Güvenlik, Mobil UX ve Mekanik Doğrulama (Blok IV–V & Dalga 2)

- **Güvenli HTML/JS Canvas Koruması (`canvas_sandbox_guard.py`):** Katı CSP (`connect-src 'none'`, `default-src 'none'`) ve yalnızca `sandbox="allow-scripts"` sözleşmesi.
- **WCAG AA Mobil/UX Katmanı (`design_tokens_v2.css`, `composer_ux_v2.js`, `stream_ux_v2.js`):** Sıfır-CDN koyu/açık `>= 4.5:1` kontrast, `100dvh` + `safe-area-inset`, `44px` dokunma hedefleri, `visualViewport` klavye dengeleme, IME güvenli gönderim ve akıllı kaydırma/kesinti toparlama.
- **Mekanik Blue Team & Kanarya Kapıları (`ast_guard.py`, `blue_team_gate_v2.py`, `canary_probe.py`, `release_freeze.py`):** Her fazda otomatik AST, gizli anahtar, JS güvenlik, defter bütünlüğü, 50 senaryoluk regresyon süiti ve 512 MB RSS / TTFT kanarya denetimi.
