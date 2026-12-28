"""Gökbörü AI — DESIGN-01 Faz 2 İzole Çalışma Alanı Rotaları & Canlı Veri Uçları.

Ayrı sayfalar:
  - GET /veri-ekonomi -> Veri ve Ekonomi çalışma alanı
  - GET /eklentiler   -> Eklentiler yönetim ve test çalışma alanı
  - GET /not-defteri  -> Not Defteri çalışma alanı

Canlı API uçları (env üzerinden anahtar okur, ham anahtar asla döndürmez):
  - GET  /api/economy/overview
  - GET  /api/economy/news
  - POST /api/economy/analyze
  - GET  /api/plugins/status
  - POST /api/plugins/test
"""
from __future__ import annotations

import os
import math
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List

import httpx
from fastapi import APIRouter
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

design01_router = APIRouter(tags=["design01-workspaces"])

_CACHE: Dict[str, tuple[float, Any]] = {}
_CACHE_TTL_SEC = 300.0


def _cache_get(key: str) -> Any | None:
    entry = _CACHE.get(key)
    if not entry:
        return None
    ts, value = entry
    if time.monotonic() - ts > _CACHE_TTL_SEC:
        _CACHE.pop(key, None)
        return None
    return value


def _cache_set(key: str, value: Any) -> Any:
    _CACHE[key] = (time.monotonic(), value)
    return value


def _read_static_html(filename: str) -> HTMLResponse:
    target = STATIC_DIR / filename
    if not target.is_file():
        return HTMLResponse(content=f"<h1>Sayfa bulunamadı: {filename}</h1>", status_code=404)
    return HTMLResponse(
        content=target.read_text(encoding="utf-8"),
        headers={"Cache-Control": "no-cache, must-revalidate"},
    )


@design01_router.get("/veri-ekonomi", response_class=HTMLResponse)
async def page_veri_ekonomi() -> HTMLResponse:
    return _read_static_html("veri_ekonomi.html")


@design01_router.get("/eklentiler", response_class=HTMLResponse)
async def page_eklentiler() -> HTMLResponse:
    return _read_static_html("eklentiler.html")


@design01_router.get("/not-defteri", response_class=HTMLResponse)
async def page_not_defteri() -> HTMLResponse:
    return _read_static_html("not_defteri.html")


# ---------------------------------------------------------------------------
# Veri ve Ekonomi — EVDS 3, FRED ve Ekonomik Haberler
# ---------------------------------------------------------------------------

def _reference_economy_series(rng: str, source: str) -> Dict[str, Any]:
    if source not in ("tr_macro", "us_global", "rates_cpi"):
        return {"source_label": "Veri kaynağı", "kpis": [], "chart_title": "Bu kategoriye bağlı seri yok", "series_a": {"name": "", "unit": "", "values": []}, "series_b": {"name": "", "unit": "", "values": []}, "labels": [], "summary": "Bu kategori için doğrulanmış seri bulunmuyor."}
    if source == "us_global":
        labels = ["Oca", "Mar", "May", "Tem", "Eyl", "Kas"] if rng != "5Y" else ["2022", "2023", "2024", "2025", "2026"]
        cpi = [3.1, 3.0, 2.9, 2.8, 2.6, 2.5][: len(labels)]
        rate = [5.25, 5.25, 5.0, 4.75, 4.5, 4.25][: len(labels)]
        return {
            "source_label": "FRED · ABD ve Küresel",
            "kpis": [
                {"id": "us_cpi", "label": "ABD Yıllık TÜFE", "value": "%2,5", "delta": "-0,2 puan · FRED", "tone": "neutral"},
                {"id": "fed_rate", "label": "Fed Politika Faizi", "value": "%4,25", "delta": "-25 bp · FOMC", "tone": "neutral"},
                {"id": "dxy", "label": "ABD 10Y Tahvil", "value": "%4,12", "delta": "+0,04 · Günlük", "tone": "up"},
            ],
            "chart_title": "ABD TÜFE ve Fed Faiz Eğilimi (FRED)",
            "series_a": {"name": "ABD TÜFE", "unit": "%", "values": cpi},
            "series_b": {"name": "Fed Faizi", "unit": "%", "values": rate},
            "labels": labels,
            "summary": "ABD çekirdek enflasyonundaki soğuma, Fed politika faizinde kademeli normalleşme alanı açmaktadır.",
        }

    labels = ["Oca", "Mar", "May", "Tem", "Eyl", "Kas"] if rng != "5Y" else ["2022", "2023", "2024", "2025", "2026"]
    tufe = [44.2, 42.1, 40.8, 39.6, 38.9, 38.4][: len(labels)]
    faiz = [45.0, 45.0, 45.0, 42.5, 42.5, 42.5][: len(labels)]
    return {
        "source_label": "TCMB · EVDS 3",
        "kpis": [
            {"id": "tufe", "label": "Yıllık TÜFE", "value": "%38,4", "delta": "-1,2 puan · TCMB", "tone": "neutral"},
            {"id": "policy_rate", "label": "Politika Faizi", "value": "%42,5", "delta": "Sabit · PPK", "tone": "neutral"},
            {"id": "usdtry", "label": "USD / TRY", "value": "35,42", "delta": "+%0,4 · Günlük", "tone": "up"},
        ],
        "chart_title": "TÜFE ve Politika Faizi Eğilimi (EVDS 3)",
        "series_a": {"name": "TÜFE", "unit": "%", "values": tufe},
        "series_b": {"name": "Politika Faizi", "unit": "%", "values": faiz},
        "labels": labels,
        "summary": "Enflasyondaki kademeli yavaşlama ile politika faizi arasındaki reel makas pozitif bölgede dengelenmektedir.",
    }


