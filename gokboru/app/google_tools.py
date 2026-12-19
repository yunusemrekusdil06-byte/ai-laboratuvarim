"""
GÖKBÖRÜ AI — Bonus Paket 7: Anahtar Bazlı (OAuth'suz) Google Cloud Akademik & Güvenlik Araçları
Dosya: gokboru/app/google_tools.py

Fonksiyonlar (her biri sert <= 8.0 sn toplam bütçe ve tam hata toleransı ile çalışır):
1. search_knowledge_graph(query) : Google Knowledge Graph Search API (+ Wikidata açık yedeği)
2. search_google_books(query)    : Google Books API v1 — kitap, yazar, ISBN (+ OpenLibrary açık yedeği)
3. check_fact_claims(query)      : Google Fact Check Tools API v1alpha1 (+ Tavily doğrulama yedeği)
4. check_url_safety(url)         : Google Safe Browsing API v4 (+ yerel oltalama/şema güvenlik denetimi)
5. search_youtube_videos(query)  : YouTube Data API v3 (+ web_search.search_youtube yedeği)
"""

from __future__ import annotations

import html
import ipaddress
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

HARD_MAX_TIMEOUT_S = 7.5
USER_AGENT = "GokboruAI/1.0 (Academic & Economic Research Suite)"
_URL_IN_TEXT_RE = re.compile(r"https?://[^\s<>()\[\]\"']+")


def _resolve_env_key(name: str, explicit: str = "") -> str:
    if explicit and explicit.strip():
        return explicit.strip().split(",")[0].strip()
    env_val = os.environ.get(name, "").strip()
    if env_val:
        return env_val.split(",")[0].strip()
    try:
        try:
            from app.providers import load_all_env_keys
        except ImportError:
            from providers import load_all_env_keys  # type: ignore
        return (load_all_env_keys().get(name, "") or "").split(",")[0].strip()
    except Exception:
        return ""


def _scrub_secret(msg: str, *secrets: str) -> str:
    out = str(msg or "")
    for s in secrets:
        if s and len(s) >= 6:
            out = out.replace(s, "[REDACTED]")
    out = re.sub(r"AIza[0-9A-Za-z_\-]{20,}", "[REDACTED]", out)
    out = re.sub(r"tvly-[0-9A-Za-z_\-]{12,}", "[REDACTED]", out)
    return re.sub(r"\s+", " ", out).strip()[:220]


def _http_json(
    url: str,
    method: str = "GET",
    payload: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout_s: float = 5.0,
    secret_to_scrub: str = "",
) -> Tuple[int, Optional[Dict[str, Any]], str]:
    eff_timeout = max(0.8, min(HARD_MAX_TIMEOUT_S, float(timeout_s)))
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json", **(headers or {})}
    if body is not None:
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=body, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=eff_timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw) if raw.strip() else {}
            return int(resp.status), (data if isinstance(data, dict) else {}), ""
    except urllib.error.HTTPError as exc:
        err_body = exc.read(320).decode("utf-8", errors="ignore")
        try:
            err_json = json.loads(err_body)
            err_msg = str((err_json.get("error") or {}).get("message") or err_body)
        except Exception:
            err_msg = err_body
        return int(exc.code), None, _scrub_secret(f"HTTP {exc.code}: {err_msg}", secret_to_scrub)
    except Exception as exc:
        return 0, None, _scrub_secret(str(exc), secret_to_scrub)


