"""
GÖKBÖRÜ AI v3.0 — FastAPI Sunucu: Çoklu Kullanıcı, Yalın/Alaz/Kün, Model Seçici ve Yönetici Kod Kilidi
Dosya: gokboru/app/main.py (Faz 4 — Part 3 / Eksiksiz Tam Sürüm)

Faz 4 — Part 3 Güncellemeleri:
1. GET /api/models uç noktası eklendi: Yalın/Alaz/Kün katmanlarını ve .env'de aktif
   olan tüm sağlayıcı/modelleri (Otomatik Yönlendirici + Manuel Seçici) döner.
2. ChatMessageRequest şemasına 'tier' ve 'model_override' alanları eklendi ve
   SSE akışına (gokboru.stream_reply) eksiksiz bağlandı.
3. GET /api/health çıktısı 'phase4', çoklu anahtar havuzu (Key Pool) ve yeni
   sağlayıcılar (BİLGE AI, Cerebras, Mistral, GitHub Models) ile güncellendi.
4. Yönetici kod kilidi, PIN doğrulama, beta telemetri ve kalıcı norm API'leri korunur.

Test Etme:
    python gokboru/app/main.py

Sunucuyu Başlatma:
    uvicorn app.main:app --app-dir gokboru --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

from contextlib import asynccontextmanager
import shutil
import re
import io

import json
import queue
import threading
import sqlite3
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

APP_DIR = Path(__file__).resolve().parent
BASE_DIR = APP_DIR.parent
STATIC_DIR = BASE_DIR / "static"
PLOTS_DIR = STATIC_DIR / "generated_plots"
UPLOADS_DIR = BASE_DIR / "uploads"
DEFAULT_DB_PATH = str(BASE_DIR / "gokboru.db")

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.agent_core import (
    parse_slash_command,
    GokboruAgent,
    VALID_MODES,
    VALID_TIERS,
    format_turkish_datetime,
    generate_podcast_dialogue,
    redact_stream_text,
    run_async_research_job,
)
from app.db import (
    DEFAULT_PROFILE_ID,
    DatabaseManager,
    VALID_MEMORY_CATEGORIES,
    VALID_MEMORY_STATUSES,
    validate_profile_id,
)
from app.db_guard import is_test_or_audit_context, resolve_safe_db_path
from app.turso_sync import turso_status
from app.manifest_builder import PLATFORM_VERSION, build_manifest_dict
from app.providers import (
    ModelRouter,
    TIER_DEFINITIONS,
    load_all_env_keys,
    synthesize_podcast_mp3,
)
from app.voice_stt import AudioValidationError, transcribe_audio_hybrid
from app.voice_tts import (
    get_voice_engine_status,
    stream_tts_mp3_with_meta,
    synthesize_tts_mp3_with_meta,
)
from app.rag_processor import process_uploaded_file
from app.google_auth import (
    build_google_auth_router,
    get_session_from_request,
    resolve_effective_requester_profile,
    resolve_verified_admin_profile,
)
from app.dynamic_quota import GLOBAL_DYNAMIC_QUOTA
from app.self_code_bridge import (
    build_live_code_manifest,
    create_github_pr_proposal,
    generate_sandbox_patch_proposal,
    search_live_code,
)
from app.telemetry_lab import (
    build_admin_report,
    ensure_admin,
    record_friction_signal,
    record_turn_metrics,
    render_markdown_report,
    submit_user_feedback,
)
from app.tools_sandbox import (
    ALLOWED_SELF_FILES,
    read_own_code,
    reverse_geocode_coords,
    run_python_sandbox,
    test_and_apply_code_patch,
)


MAX_UPLOAD_BYTES = 100 * 1024 * 1024# 25 MB
IMAGE_EXTENSIONS = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


# =============================================================================
# İSTEK ŞEMALARI (PYDANTIC MODELLERİ)
# =============================================================================

class UserCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    user_id: Optional[str] = Field(default=None, max_length=32)
    role: str = Field(default="Beta Kullanıcısı", max_length=80)
    greeting_name: Optional[str] = Field(default=None, max_length=40)
    default_city: str = Field(default="İzmir", max_length=40)
    pin: Optional[str] = Field(default=None, max_length=32)


class PinVerifyRequest(BaseModel):
    pin: str = Field(default="", max_length=32)


class PinSetRequest(BaseModel):
    new_pin: Optional[str] = Field(default="", max_length=32)
    current_pin: Optional[str] = Field(default="", max_length=32)


class TelemetrySignalRequest(BaseModel):
    profile_id: str = Field(default=DEFAULT_PROFILE_ID)
    signal_type: str = Field(..., min_length=2, max_length=60)
    summary: str = Field(default="", max_length=400)
    model_used: str = Field(default="", max_length=80)
    mode: str = Field(default="", max_length=30)
    details: Dict[str, Any] = Field(default_factory=dict)


class BetaFeedbackCreate(BaseModel):
    profile_id: str = Field(default=DEFAULT_PROFILE_ID)
    message: str = Field(..., min_length=3, max_length=2000)
    category: str = Field(default="bug", max_length=20)
    context: Dict[str, Any] = Field(default_factory=dict)


class BetaFeedbackResolve(BaseModel):
    requester_profile_id: str = Field(default=DEFAULT_PROFILE_ID)
    status: str = Field(default="resolved", max_length=20)


class NotebookCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: str = Field(default="", max_length=300)
    profile_id: str = Field(default=DEFAULT_PROFILE_ID)
    is_shared: bool = Field(default=False)


class NotebookPageUpsert(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    content: str = Field(default="")
    profile_id: str = Field(default=DEFAULT_PROFILE_ID)
    page_id: Optional[int] = None


class ChatCreate(BaseModel):
    title: str = Field(default="Yeni Sohbet", max_length=120)
    notebook_id: Optional[int] = None
    profile_id: str = Field(default=DEFAULT_PROFILE_ID)


class ChatUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=120)
    is_pinned: Optional[bool] = None
    profile_id: str = Field(default=DEFAULT_PROFILE_ID)


class ChatForkRequest(BaseModel):
    profile_id: str = Field(default=DEFAULT_PROFILE_ID)
    up_to_message_id: Optional[int] = None
    new_title: Optional[str] = Field(default=None, max_length=120)


class ChatMessageRequest(BaseModel):
    message: str = Field(..., min_length=1)
    profile_id: str = Field(default=DEFAULT_PROFILE_ID)
    notebook_id: Optional[int] = None
    mode: str = Field(default="fast")
    tier: Optional[str] = Field(default=None, max_length=20)
    model_override: Optional[str] = Field(default=None, max_length=120)
    location_label: Optional[str] = Field(default=None, max_length=120)
    auto_extract_memory: bool = True


class ProfileUpdate(BaseModel):
    entries: Dict[str, str]
    profile_id: str = Field(default=DEFAULT_PROFILE_ID)


class MemoryCreate(BaseModel):
    topic: str = Field(..., min_length=1, max_length=150)
    content: str = Field(..., min_length=1, max_length=1500)
    category: str = Field(default="general")
    importance: int = Field(default=3, ge=1, le=5)
    profile_id: str = Field(default=DEFAULT_PROFILE_ID)


class MemoryUpdate(BaseModel):
    topic: Optional[str] = Field(default=None, max_length=150)
    content: Optional[str] = Field(default=None, max_length=1500)
    status: Optional[str] = None
    importance: Optional[int] = Field(default=None, ge=1, le=5)
    profile_id: str = Field(default=DEFAULT_PROFILE_ID)


class MemoryImportRequest(BaseModel):
    bundle_json: str = Field(..., min_length=2)
    profile_id: str = Field(default=DEFAULT_PROFILE_ID)


class LessonCreate(BaseModel):
    rule_text: str = Field(..., min_length=4, max_length=500)
    source_note: str = Field(default="Kullanıcı kuralı", max_length=200)
    profile_id: str = Field(default=DEFAULT_PROFILE_ID)


class PredictionCreate(BaseModel):
    topic: str = Field(..., min_length=1, max_length=150)
    prediction_text: str = Field(..., min_length=2, max_length=600)
    probability: float = Field(..., ge=0.0, le=1.0)
    target_date: str = Field(default="", max_length=40)
    profile_id: str = Field(default=DEFAULT_PROFILE_ID)


class PredictionResolve(BaseModel):
    outcome: int = Field(..., ge=0, le=1)
    resolution_note: str = Field(default="", max_length=500)
    profile_id: str = Field(default=DEFAULT_PROFILE_ID)


class StudyCardCreate(BaseModel):
    concept: str = Field(..., min_length=1, max_length=120)
    question: str = Field(..., min_length=2, max_length=500)
    answer: str = Field(..., min_length=1, max_length=1000)
    notebook_id: Optional[int] = None
    profile_id: str = Field(default=DEFAULT_PROFILE_ID)


class StudyCardReview(BaseModel):
    rating: int = Field(..., ge=1, le=4)
    profile_id: str = Field(default=DEFAULT_PROFILE_ID)


class SpeakRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=6000)
    voice: str = Field(default="almila")


class PodcastRequest(BaseModel):
    profile_id: str = Field(default=DEFAULT_PROFILE_ID)
    notebook_id: Optional[int] = None
    chat_id: Optional[int] = None
    custom_text: Optional[str] = None
    topic_title: str = Field(default="Gökbörü Sesli Özet", max_length=140)


class LocationReverseRequest(BaseModel):
    lat: float
    lon: float


class AsyncJobCreate(BaseModel):
    query: str = Field(..., min_length=3, max_length=500)
    profile_id: str = Field(default=DEFAULT_PROFILE_ID)
    notebook_id: Optional[int] = None


class PythonRunRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=12000)


class SelfPatchRequest(BaseModel):
    filename: str = Field(..., min_length=3, max_length=60)
    new_content: str = Field(..., min_length=10)
    apply_if_valid: bool = Field(default=False)
    requester_profile_id: str = Field(default=DEFAULT_PROFILE_ID)


# =============================================================================
# PWA STATİK İÇERİKLERİ
# =============================================================================

PWA_ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <rect width="512" height="512" rx="112" fill="#080a0f"/>
  <rect x="24" y="24" width="464" height="464" rx="92" fill="none" stroke="#38bdf8" stroke-width="14" stroke-opacity="0.75"/>
  <path d="M148 340 L186 156 L256 226 L326 156 L364 340 L256 384 Z" fill="none" stroke="#e2e8f0" stroke-width="20" stroke-linejoin="round"/>
  <circle cx="218" cy="264" r="14" fill="#38bdf8"/>
  <circle cx="294" cy="264" r="14" fill="#38bdf8"/>
</svg>"""

