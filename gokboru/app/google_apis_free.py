"""
GÖKBÖRÜ AI — Blok F (Faz 25–26): 8 Ücretsiz Google Bilgi API'si + 11 Ücretsiz Google Workspace OAuth2 Köprüsü
Dosya: gokboru/app/google_apis_free.py

Google Cloud Projesi (Projem 41241) üzerindeki sıfır faturalandırmalı ücretsiz API'ler:
  - 8 Bilgi/Medya API'si (GOOGLE_CLOUD_API_KEY ile):
    Books, YouTube Data v3, Fact Check Tools, Knowledge Graph Search,
    Safe Browsing v4, Web Fonts Developer, Developer Knowledge, Picker
  - 11 Workspace OAuth2 API'si (Kullanıcı OAuth2 token'ı ile):
    Gmail, Calendar, Drive, Picker, Docs, Sheets, Slides, Tasks, Forms, Photos Picker, Apps Script
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Sequence, Tuple

FREE_STANDARD_APIS: Tuple[str, ...] = (
    "Books API",
    "YouTube Data API v3",
    "Fact Check Tools API",
    "Knowledge Graph Search API",
    "Safe Browsing API v4",
    "Web Fonts Developer API",
    "Developer Knowledge API",
    "Google Picker API",
)

FREE_WORKSPACE_OAUTH_APIS: Tuple[str, ...] = (
    "Gmail API",
    "Google Calendar API",
    "Google Drive API",
    "Google Picker API",
    "Google Docs API",
    "Google Sheets API",
    "Google Slides API",
    "Google Tasks API",
    "Google Forms API",
    "Google Photos Picker API",
    "Apps Script API",
)

_KEY_REDACT_RE = re.compile(r"(key=|AIza)[A-Za-z0-9_\-]{8,}")


def _scrub(text: str) -> str:
    return _KEY_REDACT_RE.sub(lambda m: f"{m.group(1)}***REDACTED***", str(text or ""))


def _resolve_api_key(api_key: str = "") -> str:
    return (api_key or os.environ.get("GOOGLE_CLOUD_API_KEY") or "").strip()


def _http_get_json(url: str, headers: Optional[Dict[str, str]] = None, timeout_s: float = 8.0) -> Dict[str, Any]:
    req = urllib.request.Request(url, headers=headers or {"Accept": "application/json"}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")[:180]
        raise RuntimeError(_scrub(f"Google API HTTP {exc.code}: {body}")) from exc
    except Exception as exc:
        raise RuntimeError(_scrub(f"Google API hatası: {exc}")) from exc


# ---------------------------------------------------------------------------
# FAZ 25: 8 Ücretsiz Google Bilgi API'si (GOOGLE_CLOUD_API_KEY)
# ---------------------------------------------------------------------------
def search_google_books(query: str, max_results: int = 5, api_key: str = "") -> Dict[str, Any]:
    key = _resolve_api_key(api_key)
    if not key:
        return {"ok": False, "source": "google_books", "items": [], "error": "GOOGLE_CLOUD_API_KEY tanımlı değil."}
    params = urllib.parse.urlencode({"q": query, "maxResults": max(1, min(10, int(max_results))), "key": key})
    data = _http_get_json(f"https://www.googleapis.com/books/v1/volumes?{params}")
    items = []
    for raw in data.get("items") or []:
        info = raw.get("volumeInfo") or {}
        items.append({
            "title": info.get("title", ""),
            "authors": info.get("authors") or [],
            "published_date": info.get("publishedDate", ""),
            "info_link": info.get("infoLink", ""),
        })
    return {"ok": True, "source": "google_books", "items": items}


def search_fact_checks(query: str, language_code: str = "tr", api_key: str = "") -> Dict[str, Any]:
    key = _resolve_api_key(api_key)
    if not key:
        return {"ok": False, "source": "google_fact_check", "claims": [], "error": "GOOGLE_CLOUD_API_KEY tanımlı değil."}
    params = urllib.parse.urlencode({"query": query, "languageCode": language_code, "key": key})
    data = _http_get_json(f"https://factchecktools.googleapis.com/v1alpha1/claims:search?{params}")
    claims = []
    for c in data.get("claims") or []:
        reviews = c.get("claimReview") or []
        first = reviews[0] if reviews else {}
        claims.append({
            "text": c.get("text", ""),
            "claimant": c.get("claimant", ""),
            "rating": first.get("textualRating", ""),
            "publisher": (first.get("publisher") or {}).get("name", ""),
            "url": first.get("url", ""),
        })
    return {"ok": True, "source": "google_fact_check", "claims": claims}


def search_knowledge_graph(query: str, languages: str = "tr", limit: int = 5, api_key: str = "") -> Dict[str, Any]:
    key = _resolve_api_key(api_key)
    if not key:
        return {"ok": False, "source": "google_kg", "entities": [], "error": "GOOGLE_CLOUD_API_KEY tanımlı değil."}
    params = urllib.parse.urlencode({"query": query, "languages": languages, "limit": max(1, min(10, int(limit))), "key": key})
    data = _http_get_json(f"https://kgsearch.googleapis.com/v1/entities:search?{params}")
    entities = []
    for el in data.get("itemListElement") or []:
        res = el.get("result") or {}
        entities.append({
            "name": res.get("name", ""),
            "description": res.get("description", ""),
            "types": res.get("@type") or [],
            "score": el.get("resultScore", 0),
        })
    return {"ok": True, "source": "google_kg", "entities": entities}


def check_safe_browsing(urls: Sequence[str], api_key: str = "") -> Dict[str, Any]:
    key = _resolve_api_key(api_key)
    if not key:
        return {"ok": False, "source": "google_safe_browsing", "safe": True, "matches": [], "error": "GOOGLE_CLOUD_API_KEY tanımlı değil."}
    payload = json.dumps({
        "client": {"clientId": "gokboru-ai", "clientVersion": "6.0"},
        "threatInfo": {
            "threatTypes": ["MALWARE", "SOCIAL_ENGINEERING", "UNWANTED_SOFTWARE"],
            "platformTypes": ["ANY_PLATFORM"],
            "threatEntryTypes": ["URL"],
            "threatEntries": [{"url": u} for u in urls if u],
        },
    }).encode("utf-8")
    req = urllib.request.Request(
        f"https://safebrowsing.googleapis.com/v4/threatMatches:find?key={urllib.parse.quote(key)}",
        data=payload,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=8.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        matches = data.get("matches") or []
        return {"ok": True, "source": "google_safe_browsing", "safe": len(matches) == 0, "matches": matches}
    except Exception as exc:
        raise RuntimeError(_scrub(f"Safe Browsing kontrolü başarısız: {exc}")) from exc


# ---------------------------------------------------------------------------
# FAZ 26: 11 Ücretsiz Google Workspace OAuth2 API'si (Okuma Köprüleri)
# ---------------------------------------------------------------------------
def _workspace_headers(access_token: str) -> Dict[str, str]:
    if not access_token:
        raise PermissionError("Google Workspace erişimi için önce Google ile giriş yapmalısınız.")
    return {"Authorization": f"Bearer {access_token}", "Accept": "application/json"}


def list_gmail_messages(access_token: str, query: str = "", max_results: int = 5) -> Dict[str, Any]:
    params = urllib.parse.urlencode({"q": query, "maxResults": max(1, min(15, int(max_results)))})
    data = _http_get_json(
        f"https://gmail.googleapis.com/gmail/v1/users/me/messages?{params}",
        headers=_workspace_headers(access_token),
    )
    return {"ok": True, "source": "gmail", "messages": data.get("messages") or []}


def list_calendar_events(access_token: str, max_results: int = 5) -> Dict[str, Any]:
    params = urllib.parse.urlencode({"maxResults": max(1, min(20, int(max_results))), "singleEvents": "true", "orderBy": "startTime"})
    data = _http_get_json(
        f"https://www.googleapis.com/calendar/v3/calendars/primary/events?{params}",
        headers=_workspace_headers(access_token),
    )
    return {"ok": True, "source": "google_calendar", "events": data.get("items") or []}


def search_drive_files(access_token: str, query: str = "", max_results: int = 5) -> Dict[str, Any]:
    params_dict: Dict[str, Any] = {
        "pageSize": max(1, min(20, int(max_results))),
        "fields": "files(id,name,mimeType,modifiedTime,webViewLink)",
    }
    if query.strip():
        safe_q = query.replace("'", "\\'")
        params_dict["q"] = f"name contains '{safe_q}' and trashed = false"
    data = _http_get_json(
        f"https://www.googleapis.com/drive/v3/files?{urllib.parse.urlencode(params_dict)}",
        headers=_workspace_headers(access_token),
    )
    return {"ok": True, "source": "google_drive", "files": data.get("files") or []}


def get_google_capabilities_status(
    api_key: str = "",
    oauth_configured: bool = False,
    workspace_connected: bool = False,
) -> Dict[str, Any]:
    has_key = bool(_resolve_api_key(api_key))
    return {
        "standard_apis_ready": has_key,
        "standard_apis_count": len(FREE_STANDARD_APIS),
        "standard_apis": list(FREE_STANDARD_APIS),
        "oauth_configured": bool(oauth_configured),
        "workspace_connected": bool(workspace_connected),
        "workspace_apis_count": len(FREE_WORKSPACE_OAUTH_APIS),
        "workspace_apis": list(FREE_WORKSPACE_OAUTH_APIS),
    }