def search_knowledge_graph(
    query: str,
    limit: int = 3,
    api_key: str = "",
    timeout_s: float = 7.0,
) -> Dict[str, Any]:
    """Kavram, kişi veya kurum doğrulaması (Google Knowledge Graph Search API + Wikidata yedeği)."""
    t0 = time.perf_counter()
    deadline = t0 + max(1.5, min(HARD_MAX_TIMEOUT_S, float(timeout_s)))
    clean_q = (query or "").strip()
    if not clean_q:
        return {"ok": False, "provider": "none", "google_http_status": 0, "google_error": "Boş sorgu", "items": [], "text": "", "sources": [], "latency_ms": 0}

    gkey = _resolve_env_key("GOOGLE_CLOUD_API_KEY", api_key)
    g_status, g_err = 0, "GOOGLE_CLOUD_API_KEY tanımlı değil"
    items: List[Dict[str, Any]] = []
    sources: List[Dict[str, str]] = []
    provider = "unavailable"

    if gkey:
        enc_q = urllib.parse.quote(clean_q)
        url = f"https://kgsearch.googleapis.com/v1/entities:search?query={enc_q}&limit={max(1, min(5, limit))}&languages=tr&languages=en"
        g_status, data, g_err = _http_json(
            url,
            headers={"X-Goog-Api-Key": gkey},
            timeout_s=min(4.5, deadline - time.perf_counter()),
            secret_to_scrub=gkey,
        )
        if g_status == 200 and data is not None:
            provider = "google_cloud"
            for el in (data.get("itemListElement") or [])[:limit]:
                res = (el or {}).get("result") or {}
                name = str(res.get("name") or "").strip()
                desc = str(res.get("description") or "").strip()
                raw_det = res.get("detailedDescription")
                det = raw_det[0] if isinstance(raw_det, list) and raw_det and isinstance(raw_det[0], dict) else (raw_det if isinstance(raw_det, dict) else {})
                body = str(det.get("articleBody") or "").strip()[:360]
                link = str(det.get("url") or res.get("url") or "").strip()
                types = res.get("@type") or []
                if name:
                    items.append({"name": name, "description": desc, "summary": body, "url": link, "types": types})
                    if link:
                        sources.append({"title": f"[KG] {name}", "url": link})

    rem = deadline - time.perf_counter()
    if not items and rem >= 1.2:
        wd_url = (
            "https://www.wikidata.org/w/api.php?action=wbsearchentities"
            f"&search={urllib.parse.quote(clean_q)}&language=tr&uselang=tr&format=json&limit={max(1, min(5, limit))}"
        )
        w_status, w_data, _ = _http_json(wd_url, timeout_s=min(3.2, rem))
        if w_status == 200 and w_data:
            for ent in (w_data.get("search") or [])[:limit]:
                label = str(ent.get("label") or "").strip()
                desc = str(ent.get("description") or "").strip()
                qid = str(ent.get("id") or "").strip()
                url_ent = f"https://www.wikidata.org/wiki/{qid}" if qid else ""
                if label:
                    items.append({"name": label, "description": desc, "summary": f"Wikidata Varlık Kodu: {qid}", "url": url_ent, "types": ["Entity"]})
                    if url_ent:
                        sources.append({"title": f"[Wikidata] {label} ({qid})", "url": url_ent})
            if items:
                provider = "fallback:wikidata"

    lines = [
        f"• {it['name']}" + (f" ({it['description']})" if it["description"] else "") + (f": {it['summary']}" if it["summary"] else "")
        for it in items
    ]
    header = "KAVRAM / KURUM DOĞRULAMASI:\n" if lines else ""
    return {
        "ok": bool(items),
        "provider": provider,
        "google_http_status": g_status,
        "google_error": g_err,
        "items": items,
        "text": (header + "\n".join(lines)) if lines else "",
        "sources": sources,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
    }


