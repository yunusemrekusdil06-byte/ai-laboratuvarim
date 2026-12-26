"""
GÖKBÖRÜ AI v3.2 — Ücretsiz Canlı YouTube (Kanal RSS + Video) + DuckDuckGo + Jina Okuyucu
Dosya: gokboru/app/web_search.py
"""

from __future__ import annotations

import html
import json
import re
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    from app.tools_sandbox import read_webpage_jina
except ImportError:
    try:
        from tools_sandbox import read_webpage_jina
    except ImportError:
        def read_webpage_jina(url: str, max_chars: int = 3000) -> str:
            return ""


TAVILY_SEARCH_URL = "https://api.tavily.com/search"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

_YT_STOP_RE = re.compile(
    r"\b(youtube|kanalı|kanali|kanalının|kanalinin|kanalında|kanalinda|kanal|kanallar\w*|"
    r"videosu\w*|videoları\w*|videolari\w*|videolar|video|son|en|yeni|güncel|guncel|"
    r"başlığı|basligi|başlık\w*|baslik\w*|nedir|neler\w*|ne|var\w*|anlat\w*|hakkında|hakkinda|"
    r"içerik\w*|icerik\w*|listesi|özeti|ozeti|kimdir|izle|yayınla\w*)\b",
    flags=re.IGNORECASE,
)


def _norm_tr(text: str) -> str:
    tr_map = str.maketrans("İIĞÜŞÖÇıiğüşöç", "iigusociigusoc")
    return re.sub(r"\s+", " ", (text or "").translate(tr_map).lower()).strip()


def _extract_yt_initial_data(page: str) -> Optional[Dict[str, Any]]:
    """Parantez dengeli JSONDecoder ile YouTube ytInitialData nesnesini hatasız çıkarır."""
    decoder = json.JSONDecoder()
    for marker in ("var ytInitialData = ", 'window["ytInitialData"] = ', "ytInitialData = "):
        idx = page.find(marker)
        if idx == -1:
            continue
        start = page.find("{", idx + len(marker))
        if start == -1:
            continue
        try:
            obj, _ = decoder.raw_decode(page, start)
            if isinstance(obj, dict):
                return obj
        except Exception:
            continue
    return None


def _walk_yt_renderers(obj: Any, channels: List[Dict[str, str]], videos: List[Dict[str, str]]) -> None:
    if isinstance(obj, dict):
        if "channelRenderer" in obj and isinstance(obj["channelRenderer"], dict):
            ch = obj["channelRenderer"]
            cid = str(ch.get("channelId") or "").strip()
            title = str(((ch.get("title") or {}).get("simpleText")) or "").strip()
            if not title:
                runs = ((ch.get("title") or {}).get("runs")) or []
                title = "".join(str(r.get("text") or "") for r in runs).strip()
            desc_runs = ((ch.get("descriptionSnippet") or {}).get("runs")) or []
            desc = "".join(str(r.get("text") or "") for r in desc_runs).strip()
            subs = str(((ch.get("subscriberCountText") or {}).get("simpleText")) or "").strip()
            if cid:
                channels.append({"id": cid, "title": title, "desc": desc, "subs": subs})
        if "videoRenderer" in obj and isinstance(obj["videoRenderer"], dict):
            vr = obj["videoRenderer"]
            vid = str(vr.get("videoId") or "").strip()
            title_runs = ((vr.get("title") or {}).get("runs")) or []
            title = "".join(str(r.get("text") or "") for r in title_runs).strip()
            owner_runs = ((vr.get("ownerText") or {}).get("runs")) or []
            owner = "".join(str(r.get("text") or "") for r in owner_runs).strip()
            owner_cid = ""
            if owner_runs:
                owner_cid = str(((owner_runs[0].get("navigationEndpoint") or {}).get("browseEndpoint") or {}).get("browseId") or "")
            pub = str(((vr.get("publishedTimeText") or {}).get("simpleText")) or "").strip()
            if vid and title:
                videos.append({"id": vid, "title": title, "owner": owner, "owner_id": owner_cid, "published": pub})
        for v in obj.values():
            _walk_yt_renderers(v, channels, videos)
    elif isinstance(obj, list):
        for item in obj:
            _walk_yt_renderers(item, channels, videos)


