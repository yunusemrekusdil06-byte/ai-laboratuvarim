"""Private, synthetic preview of the existing Gökbörü UI and SSE transport."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import re
import sys
from threading import Lock
import time

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "gokboru"))
from app.main import ChatMessageRequest, _chat_stream_events, _sse_response

STATIC = ROOT / "gokboru" / "static"
PROFILE = {"id": "demo", "name": "Demo", "display_name": "Demo", "has_pin": False,
           "is_admin": False, "avatar": "D"}
ASSETS = frozenset({
    "theme_v8.css", "vendor_tailwind.css", "gb_utils.js", "pdf_studio.js",
    "live_charts.js", "workspace_reports.js", "voice_wave.js", "voice_tts_ui.js",
})
VENDOR_ASSETS = frozenset({
    "vendor/fonts.css", "vendor/marked.min.js", "vendor/purify.min.js",
    "vendor/katex/katex.min.css", "vendor/katex/katex.min.js",
})
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; "
       "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "font-src 'self' data:; connect-src 'self'; media-src 'self' blob:; "
       "worker-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'")
BANNER = ('<div id="demo-notice" role="status" style="position:fixed;top:0;left:50%;'
          'transform:translateX(-50%);z-index:99999;background:#78350f;color:white;'
          'font:12px sans-serif;padding:3px 8px;border-radius:0 0 6px 6px;'
          'pointer-events:none;white-space:nowrap">DEMO · Sentetik yanıt · Gerçek API yok</div>')


class DemoChat(BaseModel):
    title: str = Field(default="Yeni Sohbet", max_length=120)


class DemoStore:
    def __init__(self):
        self.lock = Lock()
        self.chats = {}
        self.messages = {}
        self.counter = 0

    def create(self, title):
        with self.lock:
            if len(self.chats) >= 50:
                raise HTTPException(409, "Demo sohbet sınırı")
            chat_id = len(self.chats) + 1
            self.chats[chat_id] = {"id": chat_id, "title": title, "is_pinned": False}
            self.messages[chat_id] = []
            return chat_id

    def get_messages(self, chat_id, limit=None):
        with self.lock:
            if chat_id not in self.messages:
                raise HTTPException(404, "Demo sohbeti bulunamadı")
            rows = self.messages[chat_id]
            return list(rows if limit is None else rows[-limit:])

    def append(self, chat_id, role, content, meta=None):
        with self.lock:
            rows = self.messages[chat_id]
            self.counter += 1
            row = {"id": self.counter, "role": role, "content": content, "meta": meta or {}}
            rows.append(row)
            return row["id"]

    def log_telemetry_event(self, **_event):
        # Never persist or export telemetry from preview.
        return 0


class DemoAgent:
    def __init__(self, store, delay):
        self.store = store
        self.delay = delay

    def stream_reply(self, *, chat_id, user_message, tier, **_kwargs):
        user_id = self.store.append(chat_id, "user", user_message)
        yield "user_saved", {"user_message_id": user_id}
        tier = tier if tier in {"yalin", "alaz", "kun"} else "yalin"
        label = {"yalin": "Yalın", "alaz": "Alaz", "kun": "Kün"}[tier]
        primary, backup = f"demo/{tier}-primary", f"demo/{tier}-backup"
        scenario = user_message.strip().casefold()
        events = []
        model = primary
        yield "status", {"label": "Demo yanıtı hazırlanıyor…"}
        if scenario == "demo yedek":
            model = backup
            notice = {"tool": "fallback", "tier": tier, "stage": "reply",
                      "status_code": 429, "category": "rate_limit",
                      "from_model": primary, "to_model": backup,
                      "label": "Demo: yedek model deneniyor"}
            events.append(notice)
            yield "status", notice
            time.sleep(self.delay)
        yield "model", f"{label} • {model}"
        if scenario == "demo kesinti":
            yield "token", "DEMO: Bu yanıt kasıtlı olarak yarıda kesilecek."
            time.sleep(self.delay)
            return
        chunks = ["**DEMO — Sentetik yanıt.**\n\n",
                  f"Seçilen katman: **{label}**. ",
                  "Yedek model senaryosu tamamlandı." if events else "Normal akış tamamlandı.",
                  "\n\nGerçek yapay zekâ, veri tabanı, grafik veya ses motoru çağrılmadı."]
        for chunk in chunks:
            yield "token", chunk
            time.sleep(self.delay)
        content = "".join(chunks)
        meta = {"tier": tier, "model": f"{label} • {model}", "raw_model": model,
                "fallback_events": events}
        message_id = self.store.append(chat_id, "assistant", content, meta)
        yield "done", {**meta, "message_id": message_id, "user_message_id": user_id,
                       "final_content": content}


def create_demo_app(static_dir=STATIC, delay=0.3):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    store = DemoStore()
    agent = DemoAgent(store, delay)
    static_dir = Path(static_dir).resolve()

    @app.middleware("http")
    async def preview_headers(request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cache-Control"] = ("no-cache, no-transform" if
            response.headers.get("content-type", "").startswith("text/event-stream") else "no-store")
        return response

    @app.get("/")
    def index():
        page = (static_dir / "index.html").read_text(encoding="utf-8")
        page, count = re.subn(r"<body\b[^>]*>", lambda m: m.group() + BANNER, page, count=1)
        if count != 1:
            raise HTTPException(500, "Demo arayüzü geçersiz")
        return HTMLResponse(page)

    @app.get("/static/{path:path}")
    def assets(path: str):
        # Only known code/styles and font files under the two vendor font trees.
        font = (path.startswith(("vendor/fonts/", "vendor/katex/fonts/")) and
                re.fullmatch(r"[A-Za-z0-9_./-]+\.(woff2?|ttf)", path) and
                ".." not in Path(path).parts)
        if path not in ASSETS and path not in VENDOR_ASSETS and not font:
            raise HTTPException(404)
        candidate = static_dir / path
        if candidate.resolve() != candidate or not candidate.is_file():
            raise HTTPException(404)
        return FileResponse(candidate)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "demo": True, "profiles": [PROFILE],
                "server_time": datetime.now(timezone.utc).isoformat()}

    @app.get("/api/profile")
    def profile():
        return {"profile": {}}

    @app.get("/api/chats")
    def chats():
        with store.lock:
            return {"chats": list(store.chats.values())}

    @app.post("/api/chats")
    def create_chat(body: DemoChat):
        return {"id": store.create(body.title)}

    @app.get("/api/chats/{chat_id}/messages")
    def messages(chat_id: int):
        return {"messages": store.get_messages(chat_id), "documents": []}

    @app.post("/api/chats/{chat_id}/stream")
    def stream(chat_id: int, body: ChatMessageRequest):
        previous = store.get_messages(chat_id)
        message = body.message.strip()
        if not message or len(message) > 2000:
            raise HTTPException(422, "Demo mesajı 1–2000 karakter olmalı")
        if len(previous) >= 100:
            raise HTTPException(409, "Demo mesaj sınırı")
        return _sse_response(_chat_stream_events(
            gokboru=agent, database=store, body=body, chat_id=chat_id,
            pid="demo", clean_msg=message, mode="fast", tier=body.tier,
            model_override=None,
        ))

    def empty_endpoint(key):
        def endpoint():
            return {key: []}
        return endpoint

    for key in ("notebooks", "memories", "lessons", "documents"):
        app.add_api_route(f"/api/{key}", empty_endpoint(key), methods=["GET"])
    return app


if __name__ == "__main__":
    import uvicorn
    parser = argparse.ArgumentParser(description="Synthetic preview; keep port private.")
    parser.add_argument("--host", choices=["127.0.0.1", "0.0.0.0"], default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    uvicorn.run(create_demo_app(), host=args.host, port=args.port, access_log=False)