def search_google_books(
    query: str,
    max_results: int = 4,
    api_key: str = "",
    timeout_s: float = 7.0,
    country: str = "TR",
) -> Dict[str, Any]:
    """Akademik kitap, yazar ve ISBN kaynakçası (Google Books API v1 + OpenLibrary yedeği)."""
    t0 = time.perf_counter()
    deadline = t0 + max(1.5, min(HARD_MAX_TIMEOUT_S, float(timeout_s)))
    clean_q = (query or "").strip()
    if not clean_q:
        return {"ok": False, "provider": "none", "google_http_status": 0, "google_error": "Boş sorgu", "items": [], "text": "", "sources": [], "latency_ms": 0}

    gkey = _resolve_env_key("GOOGLE_CLOUD_API_KEY", api_key)
    g_status, g_err = 0, "GOOGLE_CLOUD_API_KEY tanımlı değil"
    items: List[Dict[str, Any]] = []
    sources: List[Dict[str, str]] = []
    provider = "unavailable"
    cap = max(1, min(6, max_results))
    country_param = f"&country={urllib.parse.quote((country or 'TR').strip().upper())}" if (country or "").strip() else ""

    if gkey:
        for is_tr_only in (True, False):
            if len(items) >= cap:
                break
            lang_param = "&langRestrict=tr" if is_tr_only else ""
            url = (
                f"https://www.googleapis.com/books/v1/volumes?q={urllib.parse.quote(clean_q)}"
                f"&maxResults={cap}&printType=books{country_param}{lang_param}"
            )
            g_status, data, g_err = _http_json(
                url,
                headers={"X-Goog-Api-Key": gkey},
                timeout_s=min(4.5, deadline - time.perf_counter()),
                secret_to_scrub=gkey,
            )
            if g_status == 200 and data is not None:
                provider = "google_cloud"
                seen_titles = {it.get("title", "").lower() for it in items}
                for raw_it in (data.get("items") or []):
                    if len(items) >= cap:
                        break
                    vi = (raw_it or {}).get("volumeInfo") or {}
                    title = str(vi.get("title") or "").strip()
                    if not title or title.lower() in seen_titles:
                        continue
                    seen_titles.add(title.lower())
                    authors = ", ".join(vi.get("authors") or []) or "Bilinmeyen Yazar"
                    pub_date = str(vi.get("publishedDate") or "?")[:4]
                    lang_code = str(vi.get("language") or "").lower()
                    tag = "" if (is_tr_only or lang_code == "tr") else " [Türkçe dışı kaynak]"
                    title = f"{title}{tag}"
                    publisher = str(vi.get("publisher") or "").strip()
                    isbns = [str(x.get("identifier") or "") for x in (vi.get("industryIdentifiers") or []) if x.get("identifier")]
                    isbn = isbns[0] if isbns else "ISBN yok"
                    link = str(vi.get("infoLink") or vi.get("canonicalVolumeLink") or "").strip()
                    if title:
                        items.append({"title": title, "authors": authors, "year": pub_date, "publisher": publisher, "isbn": isbn, "url": link})
                        if link:
                            sources.append({"title": f"[Kitap] {title} ({pub_date})", "url": link})

    rem = deadline - time.perf_counter()
    if not items and rem >= 1.2:
        ol_url = (
            f"https://openlibrary.org/search.json?q={urllib.parse.quote(clean_q)}"
            f"&limit={cap}&fields=title,author_name,first_publish_year,isbn,publisher,key"
        )
        o_status, o_data, _ = _http_json(ol_url, timeout_s=min(3.5, rem))
        if o_status == 200 and o_data:
            for doc in (o_data.get("docs") or [])[:cap]:
                title = str(doc.get("title") or "").strip()
                authors = ", ".join((doc.get("author_name") or [])[:3]) or "Bilinmeyen Yazar"
                year = str(doc.get("first_publish_year") or "?")
                pubs = doc.get("publisher") or []
                publisher = str(pubs[0]) if pubs else ""
                isbn_list = [s for s in (doc.get("isbn") or []) if len(str(s)) in (10, 13)]
                isbn = str(isbn_list[0]) if isbn_list else "ISBN kayıtlı değil"
                ol_key = str(doc.get("key") or "").strip()
                link = f"https://openlibrary.org{ol_key}" if ol_key.startswith("/") else ""
                if title:
                    items.append({"title": title, "authors": authors, "year": year, "publisher": publisher, "isbn": isbn, "url": link})
                    if link:
                        sources.append({"title": f"[Kitap] {title} ({year})", "url": link})
            if items:
                provider = "fallback:openlibrary"

    lines = [
        f"• {it['title']} ({it['year']}) — Yazar: {it['authors']} | ISBN: {it['isbn']}"
        + (f" | Yayınevi: {it['publisher']}" if it["publisher"] else "")
        for it in items
    ]
    return {
        "ok": bool(items),
        "provider": provider,
        "google_http_status": g_status,
        "google_error": g_err,
        "items": items,
        "text": ("AKADEMİK KİTAP VE ISBN KAYNAKÇASI:\n" + "\n".join(lines)) if lines else "",
        "sources": sources,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
    }