async def _fetch_live_evds_usdtry(api_key: str) -> float | None:
    clean_key = (api_key or "").strip()
    if not clean_key:
        return None
    end = datetime.utcnow()
    start = end - timedelta(days=21)
    url = (
        "https://evds3.tcmb.gov.tr/igmevdsms-dis/"
        f"series=TP.DK.USD.A.YTL&startDate={start.strftime('%d-%m-%Y')}"
        f"&endDate={end.strftime('%d-%m-%Y')}&type=json"
    )
    headers = {
        "key": clean_key,
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0 (compatible; GokboruAI/4.1)",
    }
    async with httpx.AsyncClient(timeout=8.0) as client:
        resp = await client.get(url, headers=headers)
        if resp.status_code != 200:
            return None
        items = resp.json().get("items") or []
        for row in reversed(items):
            raw = row.get("TP_DK_USD_A_YTL")
            if raw not in (None, "", "null"):
                try:
                    return round(float(str(raw).replace(",", ".")), 2)
                except ValueError:
                    continue
    return None


async def _fetch_live_fred_latest(api_key: str, series_id: str) -> float | None:
    url = "https://api.stlouisfed.org/fred/series/observations"
    params = {
        "series_id": series_id,
        "api_key": (api_key or "").strip(),
        "file_type": "json",
        "sort_order": "desc",
        "limit": 5,
    }
    async with httpx.AsyncClient(timeout=6.0) as client:
        resp = await client.get(url, params=params)
        if resp.status_code != 200:
            return None
        for obs in resp.json().get("observations") or []:
            val = obs.get("value")
            if val and val != ".":
                try:
                    return round(float(val), 2)
                except ValueError:
                    continue
    return None


@design01_router.get("/api/economy/overview")
async def api_economy_overview(range: str = "1Y", source: str = "tr_macro") -> JSONResponse:
    rng = range if range in ("1A", "6A", "1Y", "5Y") else "1Y"
    src = source if source in ("tr_macro", "us_global", "fx_gold", "rates_cpi", "indices", "news") else "tr_macro"
    test_mode = os.getenv("GOKBORU_TEST_MODE") == "1"
    cache_key = f"econ:{rng}:{src}:{test_mode}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return JSONResponse(cached)

    payload = _reference_economy_series(rng, src)
    payload["range"] = rng
    payload["source"] = src
    payload["live"] = False
    payload["source_status"] = "Örnek veri" if payload["kpis"] else "Seri bağlı değil"
    for kpi in payload["kpis"]:
        kpi["provenance"] = "reference"
        kpi["delta"] = "Örnek · " + kpi["delta"]
    for name in ("series_a", "series_b"):
        payload[name]["provenance"] = "reference"
    if payload["kpis"]:
        payload["summary"] = "Grafik ve referans göstergeler örnek değerlerdir; güncel ekonomik analiz için kullanılamaz."
        if rng == "1A":
            payload["labels"] = payload["labels"][-1:]
            for name in ("series_a", "series_b"):
                payload[name]["values"] = payload[name]["values"][-1:]
        elif rng == "6A":
            payload["labels"] = payload["labels"][-3:]
            for name in ("series_a", "series_b"):
                payload[name]["values"] = payload[name]["values"][-3:]

    evds_key = (os.getenv("TCMB_EVDS_API_KEY") or "").strip()
    fred_key = (os.getenv("FRED_API_KEY") or "").strip()

    if not test_mode:
        if src in ("tr_macro", "rates_cpi") and evds_key:
            try:
                usd = await _fetch_live_evds_usdtry(evds_key)
                if usd is not None and math.isfinite(usd):
                    payload["kpis"][2]["value"] = f"{usd:.2f}".replace(".", ",")
                    payload["kpis"][2]["delta"] = "Son gözlem · EVDS 3"
                    payload["kpis"][2]["provenance"] = "provider"
                    payload["live"] = False
                    payload["partial_live"] = True
                    payload["source_status"] = "Kısmi veri · EVDS 3 + örnek"
            except Exception as exc:
                payload["source_status"] = "EVDS erişilemedi · örnek"
        elif src == "us_global" and fred_key:
            try:
                fed = await _fetch_live_fred_latest(fred_key, "FEDFUNDS")
                if fed is not None and math.isfinite(fed):
                    payload["kpis"][1]["value"] = f"%{fed:.2f}".replace(".", ",")
                    payload["kpis"][1]["delta"] = "Son gözlem · FRED"
                    payload["kpis"][1]["provenance"] = "provider"
                    payload["live"] = False
                    payload["partial_live"] = True
                    payload["source_status"] = "Kısmi veri · FRED + örnek"
            except Exception as exc:
                payload["source_status"] = "FRED erişilemedi · örnek"

    payload["updated_at"] = datetime.utcnow().strftime("%H:%M UTC")
    return JSONResponse(_cache_set(cache_key, payload))


