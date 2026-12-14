"""
GÖKBÖRÜ AI v3.0 — Dinamik Sistem Manifestosu ve Öz-Farkındalık Katmanı
Dosya: gokboru/app/manifest_builder.py (Faz 1 — Part 1)

Sorumluluklar:
1. Uygulama başlarken gerçek .env anahtarlarını ve aktif AI sağlayıcılarını doğrulamak.
2. Gökbörü'nün sahip olduğu gerçek modları, arayüz butonlarını, slash komutlarını ve araçları
   her sohbet oturumunun sistem istemine şeffafça enjekte etmek.
3. Sahte iç doküman kodu, uydurma Zenodo/DOI adresi veya bağlı olmayan API (ör. Claude)
   iddialarını sistem seviyesinde kesin olarak engellemek.
4. Aktif/tamamlanan "Uyurken Ara" (async_jobs) görevlerini ana sohbet modelinin görebilmesini sağlamak.

Test Etme:
    python gokboru/app/manifest_builder.py
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Sequence

try:
    from app.providers import ModelRouter, load_all_env_keys
    from app.tools_sandbox import ALLOWED_SELF_FILES
except ImportError:
    from providers import ModelRouter, load_all_env_keys
    from tools_sandbox import ALLOWED_SELF_FILES


PLATFORM_VERSION = "3.0.0-phase1"

# Gökbörü'nün gerçekte sahip olduğu modlar (uydurma yok, birebir kod karşılığı)
REAL_MODES: Dict[str, str] = {
    "fast": "Hızlı Mod: Düşük gecikmeli yanıt (aktifse Groq birincil, yedek Gemini/OpenRouter).",
    "deep": "Derin Analiz Modu: Yüksek düşünme derinliği, kapsamlı mekanizma ve belge sentezi.",
    "council": "Konsey Modu: İki aşamalı çapraz hakemlik (birincil analiz + farklı bir modelle hakem denetimi + nihai sentez).",
    "devil": "Çürüt (Şeytanın Avukatı) Modu: Onaylamayı kapatır; varsayımlara, zayıf noktalara ve çelişkilere stres testi uygular.",
}

# Arayüzdeki gerçek özellikler ve bilişsel laboratuvarlar
REAL_FEATURES: Dict[str, str] = {
    "Dallandır (Fork)": "Mevcut sohbetin seçilen bir mesajına kadar olan bağlamını kopyalayıp yeni bir paralel sohbet dalı açar.",
    "Yaşayan Not Defteri": "Sohbetlerden otomatik veya elle Markdown not sayfaları tutar; ortak çalışma alanı destekler.",
    "2 Kişilik Podcast": "Sohbet, PDF veya Not Defteri içeriğinden iki sunuculu Türkçe MP3 sesli tartışma üretir.",
    "Brier Skor (Karar Günlüğü)": "Olasılıklı tahminleri kaydeder, sonuçlandığında Brier Skoru = (p - o)^2 ile kalibrasyon ve aşırı güven sapmasını ölçer.",
    "Sınav Koçu (FSRS)": "Aralıklı tekrar (FSRS) algoritmasıyla çalışma kartları tutar ve tekrar zamanı planlar.",
    "Kavram Ağı (Knowledge Graph)": "Sohbetlerde geçen kavramlar arasındaki ilişkileri düğüm ve bağ olarak veritabanında biriktirir.",
    "Uyurken Ara (Arka Plan Kuyruğu)": "Uzun akademik ve web araştırmalarını arka planda yürütür, durumu SQLite async_jobs tablosunda tutar ve sonucu Not Defterine kaydeder.",
    "Öz-Geliştir (Sandbox)": "app/ altındaki izinli kaynak dosyalarını okuyabilir ve önerilen değişiklikleri izole sandbox testinden geçirebilir; kullanıcı onayı olmadan canlı kodu değiştirmez.",
    "Hafıza & Kural Anayasası": "Profil bazlı çekirdek profil, öğrenilen hafıza ve kırmızı çizgi kurallarını SQLite'ta kalıcı saklar.",
}

# Gerçekte tanımlı slash komutları (olmayan /model gibi komutlar yasaktır)
REAL_SLASH_COMMANDS: Dict[str, str] = {
    "/hizli": "Hızlı Mod ile yanıtla",
    "/derin": "Derin Analiz Modu ile yanıtla",
    "/konsey": "Konsey Modu (çift yapay zekâ hakemlik) ile yanıtla",
    "/curut": "Çürüt (Şeytanın Avukatı) Modu ile yanıtla",
    "/akademik": "OpenAlex ve arXiv hakemli makale taraması yap",
    "/resmigazete": "Günün T.C. Resmi Gazete fihristini tara",
    "/python": "İzole Python hesap ve Matplotlib grafik motorunu çalıştır",
    "/ozgelistir": "Kendi izinli kaynak dosyalarını incele",
}

# Bilinen harici sağlayıcılar — .env içinde yoksa açıkça BAĞLI DEĞİL olarak raporlanır
OPTIONAL_UNCONFIGURED_PROVIDERS: Tuple[str, ...] = (
    "Anthropic Claude (Doğrudan API)",
    "OpenAI (Doğrudan API)",
    "Cerebras",
    "Mistral AI",
)


def _inspect_providers(router: Optional[ModelRouter] = None) -> Dict[str, Any]:
    """
    Mevcut router veya .env üzerinden gerçek aktif sağlayıcıları ve modelleri tespit eder.
    Hiçbir zaman ağ hatasında çökmez; yapılandırılmamış sağlayıcıları açıkça false döner.
    """
    if router is not None:
        keys = getattr(router, "keys", {}) or {}
        try:
            summary = router.status_summary()
        except Exception:
            summary = {
                "gemini": {"configured": bool(keys.get("GEMINI_API_KEY")), "active_chain": []},
                "groq": {"configured": bool(keys.get("GROQ_API_KEY")), "active_chain": []},
                "openrouter": {"configured": bool(keys.get("OPENROUTER_API_KEY")), "active_chain": []},
                "tavily": {"configured": bool(keys.get("TAVILY_API_KEY"))},
            }
        return summary

    keys = load_all_env_keys()
    return {
        "gemini": {"configured": bool(keys.get("GEMINI_API_KEY")), "active_chain": []},
        "groq": {"configured": bool(keys.get("GROQ_API_KEY")), "active_chain": []},
        "openrouter": {"configured": bool(keys.get("OPENROUTER_API_KEY")), "active_chain": []},
        "tavily": {"configured": bool(keys.get("TAVILY_API_KEY"))},
    }


def build_manifest_dict(
    router: Optional[ModelRouter] = None,
    async_jobs: Optional[Sequence[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """API (/api/manifest) ve sistem istemi için yapısal Sistem Manifestosu sözlüğü üretir."""
    prov = _inspect_providers(router=router)

    active_llm_providers: List[Dict[str, Any]] = []
    inactive_providers: List[str] = list(OPTIONAL_UNCONFIGURED_PROVIDERS)

    for key_name, display_name in (
        ("gemini", "Google AI Studio (Gemini)"),
        ("groq", "Groq"),
        ("openrouter", "OpenRouter"),
    ):
        info = prov.get(key_name) or {}
        if info.get("configured"):
            active_llm_providers.append(
                {
                    "id": key_name,
                    "name": display_name,
                    "models": list(info.get("active_chain") or []),
                }
            )
        else:
            inactive_providers.append(display_name)

    tavily_active = bool((prov.get("tavily") or {}).get("configured"))

    jobs_summary: List[Dict[str, Any]] = []
    for j in list(async_jobs or [])[:6]:
        jobs_summary.append(
            {
                "id": j.get("id"),
                "query": str(j.get("query") or "")[:160],
                "status": str(j.get("status") or "unknown"),
                "progress_note": str(j.get("progress_note") or "")[:160],
                "result_page_id": j.get("result_page_id"),
            }
        )

    return {
        "platform": "GÖKBÖRÜ AI",
        "version": PLATFORM_VERSION,
        "developers": ["Yunus Emre Kuşdil", "Samet Temizer"],
        "active_llm_providers": active_llm_providers,
        "inactive_or_unconnected_providers": inactive_providers,
        "web_search_active": tavily_active,
        "modes": dict(REAL_MODES),
        "features": dict(REAL_FEATURES),
        "slash_commands": dict(REAL_SLASH_COMMANDS),
        "self_code_files": sorted(ALLOWED_SELF_FILES),
        "recent_async_jobs": jobs_summary,
    }


def render_manifest_prompt(
    router: Optional[ModelRouter] = None,
    async_jobs: Optional[Sequence[Dict[str, Any]]] = None,
) -> str:
    """
    Her sohbet turunda sistem istemine enjekte edilecek kesin Öz-Farkındalık Manifestosunu üretir.
    """
    m = build_manifest_dict(router=router, async_jobs=async_jobs)

    active_lines: List[str] = []
    for p in m["active_llm_providers"]:
        models_txt = ", ".join(p["models"]) if p["models"] else "otomatik keşif"
        active_lines.append(f"  - {p['name']} ({p['id']}): AKTİF | Modeller: {models_txt}")
    if not active_lines:
        active_lines.append("  - Şu an tanımlı aktif dil modeli anahtarı görünmüyor.")

    inactive_txt = ", ".join(m["inactive_or_unconnected_providers"])
    modes_lines = [f"  - {k}: {v}" for k, v in m["modes"].items()]
    feature_lines = [f"  - {k}: {v}" for k, v in m["features"].items()]
    cmd_lines = [f"  - {k}: {v}" for k, v in m["slash_commands"].items()]

    jobs_block = ""
    if m["recent_async_jobs"]:
        j_lines = [
            f"  - Görev #{j['id']} [{j['status']}]: \"{j['query']}\" — Durum: {j['progress_note']}"
            + (f" (Not Sayfası ID: {j['result_page_id']})" if j.get("result_page_id") else "")
            for j in m["recent_async_jobs"]
        ]
        jobs_block = "\nSON 'UYURKEN ARA' ARKA PLAN GÖREVLERİ (DOĞRUDAN GÖREBİLİYORSUN):\n" + "\n".join(j_lines)
    else:
        jobs_block = "\nSON 'UYURKEN ARA' ARKA PLAN GÖREVLERİ: Bu profilde henüz kayıtlı görev yok."

    return (
        "=== GÖKBÖRÜ SİSTEM MANİFESTOSU (GERÇEK YETENEK VE SINIR HARİTASI) ===\n"
        f"Platform: {m['platform']} ({m['version']}) | Geliştiriciler: {', '.join(m['developers'])}\n"
        "AKTİF BAĞLI YAPAY ZEKÂ SAĞLAYICILARI (.env DOĞRULAMALI):\n"
        + "\n".join(active_lines)
        + f"\nBAĞLI OLMAYAN / KURULU OLMAYAN SAĞLAYICILAR: {inactive_txt}\n"
        + f"CANLI WEB ARAMASI (Tavily): {'AKTİF' if m['web_search_active'] else 'KAPALI'}\n"
        + f"OKUNABİLİR KENDİ KAYNAK DOSYALARIN (app/): {', '.join(m['self_code_files'])}\n\n"
        + "SAHİP OLDUĞUN GERÇEK MODLAR:\n"
        + "\n".join(modes_lines)
        + "\n\nARAYÜZDEKİ GERÇEK ÖZELLİKLER VE LABORATUVARLAR:\n"
        + "\n".join(feature_lines)
        + "\n\nTANIMLI SLASH KOMUTLARI:\n"
        + "\n".join(cmd_lines)
        + jobs_block
        + "\n\nKESİN ÖZ-FARKINDALIK VE SIFIR UYDURMA ANAYASASI:\n"
        + "1. Kendi modların, arayüz özelliklerin veya bağlı API'lerin sorulduğunda YALNIZCA yukarıdaki gerçek manifestoya dayanarak net ve dürüst cevap ver.\n"
        + "2. BAĞLI OLMAYAN bir sağlayıcıyı (ör. Anthropic Claude doğrudan API'si bağlı değilse 'Claude kullanıyorum') ASLA aktifmiş gibi iddia etme.\n"
        + "3. Sistemde var olmayan bir slash komutu (ör. '/model claude'), uydurma iç doküman kodu (ör. 'GB-2025-R01') veya sahte DOI/Zenodo adresi (ör. '10.5281/zenodo...') KESİNLİKLE UYDURMA.\n"
        + "4. TÜRKÇE DÜŞÜNME PROTOKOLÜ: İç muhakeme (düşünme süreci) ve nihai yanıtlarının tamamını doğal, akıcı ve net TÜRKÇE ile yürüt (yalnızca teknik/akademik terimlerin parantez içi İngilizce karşılığı hariç)."
    )


# =============================================================================
# DAHİLİ BİRİM TESTLERİ (FAZ 1 — PART 1 KABUL TESTİ)
# =============================================================================

def _run_self_tests() -> None:
    class _FakeRouter:
        keys = {"GEMINI_API_KEY": "x", "GROQ_API_KEY": "y", "OPENROUTER_API_KEY": "", "TAVILY_API_KEY": "t"}

        def status_summary(self) -> Dict[str, Any]:
            return {
                "gemini": {"configured": True, "active_chain": ["gemini-4-hydrogen"]},
                "groq": {"configured": True, "active_chain": ["openai/gpt-oss-120b"]},
                "openrouter": {"configured": False, "active_chain": []},
                "tavily": {"configured": True},
            }

    sample_jobs = [
        {"id": 7, "query": "Nörofinansta kayıptan kaçınma", "status": "done", "progress_note": "Kaydedildi", "result_page_id": 12}
    ]

    manifest_dict = build_manifest_dict(router=_FakeRouter(), async_jobs=sample_jobs)  # type: ignore[arg-type]
    assert len(manifest_dict["active_llm_providers"]) == 2
    assert any("Anthropic Claude" in p for p in manifest_dict["inactive_or_unconnected_providers"])
    assert "Dallandır (Fork)" in manifest_dict["features"]
    assert manifest_dict["recent_async_jobs"][0]["id"] == 7

    prompt_text = render_manifest_prompt(router=_FakeRouter(), async_jobs=sample_jobs)  # type: ignore[arg-type]
    assert "gemini-4-hydrogen" in prompt_text
    assert "BAĞLI OLMAYAN / KURULU OLMAYAN SAĞLAYICILAR" in prompt_text
    assert "Nörofinansta kayıptan kaçınma" in prompt_text
    assert "TÜRKÇE DÜŞÜNME PROTOKOLÜ" in prompt_text
    assert "KESİNLİKLE UYDURMA" in prompt_text

    print("FAZ 1 — PART 1 (manifest_builder.py) TÜM TESTLER GEÇTİ (2/2)!")


if __name__ == "__main__":
    _run_self_tests()