def check_fact_claims(
    query: str,
    max_results: int = 4,
    api_key: str = "",
    timeout_s: float = 7.0,
) -> Dict[str, Any]:
    """İddia ve haber doğrulama (Google Fact Check Tools API + güvenilir doğrulama kaynakları yedeği)."""
    t0 = time.perf_counter()
    deadline = t0 + max(1.5, min(HARD_MAX_TIMEOUT_S, float(timeout_s)))
    clean_q = (query or "").strip()
    if not clean_q:
        return {"ok": False, "provider": "none", "google_http_status": 0, "google_error": "Boş sorgu", "items": [], "text": "", "sources": [], "latency_ms": 0}

    gkey = _resolve_env_key("GOOGLE_CLOUD_API_KEY", api_key)
    g_status, g_err = 0, "GOOGLE_CLOUD_API_KEY tanımlı değil"
    items: List[Dict[str, Any]] = []
    sources: List[Dict[str, str]] = []
    provider = "unavailable"
    cap = max(1, min(5, max_results))

    if gkey:
        url = (
            f"https://factchecktools.googleapis.com/v1alpha1/claims:search"
            f"?query={urllib.parse.quote(clean_q)}&pageSize={cap}"
        )
        g_status, data, g_err = _http_json(
            url,
            headers={"X-Goog-Api-Key": gkey},
            timeout_s=min(4.5, deadline - time.perf_counter()),
            secret_to_scrub=gkey,
        )
        if g_status == 200 and data is not None:
            provider = "google_cloud"
            for cl in (data.get("claims") or [])[:cap]:
                claim_txt = str(cl.get("text") or "").strip()
                reviews = cl.get("claimReview") or []
                rev = reviews[0] if reviews else {}
                pub_name = str(((rev.get("publisher") or {}).get("name")) or "Doğrulayıcı").strip()
                rating = str(rev.get("textualRating") or "İncelendi").strip()
                r_url = str(rev.get("url") or "").strip()
                if claim_txt or r_url:
                    items.append({"claim": claim_txt, "publisher": pub_name, "rating": rating, "url": r_url})
                    if r_url:
                        sources.append({"title": f"[Doğrulama: {pub_name}] {rating}", "url": r_url})

    tkey = _resolve_env_key("TAVILY_API_KEY")
    rem = deadline - time.perf_counter()
    if not items and tkey and rem >= 1.4:
        t_status, t_data, _ = _http_json(
            "https://api.tavily.com/search",
            method="POST",
            payload={
                "api_key": tkey,
                "query": f"{clean_q} doğrulama fact check",
                "max_results": cap,
                "include_domains": ["teyit.org", "dogrulukpayi.com", "reuters.com", "apnews.com", "fullfact.org", "snopes.com", "aa.com.tr"],
            },
            timeout_s=min(3.5, rem),
            secret_to_scrub=tkey,
        )
        if t_status == 200 and t_data:
            for r in (t_data.get("results") or [])[:cap]:
                title = str(r.get("title") or "").strip()
                r_url = str(r.get("url") or "").strip()
                snippet = str(r.get("content") or "").strip()[:220]
                host = urllib.parse.urlparse(r_url).netloc.replace("www.", "")
                if title and r_url:
                    items.append({"claim": title, "publisher": host, "rating": snippet, "url": r_url})
                    sources.append({"title": f"[Teyit/{host}] {title[:60]}", "url": r_url})
            if items:
                provider = "fallback:tavily_factcheck"

    lines = [f"• [{it['publisher']}] {it['claim']} — Sonuç/Özet: {it['rating']}" for it in items]
    return {
        "ok": bool(items) or g_status == 200,
        "provider": provider,
        "google_http_status": g_status,
        "google_error": g_err,
        "items": items,
        "text": ("İDDİA VE HABER DOĞRULAMA BULGULARI:\n" + "\n".join(lines)) if lines else "",
        "sources": sources,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
    }