def _fetch_youtube_channel_rss(channel_id: str, max_videos: int = 8) -> Tuple[str, List[Dict[str, str]]]:
    rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={urllib.parse.quote(channel_id)}"
    req = urllib.request.Request(rss_url, headers={"User-Agent": USER_AGENT, "Accept-Language": "tr-TR,tr;q=0.9"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            xml_txt = r.read().decode("utf-8", errors="ignore")
    except Exception:
        return "", []

    ch_m = re.search(r"<author>\s*<name>([^<]+)</name>", xml_txt)
    ch_name = html.unescape(ch_m.group(1)).strip() if ch_m else ""
    entries: List[Dict[str, str]] = []
    for block in re.findall(r"<entry>([\s\S]*?)</entry>", xml_txt)[:max_videos]:
        t_m = re.search(r"<title>([\s\S]*?)</title>", block)
        p_m = re.search(r"<published>([^<]+)</published>", block)
        v_m = re.search(r"<yt:videoId>([^<]+)</yt:videoId>", block)
        d_m = re.search(r"<media:description>([\s\S]*?)</media:description>", block)
        title = html.unescape(t_m.group(1)).strip() if t_m else ""
        pub = (p_m.group(1)[:10] if p_m else "")
        vid = (v_m.group(1).strip() if v_m else "")
        desc = html.unescape(d_m.group(1)).strip()[:240] if d_m else ""
        if title:
            entries.append({
                "title": title,
                "published": pub,
                "url": f"https://www.youtube.com/watch?v={vid}" if vid else "",
                "desc": desc,
            })
    return ch_name, entries


def search_youtube_live(query: str, max_videos: int = 8) -> Tuple[str, List[Dict[str, str]]]:
    """
    Ücretsiz, API anahtarsız, canlı YouTube kanal ve video çözümleyici.
    Soru eklerini temizleyip gerçek kanal adını bulur ve kanalın canlı XML RSS akışını çeker.
    """
    clean_q = _YT_STOP_RE.sub(" ", query or "")
    clean_q = re.sub(r"[?!.,:;\"'“”()]+", " ", clean_q)
    clean_q = re.sub(r"\s+", " ", clean_q).strip() or (query or "").strip()
    if not clean_q:
        return "", []

    search_q = f"{clean_q} youtube kanalı" if len(clean_q.split()) <= 2 else clean_q
    url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(search_q)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.5",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            page = r.read().decode("utf-8", errors="ignore")
    except Exception:
        return "", []

    channels: List[Dict[str, str]] = []
    videos: List[Dict[str, str]] = []
    data = _extract_yt_initial_data(page)
    if data:
        _walk_yt_renderers(data, channels, videos)

    q_norm = _norm_tr(clean_q)
    q_tokens = [tok for tok in re.findall(r"[a-z0-9]+", q_norm) if len(tok) >= 2]

    cand_channels: Dict[str, Dict[str, Any]] = {}
    for ch in channels:
        cid = ch["id"]
        t_norm = _norm_tr(ch["title"])
        score = 15.0
        if t_norm == q_norm:
            score += 120.0
        elif q_norm in t_norm or (t_norm and t_norm in q_norm):
            score += 65.0
        score += sum(18.0 for tok in q_tokens if tok in t_norm)
        if cid not in cand_channels or score > cand_channels[cid]["score"]:
            cand_channels[cid] = {**ch, "score": score}

    for v in videos[:14]:
        cid = v.get("owner_id") or ""
        if not cid:
            continue
        o_norm = _norm_tr(v.get("owner") or "")
        score = 8.0
        if o_norm == q_norm:
            score += 100.0
        elif q_norm in o_norm or (o_norm and o_norm in q_norm):
            score += 55.0
        score += sum(14.0 for tok in q_tokens if tok in o_norm)
        if cid not in cand_channels or score > cand_channels[cid]["score"]:
            cand_channels[cid] = {"id": cid, "title": v.get("owner") or "", "desc": "", "subs": "", "score": score}

    for cid in list(dict.fromkeys(re.findall(r'"browseId":"(UC[a-zA-Z0-9_-]{20,})"', page)))[:4]:
        if cid not in cand_channels:
            cand_channels[cid] = {"id": cid, "title": "", "desc": "", "subs": "", "score": 2.0}

    ranked = sorted(cand_channels.values(), key=lambda x: -x["score"])
    blocks: List[str] = []
    sources: List[Dict[str, str]] = []

    for ch in ranked[:4]:
        cid = ch["id"]
        rss_name, rss_videos = _fetch_youtube_channel_rss(cid, max_videos=max_videos)
        if not rss_videos:
            continue
        ch_title = rss_name or ch.get("title") or cid
        ch_url = f"https://www.youtube.com/channel/{cid}"
        sources.append({"title": f"{ch_title} — YouTube Kanalı", "url": ch_url})
        lines = [f"[CANLI YOUTUBE KANALI: {ch_title}] (URL: {ch_url})"]
        if ch.get("desc"):
            lines.append(f"Kanal Açıklaması: {ch['desc']}")
        lines.append("En Güncel Yüklenen Videolar (Yeniden Eskiye — Canlı RSS):")
        for idx, v in enumerate(rss_videos, start=1):
            lines.append(f"  {idx}. [{v['published']}] {v['title']} ({v['url']})")
            if idx <= 2 and v.get("desc"):
                lines.append(f"     Özet: {v['desc']}")
        blocks.append("\n".join(lines))
        if ch["score"] >= 50.0 or len(blocks) >= 2:
            break

    if not blocks and videos:
        lines = [f"[CANLI YOUTUBE ARAMA SONUÇLARI: {clean_q}]"]
        for idx, v in enumerate(videos[:6], start=1):
            v_url = f"https://www.youtube.com/watch?v={v['id']}"
            sources.append({"title": f"{v['title']} ({v['owner']})", "url": v_url})
            lines.append(f"  {idx}. {v['title']} — Kanal: {v['owner']} ({v['published']}) | {v_url}")
        blocks.append("\n".join(lines))

    return "\n\n".join(blocks), sources


def _ddg_library_search(query: str, max_results: int = 6) -> List[Dict[str, str]]:
    DDGS = None
    try:
        from ddgs import DDGS as _DDGS  # type: ignore
        DDGS = _DDGS
    except ImportError:
        try:
            from duckduckgo_search import DDGS as _DDGS  # type: ignore
            DDGS = _DDGS
        except ImportError:
            return []

    results: List[Dict[str, str]] = []
    try:
        with DDGS() as ddgs:
            raw_items = ddgs.text(query, region="tr-tr", max_results=max_results)
            if raw_items:
                for it in raw_items:
                    title = str(it.get("title") or "").strip()
                    href = str(it.get("href") or it.get("link") or "").strip()
                    body = str(it.get("body") or it.get("snippet") or "").strip()
                    if href and not href.startswith("http"):
                        href = ""
                    if title or body:
                        results.append({"title": title or "Web Kaynağı", "url": href, "snippet": body[:1000]})
    except Exception:
        return []
    return results


def _ddg_html_fallback(query: str, max_results: int = 6, timeout: int = 12) -> List[Dict[str, str]]:
    data = urllib.parse.urlencode({"q": query, "kl": "tr-tr"}).encode("utf-8")
    req = urllib.request.Request(
        "https://html.duckduckgo.com/html/",
        data=data,
        headers={
            "User-Agent": USER_AGENT,
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.7",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            page = resp.read().decode("utf-8", errors="ignore")
    except Exception:
        return []

    links = re.findall(
        r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>([\s\S]*?)</a>',
        page,
        flags=re.IGNORECASE,
    )
    snippets = re.findall(
        r'<(?:a|div)[^>]*class="result__snippet"[^>]*>([\s\S]*?)</(?:a|div)>',
        page,
        flags=re.IGNORECASE,
    )

    out: List[Dict[str, str]] = []
    for idx, (raw_url, raw_title) in enumerate(links[:max_results]):
        url = html.unescape(raw_url)
        if "uddg=" in url:
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            if qs.get("uddg"):
                url = qs["uddg"][0]
        title = re.sub(r"<[^>]+>", "", html.unescape(raw_title)).strip()
        snip = ""
        if idx < len(snippets):
            snip = re.sub(r"<[^>]+>", "", html.unescape(snippets[idx])).strip()
        if url.startswith("http") and (title or snip):
            out.append({"title": title or "Web Kaynağı", "url": url, "snippet": snip[:1000]})
    return out


def _tavily_fallback(query: str, api_key: str, max_results: int = 5, timeout: int = 15) -> Tuple[str, List[Dict[str, str]]]:
    key = (api_key or "").strip()
    if not key:
        return "", []
    payload = {
        "api_key": key,
        "query": query.strip()[:380],
        "search_depth": "basic",
        "max_results": max_results,
        "include_answer": True,
    }
    req = urllib.request.Request(
        TAVILY_SEARCH_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "GokboruAI/3.2"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return "", []

    answer = str(data.get("answer") or "").strip()
    items: List[Dict[str, str]] = []
    for it in (data.get("results") or [])[:max_results]:
        items.append({
            "title": str(it.get("title") or "Kaynak").strip(),
            "url": str(it.get("url") or "").strip(),
            "snippet": str(it.get("content") or "").strip()[:1000],
        })
    return answer, items


def search_web_multi(
    queries: Sequence[str],
    tavily_api_key: str = "",
    max_results_per_query: int = 5,
    fetch_full_top_page: bool = True,
    include_youtube: bool = False,
) -> Tuple[str, List[Dict[str, str]]]:
    """
    Ücretsiz Çoklu Arama:
      1. YouTube/kanal/video sorusuysa canlı YouTube RSS & kanal araması.
      2. DuckDuckGo (ddgs -> HTML fallback) ücretsiz genel web araması.
      3. Ücretsiz sonuçlar boşsa otomatik Tavily yedeği (kullanıcıya asla sormadan).
    """
    clean_queries = [q.strip() for q in queries if q and q.strip()][:2]
    if not clean_queries:
        return "", []

    blocks: List[str] = []
    sources: List[Dict[str, str]] = []
    seen_urls: set[str] = set()

    if include_youtube:
        for yq in clean_queries:
            yt_txt, yt_srcs = search_youtube_live(yq, max_videos=8)
            if yt_txt:
                blocks.append(yt_txt)
                for s in yt_srcs:
                    if s["url"] and s["url"] not in seen_urls:
                        seen_urls.add(s["url"])
                        sources.append(s)
                break

    collected: List[Dict[str, str]] = []
    quick_answer = ""

    # Dalga 1C (H1.6): Tavily anahtarı varsa güncel haber/ekonomi/genel web aramasında
    # Tavily birincil motor olarak çalışır; DuckDuckGo yalnızca yedek/tamamlayıcıdır.
    if tavily_api_key:
        for idx_q, q in enumerate(clean_queries):
            t_ans, t_hits = _tavily_fallback(q, tavily_api_key, max_results=max_results_per_query)
            if t_ans and not quick_answer:
                quick_answer = t_ans
            for h in t_hits:
                u = h.get("url") or ""
                key = u or h.get("title", "")
                if key and key not in seen_urls:
                    seen_urls.add(key)
                    collected.append(h)
            if idx_q == 0 and len(collected) >= 3:
                break

    if len(collected) < 2:
        for q in clean_queries:
            hits = _ddg_library_search(q, max_results=max_results_per_query)
            if not hits:
                hits = _ddg_html_fallback(q, max_results=max_results_per_query)
            for h in hits:
                u = h.get("url") or ""
                key = u or h.get("title", "")
                if key and key not in seen_urls:
                    seen_urls.add(key)
                    collected.append(h)

    if quick_answer:
        blocks.append(f"[Hızlı Arama Özeti]\n{quick_answer}")

    for idx, item in enumerate(collected[:6], start=1):
        title = item.get("title", "Kaynak")
        url = item.get("url", "")
        snippet = item.get("snippet", "")
        if url.startswith("http"):
            sources.append({"title": title, "url": url})
        blocks.append(f"[Web {idx}] {title}\nURL: {url}\nÖzet: {snippet}")

    if fetch_full_top_page and not include_youtube and collected:
        for item in collected[:2]:
            u = item.get("url") or ""
            if not u.startswith("http") or any(skip in u.lower() for skip in (".pdf", "youtube.com", "youtu.be", "instagram.com", "tiktok.com")):
                continue
            try:
                full_txt = read_webpage_jina(u, max_chars=2400)
                if full_txt and len(full_txt) > 120 and not full_txt.startswith("[Sayfa okunamadı"):
                    blocks.append(f"[Tam Sayfa İçeriği — {item.get('title', 'Sayfa')}]\n{full_txt}")
                    break
            except Exception:
                continue

    return "\n\n".join(blocks), sources
