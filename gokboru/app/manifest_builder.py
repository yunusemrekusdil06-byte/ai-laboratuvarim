"""
GÖKBÖRÜ AI v4.0 — Dinamik Sistem Manifestosu (Yalın/Alaz/Kün + 2026 Çoklu-Uzman Senkronu)
Dosya: gokboru/app/manifest_builder.py

Not: Bu manifesto artık her sıradan sohbette bağlamı kirletmez; yalnızca kullanıcı
Gökbörü'nün kendi modlarını, aktif motorlarını, mimarisini veya görevlerini sorduğunda yüklenir.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    from app.providers import ModelRouter, TIER_DEFINITIONS, load_all_env_keys
    from app.tools_sandbox import ALLOWED_SELF_FILES
except ImportError:
    from providers import ModelRouter, TIER_DEFINITIONS, load_all_env_keys
    from tools_sandbox import ALLOWED_SELF_FILES


PLATFORM_VERSION = "4.0.0-dalga1"

REAL_TIERS: Dict[str, str] = {
    "yalin": "Gökbörü Yalın (Sistem-1): Ultra hızlı, kısa ve doğrudan yanıtlar (Groq Qwen 3.8 / NVIDIA Lightning / Gemini Flash-Lite).",
    "alaz": "Gökbörü Alaz (Dengeli Analiz): Günlük derinlik, canlı web/YouTube ve araç sentezi (Qwen4-35B-A3B / Gemini 3 Flash orta düşünme / GLM-5.3).",
    "kun": "Gökbörü Kün (Sistem-2 Zirve Akıl): Gerçek yüksek düşünme bütçesiyle çok katmanlı analitik muhakeme (Kimi K3.1 Pro 3T / Nemotron 3 Ultra 550B / Step-5 / Gemini 3 Flash yüksek düşünme).",
}

REAL_MODES: Dict[str, str] = {
    "fast": "Standart akış modu (aktif katmana göre çalışır).",
    "deep": "Derin Analiz modu (Kün katmanını ve yüksek düşünme bütçesini tetikler).",
    "council": "Konsey modu (birincil Kün analizi + farklı model ailesinden bağımsız hakem eleştirisi + nihai sentez).",
    "devil": "Şeytanın Avukatı (Çürüt) modu (onaylamayı kapatıp varsayımlara stres testi uygular).",
}

REAL_FEATURES: Dict[str, str] = {
    "Çoklu-Uzman Orkestrasyon": "Yalın, Alaz ve Kün katmanlarında NVIDIA Build (NIM), OpenRouter, Google Gemini, Mistral ve Groq motorlarını görevine göre yönlendirir.",
    "Almila & Bora Canlı Ses": "Canlı MP3 akışlı, 1.0x-2.0x hız ayarlı konuşma ve Whisper ses tanıma.",
    "Canlı Web & YouTube Tarayıcı": "Ücretsiz DuckDuckGo + canlı YouTube kanal RSS + Jina tam sayfa okuyucu + otomatik yedek arama.",
    "Dallandır (Fork) & Yaşayan Not Defteri": "Paralel sohbet dalları ve kalıcı Markdown not sayfaları.",
    "Brier Skor / Sınav Koçu (FSRS) / Kavram Ağı": "Tahmin kalibrasyonu, aralıklı tekrar kartları ve bilgi grafı.",
    "Uyurken Ara (Arka Plan Kuyruğu)": "Uzun araştırmaları SQLite async_jobs tablosunda arka planda yürütür.",
    "Grafik Motoru (Chart Studio v8.0)": "Veri/denklem için Matplotlib + 5 ms BBox geometri denetçisi, kavramsal diyagramlar için Vektör SVG (<svg> Bézier) ve zorunlu 60/100 görsel hakem kalite kapısı.",
    "Öz-Geliştir (Sandbox)": "Yalnızca yönetici için app/ kaynak dosyalarını okuma ve izole test.",
}

REAL_SLASH_COMMANDS: Dict[str, str] = {
    "/yalin": "Yalın (hızlı) katmanla yanıtla",
    "/alaz": "Alaz (dengeli) katmanla yanıtla",
    "/kun": "Kün (zirve derin muhakeme) katmanıyla yanıtla",
    "/konsey": "Konsey (çapraz hakemlik) moduyla yanıtla",
    "/curut": "Şeytanın Avukatı (varsayım stres testi) moduyla yanıtla",
    "/akademik": "OpenAlex ve arXiv hakemli makale taraması yap",
    "/resmigazete": "Günün T.C. Resmi Gazete fihristini tara",
    "/python": "İzole Python hesap ve grafik motorunu çalıştır",
    "/ozgelistir": "Kendi izinli kaynak dosyalarını incele (Yönetici)",
}

OPTIONAL_UNCONFIGURED_PROVIDERS: Tuple[str, ...] = (
    "Anthropic Claude (Doğrudan API)",
    "OpenAI (Doğrudan API)",
)


def _inspect_providers(router: Optional[ModelRouter] = None) -> Dict[str, Any]:
    if router is not None:
        try:
            return router.status_summary()
        except Exception:
            pass
    keys = load_all_env_keys()
    out_prov = {
        pid: {"configured": bool(keys.get(env_k)), "active_chain": []}
        for pid, env_k in (
            ("nvidia", "NVIDIA_API_KEY"),
            ("gemini", "GEMINI_API_KEY"),
            ("openrouter", "OPENROUTER_API_KEY"),
            ("mistral", "MISTRAL_API_KEY"),
            ("groq", "GROQ_API_KEY"),
            ("github", "GITHUB_MODELS_API_KEY"),
            ("cerebras", "CEREBRAS_API_KEY"),
        )
    }
    out_prov["bilge"] = {
        "configured": bool(keys.get("BILGE_API_BASE_URL") or keys.get("BILGE_API_KEY")),
        "active_chain": [keys.get("BILGE_MODEL") or "bilge-gemma3-27b-it"] if keys.get("BILGE_API_BASE_URL") else [],
    }
    return out_prov


def build_manifest_dict(
    router: Optional[ModelRouter] = None,
    async_jobs: Optional[Sequence[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    prov = _inspect_providers(router=router)

    active_llm_providers: List[Dict[str, Any]] = []
    inactive_providers: List[str] = list(OPTIONAL_UNCONFIGURED_PROVIDERS)

    for key_name, display_name in (
        ("nvidia", "NVIDIA Build (NIM 2026)"),
        ("openrouter", "OpenRouter (2026 Free)"),
        ("gemini", "Google AI Studio (Gemini)"),
        ("mistral", "Mistral AI"),
        ("groq", "Groq"),
        ("github", "GitHub Models"),
        ("cerebras", "Cerebras"),
        ("bilge", "BİLGE AI"),
    ):
        info = prov.get(key_name) or {}
        if info.get("configured"):
            active_llm_providers.append({
                "id": key_name,
                "name": display_name,
                "models": list(info.get("active_chain") or []),
            })
        else:
            inactive_providers.append(display_name)

    jobs_summary: List[Dict[str, Any]] = []
    for j in list(async_jobs or [])[:6]:
        jobs_summary.append({
            "id": j.get("id"),
            "query": str(j.get("query") or "")[:160],
            "status": str(j.get("status") or "unknown"),
            "progress_note": str(j.get("progress_note") or "")[:160],
            "result_page_id": j.get("result_page_id"),
        })

    return {
        "platform": "GÖKBÖRÜ AI",
        "version": PLATFORM_VERSION,
        "developers": ["Yunus Emre Kuşdil", "Samet Temizer"],
        "active_llm_providers": active_llm_providers,
        "inactive_or_unconnected_providers": inactive_providers,
        "web_search_active": True,
        "econ_data_apis": {
            "fred": bool((prov.get("fred") or {}).get("configured")),
            "tcmb_evds": bool((prov.get("tcmb_evds") or {}).get("configured")),
        },
        "tiers": dict(REAL_TIERS),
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
    m = build_manifest_dict(router=router, async_jobs=async_jobs)
    active_lines = [
        f"  - {p['name']}: AKTİF | Modeller: {', '.join(p['models'][:6]) or 'hazır'}"
        for p in m["active_llm_providers"]
    ]
    tier_lines = [f"  - {k}: {v}" for k, v in m["tiers"].items()]
    mode_lines = [f"  - {k}: {v}" for k, v in m["modes"].items()]
    cmd_lines = [f"  - {k}: {v}" for k, v in m["slash_commands"].items()]

    jobs_block = ""
    if m["recent_async_jobs"]:
        j_lines = [
            f"  - Görev #{j['id']} [{j['status']}]: \"{j['query']}\" — {j['progress_note']}"
            for j in m["recent_async_jobs"]
        ]
        jobs_block = "\nSON 'UYURKEN ARA' GÖREVLERİ:\n" + "\n".join(j_lines)

    return (
        f"=== GÖKBÖRÜ AI {m['version']} GERÇEK SİSTEM HARİTASI ===\n"
        f"Geliştiriciler: {', '.join(m['developers'])}\n"
        "AKTİF MOTOR SAĞLAYICILARI:\n" + "\n".join(active_lines) + "\n"
        f"BAĞLI OLMAYANLAR: {', '.join(m['inactive_or_unconnected_providers'])}\n"
        "GERÇEK KATMANLAR (YALIN / ALAZ / KÜN):\n" + "\n".join(tier_lines) + "\n"
        "AKIŞ MODLARI:\n" + "\n".join(mode_lines) + "\n"
        "SLASH KOMUTLARI:\n" + "\n".join(cmd_lines) + jobs_block + "\n"
        "Not: Sistem sorulduğunda yalnızca bu gerçek verilere dayan; olmayan API veya komut uydurma."
    )


if __name__ == "__main__":
    md = build_manifest_dict()
    assert md["version"] == "4.0.0-dalga1"
    assert set(md["tiers"].keys()) == {"yalin", "alaz", "kun"}
    print("manifest_builder.py v4.0 TESTI GECTI!")
