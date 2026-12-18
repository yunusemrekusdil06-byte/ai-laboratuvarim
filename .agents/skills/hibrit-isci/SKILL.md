---
name: hibrit-isci
description: >-
  Antigravity (agy) ana kontrolör/mimar rolünde kalırken rutin kod incelemesi,
  ikinci görüş, küçük hedefli görevler veya kota tasarrufu gerektiren alt işleri
  OpenCode (opencode run --standalone) üzerinden Groq, NVIDIA veya OpenRouter
  işçi modellerine delege etmek için kullanılır.
---

# Hibrit İşçi (Patron = AGY, İşçi = OpenCode) Akışı

Bu skill, yüksek kaliteli **Antigravity (`agy`)** kotasını planlama, kritik karar ve nihai doğrulamaya saklarken; düşük maliyetli/ücretsiz **Groq / NVIDIA / OpenRouter** modellerini **OpenCode** üzerinden kontrollü alt işçi olarak çalıştırmak için kullanılır.

## Rol Dağılımı

- **Patron / Kontrolör (`agy`)**: Görevi sınırlar, işçiye net kapsam verir, dönen çıktıyı/farkı inceler, `blue_team_audit.py` ile doğrular ve kullanıcıya dürüst rapor sunar.
- **İşçi (`opencode run --standalone`)**: Verilen dar kapsamda analiz, kod incelemesi, ikinci görüş, test taslağı veya hedefli küçük düzenleme üretir.
- **Kör güven yasak:** İşçinin ürettiği hiçbir kod veya iddia patron tarafından dosya/komut çıktısıyla doğrulanmadan kabul edilmez.

## Göreve Göre İşçi Modeli Seçimi

| İşçi Tipi | Model (`-m`) | Ne Zaman Seçilir? |
| :--- | :--- | :--- |
| Hızlı Tarama / Özet İşçisi | `groq/qwen/qwen3.8-27b` | Log özeti, hızlı dosya taraması, kısa taslak |
| Standart Kod İşçisi | `groq/openai/gpt-oss-120b` | Hedefli diff, test yazımı, hata ayıklama |
| İkinci Görüş / Kod İnceleyici | `nvidia/qwen/qwen4-35b-a3b` | Çapraz kod incelemesi, regresyon kontrolü |
| Derin Mimari İşçisi | `nvidia/nvidia/nemotron-3-ultra-550b-a55b` | Karmaşık kök neden analizi, mimari karşılaştırma |
| Acil Ücretsiz Yedek İşçi | `openrouter/openrouter/free` | Groq/NVIDIA geçici 429 verirse |

## Çalıştırma Prosedürü

### 1. Salt-Okunur Analiz / İkinci Görüş İşçisi (Önerilen İlk Mod)

Oturum listesini kirletmemek için `--archived` bayrağını kullan ve `.env` değerlerini asla ekrana basma:

```bash
cd /workspaces/ai-laboratuvarim
set -a && source .env && set +a
opencode run --standalone --archived -m nvidia/qwen/qwen4-35b-a3b \
  "Yalnızca salt-okunur inceleme yap, dosya değiştirme. gokboru/static/index.html içindeki sendMessage() akışında çift mesaj riskini satır numaralarıyla raporla."
```

### 2. Dar Kapsamlı Uygulama İşçisi

İşçiye her zaman **tam dosya yolu**, **değiştirilmeyecek sınırlar** ve **beklenen çıktı formatı** ver:

```bash
cd /workspaces/ai-laboratuvarim
set -a && source .env && set +a
opencode run --standalone --archived -m groq/openai/gpt-oss-120b \
  "AGENTS.md kurallarına uy. Yalnızca <hedef_dosya> içinde <hedef_düzeltme> yap; yama betiği (fix_*.py) oluşturma, başka dosyaya dokunma."
```

### 3. Patron Doğrulaması (Zorunlu)

İşçi tamamlandıktan sonra patron (`agy`) mutlaka şu kontrolleri yapar:

1. Sadece hedeflenen dosyaların değiştiğini doğrula:
   ```bash
   git status --short
   git diff
   ```
2. Mekanik ve güvenlik denetimini çalıştır:
   ```bash
   /workspaces/ai-laboratuvarim/.venv/bin/python /workspaces/ai-laboratuvarim/gokboru/blue_team_audit.py
   ```
3. İşçinin tespitlerini veya düzeltmesini gerçek test çıktısıyla kanıtla; kanıtlanmamış iddia raporlama.

## Sınırlar ve Yasaklar

- `.env` içeriği, API anahtarları, `gokboru.db` veya `uploads/` verileri işçi prompt'una gömülmez.
- Büyük ve çok dosyalı mimari yeniden yazımlar tek kör işçi çağrısına verilmez; patron önce planı böler.
- Bir işçi 429/503 veya timeout verirse listedeki bir sonraki canlı 200 OK sağlayıcıya geçilir.