PWA_MANIFEST: Dict[str, Any] = {
    "name": "Gökbörü",
    "short_name": "Gökbörü",
    "description": "GÖKBÖRÜ AI — Çoklu-Motorlu Analitik Yapay Zekâ",
    "start_url": "/",
    "display": "standalone",
    "background_color": "#000000",
    "theme_color": "#000000",
    "icons": [
        {
            "src": "/static/splash_assets/icon-192.png",
            "sizes": "192x192",
            "type": "image/png",
            "purpose": "any maskable",
        },
        {
            "src": "/static/splash_assets/icon-512.png",
            "sizes": "512x512",
            "type": "image/png",
            "purpose": "any maskable",
        },
    ],
}

PWA_SERVICE_WORKER_JS = """const CACHE_NAME = 'gokboru-v4-5-1-hotfix';
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()));
self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET' || event.request.url.includes('/api/')) return;
  event.respondWith(fetch(event.request).catch(() => caches.match(event.request)));
});
"""


def _sse_pack(event_type: str, payload: Any) -> str:
    data = json.dumps({"type": event_type, "payload": payload}, ensure_ascii=False)
    return f"data: {data}\n\n"


def _resolve_profile(profile_id: Optional[str]) -> str:
    try:
        return validate_profile_id(profile_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def create_app(
    db: Optional[DatabaseManager] = None,
    agent: Optional[GokboruAgent] = None,
    uploads_dir: Optional[Path] = None,
) -> FastAPI:
    database = db or DatabaseManager(resolve_safe_db_path(DEFAULT_DB_PATH))
    router = agent.router if agent is not None else ModelRouter(load_all_env_keys())
    gokboru = agent or GokboruAgent(db=database, router=router)

    target_uploads = uploads_dir or UPLOADS_DIR
    target_uploads.mkdir(parents=True, exist_ok=True)
    STATIC_DIR.mkdir(parents=True, exist_ok=True)
    PLOTS_DIR.mkdir(parents=True, exist_ok=True)

    try:
        from app.http_client import close_http_clients, init_http_clients
    except ImportError:
        from http_client import close_http_clients, init_http_clients  # type: ignore

    @asynccontextmanager
    async def _lifespan(_app: FastAPI):
        _app.state.http_client = await init_http_clients()
        try:
            yield
        finally:
            from app.turso_sync import flush_pending
            import asyncio
            await asyncio.to_thread(flush_pending, 10.0)
            await close_http_clients()

    api = FastAPI(title="GÖKBÖRÜ AI", version=PLATFORM_VERSION, lifespan=_lifespan)
    api.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    api.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    api.state.db = database
    api.state.agent = gokboru
    api.state.router = router
    try:
        from app.faz5_routes import register_faz5_routes
    except ImportError:
        from faz5_routes import register_faz5_routes  # type: ignore
    register_faz5_routes(api)
    api.include_router(build_google_auth_router(database))

    # -------------------------------------------------------------------------
    # ARAYÜZ, SAĞLIK, MODELLER, MANİFESTO VE PWA
    # -------------------------------------------------------------------------

    @api.get("/", response_class=HTMLResponse)
    def serve_index() -> Response:
        index_path = STATIC_DIR / "index.html"
        if index_path.is_file():
            return FileResponse(index_path, media_type="text/html; charset=utf-8")
        return HTMLResponse(
            content=(
                "<!doctype html><html lang='tr'><body style='background:#080a0f;color:#e4e6eb;"
                "font-family:sans-serif;padding:40px;'><h2>GÖKBÖRÜ AI v3.0 Sunucusu Hazır</h2>"
                "<p><code>static/index.html</code> dosyası bekleniyor.</p></body></html>"
            )
        )

    @api.get("/manifest.json")
    def serve_manifest() -> JSONResponse:
        return JSONResponse(content=PWA_MANIFEST, media_type="application/manifest+json")

    @api.get("/sw.js")
    def serve_sw() -> Response:
        return Response(content=PWA_SERVICE_WORKER_JS, media_type="application/javascript")

    @api.middleware("http")
    async def add_search_engine_noindex_header(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Robots-Tag"] = "noindex, nofollow, noarchive, nosnippet, noimageindex"
        return response

    @api.get("/robots.txt")
    def serve_robots_txt() -> Response:
        return Response(content="User-agent: *\nDisallow: /\n", media_type="text/plain; charset=utf-8")

    @api.get("/icon.svg")
    def serve_icon() -> Response:
        icon_file = STATIC_DIR / "splash_assets" / "icon-512.png"
        if icon_file.is_file():
            return FileResponse(str(icon_file), media_type="image/png")
        return Response(content=b"", status_code=404)

    @api.get("/favicon.ico")
    def serve_favicon() -> Response:
        icon_file = STATIC_DIR / "splash_assets" / "icon-192.png"
        if icon_file.is_file():
            return FileResponse(str(icon_file), media_type="image/png")
        return Response(content=b"", status_code=404)

    @api.get("/api/models")
    def list_models_and_tiers() -> Dict[str, Any]:
        """Abacus AI tarzı Otomatik/Manuel Model Seçici ve Yalın/Alaz/Kün katman listesi."""
        tiers = [
            {
                "id": tid,
                "label": info["label"],
                "subtitle": info["subtitle"],
                "default_mode": info["default_mode"],
            }
            for tid, info in TIER_DEFINITIONS.items()
        ]
        avail = (
            router.list_available_models()
            if hasattr(router, "list_available_models")
            else [{"id": "auto", "provider": "auto", "label": "Otomatik Yönlendirici (Önerilen)", "badge": "Auto"}]
        )
        return {
            "tiers": tiers,
            "models": avail,
            "providers": router.status_summary(),
        }

    @api.get("/api/health")
    def health_check(probe: int = Query(default=0)) -> Dict[str, Any]:
        summary = router.status_summary()
        flat_models: List[str] = []
        for p_name, p_info in summary.items():
            if isinstance(p_info, dict) and p_info.get("configured") and p_info.get("active_chain"):
                flat_models.extend(p_info.get("active_chain") or [])
        avail = router.list_available_models() if hasattr(router, "list_available_models") else []
        payload: Dict[str, Any] = {
            "status": "ok",
            "version": PLATFORM_VERSION,
            "phase": "v4.1-dalga1",
            "manifest_ready": True,
            "telemetry_ready": True,
            "admin_code_lock": True,
            "key_pool_enabled": True,
            "turso_sync": turso_status(),
            "server_time": format_turkish_datetime(),
            "providers": summary,
            "models": flat_models,
            "available_models": avail,
            "tiers": [
                {"id": tid, "label": info["label"], "subtitle": info["subtitle"]}
                for tid, info in TIER_DEFINITIONS.items()
            ],
            "profiles": database.list_profiles(),
        }
        if int(probe or 0) == 1 and hasattr(router, "probe_live_providers"):
            payload["live_probe"] = router.probe_live_providers()
        return payload

    @api.get("/api/manifest")
    def get_manifest(profile_id: str = Query(default=DEFAULT_PROFILE_ID)) -> Dict[str, Any]:
        pid = _resolve_profile(profile_id)
        recent_jobs = database.list_async_jobs(profile_id=pid, limit=6)
        manifest = build_manifest_dict(router=router, async_jobs=recent_jobs)

        user_meta = database.get_user(pid)
        if not user_meta or not user_meta.get("is_admin"):
            manifest["self_code_files"] = []
            manifest["slash_commands"] = {
                k: v for k, v in (manifest.get("slash_commands") or {}).items() if k != "/ozgelistir"
            }
            manifest["features"] = {
                k: v for k, v in (manifest.get("features") or {}).items() if not k.startswith("Öz-Geliştir")
            }
        return manifest

    @api.get("/api/profiles")
    def get_profiles() -> Dict[str, Any]:
        return {"profiles": database.list_profiles()}

    # -------------------------------------------------------------------------
    # ÇOKLU KULLANICI YÖNETİMİ VE PIN KİLİDİ
    # -------------------------------------------------------------------------

    @api.post("/api/users")
    def create_user_endpoint(body: UserCreate) -> Dict[str, Any]:
        try:
            user = database.create_user(
                name=body.name,
                user_id=body.user_id,
                role=body.role,
                greeting_name=body.greeting_name,
                default_city=body.default_city,
                pin=body.pin,
                is_admin=False,
            )
            return {"user": user}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @api.post("/api/users/{profile_id}/verify-pin")
    def verify_user_pin_endpoint(profile_id: str, body: PinVerifyRequest) -> Dict[str, Any]:
        pid = _resolve_profile(profile_id)
        try:
            ok = database.verify_user_pin(pid, body.pin)
            return {"profile_id": pid, "verified": ok}
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @api.post("/api/users/{profile_id}/pin")
    def set_user_pin_endpoint(profile_id: str, body: PinSetRequest) -> Dict[str, Any]:
        pid = _resolve_profile(profile_id)
        try:
            return database.set_user_pin(
                profile_id=pid,
                new_pin=body.new_pin,
                current_pin=body.current_pin,
            )
        except ValueError as exc:
            msg = str(exc)
            if "bulunamadı" in msg.lower():
                raise HTTPException(status_code=404, detail=msg)
            if "hatalı" in msg.lower():
                raise HTTPException(status_code=403, detail=msg)
            raise HTTPException(status_code=400, detail=msg)

    @api.delete("/api/users/{profile_id}")
    def delete_user_endpoint(
        profile_id: str,
        requester_profile_id: str = Query(default=DEFAULT_PROFILE_ID),
    ) -> Dict[str, Any]:
        pid = _resolve_profile(profile_id)
        req_pid = _resolve_profile(requester_profile_id)
        try:
            ensure_admin(database, req_pid)
            deleted = database.delete_user(pid)
            if not deleted:
                raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı.")
            return {"deleted": True, "profile_id": pid}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    # -------------------------------------------------------------------------
    # CANLI BETA TELEMETRİ, GERİ BİLDİRİM VE YÖNETİCİ GELİŞİM RAPORU
    # -------------------------------------------------------------------------

    @api.post("/api/telemetry/signal")
    def log_telemetry_signal_endpoint(body: TelemetrySignalRequest) -> Dict[str, Any]:
        pid = _resolve_profile(body.profile_id)
        ev_id = record_friction_signal(
            db=database,
            profile_id=pid,
            signal_type=body.signal_type,
            summary=body.summary,
            model_used=body.model_used,
            mode=body.mode,
            details=body.details,
        )
        return {"recorded": True, "id": ev_id}

    @api.post("/api/beta/feedback")
    def submit_beta_feedback_endpoint(body: BetaFeedbackCreate) -> Dict[str, Any]:
        pid = _resolve_profile(body.profile_id)
        try:
            return submit_user_feedback(
                db=database,
                profile_id=pid,
                message=body.message,
                category=body.category,
                context=body.context,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @api.get("/api/admin/telemetry/report")
    def get_admin_telemetry_report(
        request: Request,
        requester_profile_id: str = Query(default=DEFAULT_PROFILE_ID),
    ) -> Dict[str, Any]:
        req_pid = _resolve_profile(resolve_effective_requester_profile(request, requester_profile_id))
        try:
            return build_admin_report(database, requester_profile_id=req_pid)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))

    @api.get("/api/admin/telemetry/report.md")
    def get_admin_telemetry_markdown(
        requester_profile_id: str = Query(default=DEFAULT_PROFILE_ID),
    ) -> Response:
        req_pid = _resolve_profile(requester_profile_id)
        try:
            report = build_admin_report(database, requester_profile_id=req_pid)
            md_text = render_markdown_report(report)
            return Response(
                content=md_text,
                media_type="text/markdown; charset=utf-8",
                headers={"Content-Disposition": 'attachment; filename="gokboru_beta_raporu.md"'},
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))

    @api.patch("/api/admin/feedback/{feedback_id}")
    def resolve_admin_feedback_endpoint(feedback_id: int, body: BetaFeedbackResolve) -> Dict[str, Any]:
        req_pid = _resolve_profile(body.requester_profile_id)
        try:
            ensure_admin(database, req_pid)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        ok = database.resolve_beta_feedback(feedback_id, status=body.status)
        if not ok:
            raise HTTPException(status_code=404, detail="Geri bildirim kaydı bulunamadı.")
        return {"updated": True, "id": feedback_id, "status": body.status}

    # -------------------------------------------------------------------------
    # NOT DEFTERLERİ VE YAŞAYAN NOT SAYFALARI (ORTAK ALAN DESTEKLİ)
    # -------------------------------------------------------------------------

    @api.get("/api/notebooks")
    def get_notebooks(profile_id: str = Query(default=DEFAULT_PROFILE_ID)) -> Dict[str, Any]:
        pid = _resolve_profile(profile_id)
        return {"notebooks": database.list_notebooks(profile_id=pid)}

    @api.post("/api/notebooks")
    def create_notebook(body: NotebookCreate) -> Dict[str, Any]:
        pid = _resolve_profile(body.profile_id)
        try:
            nb_id = database.create_notebook(
                body.name,
                body.description,
                profile_id=pid,
                is_shared=body.is_shared,
            )
            return {
                "id": nb_id,
                "profile_id": "shared" if body.is_shared else pid,
                "name": body.name.strip(),
                "description": body.description.strip(),
                "is_shared": 1 if body.is_shared else 0,
                "doc_count": 0,
                "page_count": 0,
            }
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=400, detail="Bu isimde bir not defteri zaten mevcut.")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @api.delete("/api/notebooks/{notebook_id}")
    def delete_notebook(
        notebook_id: int,
        profile_id: str = Query(default=DEFAULT_PROFILE_ID),
    ) -> Dict[str, Any]:
        pid = _resolve_profile(profile_id)
        if not database.delete_notebook(notebook_id, profile_id=pid):
            raise HTTPException(status_code=404, detail="Not defteri bulunamadı.")
        return {"deleted": True, "id": notebook_id}

    @api.get("/api/notebooks/{notebook_id}/pages")
    def get_notebook_pages(notebook_id: int) -> Dict[str, Any]:
        return {"pages": database.list_notebook_pages(notebook_id)}

    @api.post("/api/notebooks/{notebook_id}/pages")
    def upsert_notebook_page(notebook_id: int, body: NotebookPageUpsert) -> Dict[str, Any]:
        pid = _resolve_profile(body.profile_id)
        page_id = database.upsert_notebook_page(
            notebook_id=notebook_id,
            title=body.title,
            content=body.content,
            profile_id=pid,
            page_id=body.page_id,
            auto_generated=False,
        )
        return {"id": page_id, "notebook_id": notebook_id, "title": body.title.strip()}

    @api.delete("/api/notebook-pages/{page_id}")
    def delete_notebook_page(page_id: int) -> Dict[str, Any]:
        if not database.delete_notebook_page(page_id):
            raise HTTPException(status_code=404, detail="Not sayfası bulunamadı.")
        return {"deleted": True, "id": page_id}

    # -------------------------------------------------------------------------
    # SOHBETLER, DALLANDIRMA (FORK), MESAJ DÜZENLEME VE CANLI SSE AKIŞI
    # -------------------------------------------------------------------------

    @api.get("/api/chats")
    def get_chats(
        profile_id: str = Query(default=DEFAULT_PROFILE_ID),
        notebook_id: Optional[int] = Query(default=None),
    ) -> Dict[str, Any]:
        pid = _resolve_profile(profile_id)
        return {"chats": database.list_chats(notebook_id=notebook_id, profile_id=pid)}

    @api.post("/api/chats")
    def create_chat(body: ChatCreate) -> Dict[str, Any]:
        pid = _resolve_profile(body.profile_id)
        chat_id = database.create_chat(
            title=body.title,
            notebook_id=body.notebook_id,
            profile_id=pid,
        )
        return {
            "id": chat_id,
            "profile_id": pid,
            "title": body.title.strip() or "Yeni Sohbet",
            "notebook_id": body.notebook_id,
        }

    @api.post("/api/chats/{chat_id}/fork")
    def fork_chat_endpoint(chat_id: int, body: ChatForkRequest) -> Dict[str, Any]:
        pid = _resolve_profile(body.profile_id)
        try:
            new_id = database.fork_chat(
                source_chat_id=chat_id,
                profile_id=pid,
                up_to_message_id=body.up_to_message_id,
                new_title=body.new_title,
            )
            return {"id": new_id, "parent_chat_id": chat_id, "chat": database.get_chat(new_id, profile_id=pid)}
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @api.patch("/api/chats/{chat_id}")
    def update_chat(chat_id: int, body: ChatUpdate) -> Dict[str, Any]:
        pid = _resolve_profile(body.profile_id)
        updated = False
        if body.title is not None:
            try:
                updated = database.rename_chat(chat_id, body.title, profile_id=pid) or updated
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc))
        if body.is_pinned is not None:
            updated = database.toggle_pin_chat(chat_id, body.is_pinned, profile_id=pid) or updated
        if not updated:
            raise HTTPException(status_code=404, detail="Sohbet bulunamadı.")
        return {"updated": True, "id": chat_id}

    @api.delete("/api/chats/{chat_id}")
    def delete_chat(
        chat_id: int,
        profile_id: str = Query(default=DEFAULT_PROFILE_ID),
    ) -> Dict[str, Any]:
        pid = _resolve_profile(profile_id)
        if not database.delete_chat(chat_id, profile_id=pid):
            raise HTTPException(status_code=404, detail="Sohbet bulunamadı.")
        return {"deleted": True, "id": chat_id}

    @api.get("/api/chats/{chat_id}/messages")
    def get_chat_messages(
        chat_id: int,
        profile_id: str = Query(default=DEFAULT_PROFILE_ID),
    ) -> Dict[str, Any]:
        pid = _resolve_profile(profile_id)
        chat_row = database.get_chat(chat_id, profile_id=pid)
        if not chat_row:
            raise HTTPException(status_code=404, detail="Bu profile ait sohbet bulunamadı.")
        nb_id = chat_row.get("notebook_id")
        return {
            "chat": chat_row,
            "messages": database.get_messages(chat_id),
            "documents": database.list_documents(chat_id=chat_id, notebook_id=nb_id, profile_id=pid),
        }

    @api.delete("/api/chats/{chat_id}/messages/from/{message_id}")
    def delete_messages_from_endpoint(
        chat_id: int,
        message_id: int,
        profile_id: str = Query(default=DEFAULT_PROFILE_ID),
    ) -> Dict[str, Any]:
        pid = _resolve_profile(profile_id)
        try:
            deleted_count = database.delete_messages_from(
                chat_id=chat_id,
                message_id=message_id,
                profile_id=pid,
            )
            return {
                "deleted": True,
                "chat_id": chat_id,
                "from_message_id": message_id,
                "deleted_count": deleted_count,
            }
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    admission_lock = threading.Lock()

    @api.post("/api/chats/{chat_id}/stream")
    def stream_chat_reply(chat_id: int, body: ChatMessageRequest, request: Request) -> StreamingResponse:
        pid = _resolve_profile(body.profile_id)
        clean_msg = body.message.strip()
        if not clean_msg:
            raise HTTPException(status_code=400, detail="Boş mesaj gönderilemez.")

        chat_row = database.get_chat(chat_id, profile_id=pid)
        if not chat_row:
            raise HTTPException(status_code=404, detail="Bu profile ait sohbet bulunamadı.")

        req_mode = str(body.mode).strip().lower()
        mode = req_mode if req_mode in VALID_MODES else "fast"
        req_tier = (body.tier or "").strip().lower()
        if req_tier and req_tier not in VALID_TIERS:
            raise HTTPException(422, "Geçersiz katman.")
        _, mode, _, parsed = parse_slash_command(clean_msg, mode, req_tier or None)
        tier = "kun" if mode == "council" else parsed or router.resolve_tier(mode=mode, tier=None)
        session = get_session_from_request(request) or {}
        account = session.get("profile_id")
        session_email = str(session.get("email") or "")
        if not account and tier == "kun":
            raise HTTPException(401, "Kün modunu kullanmak için hesap oluşturun")
        if account and account != pid:
            raise HTTPException(403, "Aktif sohbet profili oturumla eşleşmiyor.")
        quota_id = account or "guest"
        owner = bool(session.get("is_admin") and account == DEFAULT_PROFILE_ID)
        model_override = (body.model_override or "").strip() or None
        if model_override and model_override.lower() != "auto":
            try:
                router.validate_model_override(tier, model_override)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
        with admission_lock:
            decision = GLOBAL_DYNAMIC_QUOTA.evaluate(
                profile_id=quota_id, tier=tier, email=session_email, is_admin=owner,
                provider_key_counts=router.provider_key_counts(),
            )
            if not decision.allowed or decision.downgraded:
                raise HTTPException(
                    429,
                    decision.lock_message or "Seçilen katmanın kotası doldu. Başka bir katman seçebilirsiniz.",
                )
            quota_engine = GLOBAL_DYNAMIC_QUOTA
            reserved_day = quota_engine.record_turn(
                profile_id=quota_id, tier=tier, email=session_email, is_admin=owner
            )

        def event_generator() -> Iterator[str]:
            t0 = time.perf_counter()
            stream_model = ""
            token_chars = 0
            stream_ok = True
            stream_err = ""
            _HEARTBEAT_SENTINEL = object()
            q: "queue.Queue[Any]" = queue.Queue()

            def _worker() -> None:
                generated = False
                try:
                    for item in gokboru.stream_reply(
                        chat_id=chat_id,
                        user_message=clean_msg,
                        profile_id=pid,
                        notebook_id=body.notebook_id,
                        mode=mode,
                        tier=tier,
                        model_override=model_override,
                        location_label=body.location_label,
                        auto_extract_memory=body.auto_extract_memory,
                    ):
                        if item[0] in ("token", "done") and item[1]:
                            generated = True
                        q.put(("ev", item))
                except Exception as exc:
                    q.put(("err", str(exc)))
                finally:
                    if not generated:
                        quota_engine.release_turn(quota_id, tier, reserved_day, is_admin=owner, email=session_email)
                    q.put(("end", _HEARTBEAT_SENTINEL))

            th = threading.Thread(target=_worker, daemon=True)
            th.start()

            try:
                while True:
                    try:
                        kind, data = q.get(timeout=8.0)
                    except queue.Empty:
                        # Codespaces / reverse-proxy 60 sn idle kopmasını kesin önleyen canlı SSE nabzı
                        yield ": ping\n\n"
                        continue

                    if kind == "end":
                        break
                    if kind == "err":
                        stream_ok = False
                        stream_err = redact_stream_text(str(data)).strip() or "Yanıt akışı sırasında beklenmeyen bir teknik sorun oluştu."
                        yield _sse_pack("error", stream_err)
                        break

                    event_type, payload = data
                    if event_type == "thought":
                        continue
                    if event_type == "error":
                        stream_ok = False
                        stream_err = redact_stream_text(str(payload))[:280]
                    if event_type == "model":
                        stream_model = str(payload or "")
                    elif event_type == "token":
                        token_chars += len(str(payload or ""))
                    elif event_type in ("status", "fallback") and isinstance(payload, dict) and payload.get("tool") == "fallback":
                        try:
                            record_friction_signal(
                                db=database,
                                profile_id=pid,
                                signal_type="provider_fallback",
                                summary=str(payload.get("label") or "Yedek sağlayıcıya geçildi"),
                                model_used=stream_model,
                                mode=mode,
                                details={"chat_id": chat_id, "tier": tier or ""},
                            )
                        except Exception:
                            pass
                    elif event_type == "done" and isinstance(payload, dict):
                        if payload.get("model"):
                            stream_model = str(payload.get("model"))
                        last_user_id = payload.get("user_message_id")
                        if last_user_id is None:
                            recent_msgs = database.get_messages(chat_id, limit=4)
                            for m in reversed(recent_msgs):
                                if m.get("role") == "user":
                                    last_user_id = m.get("id")
                                    break
                        payload = {**payload, "user_message_id": last_user_id, "thought": ""}
                        if token_chars == 0:
                            try:
                                record_friction_signal(
                                    db=database,
                                    profile_id=pid,
                                    signal_type="empty_reply",
                                    summary="Akış token üretmeden sonlandı",
                                    model_used=stream_model,
                                    mode=mode,
                                    details={"chat_id": chat_id},
                                )
                            except Exception:
                                pass
                    yield _sse_pack(event_type, payload)
                    if event_type == "user_saved" and isinstance(payload, dict) and payload.get("progress_label"):
                        yield _sse_pack("status", {"tool": "context", "label": payload["progress_label"]})
            except Exception as exc:
                stream_ok = False
                stream_err = redact_stream_text(str(exc)).strip() or "Yanıt akışı sırasında beklenmeyen bir teknik sorun oluştu."
                yield _sse_pack("error", stream_err)
            finally:
                latency_ms = int((time.perf_counter() - t0) * 1000)
                try:
                    record_turn_metrics(
                        db=database,
                        profile_id=pid,
                        model_used=stream_model,
                        mode=mode,
                        latency_ms=latency_ms,
                        ok=stream_ok,
                        error_summary=stream_err,
                        details={
                            "chat_id": chat_id,
                            "token_chars": token_chars,
                            "tier": tier or "",
                            "model_override": model_override or "auto",
                        },
                    )
                except Exception:
                    pass

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    # -------------------------------------------------------------------------
    # BELGE, TAM PDF VE FOTOĞRAF (VISION) YÜKLEME
    # -------------------------------------------------------------------------

    @api.get("/api/documents")
    def list_documents(
        profile_id: str = Query(default=DEFAULT_PROFILE_ID),
        chat_id: Optional[int] = Query(default=None),
        notebook_id: Optional[int] = Query(default=None),
        permanent_only: bool = Query(default=False),
    ) -> Dict[str, Any]:
        pid = _resolve_profile(profile_id)
        return {
            "documents": database.list_documents(
                chat_id=chat_id,
                notebook_id=notebook_id,
                profile_id=pid,
                notebook_permanent_only=permanent_only,
            )
        }

    # --- GÖKBÖRÜ v4.2 PARÇALI DOSYA YÜKLEME (HTTP 413 KESİN ÇÖZÜMÜ) ---
    _chunk_upload_root = Path("/tmp/gokboru_upload_chunks")
    _chunk_upload_root.mkdir(parents=True, exist_ok=True)

    @api.post("/api/documents/upload-chunk")
    async def upload_document_chunk(
        chunk: UploadFile = File(...),
        upload_id: str = Form(...),
        chunk_index: int = Form(...),
        total_chunks: int = Form(...),
        filename: str = Form(...),
        mime_type: str = Form("application/octet-stream"),
        profile_id: str = Form(DEFAULT_PROFILE_ID),
        chat_id: Optional[int] = Form(None),
        notebook_id: Optional[int] = Form(None),
        scope: str = Form("chat"),
    ) -> Dict[str, Any]:
        safe_uid = re.sub(r"[^a-zA-Z0-9_-]", "", upload_id)[:64] or uuid.uuid4().hex
        work_dir = _chunk_upload_root / safe_uid
        work_dir.mkdir(parents=True, exist_ok=True)

        part_bytes = await chunk.read()
        (work_dir / f"{int(chunk_index):05d}.part").write_bytes(part_bytes)

        if int(chunk_index) + 1 < int(total_chunks):
            return {"status": "partial", "upload_id": safe_uid, "received_index": int(chunk_index)}

        merged = bytearray()
        for idx in range(int(total_chunks)):
            pf = work_dir / f"{idx:05d}.part"
            if not pf.is_file():
                raise HTTPException(status_code=400, detail=f"Eksik dosya parçası: {idx}")
            merged.extend(pf.read_bytes())
        shutil.rmtree(work_dir, ignore_errors=True)

        if len(merged) > 100 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Dosya boyutu 100 MB sınırını aşıyor.")

        import inspect
        import tempfile
        from starlette.datastructures import Headers as StarletteHeaders

        spooled = tempfile.SpooledTemporaryFile(max_size=10 * 1024 * 1024)
        spooled.write(bytes(merged))
        spooled.seek(0)

        assembled_file = UploadFile(
            file=spooled,
            filename=Path(filename or "dosya.pdf").name,
            headers=StarletteHeaders({"content-type": mime_type or "application/octet-stream"}),
        )
        sig_params = inspect.signature(upload_document).parameters
        cand_kwargs = {
            "file": assembled_file,
            "profile_id": profile_id,
            "chat_id": chat_id,
            "notebook_id": notebook_id,
            "scope": scope,
        }
        call_kwargs = {k: v for k, v in cand_kwargs.items() if k in sig_params}
        try:
            if inspect.iscoroutinefunction(upload_document):
                return await upload_document(**call_kwargs)
            return upload_document(**call_kwargs)
        finally:
            try:
                await assembled_file.close()
            except Exception:
                pass
    # --- GÖKBÖRÜ v4.2 PARÇALI DOSYA YÜKLEME SONU ---

    @api.post("/api/documents/upload")
    async def upload_document(
        file: UploadFile = File(...),
        profile_id: str = Form(default=DEFAULT_PROFILE_ID),
        chat_id: Optional[int] = Form(default=None),
        notebook_id: Optional[int] = Form(default=None),
        scope: str = Form(default="chat"),
    ) -> Dict[str, Any]:
        pid = _resolve_profile(profile_id)
        filename = (file.filename or "dosya.txt").strip()
        ext = Path(filename).suffix.lower()
        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(status_code=400, detail="Yüklenen dosya boş.")
        if len(raw_bytes) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Dosya boyutu 100 MB sınırını aşıyor.")

        target_chat_id = chat_id
        target_notebook_id = notebook_id
        if scope.strip().lower() == "notebook":
            if target_notebook_id is None:
                raise HTTPException(status_code=400, detail="Kalıcı belge için bir Not Defteri seçilmelidir.")
            target_chat_id = None

        raw_path_str = ""
        mime_type = file.content_type or "text/plain"

        if ext in IMAGE_EXTENSIONS or mime_type.startswith("image/"):
            mime_type = IMAGE_EXTENSIONS.get(ext, mime_type if mime_type.startswith("image/") else "image/png")
            saved_file = target_uploads / f"img_{uuid.uuid4().hex[:12]}{ext or '.png'}"
            saved_file.write_bytes(raw_bytes)
            raw_path_str = str(saved_file)
            file_type = "image"
            full_text = f"[Yüklü Görsel: {filename} ({len(raw_bytes)} bayt) — Vision motoru ile doğrudan incelenir]"
            chunks = [("Görsel", full_text)]
        else:
            if ext == ".pdf":
                mime_type = "application/pdf"
                saved_file = target_uploads / f"pdf_{uuid.uuid4().hex[:12]}.pdf"
                saved_file.write_bytes(raw_bytes)
                raw_path_str = str(saved_file)
                try:
                    file_type, full_text, chunks = process_uploaded_file(filename, raw_bytes)
                except ValueError:
                    file_type = "pdf"
                    full_text = f"[Taranmış/Görsel PDF: {filename} — Vision 1M motoru ile sayfa görüntüsünden okunur]"
                    chunks = [("PDF", full_text)]
                except RuntimeError as exc:
                    raise HTTPException(status_code=400, detail=str(exc))
            else:
                try:
                    file_type, full_text, chunks = process_uploaded_file(filename, raw_bytes)
                except (ValueError, RuntimeError) as exc:
                    raise HTTPException(status_code=400, detail=str(exc))

        doc_id = database.save_document(
            filename=filename,
            file_type=file_type,
            content=full_text,
            chunks=chunks,
            chat_id=target_chat_id,
            notebook_id=target_notebook_id,
            profile_id=pid,
            mime_type=mime_type,
            raw_path=raw_path_str,
        )
        return {
            "id": doc_id,
            "profile_id": pid,
            "filename": filename,
            "file_type": file_type,
            "mime_type": mime_type,
            "scope": "notebook" if target_chat_id is None and target_notebook_id is not None else "chat",
            "chunk_count": len(chunks),
            "char_count": len(full_text),
        }

    @api.delete("/api/documents/{doc_id}")
    def delete_document(
        doc_id: int,
        profile_id: str = Query(default=DEFAULT_PROFILE_ID),
    ) -> Dict[str, Any]:
        pid = _resolve_profile(profile_id)
        if not database.delete_document(doc_id, profile_id=pid):
            raise HTTPException(status_code=404, detail="Belge bulunamadı.")
        return {"deleted": True, "id": doc_id}

    # -------------------------------------------------------------------------
    # SESLİ SOHBET (WHISPER STT + EDGE-TTS) & 2 KİŞİLİK TÜRKÇE PODCAST
    # -------------------------------------------------------------------------

    @api.get("/api/voice/status")
    def voice_status_endpoint() -> Dict[str, Any]:
        return get_voice_engine_status()

    @api.post("/api/voice/transcribe")
    async def transcribe_voice(
        file: UploadFile = File(...),
        duration_ms: Optional[int] = Form(default=None),
    ) -> Dict[str, str]:
        raw = await file.read()
        try:
            res = transcribe_audio_hybrid(
                audio_bytes=raw,
                filename=file.filename or "voice.webm",
                mime_type=file.content_type or "audio/webm",
                gemini_keys=router.keys.get("GEMINI_API_KEY", ""),
                groq_keys=router.keys.get("GROQ_API_KEY", ""),
                elevenlabs_keys=router.keys.get("ELEVENLABS_API_KEY", ""),
                client_duration_ms=duration_ms,
            )
            return {
                "text": res["text"],
                "engine": res["engine"],
                "repair": res.get("repair", "none"),
                "elapsed_ms": res.get("elapsed_ms", "0"),
            }
        except AudioValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:
            safe_detail = redact_stream_text(str(exc)).strip() or "Ses servisi yanıt vermedi."
            raise HTTPException(status_code=500, detail=f"Ses çözümlenemedi: {safe_detail[:200]}")

    @api.post("/api/voice/speak")
    async def speak_text(body: SpeakRequest) -> Response:
        raw_text = str(body.text or "").strip()
        if not raw_text:
            raise HTTPException(status_code=400, detail="Seslendirilecek metin boş.")
        try:
            mp3_bytes, engine_used = await synthesize_tts_mp3_with_meta(raw_text, voice_key=body.voice)
            media_t = "audio/wav" if mp3_bytes[:4] == b"RIFF" else "audio/mpeg"
            return Response(
                content=mp3_bytes,
                media_type=media_t,
                headers={
                    "X-TTS-Voice": str(body.voice or "almila"),
                    "X-TTS-Engine": engine_used,
                    "Cache-Control": "no-store",
                },
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:
            safe_detail = redact_stream_text(str(exc)).strip() or "Ses motoru yanıt vermedi."
            raise HTTPException(status_code=500, detail=f"Ses üretilemedi: {safe_detail[:200]}")

    # --- GÖKBÖRÜ CANLI SES AKIŞI (POST STREAM — CARTESIA / ELEVENLABS) ---
    @api.post("/api/voice/stream")
    async def stream_voice_post(body: SpeakRequest, request: Request) -> StreamingResponse:
        voice_k = (body.voice or "almila").strip().lower()
        raw_text = str(body.text or "").strip()
        if not raw_text:
            raise HTTPException(status_code=400, detail="Seslendirilecek metin boş.")

        try:
            engine_used, chunk_iter = await stream_tts_mp3_with_meta(raw_text, voice_key=voice_k)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:
            safe_detail = redact_stream_text(str(exc)).strip() or "Ses akışı yanıt vermedi."
            raise HTTPException(status_code=500, detail=f"Ses akışı başlatılamadı: {safe_detail[:200]}")

        async def _audio_gen():
            async for chunk in chunk_iter:
                if await request.is_disconnected():
                    break
                yield chunk

        return StreamingResponse(
            _audio_gen(),
            media_type="audio/mpeg",
            headers={
                "Cache-Control": "no-store",
                "X-Accel-Buffering": "no",
                "X-TTS-Voice": voice_k,
                "X-TTS-Engine": engine_used,
            },
        )

    @api.get("/api/voice/stream")
    async def stream_voice_get(
        request: Request,
        text: str = Query(..., min_length=1, max_length=6000),
        voice: str = Query(default="almila"),
    ) -> StreamingResponse:
        return await stream_voice_post(SpeakRequest(text=text, voice=voice), request)
    # --- GÖKBÖRÜ CANLI SES AKIŞI SONU ---

    @api.post("/api/podcast/generate")
    async def generate_podcast(body: PodcastRequest) -> Response:
        pid = _resolve_profile(body.profile_id)
        source_chunks: List[str] = []

        if body.custom_text and body.custom_text.strip():
            source_chunks.append(body.custom_text.strip())
        if body.notebook_id is not None:
            for p in database.list_notebook_pages(body.notebook_id)[:5]:
                source_chunks.append(f"[{p['title']}]\n{p['content']}")
            for d in database.list_documents(notebook_id=body.notebook_id, profile_id=pid, include_content=True)[:3]:
                source_chunks.append(f"[{d['filename']}]\n{(d.get('content') or '')[:8000]}")
        if body.chat_id is not None:
            for d in database.list_documents(chat_id=body.chat_id, profile_id=pid, include_content=True)[:3]:
                source_chunks.append(f"[{d['filename']}]\n{(d.get('content') or '')[:8000]}")
            msgs = database.get_messages(body.chat_id, limit=8)
            if msgs:
                source_chunks.append("\n".join(f"{m['role']}: {m['content'][:1200]}" for m in msgs))

        combined = "\n\n".join(source_chunks).strip()
        if not combined:
            raise HTTPException(status_code=400, detail="Podcast üretmek için kaynak metin, sohbet veya belge bulunamadı.")

        try:
            profile_name = database.get_profile_meta(pid)["name"]
            turns = generate_podcast_dialogue(
                router=router,
                source_text=combined,
                topic_title=body.topic_title,
                profile_name=profile_name,
            )
            mp3_bytes = await synthesize_podcast_mp3(turns)
            return Response(
                content=mp3_bytes,
                media_type="audio/mpeg",
                headers={"Content-Disposition": 'inline; filename="gokboru_podcast.mp3"'},
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Podcast oluşturulamadı: {exc}")

    # -------------------------------------------------------------------------
    # GPS KONUM ÇÖZÜMLEME, PYTHON MOTORU VE YALNIZCA YÖNETİCİ ÖZ-GELİŞTİRME
    # -------------------------------------------------------------------------

    @api.post("/api/location/reverse")
    def reverse_location(body: LocationReverseRequest) -> Dict[str, str]:
        return reverse_geocode_coords(body.lat, body.lon)

    @api.post("/api/python/run")
    def run_python_direct(body: PythonRunRequest) -> Dict[str, Any]:
        return run_python_sandbox(body.code, timeout=20)

    @api.get("/api/self-code")
    def list_self_code_files(
        request: Request,
        requester_profile_id: str = Query(default="guest"),
    ) -> Dict[str, Any]:
        try:
            req_pid = _resolve_profile(resolve_verified_admin_profile(request, requester_profile_id))
            ensure_admin(database, req_pid)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        return {"files": sorted(ALLOWED_SELF_FILES)}

    @api.get("/api/self-code/{filename}")
    def get_self_code(
        filename: str,
        request: Request,
        requester_profile_id: str = Query(default="guest"),
    ) -> Dict[str, str]:
        try:
            req_pid = _resolve_profile(resolve_verified_admin_profile(request, requester_profile_id))
            ensure_admin(database, req_pid)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        try:
            return {"filename": filename, "content": read_own_code(filename)}
        except (ValueError, FileNotFoundError):
            raise HTTPException(status_code=404, detail="İstenen kaynak dosyası bulunamadı.")

    @api.post("/api/self-code/patch")
    def patch_self_code(body: SelfPatchRequest, request: Request) -> Dict[str, Any]:
        try:
            req_pid = _resolve_profile(resolve_verified_admin_profile(request, body.requester_profile_id))
            ensure_admin(database, req_pid)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        return test_and_apply_code_patch(
            filename=body.filename,
            new_content=body.new_content,
            apply_if_valid=body.apply_if_valid,
        )

    @api.get("/api/quota/status")
    def get_dynamic_quota_status(
        request: Request,
        profile_id: str = Query(default="guest"),
    ) -> Dict[str, Any]:
        sess = get_session_from_request(request)
        eff_pid = str(sess.get("profile_id")) if (sess and sess.get("profile_id")) else "guest"
        email = str(sess.get("email") or "") if sess else ""
        is_adm = bool(sess and sess.get("is_admin") and eff_pid == DEFAULT_PROFILE_ID)
        return GLOBAL_DYNAMIC_QUOTA.user_status_payload(
            profile_id=eff_pid,
            email=email,
            is_admin=is_adm,
            provider_key_counts=router.provider_key_counts(),
        )

    @api.get("/api/admin/quota/overview")
    def get_admin_quota_overview(
        request: Request,
        requester_profile_id: str = Query(default="guest"),
    ) -> Dict[str, Any]:
        try:
            req_pid = _resolve_profile(resolve_verified_admin_profile(request, requester_profile_id))
            ensure_admin(database, req_pid)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        return GLOBAL_DYNAMIC_QUOTA.admin_overview_payload(
            provider_key_counts=router.provider_key_counts(),
        )

    @api.get("/api/admin/code/manifest")
    def admin_code_manifest_endpoint(
        request: Request,
        requester_profile_id: str = Query(default="guest"),
    ) -> Dict[str, Any]:
        try:
            req_pid = _resolve_profile(resolve_verified_admin_profile(request, requester_profile_id))
            ensure_admin(database, req_pid)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        return build_live_code_manifest()

    @api.get("/api/admin/code/search")
    def admin_code_search_endpoint(
        request: Request,
        q: str = Query(..., min_length=2, max_length=120),
        max_hits: int = Query(default=20, ge=1, le=50),
        requester_profile_id: str = Query(default="guest"),
    ) -> Dict[str, Any]:
        try:
            req_pid = _resolve_profile(resolve_verified_admin_profile(request, requester_profile_id))
            ensure_admin(database, req_pid)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        try:
            return search_live_code(q, max_hits=max_hits)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @api.post("/api/admin/code/propose-patch")
    def admin_code_propose_patch_endpoint(body: SelfPatchRequest, request: Request) -> Dict[str, Any]:
        try:
            req_pid = _resolve_profile(resolve_verified_admin_profile(request, body.requester_profile_id))
            ensure_admin(database, req_pid)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        return generate_sandbox_patch_proposal(filename=body.filename, new_content=body.new_content)

    @api.post("/api/admin/code/github-pr")
    def admin_code_github_pr_endpoint(body: Dict[str, Any], request: Request) -> Dict[str, Any]:
        try:
            req_pid = _resolve_profile(
                resolve_verified_admin_profile(request, str(body.get("requester_profile_id") or "guest"))
            )
            ensure_admin(database, req_pid)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        try:
            return create_github_pr_proposal(
                branch_name=str(body.get("branch_name") or ""),
                title=str(body.get("title") or ""),
                body=str(body.get("body") or ""),
                file_changes=body.get("file_changes") or [],
                base_branch=str(body.get("base_branch") or "main"),
                dry_run=bool(body.get("dry_run", True)),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc))

    # -------------------------------------------------------------------------
    # HAFIZA, ÇEKİRDEK PROFİL, HATA/KURAL ANAYASASI
    # -------------------------------------------------------------------------

    @api.get("/api/profile")
    def get_profile(profile_id: str = Query(default=DEFAULT_PROFILE_ID)) -> Dict[str, Any]:
        pid = _resolve_profile(profile_id)
        try:
            meta = database.get_profile_meta(pid)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        return {
            "profile_id": pid,
            "meta": meta,
            "profile": database.get_core_profile(profile_id=pid),
        }

    @api.put("/api/profile")
    def update_profile(body: ProfileUpdate) -> Dict[str, Any]:
        pid = _resolve_profile(body.profile_id)
        saved = 0
        for key, value in body.entries.items():
            clean_key = key.strip()
            if clean_key:
                database.set_core_profile(clean_key, value, profile_id=pid)
                saved += 1
        return {"saved": saved, "profile_id": pid, "profile": database.get_core_profile(profile_id=pid)}

    @api.get("/api/memories")
    def get_memories(
        profile_id: str = Query(default=DEFAULT_PROFILE_ID),
        status: Optional[str] = Query(default="active"),
        category: Optional[str] = Query(default=None),
        q: Optional[str] = Query(default=None),
    ) -> Dict[str, Any]:
        pid = _resolve_profile(profile_id)
        status_filter = None if status == "all" else status
        return {
            "profile_id": pid,
            "memories": database.list_memories(status=status_filter, category=category, query=q, profile_id=pid),
            "categories": sorted(VALID_MEMORY_CATEGORIES),
            "statuses": sorted(VALID_MEMORY_STATUSES),
        }

    @api.post("/api/memories")
    def create_memory(body: MemoryCreate) -> Dict[str, Any]:
        pid = _resolve_profile(body.profile_id)
        try:
            mem_id = database.add_memory(
                topic=body.topic,
                content=body.content,
                category=body.category,
                importance=body.importance,
                profile_id=pid,
            )
            return {"id": mem_id, "profile_id": pid, "topic": body.topic.strip()}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @api.patch("/api/memories/{memory_id}")
    def patch_memory(memory_id: int, body: MemoryUpdate) -> Dict[str, Any]:
        pid = _resolve_profile(body.profile_id)
        try:
            ok = database.update_memory(
                memory_id=memory_id,
                topic=body.topic,
                content=body.content,
                status=body.status,
                importance=body.importance,
                profile_id=pid,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if not ok:
            raise HTTPException(status_code=404, detail="Hafıza kaydı bulunamadı.")
        return {"updated": True, "id": memory_id}

    @api.delete("/api/memories/{memory_id}")
    def remove_memory(
        memory_id: int,
        profile_id: str = Query(default=DEFAULT_PROFILE_ID),
    ) -> Dict[str, Any]:
        pid = _resolve_profile(profile_id)
        if not database.delete_memory(memory_id, profile_id=pid):
            raise HTTPException(status_code=404, detail="Hafıza kaydı bulunamadı.")
        return {"deleted": True, "id": memory_id}

    @api.get("/api/lessons")
    def get_lessons(profile_id: str = Query(default=DEFAULT_PROFILE_ID)) -> Dict[str, Any]:
        pid = _resolve_profile(profile_id)
        return {"lessons": database.list_lessons(profile_id=pid, active_only=True)}

    @api.post("/api/lessons")
    def create_lesson(body: LessonCreate) -> Dict[str, Any]:
        pid = _resolve_profile(body.profile_id)
        try:
            lid, created = database.upsert_lesson(body.rule_text, body.source_note, profile_id=pid)
            return {"id": lid, "rule_text": body.rule_text.strip(), "created": created}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @api.delete("/api/lessons/{lesson_id}")
    def delete_lesson(
        lesson_id: int,
        profile_id: str = Query(default=DEFAULT_PROFILE_ID),
    ) -> Dict[str, Any]:
        pid = _resolve_profile(profile_id)
        if not database.delete_lesson(lesson_id, profile_id=pid):
            raise HTTPException(status_code=404, detail="Kural bulunamadı.")
        return {"deleted": True, "id": lesson_id}

    @api.get("/api/memory/export")
    def export_memory(profile_id: str = Query(default=DEFAULT_PROFILE_ID)) -> Response:
        pid = _resolve_profile(profile_id)
        bundle = database.export_memory_bundle(profile_id=pid)
        return Response(
            content=bundle,
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="gokboru_{pid}_hafiza_v3.json"'},
        )

    @api.post("/api/memory/import")
    def import_memory(body: MemoryImportRequest) -> Dict[str, Any]:
        pid = _resolve_profile(body.profile_id)
        try:
            stats = database.import_memory_bundle(body.bundle_json, profile_id=pid)
            return {"imported": True, "profile_id": pid, **stats}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    # -------------------------------------------------------------------------
    # BİLİŞSEL MODÜLLER: TAHMİN GÜNLÜĞÜ, SINAV KOÇU, KAVRAM AĞI & UYURKEN ARA
    # -------------------------------------------------------------------------

    @api.get("/api/predictions")
    def list_predictions(profile_id: str = Query(default=DEFAULT_PROFILE_ID)) -> Dict[str, Any]:
        pid = _resolve_profile(profile_id)
        return database.list_predictions_with_stats(profile_id=pid)

    @api.post("/api/predictions")
    def add_prediction(body: PredictionCreate) -> Dict[str, Any]:

        pid = _resolve_profile(body.profile_id)
        pred_id = database.add_prediction(
            topic=body.topic,
            prediction_text=body.prediction_text,
            probability=body.probability,
            target_date=body.target_date,
            profile_id=pid,
        )
        return {"id": pred_id}

    @api.patch("/api/predictions/{prediction_id}/resolve")
    def resolve_prediction(prediction_id: int, body: PredictionResolve) -> Dict[str, Any]:
        pid = _resolve_profile(body.profile_id)
        try:
            return database.resolve_prediction(
                prediction_id=prediction_id,
                outcome=body.outcome,
                resolution_note=body.resolution_note,
                profile_id=pid,
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @api.get("/api/study-cards")
    def list_study_cards(
        profile_id: str = Query(default=DEFAULT_PROFILE_ID),
        due_only: bool = Query(default=False),
    ) -> Dict[str, Any]:
        pid = _resolve_profile(profile_id)
        return {"cards": database.list_study_cards(profile_id=pid, due_only=due_only)}

    @api.post("/api/study-cards")
    def create_study_card(body: StudyCardCreate) -> Dict[str, Any]:
        pid = _resolve_profile(body.profile_id)
        cid = database.add_study_card(
            concept=body.concept,
            question=body.question,
            answer=body.answer,
            notebook_id=body.notebook_id,
            profile_id=pid,
        )
        return {"id": cid}

    @api.post("/api/study-cards/{card_id}/review")
    def review_study_card(card_id: int, body: StudyCardReview) -> Dict[str, Any]:
        pid = _resolve_profile(body.profile_id)
        try:
            return database.review_study_card(card_id=card_id, rating=body.rating, profile_id=pid)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @api.get("/api/knowledge-graph")
    def get_knowledge_graph(profile_id: str = Query(default=DEFAULT_PROFILE_ID)) -> Dict[str, Any]:
        pid = _resolve_profile(profile_id)
        return database.get_knowledge_graph(profile_id=pid)

    @api.get("/api/jobs")
    def list_jobs(profile_id: str = Query(default=DEFAULT_PROFILE_ID)) -> Dict[str, Any]:
        pid = _resolve_profile(profile_id)
        return {"jobs": database.list_async_jobs(profile_id=pid)}

    @api.post("/api/jobs")
    def create_job(body: AsyncJobCreate, background_tasks: BackgroundTasks) -> Dict[str, Any]:
        pid = _resolve_profile(body.profile_id)
        job_id = database.create_async_job(
            query=body.query,
            profile_id=pid,
            notebook_id=body.notebook_id,
        )
        background_tasks.add_task(
            run_async_research_job,
            database,
            router,
            job_id,
            body.query,
            pid,
            body.notebook_id,
        )
        return {"id": job_id, "status": "queued"}

    from gokboru.app.v2_wiring_router import router as _v2_wiring_router
    api.include_router(_v2_wiring_router)

    from gokboru.app.design01_routes import design01_router as _design01_router
    api.include_router(_design01_router)

    return api


app = (
    create_app(db=DatabaseManager(":memory:"))
    if (is_test_or_audit_context() and not os.environ.get("GOKBORU_DB_PATH"))
    else create_app()
)


# =============================================================================
# DAHİLİ BİRİM TESTLERİ (FAZ 4 — PART 3 KABUL TESTİ)
# =============================================================================

def _run_self_tests() -> None:
    import asyncio
    import tempfile
    from app.agent_core import _MockModelRouter

    test_db = DatabaseManager(":memory:")
    with tempfile.TemporaryDirectory(prefix="gokboru_up_") as tmp_up:
        try:
            mock_router = _MockModelRouter()
            test_agent = GokboruAgent(db=test_db, router=mock_router)
            test_app = create_app(db=test_db, agent=test_agent, uploads_dir=Path(tmp_up))
            ep = {r.name: r.endpoint for r in test_app.routes if hasattr(r, "endpoint")}

            # 1. Sağlık ve Faz 4 kontrolü
            health = ep["health_check"]()
            assert health["phase"] == "phase4" and health["key_pool_enabled"] is True
            assert len(health["tiers"]) == 3

            # 2. Yeni GET /api/models uç noktası (Yalın/Alaz/Kün + Auto + Manuel modeller)
            m_data = ep["list_models_and_tiers"]()
            tier_ids = {t["id"] for t in m_data["tiers"]}
            model_ids = {m["id"] for m in m_data["models"]}
            assert tier_ids == {"yalin", "alaz", "kun"}
            assert "auto" in model_ids and "gemini/gemini-2.5-pro" in model_ids

            # 3. SSE Akışında tier='kun' + model_override='groq/openai/gpt-oss-120b' doğrulaması
            chat = ep["create_chat"](ChatCreate(title="Faz 4 SSE", profile_id="yunus"))
            stream_resp = ep["stream_chat_reply"](
                chat["id"],
                ChatMessageRequest(
                    message="Taylor kuralı katsayılarını özetle.",
                    profile_id="yunus",
                    mode="deep",
                    tier="kun",
                    model_override="groq/openai/gpt-oss-120b",
                    auto_extract_memory=False,
                ),
            )
            chunks: List[str] = []

            async def _drain() -> None:
                async for part in stream_resp.body_iterator:
                    chunks.append(part.decode("utf-8") if isinstance(part, bytes) else str(part))

            asyncio.run(_drain())
            sse_out = "".join(chunks)
            assert '"tier": "kun"' in sse_out
            assert '"model_override": "groq/openai/gpt-oss-120b"' in sse_out
            assert mock_router.last_call_kwargs["tier"] == "kun"
            assert mock_router.last_call_kwargs["model_override"] == "groq/openai/gpt-oss-120b"

            # 4. Yönetici kod kilidi koruması (Samet -> 403, Yunus -> 200)
            blocked = False
            try:
                ep["list_self_code_files"](requester_profile_id="samet")
            except HTTPException as exc:
                blocked = exc.status_code == 403
            assert blocked is True
            assert "db.py" in ep["list_self_code_files"](requester_profile_id="yunus")["files"]

            # 5. PIN + Çoklu kullanıcı + Telemetri raporu kontrolü
            u = ep["create_user_endpoint"](UserCreate(name="Zeynep Arslan", pin="5678"))["user"]
            assert u["has_pin"] is True
            assert ep["verify_user_pin_endpoint"](u["id"], PinVerifyRequest(pin="5678"))["verified"] is True
            rep = ep["get_admin_telemetry_report"](requester_profile_id="yunus")
            assert rep["overview"]["registered_users"] == 3

            print("FAZ 4 — PART 3 (main.py — /api/models + YALIN/ALAZ/KÜN + AUTO/MANUEL SSE) TÜM TESTLER GEÇTİ (5/5)!")
        finally:
            test_db.close()


if __name__ == "__main__":
    _run_self_tests()

from .v4_part3_router import router as v4_part3_router
app.include_router(v4_part3_router)