def _heuristic_url_risks(clean_url: str) -> List[str]:
    risks: List[str] = []
    parsed = urllib.parse.urlparse(clean_url)
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower()
    if scheme not in ("http", "https"):
        risks.append(f"Güvensiz protokol şeması: {scheme or 'yok'}")
    if parsed.username or "@" in (parsed.netloc or ""):
        risks.append("Kimlik gizleme (@ userinfo) oltalama kalıbı tespit edildi")
    if "xn--" in host:
        risks.append("Punycode / IDN homograf alan adı tespit edildi")
    if host in ("localhost", "localhost.localdomain") or host.endswith(".internal"):
        risks.append("Dahili/yerel ağ adresi (SSRF koruması)")
    try:
        ip_obj = ipaddress.ip_address(host.strip("[]"))
        if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved:
            risks.append("Özel/yerel IP adresi engellendi (SSRF koruması)")
        else:
            risks.append("Doğrudan ham IP adresi kullanımı")
    except ValueError:
        pass
    if host.count(".") >= 4:
        risks.append("Aşırı alt-alan adı zinciri (şüpheli yönlendirme)")
    return risks


def check_url_safety(
    url: str,
    api_key: str = "",
    timeout_s: float = 7.0,
) -> Dict[str, Any]:
    """Zararlı link ve oltalama kontrolü (Google Safe Browsing API v4 + yerel deterministik denetim)."""
    t0 = time.perf_counter()
    deadline = t0 + max(1.5, min(HARD_MAX_TIMEOUT_S, float(timeout_s)))
    clean_url = (url or "").strip()
    if not clean_url:
        return {"ok": False, "safe": False, "provider": "none", "google_http_status": 0, "google_error": "Boş URL", "threats": ["Boş URL"], "text": "", "latency_ms": 0}

    local_risks = _heuristic_url_risks(clean_url)
    gkey = _resolve_env_key("GOOGLE_CLOUD_API_KEY", api_key)
    g_status, g_err = 0, "GOOGLE_CLOUD_API_KEY tanımlı değil"
    threats: List[str] = list(local_risks)
    provider = "fallback:local_url_heuristics"

    if gkey and clean_url.startswith(("http://", "https://")) and not local_risks:
        sb_url = "https://safebrowsing.googleapis.com/v4/threatMatches:find"
        payload = {
            "client": {"clientId": "gokboru-ai", "clientVersion": "1.0.0"},
            "threatInfo": {
                "threatTypes": ["MALWARE", "SOCIAL_ENGINEERING", "UNWANTED_SOFTWARE", "POTENTIALLY_HARMFUL_APPLICATION"],
                "platformTypes": ["ANY_PLATFORM"],
                "threatEntryTypes": ["URL"],
                "threatEntries": [{"url": clean_url}],
            },
        }
        g_status, data, g_err = _http_json(
            sb_url,
            method="POST",
            payload=payload,
            headers={"X-Goog-Api-Key": gkey},
            timeout_s=min(4.5, deadline - time.perf_counter()),
            secret_to_scrub=gkey,
        )
        if g_status == 200 and data is not None:
            provider = "google_cloud"
            for m in data.get("matches") or []:
                tt = str((m or {}).get("threatType") or "ZARARLI_BAGLANTI").strip()
                if tt not in threats:
                    threats.append(tt)

    is_safe = len(threats) == 0
    verdict = "GÜVENLİ GÖRÜNÜYOR" if is_safe else f"RİSKLİ / ZARARLI ({', '.join(threats)})"
    return {
        "ok": True,
        "safe": is_safe,
        "provider": provider,
        "google_http_status": g_status,
        "google_error": g_err,
        "threats": threats,
        "text": f"BAĞLANTI GÜVENLİK DENETİMİ ({clean_url}): {verdict}",
        "latency_ms": int((time.perf_counter() - t0) * 1000),
    }