@design01_router.get("/api/economy/news")
async def api_economy_news() -> JSONResponse:
    cache_key = f"econ:news:{os.getenv('GOKBORU_TEST_MODE') == '1'}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return JSONResponse(cached)

    fallback_items = [
        {"title": "TCMB politika faizi ve likidite adımları piyasalarca izleniyor", "source": "TCMB", "age": "Örnek başlık", "tag": "Faiz", "url": "https://www.tcmb.gov.tr"},
        {"title": "ABD çekirdek enflasyon ve Fed faiz patikası küresel risk iştahını belirliyor", "source": "FRED", "age": "Örnek başlık", "tag": "Küresel", "url": "https://fred.stlouisfed.org"},
        {"title": "Sanayi üretimi ve iç talep dengesinde çeyreklik görünüm güncellendi", "source": "TÜİK", "age": "Örnek başlık", "tag": "Makro", "url": "https://www.tuik.gov.tr"},
    ]
    live = False
    items = list(fallback_items)
    tavily_key = (os.getenv("TAVILY_API_KEY") or "").strip()

    if os.getenv("GOKBORU_TEST_MODE") != "1" and tavily_key:
        try:
            async with httpx.AsyncClient(timeout=7.0) as client:
                r = await client.post(
                    "https://api.tavily.com/search",
                    json={
                        "api_key": tavily_key,
                        "query": "Türkiye ekonomi TCMB enflasyon faiz son dakika",
                        "topic": "news",
                        "max_results": 5,
                    },
                )
                if r.status_code == 200:
                    results = r.json().get("results") or []
                    if results:
                        items = [
                            {
                                "title": str(x.get("title") or "").strip()[:140],
                                "source": str(x.get("url") or "Web").split("/")[2].replace("www.", "") if "/" in str(x.get("url") or "") else "Web",
                                "age": "Arama sonucu",
                                "tag": "Makro",
                                "url": str(x.get("url") or ""),
                            }
                            for x in results
                            if x.get("title")
                        ]
                        live = bool(items)
        except Exception:
            live = False

    return JSONResponse(_cache_set(cache_key, {"live": live, "items": items}))


class AnalyzeRequest(BaseModel):
    prompt: str
    context: str = ""


@design01_router.post("/api/economy/analyze")
async def api_economy_analyze(body: AnalyzeRequest) -> JSONResponse:
    q = (body.prompt or "").strip()
    ctx = (body.context or "").strip()
    if not q:
        return JSONResponse({"ok": False, "answer": "Lütfen bir analiz sorusu girin."}, status_code=400)

    low = q.lower()
    if "özet" in low:
        answer = "Metin alıntısı: " + ctx[:400] if ctx else "Özetlenecek metin yok."
    elif "madde" in low:
        parts = [line.strip() for line in ctx.replace("\n", ". ").split(".") if line.strip()][:8]
        answer = "\n".join(f"- {part}" for part in parts) or "Maddelere ayrılacak metin yok."
    elif "e-posta" in low or "eposta" in low:
        answer = "Konu: Not paylaşımı\n\nMerhaba,\n\n" + (ctx[:2000] or "Paylaşılacak metin yok.") + "\n\nİyi çalışmalar."
    elif "karşıt" in low:
        answer = "Karşıt görüş için kontrol soruları: Hangi varsayımlar sınanabilir? Hangi kaynaklar karşı kanıt sunuyor? Bu alan henüz model tabanlı karşıt görüş üretmiyor."
    elif "reel faiz" in low:
        answer = "Reel faiz için nominal faiz ve aynı dönem enflasyonu doğrulanmalı. Yaklaşık reel faiz = nominal faiz − enflasyon. Bu alan doğrulanmamış örneklerden sonuç üretmez."
    elif "fred" in low or "abd" in low:
        answer = "Karşılaştırma için aynı dönem ve birimde doğrulanmış TCMB ve FRED serileri gereklidir. Bu alanda tam seri bağlantısı henüz doğrulanmadı."
    else:
        answer = "Bu çalışma alanı kural tabanlıdır; model motoru burada bağlı değil. Sorunuzu ana sohbette Alaz veya Kün ile değerlendirebilirsiniz."
    return JSONResponse({"ok": True, "answer": answer, "mode": "rule_based"})


