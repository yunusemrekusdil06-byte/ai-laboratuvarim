"""
GÖKBÖRÜ AI — Blok F (Faz 22–24): Google OAuth2 Giriş, İzole Kullanıcı Oturumu ve Yönetici RBAC
Dosya: gokboru/app/google_auth.py

Sorumluluklar:
1. Google OAuth2 yetkilendirme (/auth/google/login -> /auth/callback -> /auth/me -> /auth/logout)
2. HMAC-SHA256 imzalı HttpOnly oturum çerezi (gokboru_session) ve CSRF state doğrulaması
3. Google sub/e-posta bazlı otomatik izole kullanıcı profili oluşturma (Turso/SQLite)
4. Yönetici RBAC koruması (Yalnızca yönetici hesabı Beta Raporu ve Öz-Geliştir'e erişebilir)
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from typing import Literal
from fastapi.responses import JSONResponse, RedirectResponse

try:
    from app.google_apis_free import get_google_capabilities_status
except ImportError:
    from google_apis_free import get_google_capabilities_status  # type: ignore

try:
    from app.turso_sync import schedule_push as _turso_schedule_push
except ImportError:
    try:
        from turso_sync import schedule_push as _turso_schedule_push  # type: ignore
    except ImportError:
        _turso_schedule_push = None  # type: ignore


_AUTH_RATE_BUCKETS: Dict[str, List[float]] = {}
_AUTH_RATE_WINDOW_SEC = 300.0
_AUTH_RATE_MAX_ATTEMPTS = 10


def _client_ip_key(request: Request) -> str:
    xff = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if xff:
        return xff
    return str(getattr(request.client, "host", "") or "unknown")


def _check_auth_rate_limit(bucket_key: str) -> None:
    now = time.time()
    arr = [t for t in _AUTH_RATE_BUCKETS.get(bucket_key, []) if now - t < _AUTH_RATE_WINDOW_SEC]
    if len(arr) >= _AUTH_RATE_MAX_ATTEMPTS:
        _AUTH_RATE_BUCKETS[bucket_key] = arr
        raise HTTPException(
            status_code=429,
            detail="Çok fazla başarısız giriş denemesi. Lütfen 5 dakika sonra tekrar deneyin.",
        )
    arr.append(now)
    _AUTH_RATE_BUCKETS[bucket_key] = arr


def _clear_auth_rate_limit(bucket_key: str) -> None:
    _AUTH_RATE_BUCKETS.pop(bucket_key, None)


def _sync_auth_db(database: Any) -> None:
    db_path = getattr(database, "db_path", None)
    if _turso_schedule_push and db_path:
        try:
            _turso_schedule_push(db_path)
        except Exception:
            pass

SESSION_COOKIE_NAME = "gokboru_session"
STATE_COOKIE_NAME = "gokboru_oauth_state"
SESSION_TTL_SECONDS = 7 * 24 * 3600
STATE_TTL_SECONDS = 600

GOOGLE_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_ENDPOINT = "https://openidconnect.googleapis.com/v1/userinfo"

BASE_OAUTH_SCOPES: Tuple[str, ...] = ("openid", "email", "profile")
DRIVE_FILE_SCOPE: str = "https://www.googleapis.com/auth/drive.file"
WORKSPACE_OAUTH_SCOPES: Tuple[str, ...] = (
    "https://www.googleapis.com/auth/drive.file",
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/tasks.readonly",
)

_EPHEMERAL_SECRET = secrets.token_hex(32)


def _get_session_secret() -> bytes:
    raw = (os.environ.get("GOKBORU_SESSION_SECRET") or "").strip()
    return (raw or _EPHEMERAL_SECRET).encode("utf-8")


_MD_URL_RE = re.compile(r"\[[^\]]*\]\((https?://[^)\s]+)\)")
_BARE_URL_RE = re.compile(r"(https?://[^\s\])<>\"']+)")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def sanitize_redirect_uri(raw: str) -> str:
    """Ortam değişkenine yanlışlıkla yapıştırılan Markdown [url](url) veya tırnak sarmalayıcılarını temizler."""
    val = (raw or "").strip().strip('"').strip("'").strip("<>")
    if not val:
        return ""
    md = _MD_URL_RE.search(val)
    if md:
        return md.group(1).strip()
    bare = _BARE_URL_RE.search(val)
    if bare:
        return bare.group(1).strip()
    return val


def _get_oauth_config() -> Dict[str, str]:
    client_id = (os.environ.get("GOOGLE_OAUTH_CLIENT_ID") or os.environ.get("GOOGLE_CLIENT_ID") or "").strip()
    client_secret = (os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET") or os.environ.get("GOOGLE_CLIENT_SECRET") or "").strip()
    raw_redirect = (
        os.environ.get("GOOGLE_OAUTH_REDIRECT_URI")
        or os.environ.get("GOOGLE_REDIRECT_URI")
        or ("https://gokboru-ai.onrender.com/auth/callback" if os.environ.get("RENDER") else "http://localhost:8000/auth/callback")
    )
    redirect_uri = sanitize_redirect_uri(raw_redirect)
    return {
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
    }


def _get_admin_emails() -> List[str]:
    raw = (os.environ.get("GOKBORU_ADMIN_EMAILS") or "yunusemrekusdil06@gmail.com").strip()
    return [e.strip().lower() for e in raw.split(",") if e.strip()]


def is_oauth_configured() -> bool:
    cfg = _get_oauth_config()
    return bool(cfg["client_id"] and cfg["client_secret"])


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(token: str) -> bytes:
    pad = "=" * (-len(token) % 4)
    return base64.urlsafe_b64decode((token + pad).encode("ascii"))


def sign_session_token(payload: Dict[str, Any], ttl_seconds: int = SESSION_TTL_SECONDS) -> str:
    body = dict(payload)
    now = int(time.time())
    body.setdefault("iat", now)
    body.setdefault("exp", now + ttl_seconds)
    encoded = _b64url_encode(json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    sig = hmac.new(_get_session_secret(), encoded.encode("ascii"), hashlib.sha256).digest()
    return f"{encoded}.{_b64url_encode(sig)}"


def verify_session_token(token: str) -> Optional[Dict[str, Any]]:
    if not token or "." not in token:
        return None
    try:
        encoded, sig_b64 = token.split(".", 1)
        expected_sig = hmac.new(_get_session_secret(), encoded.encode("ascii"), hashlib.sha256).digest()
        provided_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, provided_sig):
            return None
        data = json.loads(_b64url_decode(encoded).decode("utf-8"))
        if not isinstance(data, dict):
            return None
        if int(data.get("exp", 0)) < int(time.time()):
            return None
        return data
    except Exception:
        return None


def get_session_from_request(request: Request) -> Optional[Dict[str, Any]]:
    raw_cookie = request.cookies.get(SESSION_COOKIE_NAME, "")
    return verify_session_token(raw_cookie)


def resolve_effective_requester_profile(request: Request, fallback_profile_id: str) -> str:
    """
    İmzalı Google oturum çerezi varsa istemcinin query parametresiyle başka profil (ör. admin)
    taklit etmesini engeller; oturumdaki doğrulanmış profile_id'yi zorlar.
    """
    sess = get_session_from_request(request)
    if sess and sess.get("profile_id"):
        return str(sess["profile_id"])
    return fallback_profile_id


def resolve_verified_admin_profile(request: Request, fallback_profile_id: str = "guest") -> str:
    """
    Faz 3 Yönetici Kilidi: OAuth aktifken imzalı Google oturumu olmadan admin erişimini reddeder.
    OAuth kapalı yerel testlerde ise anonim varsayılanı 'guest' tutarak sızıntıyı engeller.
    """
    sess = get_session_from_request(request)
    if sess and sess.get("profile_id"):
        email = str(sess.get("email") or "").strip().lower()
        if email and email in _get_admin_emails():
            return str(sess["profile_id"])
        raise PermissionError("Bu işlem yalnızca yetkili yönetici Google hesabı ile yapılabilir.")
    if is_oauth_configured():
        raise PermissionError("Yönetici işlemi için Google ile giriş yapmanız gerekiyor.")
    pid = (fallback_profile_id or "guest").strip().lower()
    if not pid or pid in ("guest", "misafir", "anon"):
        raise PermissionError("Anonim oturumla yönetici uç noktasına erişilemez.")
    return pid


def build_google_auth_url(
    state: str,
    include_workspace_scopes: bool = False,
    include_drive_file: bool = True,
    redirect_uri_override: Optional[str] = None,
) -> str:
    cfg = _get_oauth_config()
    if not cfg["client_id"]:
        raise RuntimeError("GOOGLE_OAUTH_CLIENT_ID tanımlı değil.")
    scopes = list(BASE_OAUTH_SCOPES)
    if include_drive_file and DRIVE_FILE_SCOPE not in scopes:
        scopes.append(DRIVE_FILE_SCOPE)
    if include_workspace_scopes:
        for sc in WORKSPACE_OAUTH_SCOPES:
            if sc not in scopes:
                scopes.append(sc)
    params = {
        "client_id": cfg["client_id"],
        "redirect_uri": redirect_uri_override or cfg["redirect_uri"],
        "response_type": "code",
        "scope": " ".join(scopes),
        "state": state,
        "access_type": "offline",
        "include_granted_scopes": "true",
        "prompt": "select_account",
    }
    return f"{GOOGLE_AUTH_ENDPOINT}?{urllib.parse.urlencode(params)}"


def exchange_code_for_tokens(code: str, redirect_uri: str, timeout_s: float = 10.0) -> Dict[str, Any]:
    cfg = _get_oauth_config()
    if not cfg["client_id"] or not cfg["client_secret"]:
        raise RuntimeError("Google OAuth2 istemci bilgileri eksik.")
    form_data = urllib.parse.urlencode({
        "code": code,
        "client_id": cfg["client_id"],
        "client_secret": cfg["client_secret"],
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }).encode("utf-8")
    req = urllib.request.Request(
        GOOGLE_TOKEN_ENDPOINT,
        data=form_data,
        headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")[:200]
        raise RuntimeError(f"Google token değişimi başarısız (HTTP {exc.code}): {detail}") from exc


def fetch_google_userinfo(access_token: str, timeout_s: float = 8.0) -> Dict[str, Any]:
    req = urllib.request.Request(
        GOOGLE_USERINFO_ENDPOINT,
        headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Google profil bilgisi alınamadı (HTTP {exc.code}).") from exc


def _ensure_oauth_table(database: Any) -> None:
    with database._connect() as conn:  # type: ignore[attr-defined]
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS google_oauth_accounts (
                google_sub TEXT PRIMARY KEY,
                profile_id TEXT NOT NULL,
                email TEXT NOT NULL,
                display_name TEXT NOT NULL,
                avatar_url TEXT DEFAULT '',
                scopes TEXT DEFAULT '',
                access_token TEXT DEFAULT '',
                refresh_token TEXT DEFAULT '',
                expires_at INTEGER DEFAULT 0,
                updated_at INTEGER NOT NULL
            )
            """
        )
        conn.commit()