def search_youtube_videos(
    query: str,
    max_results: int = 4,
    api_key: str = "",
    timeout_s: float = 7.0,
) -> Dict[str, Any]:
    """Akademik ders ve analiz videosu arama (YouTube Data API v3 + web_search yedeği)."""
    t0 = time.perf_counter()
    deadline = t0 + max(1.5, min(HARD_MAX_TIMEOUT_S, float(timeout_s)))
    clean_q = (query or "").strip()
    if not clean_q:
        return {"ok": False, "provider": "none", "google_http_status": 0, "google_error": "Boş sorgu", "items": [], "text": "", "sources": [], "latency_ms": 0}

    gkey = _resolve_env_key("GOOGLE_CLOUD_API_KEY", api_key)
    g_status, g_err = 0, "GOOGLE_CLOUD_API_KEY tanımlı değil"
    items: List[Dict[str, Any]] = []
    sources: List[Dict[str, str]] = []
    provider = "unavailable"
    cap = max(1, min(6, max_results))

    if gkey:
        yt_url = (
            "https://www.googleapis.com/youtube/v3/search?part=snippet&type=video&safeSearch=moderate"
            f"&relevanceLanguage=tr&regionCode=TR&maxResults={cap}&q={urllib.parse.quote(clean_q)}"
        )
        g_status, data, g_err = _http_json(
            yt_url,
            headers={"X-Goog-Api-Key": gkey},
            timeout_s=min(4.5, deadline - time.perf_counter()),
            secret_to_scrub=gkey,
        )
        if g_status == 200 and data is not None:
            provider = "google_cloud"
            for it in (data.get("items") or [])[:cap]:
                vid = str(((it.get("id") or {}).get("videoId")) or "").strip()
                sn = it.get("snippet") or {}
                title = html.unescape(str(sn.get("title") or "").strip())
                ch = html.unescape(str(sn.get("channelTitle") or "").strip())
                pub = str(sn.get("publishedAt") or "")[:10]
                if vid and title:
                    v_url = f"https://www.youtube.com/watch?v={vid}"
                    items.append({"title": title, "channel": ch, "published": pub, "url": v_url})
                    sources.append({"title": f"[YouTube] {title}", "url": v_url})

    rem = deadline - time.perf_counter()
    if not items and rem >= 1.4:
        try:
            try:
                from app.web_search import search_youtube_live
            except ImportError:
                from web_search import search_youtube_live  # type: ignore
            yt_txt, yt_srcs = search_youtube_live(clean_q, max_videos=cap)
            if yt_srcs:
                provider = "fallback:web_youtube_live"
                for s in yt_srcs[:cap]:
                    items.append({"title": s.get("title", ""), "channel": "", "published": "", "url": s.get("url", "")})
                sources.extend(yt_srcs[:cap])
                return {
                    "ok": True,
                    "provider": provider,
                    "google_http_status": g_status,
                    "google_error": g_err,
                    "items": items,
                    "text": yt_txt,
                    "sources": sources,
                    "latency_ms": int((time.perf_counter() - t0) * 1000),
                }
        except Exception:
            pass

    tkey = _resolve_env_key("TAVILY_API_KEY")
    rem2 = deadline - time.perf_counter()
    if not items and tkey and rem2 >= 1.2:
        t_status, t_data, _ = _http_json(
            "https://api.tavily.com/search",
            method="POST",
            payload={
                "api_key": tkey,
                "query": f"{clean_q} youtube ders analiz",
                "max_results": cap,
                "include_domains": ["youtube.com"],
            },
            timeout_s=min(3.2, rem2),
            secret_to_scrub=tkey,
        )
        if t_status == 200 and t_data:
            for r in (t_data.get("results") or [])[:cap]:
                title = str(r.get("title") or "").replace("- YouTube", "").strip()
                v_url = str(r.get("url") or "").strip()
                if title and v_url:
                    items.append({"title": title, "channel": "YouTube", "published": "", "url": v_url})
                    sources.append({"title": f"[YouTube] {title}", "url": v_url})
            if items:
                provider = "fallback:tavily_youtube"

    lines = [f"• {it['title']} — Kanal: {it['channel']} ({it['published']}) | {it['url']}" for it in items]
    return {
        "ok": bool(items),
        "provider": provider,
        "google_http_status": g_status,
        "google_error": g_err,
        "items": items,
        "text": ("YOUTUBE DERS VE ANALİZ VİDEOLARI:\n" + "\n".join(lines)) if lines else "",
        "sources": sources,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
    }


