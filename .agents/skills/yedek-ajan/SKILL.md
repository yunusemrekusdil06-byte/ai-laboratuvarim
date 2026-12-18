---
name: yedek-ajan
description: >-
  Antigravity (agy) kotası dolduğunda, hız sınırına takıldığında veya kullanıcı
  yedek kodlama ajanına (OpenCode) geçmek istediğinde kullanılır. Kök dizindeki
  opencode.jsonc yapılandırması ile canlı doğrulanmış NVIDIA, Groq ve OpenRouter
  modellerini .env anahtarlarını ekrana basmadan başlatır ve AGENTS.md kurallarıyla
  güvenli devir-teslim (handoff) yürütür.
---

# Yedek Ajan (OpenCode) Çalıştırma Rehberi

Bu skill, Antigravity (`agy`) yerine veya kotanın zorlandığı anlarda **OpenCode** (`opencode`) kodlama ajanını canlı 200 OK doğrulanmış **Groq / NVIDIA / OpenRouter** motorlarıyla güvenli biçimde devreye almak için kullanılır.

## Güvenlik ve Kurallar (Kırmızı Çizgiler)

1. **Sırları koru:** `.env` içeriğini veya API anahtarlarını asla ekrana basma (`cat .env`, `echo $GROQ_API_KEY` vb. yasak).
2. **Anayasa uyumu:** Her yedek ajan oturumu [AGENTS.md](../../../AGENTS.md) kurallarına tabidir; `gokboru/`, `EconChess` ve `ÜRET-EM` izolasyonu bozulmaz.
3. **Python ortamı:** Her zaman `/workspaces/ai-laboratuvarim/.venv/bin/python` kullanılır.
4. **Kör onaylama yok:** Kod değişikliği sonrası `.venv/bin/python gokboru/blue_team_audit.py` çalıştırılmadan iş tamamlandı sayılmaz.

## Canlı Doğrulanmış Yedek Model Matrisi

Yapılandırma dosyası: [opencode.jsonc](../../../opencode.jsonc)

| Kullanım Senaryosu | Önerilen Model (`-m`) | Sağlayıcı | Özellik |
| :--- | :--- | :--- | :--- |
| Varsayılan / Dengeli Kod | `groq/openai/gpt-oss-120b` | Groq | 120B, çok hızlı (~366 ms) |
| Ultra Hızlı Küçük İşler | `groq/qwen/qwen3.8-27b` | Groq | 27B, anlık (~169 ms) |
| Dengeli Analiz & Kod | `nvidia/qwen/qwen4-35b-a3b` | NVIDIA NIM | 35B MoE (~563 ms) |
| Derin Mimari / Muhakeme | `nvidia/nvidia/nemotron-3-ultra-550b-a55b` | NVIDIA NIM | 550B (~1011 ms) |
| Görsel + Kod Analizi | `nvidia/nvidia/nemotron-3.5-super-vl-120b-a12b` | NVIDIA NIM | 120B VL (~612 ms) |
| Ücretsiz Acil Yedek | `openrouter/openrouter/free` | OpenRouter | Otomatik free yönlendirme |

> Not: Mistral AI (HTTP 402/403 abonelik/bütçe engeli) ve GitHub Models (geçersiz plain-text yanıt) canlı testten geçmediği için etkin listeye alınmamıştır.

## Adım Adım Çalıştırma

### 1. Ortamı Yükle ve Yapılandırmayı Doğrula (Sır Basmadan)

```bash
cd /workspaces/ai-laboratuvarim
set -a && source .env && set +a
opencode debug config
opencode models --standalone | grep -E '^(groq|nvidia|openrouter)/'
```

### 2. Etkileşimli Yedek Oturum Başlat

```bash
cd /workspaces/ai-laboratuvarim
set -a && source .env && set +a
opencode --standalone
```

### 3. Tek Komutluk Yedek Görev Çalıştır

```bash
cd /workspaces/ai-laboratuvarim
set -a && source .env && set +a
opencode run --standalone -m groq/openai/gpt-oss-120b "AGENTS.md kurallarına uyarak ilgili görevi yap."
```

Derin mimari veya ağır hata ayıklama için modeli değiştir:

```bash
opencode run --standalone -m nvidia/nvidia/nemotron-3-ultra-550b-a55b "<görev>"
```

## Devir-Teslim (Handoff) ve Doğrulama

1. Yedek ajan işini bitirdikten sonra yapılan değişiklikleri denetle:
   ```bash
   git status --short
   git diff --stat
   ```
2. Zorunlu mekanik denetimi çalıştır:
   ```bash
   /workspaces/ai-laboratuvarim/.venv/bin/python /workspaces/ai-laboratuvarim/gokboru/blue_team_audit.py
   ```
3. Önemli hata veya kalıcı ders çıktıysa `gokboru/engineering_ledger/events.jsonl` kaydını güncelle.