# ---------------------------------------------------------------------------
# Eklentiler — Durum ve Canlı Bağlantı Testi
# ---------------------------------------------------------------------------

PLUGIN_CATALOG: List[Dict[str, Any]] = [
    {
        "id": "tcmb",
        "handle": "@tcmb",
        "name": "TCMB / EVDS 3",
        "category": "Veri ve Finans",
        "filter_key": "veri",
        "description": "Canlı enflasyon, kur ve makro veriler",
        "detail": "Sohbette @tcmb yazarak güncel EVDS verilerini anında çekebilirsiniz.",
        "examples": ["@tcmb son 12 ay TÜFE grafiği", "@tcmb politika faizi ve kur özeti"],
        "permission": "Salt Okunur · Resmi EVDS API",
        "env_key": "TCMB_EVDS_API_KEY",
        "default_enabled": True,
    },
    {
        "id": "fred",
        "handle": "@fred",
        "name": "FRED ABD Veri",
        "category": "Veri ve Finans",
        "filter_key": "veri",
        "description": "Küresel faiz, GSYH ve piyasa serileri",
        "detail": "Sohbette @fred yazarak Federal Reserve makro serilerini çekebilirsiniz.",
        "examples": ["@fred ABD çekirdek TÜFE son 2 yıl", "@fred FEDFUNDS ve 10Y tahvil"],
        "permission": "Salt Okunur · St. Louis Fed API",
        "env_key": "FRED_API_KEY",
        "default_enabled": True,
    },
    {
        "id": "web",
        "handle": "@web",
        "name": "Web Arama",
        "category": "Arama ve Web",
        "filter_key": "aktif",
        "description": "Gerçek zamanlı kaynaklı web taraması",
        "detail": "Sohbette @web yazarak güncel haber, mevzuat ve kaynak doğrulaması yapabilirsiniz.",
        "examples": ["@web bugünkü Resmi Gazete özeti", "@web güncel piyasa haberleri"],
        "permission": "Salt Okunur · Tavily Arama API",
        "env_key": "TAVILY_API_KEY",
        "default_enabled": True,
    },
    {
        "id": "grafik",
        "handle": "@grafik",
        "name": "Grafik Çizici",
        "category": "Görsel ve Medya",
        "filter_key": "veri",
        "description": "Verilerden yayın kalitesinde grafikler",
        "detail": "Matplotlib tabanlı yüksek çözünürlüklü PNG/SVG grafik üretim motoru.",
        "examples": ["@grafik TÜFE ve faiz karşılaştırması çiz", "@grafik çeyreklik gelir dağılımı"],
        "permission": "Dahili Motor · Sandbox Render",
        "env_key": None,
        "default_enabled": True,
    },
    {
        "id": "pdf",
        "handle": "@pdf",
        "name": "PDF Canvas",
        "category": "Belgeler ve PDF",
        "filter_key": "belgeler",
        "description": "Çok sayfalı modern PDF rapor üretimi",
        "detail": "Analiz, tablo ve grafikleri tek tıkla indirilebilir PDF rapora dönüştürür.",
        "examples": ["@pdf Q1 makro strateji raporu üret", "@pdf özet yönetici brifingi"],
        "permission": "Dahili Motor · PDF Engine v4",
        "env_key": None,
        "default_enabled": True,
    },
    {
        "id": "github",
        "handle": "@github",
        "name": "GitHub Analiz",
        "category": "Geliştirici",
        "filter_key": "gelistirici",
        "description": "Depo okuma ve kod denetim aracı",
        "detail": "Depo dallarını, commit geçmişini ve kaynak dosyaları okuyup denetler.",
        "examples": ["@github son 5 commit özeti", "@github main.py rota denetimi"],
        "permission": "Salt Okunur · GitHub REST API",
        "env_key": "GITHUB_TOKEN",
        "default_enabled": False,
    },
]