def _ensure_local_auth_table(database: Any) -> None:
    with database._connect() as conn:  # type: ignore[attr-defined]
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS local_auth_accounts (
                email TEXT PRIMARY KEY,
                profile_id TEXT NOT NULL,
                display_name TEXT NOT NULL,
                password_salt TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            )
            """
        )
        conn.commit()


def _hash_password(password: str, salt_hex: Optional[str] = None) -> Tuple[str, str]:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return salt.hex(), dk.hex()


def _verify_password(password: str, salt_hex: str, expected_hash_hex: str) -> bool:
    try:
        _, actual = _hash_password(password, salt_hex=salt_hex)
        return hmac.compare_digest(actual, expected_hash_hex)
    except Exception:
        return False


def provision_google_user(
    database: Any,
    userinfo: Dict[str, Any],
    tokens: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Doğrulanmış Google kullanıcısını izole bir Gökbörü profiline bağlar.
    Yönetici e-postasıysa mevcut yönetici profiline ('yunus'), diğer kullanıcılarda
    tamamen izole 'g_<hash>' profiline atar.
    """
    _ensure_oauth_table(database)
    sub = str(userinfo.get("sub") or "").strip()
    email = str(userinfo.get("email") or "").strip().lower()
    if not sub or not email:
        raise ValueError("Google hesabından geçerli kimlik (sub/email) alınamadı.")

    name = str(userinfo.get("name") or email.split("@")[0]).strip()[:80]
    avatar_url = str(userinfo.get("picture") or "").strip()
    admin_emails = _get_admin_emails()
    is_admin = email in admin_emails

    if is_admin:
        profiles = database.list_profiles()
        admin_prof = next((p for p in profiles if p.get("is_admin")), None)
        profile_id = str(admin_prof["id"]) if admin_prof else "yunus"
    else:
        profile_id = "g_" + hashlib.sha256(sub.encode("utf-8")).hexdigest()[:12]
        existing = {p["id"] for p in database.list_profiles()}
        if profile_id not in existing:
            database.create_user(
                name=name,
                user_id=profile_id,
                role="Gökbörü Kullanıcısı",
                default_city="Türkiye",
                is_admin=False,
            )

    now = int(time.time())
    expires_in = int(tokens.get("expires_in") or 3600)
    scopes = str(tokens.get("scope") or "")
    access_token = str(tokens.get("access_token") or "")
    refresh_token = str(tokens.get("refresh_token") or "")

    with database._connect() as conn:  # type: ignore[attr-defined]
        old = conn.execute(
            "SELECT refresh_token FROM google_oauth_accounts WHERE google_sub = ?",
            (sub,),
        ).fetchone()
        kept_refresh = refresh_token or (str(old[0]) if old and old[0] else "")
        conn.execute(
            """
            INSERT INTO google_oauth_accounts
                (google_sub, profile_id, email, display_name, avatar_url, scopes, access_token, refresh_token, expires_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(google_sub) DO UPDATE SET
                profile_id = excluded.profile_id,
                email = excluded.email,
                display_name = excluded.display_name,
                avatar_url = excluded.avatar_url,
                scopes = excluded.scopes,
                access_token = excluded.access_token,
                refresh_token = ?,
                expires_at = excluded.expires_at,
                updated_at = excluded.updated_at
            """,
            (sub, profile_id, email, name, avatar_url, scopes, access_token, kept_refresh, now + expires_in, now, kept_refresh),
        )
        conn.commit()
    _sync_auth_db(database)

    return {
        "sub": sub,
        "profile_id": profile_id,
        "email": email,
        "name": name,
        "avatar_url": avatar_url,
        "is_admin": is_admin,
        "workspace_connected": any(s in scopes for s in ("drive.file", "calendar.readonly", "tasks.readonly")),
    }