def collect_google_academic_context(
    user_message: str,
    use_academic: bool = False,
    use_youtube: bool = False,
    total_budget_s: float = 7.5,
) -> Tuple[str, List[Dict[str, str]], List[str]]:
    """`agent_core.py` için mesaj niyetine göre toplam <= 7.5 sn bütçeyle uygun araçları çalıştırır."""
    msg = (user_message or "").strip()
    if not msg:
        return "", [], []
    total_deadline = time.perf_counter() + max(2.0, min(HARD_MAX_TIMEOUT_S, float(total_budget_s)))
    low = msg.lower()
    blocks: List[str] = []
    sources: List[Dict[str, str]] = []
    triggered: List[str] = []

    for found_url in _URL_IN_TEXT_RE.findall(msg)[:2]:
        rem = total_deadline - time.perf_counter()
        if rem < 1.0:
            break
        sb = check_url_safety(found_url, timeout_s=min(3.5, rem))
        if sb.get("text"):
            blocks.append(sb["text"])
            triggered.append("url_safety")

    rem = total_deadline - time.perf_counter()
    wants_books = any(k in low for k in ("kitap", "isbn", "kaynakça", "kaynakca", "ders kitabı", "literatür", "google books", "books"))
    if rem >= 1.5 and (wants_books or use_academic):
        bk_q = "mikroiktisat" if "mikroiktisat" in low else (msg[:120])
        bk = search_google_books(bk_q, max_results=3, timeout_s=min(4.5, rem))
        if bk.get("text"):
            blocks.append(bk["text"])
            sources.extend(bk.get("sources") or [])
            triggered.append("books")

    rem = total_deadline - time.perf_counter()
    is_pure_econ_or_chart = any(
        k in low for k in ("tekel", "monopol", "sympy", "grafik", "grafiğini", "phillips", "is-lm", "ad-as", "solow", "cournot", "marjinal", "denge", "pdf raporu")
    )
    wants_fact = any(k in low for k in ("iddia", "gerçek mi", "teyit", "fact check", "yalan haber", "haber doğru mu", "söylenti"))
    if rem >= 1.5 and wants_fact and not is_pure_econ_or_chart:
        fc = check_fact_claims(msg[:160], max_results=3, timeout_s=min(4.5, rem))
        if fc.get("text"):
            blocks.append(fc["text"])
            sources.extend(fc.get("sources") or [])
            triggered.append("fact_check")

    rem = total_deadline - time.perf_counter()
    if rem >= 1.5 and any(k in low for k in ("kimdir", "kurumu nedir", "kavramı nedir", "knowledge graph")):
        kg = search_knowledge_graph(msg[:120], limit=2, timeout_s=min(4.0, rem))
        if kg.get("text"):
            blocks.append(kg["text"])
            sources.extend(kg.get("sources") or [])
            triggered.append("knowledge_graph")

    rem = total_deadline - time.perf_counter()
    wants_yt = use_youtube or any(k in low for k in ("youtube", "video", "ders videosu", "anlatım videosu"))
    if rem >= 1.5 and wants_yt:
        yt_q = "mikroiktisat dersi" if "mikroiktisat" in low else msg[:120]
        yt = search_youtube_videos(yt_q, max_results=3, timeout_s=min(4.5, rem))
        if yt.get("text"):
            blocks.append(yt["text"])
            sources.extend(yt.get("sources") or [])
            triggered.append("youtube")

    return "\n\n".join(blocks), sources, triggered