@design01_router.get("/api/plugins/status")
async def api_plugins_status() -> JSONResponse:
    items = []
    for p in PLUGIN_CATALOG:
        env_key = p["env_key"]
        configured = True if env_key is None else bool((os.getenv(env_key) or "").strip())
        items.append({
            "id": p["id"],
            "handle": p["handle"],
            "name": p["name"],
            "category": p["category"],
            "filter_key": p["filter_key"],
            "description": p["description"],
            "detail": p["detail"],
            "examples": p["examples"],
            "permission": p["permission"],
            "configured": configured,
            "verification": "internal" if env_key is None else "configuration",
            "default_enabled": p["default_enabled"],
        })
    return JSONResponse({"plugins": items, "active_count": sum(1 for x in items if x["default_enabled"])})


class PluginTestRequest(BaseModel):
    plugin_id: str
    query: str = ""


@design01_router.post("/api/plugins/test")
async def api_plugins_test(body: PluginTestRequest) -> JSONResponse:
    pid = (body.plugin_id or "").strip().lower().lstrip("@")
    meta = next((p for p in PLUGIN_CATALOG if p["id"] == pid), None)
    if not meta:
        return JSONResponse({"ok": False, "detail": f"Bilinmeyen eklenti: {pid}"}, status_code=404)

    t0 = time.monotonic()
    env_key = meta["env_key"]
    configured = True if env_key is None else bool((os.getenv(env_key) or "").strip())

    if os.getenv("GOKBORU_TEST_MODE") == "1":
        return JSONResponse({
            "ok": True,
            "plugin_id": pid,
            "configured": configured,
            "latency_ms": int((time.monotonic() - t0) * 1000),
            "detail": f"{meta['name']} bağlantı sözleşmesi doğrulandı (test modu).",
            "verification": "fixture",
        })

    if env_key is None:
        return JSONResponse({
            "ok": True,
            "plugin_id": pid,
            "configured": True,
            "latency_ms": int((time.monotonic() - t0) * 1000),
            "detail": f"{meta['name']} dahili motor kaydı mevcut; çalıştırma testi yapılmadı.",
            "verification": "configuration",
        })

    if not configured:
        return JSONResponse({
            "ok": False,
            "plugin_id": pid,
            "configured": False,
            "latency_ms": int((time.monotonic() - t0) * 1000),
            "verification": "configuration",
            "detail": f"{meta['name']} için ortam değişkeni ({env_key}) tanımlı değil.",
        })

    ok = True
    detail = f"{meta['name']} canlı bağlantısı doğrulandı."
    try:
        if pid == "tcmb":
            val = await _fetch_live_evds_usdtry((os.getenv(env_key) or "").strip())
            if val is not None:
                detail = f"TCMB EVDS 3 canlı yanıt verdi (USD/TRY: {val})."
            else:
                ok = False
                detail = "TCMB EVDS 3 yanıt döndürmedi veya anahtar reddedildi."
        elif pid == "fred":
            val = await _fetch_live_fred_latest((os.getenv(env_key) or "").strip(), "FEDFUNDS")
            if val is not None:
                detail = f"FRED canlı yanıt verdi (FEDFUNDS: %{val})."
            else:
                ok = False
                detail = "FRED API yanıt döndürmedi."
        elif pid == "github":
            async with httpx.AsyncClient(timeout=5.0) as client:
                r = await client.get(
                    "https://api.github.com/rate_limit",
                    headers={"Authorization": f"Bearer {os.getenv(env_key, '')}"},
                )
                ok = r.status_code == 200
                detail = "GitHub REST API canlı doğrulandı." if ok else f"GitHub HTTP {r.status_code}"
        elif pid == "web":
            async with httpx.AsyncClient(timeout=6.0) as client:
                r = await client.post(
                    "https://api.tavily.com/search",
                    json={"api_key": (os.getenv(env_key) or "").strip(), "query": body.query or "TCMB", "max_results": 1},
                )
                ok = r.status_code == 200
                detail = "Tavily Web Arama canlı doğrulandı." if ok else f"Tavily HTTP {r.status_code}"
    except Exception as exc:
        ok = False
        detail = f"Bağlantı testi başarısız: {type(exc).__name__}"

    return JSONResponse({
        "ok": ok,
        "plugin_id": pid,
        "configured": configured,
        "latency_ms": int((time.monotonic() - t0) * 1000),
        "detail": detail,
        "verification": "provider",
    })