def get_stored_workspace_token(database: Any, profile_id: str) -> Optional[str]:
    _ensure_oauth_table(database)
    with database._connect() as conn:  # type: ignore[attr-defined]
        row = conn.execute(
            "SELECT access_token, expires_at FROM google_oauth_accounts WHERE profile_id = ? ORDER BY updated_at DESC LIMIT 1",
            (profile_id,),
        ).fetchone()
    if not row or not row[0]:
        return None
    if int(row[1] or 0) < int(time.time()):
        return None
    return str(row[0])


class CanvasExport(BaseModel):
    target: Literal["drive", "docs"]
    title: str = Field(min_length=1, max_length=180)
    content: str = Field(min_length=1, max_length=6_600_000)


def _send_canvas_file(item: CanvasExport, access: str) -> Dict[str, str]:
    metadata = {"name": item.title}
    if item.target == "drive":
        try:
            content = base64.b64decode(item.content, validate=True)
        except ValueError:
            raise HTTPException(422, "Belge okunamadı.")
        if not content.startswith(b"%PDF-") or b"%%EOF" not in content[-1024:]:
            raise HTTPException(422, "Geçerli PDF bulunamadı.")
        mime = "application/pdf"
        if not item.title.lower().endswith(".pdf"):
            metadata["name"] += ".pdf"
    else:
        metadata["mimeType"] = "application/vnd.google-apps.document"
        content = item.content.encode("utf-8")
        mime = "text/plain; charset=UTF-8"
    if len(content) > 4_950_000:
        raise HTTPException(413, "Belge tek seferde aktarılamayacak kadar büyük.")
    boundary = "gb_" + secrets.token_hex(18)
    part = b"--" + boundary.encode()
    body = b"\r\n".join([part, b"Content-Type: application/json; charset=UTF-8", b"",
                          json.dumps(metadata).encode(), part, b"Content-Type: " + mime.encode(),
                          b"", content, part + b"--", b""])
    req = urllib.request.Request(
        "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&fields=id",
        data=body, headers={"Authorization": "Bearer " + access,
                            "Content-Type": "multipart/related; boundary=" + boundary})
    try:
        with urllib.request.urlopen(req, timeout=25) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise HTTPException(403, "Google Drive bağlantınızı ve izninizi kontrol edin.") from None
        raise HTTPException(502, "Google aktarımı doğrulanamadı.") from None
    except (OSError, ValueError):
        raise HTTPException(502, "Aktarım doğrulanamadı. Tekrar denemeden önce Drive’ı kontrol edin.") from None
    file_id = data.get("id") if isinstance(data, dict) else None
    if not isinstance(file_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+", file_id):
        raise HTTPException(502, "Google belge kimliği alınamadı.")
    return {"id": file_id}


def build_google_auth_router(database: Any) -> APIRouter:
    router = APIRouter(tags=["google-oauth-and-apis"])

    @router.get("/auth/google/login")
    def google_login_endpoint(
        workspace: bool = Query(default=False),
    ) -> RedirectResponse:
        if not is_oauth_configured():
            raise HTTPException(
                status_code=503,
                detail="Google OAuth2 henüz yapılandırılmadı (GOOGLE_OAUTH_CLIENT_ID / GOOGLE_OAUTH_CLIENT_SECRET eksik).",
            )
        state_val = sign_session_token({"nonce": secrets.token_urlsafe(16), "ws": bool(workspace)}, ttl_seconds=STATE_TTL_SECONDS)
        auth_url = build_google_auth_url(state=state_val, include_workspace_scopes=workspace)
        resp = RedirectResponse(url=auth_url, status_code=302)
        resp.set_cookie(
            key=STATE_COOKIE_NAME,
            value=state_val,
            httponly=True,
            samesite="lax",
            max_age=STATE_TTL_SECONDS,
            secure=bool(os.environ.get("RENDER")),
        )
        return resp

    @router.get("/auth/callback")
    def google_callback_endpoint(
        request: Request,
        code: str = Query(default=""),
        state: str = Query(default=""),
        error: str = Query(default=""),
    ) -> RedirectResponse:
        if error:
            raise HTTPException(status_code=400, detail=f"Google giriş iptal edildi: {error}")
        if not code or not state:
            raise HTTPException(status_code=400, detail="Eksik OAuth2 code veya state parametresi.")
        cookie_state = request.cookies.get(STATE_COOKIE_NAME, "")
        if not cookie_state or not hmac.compare_digest(cookie_state, state) or not verify_session_token(state):
            raise HTTPException(status_code=400, detail="Geçersiz veya süresi dolmuş OAuth2 güvenlik durumu (state).")

        cfg = _get_oauth_config()
        try:
            tokens = exchange_code_for_tokens(code=code, redirect_uri=cfg["redirect_uri"])
            userinfo = fetch_google_userinfo(str(tokens.get("access_token") or ""))
            user_ctx = provision_google_user(database, userinfo, tokens)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Google oturumu doğrulanamadı: {exc}") from exc

        sess_token = sign_session_token(
            {
                "profile_id": user_ctx["profile_id"],
                "email": user_ctx["email"],
                "name": user_ctx["name"],
                "avatar_url": user_ctx["avatar_url"],
                "is_admin": user_ctx["is_admin"],
                "workspace_connected": user_ctx["workspace_connected"],
            }
        )
        resp = RedirectResponse(url="/", status_code=302)
        resp.delete_cookie(STATE_COOKIE_NAME)
        resp.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=sess_token,
            httponly=True,
            samesite="lax",
            max_age=SESSION_TTL_SECONDS,
            secure=bool(os.environ.get("RENDER")),
        )
        return resp

    @router.get("/auth/me")
    def auth_me_endpoint(request: Request) -> Dict[str, Any]:
        cfg = _get_oauth_config()
        sess = get_session_from_request(request)
        if not sess:
            return {
                "authenticated": False,
                "profile_id": None,
                "email": None,
                "name": None,
                "avatar_url": None,
                "is_admin": False,
                "workspace_connected": False,
                "oauth_configured": is_oauth_configured(),
                "local_auth_enabled": True,
                "redirect_uri": cfg["redirect_uri"],
            }
        return {
            "authenticated": True,
            "profile_id": sess.get("profile_id"),
            "email": sess.get("email"),
            "name": sess.get("name"),
            "avatar_url": sess.get("avatar_url"),
            "is_admin": bool(sess.get("is_admin")),
            "workspace_connected": bool(sess.get("workspace_connected")),
            "oauth_configured": is_oauth_configured(),
            "local_auth_enabled": True,
            "redirect_uri": cfg["redirect_uri"],
        }

    @router.post("/auth/register")
    async def local_register_endpoint(request: Request) -> JSONResponse:
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(status_code=400, detail="Geçersiz JSON isteği.")
        email = str(body.get("email") or "").strip().lower()
        password = str(body.get("password") or "")
        name = str(body.get("name") or "").strip()[:80]
        _check_auth_rate_limit(f"reg:{_client_ip_key(request)}")
        if not _EMAIL_RE.match(email):
            raise HTTPException(status_code=400, detail="Lütfen geçerli bir e-posta adresi girin.")
        if len(password) < 6 or len(password) > 128:
            raise HTTPException(status_code=400, detail="Şifre 6 ile 128 karakter arasında olmalıdır.")
        if not name:
            name = email.split("@")[0][:40]

        _ensure_local_auth_table(database)
        with database._connect() as conn:  # type: ignore[attr-defined]
            exists = conn.execute("SELECT email FROM local_auth_accounts WHERE email = ?", (email,)).fetchone()
            if exists:
                raise HTTPException(status_code=409, detail="Bu e-posta adresi zaten kayıtlı. Lütfen giriş yapın.")

        is_admin = email in _get_admin_emails()
        if is_admin:
            profiles = database.list_profiles()
            admin_prof = next((p for p in profiles if p.get("is_admin")), None)
            profile_id = str(admin_prof["id"]) if admin_prof else "yunus"
        else:
            profile_id = "u_" + hashlib.sha256(email.encode("utf-8")).hexdigest()[:12]
            existing_ids = {p["id"] for p in database.list_profiles()}
            if profile_id not in existing_ids:
                database.create_user(
                    name=name,
                    user_id=profile_id,
                    role="Gökbörü Kullanıcısı",
                    default_city="Türkiye",
                    is_admin=False,
                )

        salt_hex, hash_hex = _hash_password(password)
        now = int(time.time())
        with database._connect() as conn:  # type: ignore[attr-defined]
            conn.execute(
                """
                INSERT INTO local_auth_accounts (email, profile_id, display_name, password_salt, password_hash, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (email, profile_id, name, salt_hex, hash_hex, now, now),
            )
            conn.commit()
        _sync_auth_db(database)

        sess_token = sign_session_token(
            {
                "profile_id": profile_id,
                "email": email,
                "name": name,
                "avatar_url": "",
                "is_admin": is_admin,
                "workspace_connected": False,
            }
        )
        resp = JSONResponse(
            {
                "ok": True,
                "authenticated": True,
                "profile_id": profile_id,
                "email": email,
                "name": name,
                "is_admin": is_admin,
            }
        )
        resp.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=sess_token,
            httponly=True,
            samesite="lax",
            max_age=SESSION_TTL_SECONDS,
            secure=bool(os.environ.get("RENDER")),
        )
        return resp

    @router.post("/auth/login")
    async def local_login_endpoint(request: Request) -> JSONResponse:
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(status_code=400, detail="Geçersiz JSON isteği.")
        email = str(body.get("email") or "").strip().lower()
        password = str(body.get("password") or "")
        if not email or not password:
            raise HTTPException(status_code=400, detail="E-posta ve şifre gereklidir.")
        rl_key = f"login:{_client_ip_key(request)}:{email}"
        _check_auth_rate_limit(rl_key)

        _ensure_local_auth_table(database)
        with database._connect() as conn:  # type: ignore[attr-defined]
            row = conn.execute(
                "SELECT profile_id, display_name, password_salt, password_hash FROM local_auth_accounts WHERE email = ?",
                (email,),
            ).fetchone()
        if not row or not _verify_password(password, str(row[2]), str(row[3])):
            raise HTTPException(status_code=401, detail="E-posta veya şifre hatalı.")
        _clear_auth_rate_limit(rl_key)

        profile_id = str(row[0])
        name = str(row[1])
        is_admin = email in _get_admin_emails()
        sess_token = sign_session_token(
            {
                "profile_id": profile_id,
                "email": email,
                "name": name,
                "avatar_url": "",
                "is_admin": is_admin,
                "workspace_connected": False,
            }
        )
        resp = JSONResponse(
            {
                "ok": True,
                "authenticated": True,
                "profile_id": profile_id,
                "email": email,
                "name": name,
                "is_admin": is_admin,
            }
        )
        resp.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=sess_token,
            httponly=True,
            samesite="lax",
            max_age=SESSION_TTL_SECONDS,
            secure=bool(os.environ.get("RENDER")),
        )
        return resp

    @router.post("/auth/change-password")
    async def local_change_password_endpoint(request: Request) -> JSONResponse:
        sess = get_session_from_request(request)
        if not sess or not sess.get("email"):
            raise HTTPException(status_code=401, detail="Şifre değiştirmek için giriş yapmalısınız.")
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(status_code=400, detail="Geçersiz JSON isteği.")
        current_pw = str(body.get("current_password") or "")
        new_pw = str(body.get("new_password") or "")
        if len(new_pw) < 6 or len(new_pw) > 128:
            raise HTTPException(status_code=400, detail="Yeni şifre 6 ile 128 karakter arasında olmalıdır.")
        email = str(sess["email"]).strip().lower()
        _ensure_local_auth_table(database)
        with database._connect() as conn:  # type: ignore[attr-defined]
            row = conn.execute(
                "SELECT password_salt, password_hash FROM local_auth_accounts WHERE email = ?",
                (email,),
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Bu hesap için yerel şifre kaydı bulunamadı (Google ile giriş yapılmış olabilir).")
            if not _verify_password(current_pw, str(row[0]), str(row[1])):
                raise HTTPException(status_code=401, detail="Mevcut şifreniz hatalı.")
            new_salt, new_hash = _hash_password(new_pw)
            conn.execute(
                "UPDATE local_auth_accounts SET password_salt = ?, password_hash = ?, updated_at = ? WHERE email = ?",
                (new_salt, new_hash, int(time.time()), email),
            )
            conn.commit()
        _sync_auth_db(database)
        return JSONResponse({"ok": True, "message": "Şifreniz PBKDF2-SHA256 ile güncellendi."})

    @router.post("/auth/logout")
    def auth_logout_endpoint() -> JSONResponse:
        resp = JSONResponse({"ok": True, "authenticated": False})
        resp.delete_cookie(SESSION_COOKIE_NAME)
        resp.delete_cookie(STATE_COOKIE_NAME)
        return resp

    @router.get("/api/google/status")
    def google_status_endpoint(request: Request) -> Dict[str, Any]:
        sess = get_session_from_request(request)
        api_key = (os.environ.get("GOOGLE_CLOUD_API_KEY") or "").strip()
        return get_google_capabilities_status(
            api_key=api_key,
            oauth_configured=is_oauth_configured(),
            workspace_connected=bool(sess and sess.get("workspace_connected")),
        )

    @router.get("/api/google/picker-config")
    def google_picker_config_endpoint(request: Request) -> Dict[str, Any]:
        cfg = _get_oauth_config()
        sess = get_session_from_request(request)
        api_key = (os.environ.get("GOOGLE_CLOUD_API_KEY") or "").strip()
        access_token = ""
        if sess and sess.get("profile_id"):
            try:
                _ensure_oauth_table(database)
                with database._connect() as conn:  # type: ignore[attr-defined]
                    row = conn.execute(
                        "SELECT access_token FROM google_oauth_accounts WHERE profile_id = ? ORDER BY updated_at DESC LIMIT 1",
                        (str(sess["profile_id"]),),
                    ).fetchone()
                    if row and row[0]:
                        access_token = str(row[0])
            except Exception:
                access_token = ""
        return {
            "oauth_configured": is_oauth_configured(),
            "authenticated": bool(sess and sess.get("profile_id")),
            "client_id": cfg["client_id"],
            "api_key": api_key,
            "access_token": access_token,
            "scope": DRIVE_FILE_SCOPE,
            "redirect_uri": cfg["redirect_uri"],
        }

    @router.post("/api/google/canvas/export")
    def export_canvas(item: CanvasExport, request: Request):
        session = get_session_from_request(request) or {}
        profile = session.get("profile_id")
        access = get_stored_workspace_token(database, profile) if profile else None
        if not access:
            raise HTTPException(401, "Google ile yeniden giriş yapın.")
        return _send_canvas_file(item, access)

    @router.post("/api/google/drive/import")
    async def google_drive_import_endpoint(request: Request) -> Dict[str, Any]:
        sess = get_session_from_request(request)
        if not sess or not sess.get("profile_id"):
            raise HTTPException(status_code=401, detail="Google Drive içe aktarma için Google ile giriş yapmalısınız.")
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(status_code=400, detail="Geçersiz JSON isteği.")
        file_id = re.sub(r"[^a-zA-Z0-9_-]", "", str(body.get("file_id") or ""))
        file_name = str(body.get("file_name") or "drive_belgesi.txt").strip()[:160]
        mime_type = str(body.get("mime_type") or "application/octet-stream").strip()
        chat_id = body.get("chat_id")
        notebook_id = body.get("notebook_id")
        if not file_id:
            raise HTTPException(status_code=400, detail="Geçerli bir Google Drive file_id gereklidir.")

        _ensure_oauth_table(database)
        with database._connect() as conn:  # type: ignore[attr-defined]
            row = conn.execute(
                "SELECT access_token FROM google_oauth_accounts WHERE profile_id = ? ORDER BY updated_at DESC LIMIT 1",
                (str(sess["profile_id"]),),
            ).fetchone()
        access_token = str(row[0]) if (row and row[0]) else ""
        if not access_token:
            raise HTTPException(status_code=401, detail="Google Drive erişim anahtarı bulunamadı; yeniden giriş yapın.")

        if mime_type.startswith("application/vnd.google-apps."):
            export_mime = "text/plain" if "document" in mime_type else "application/pdf"
            dl_url = f"https://www.googleapis.com/drive/v3/files/{file_id}/export?mimeType={urllib.parse.quote(export_mime, safe='')}"
            if export_mime == "text/plain" and not file_name.lower().endswith(".txt"):
                file_name += ".txt"
            elif export_mime == "application/pdf" and not file_name.lower().endswith(".pdf"):
                file_name += ".pdf"
            mime_type = export_mime
        else:
            dl_url = f"https://www.googleapis.com/drive/v3/files/{file_id}?alt=media"

        req = urllib.request.Request(dl_url, headers={"Authorization": f"Bearer {access_token}"})
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                raw_bytes = r.read(20 * 1024 * 1024)
        except urllib.error.HTTPError as exc:
            raise HTTPException(status_code=502, detail=f"Google Drive dosyası indirilemedi (HTTP {exc.code}).") from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Google Drive bağlantı hatası: {exc}") from exc

        try:
            from app.file_processor import process_uploaded_file
        except ImportError:
            from file_processor import process_uploaded_file  # type: ignore
        try:
            file_type, full_text, chunks = process_uploaded_file(file_name, raw_bytes)
        except Exception:
            file_type = "text"
            full_text = raw_bytes.decode("utf-8", errors="replace")[:40000]
            chunks = [("Drive", full_text)]

        doc_id = database.save_document(
            filename=file_name,
            file_type=file_type,
            content=full_text,
            chunks=chunks,
            chat_id=int(chat_id) if chat_id is not None else None,
            notebook_id=int(notebook_id) if notebook_id is not None else None,
            profile_id=str(sess["profile_id"]),
            mime_type=mime_type,
            raw_path="",
        )
        return {"ok": True, "id": doc_id, "filename": file_name, "file_type": file_type}

    return router
