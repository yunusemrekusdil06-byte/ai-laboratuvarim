"""Part 3 (Faz 13–17) FastAPI Router — Internal Code Reader, Modern PDF Canvas, Persistent Charts & CLōD Media."""
from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .chart_persistence import chart_store
from .code_introspect import fetch_github_commits, list_local_tree, read_local_file
from .google_auth import resolve_verified_admin_profile
from .media_router_v4 import get_media_fleet_status
from .pdf_engine_v4 import create_canvas_pdf_artifact, resolve_canvas_pdf_path

router = APIRouter()


def _require_verified_admin(request: Request) -> str:
    try:
        admin = resolve_verified_admin_profile(request)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if not admin:
        raise HTTPException(status_code=403, detail="Bu dahili uç yalnızca doğrulanmış yönetici oturumuna açıktır.")
    return admin


@router.get("/api/internal/code/tree")
def api_internal_code_tree(request: Request, prefix: str = "", limit: int = 200) -> Dict[str, Any]:
    _require_verified_admin(request)
    try:
        return list_local_tree(prefix=prefix, limit=limit)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/api/internal/code/read")
def api_internal_code_read(
    request: Request,
    path: str = Query(..., min_length=1),
    start_line: int = 1,
    end_line: int = 250,
) -> Dict[str, Any]:
    _require_verified_admin(request)
    try:
        return read_local_file(path, start_line=start_line, end_line=end_line)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/api/internal/code/github/commits")
def api_internal_github_commits(
    request: Request,
    branch: str = "deploy/render-live",
    limit: int = 10,
) -> Dict[str, Any]:
    _require_verified_admin(request)
    return fetch_github_commits(branch=branch, limit=limit)


class CanvasPdfRequest(BaseModel):
    title: str = Field(default="GÖKBÖRÜ AI Belgesi", max_length=180)
    content_md: str = Field(..., min_length=1, max_length=250_000)
    subtitle: str = Field(default="", max_length=180)


@router.post("/api/canvas/pdf")
def api_canvas_pdf_create(payload: CanvasPdfRequest) -> Dict[str, Any]:
    return create_canvas_pdf_artifact(
        title=payload.title,
        content_md=payload.content_md,
        subtitle=payload.subtitle,
    )


@router.get("/api/canvas/pdf/{doc_id}")
def api_canvas_pdf_get(doc_id: str, download: int = 0) -> FileResponse:
    pdf_path = resolve_canvas_pdf_path(doc_id)
    if not pdf_path:
        raise HTTPException(status_code=404, detail="PDF belgesi bulunamadı.")
    headers = {}
    if download:
        headers["Content-Disposition"] = f'attachment; filename="{doc_id}.pdf"'
    else:
        headers["Content-Disposition"] = f'inline; filename="{doc_id}.pdf"'
    return FileResponse(str(pdf_path), media_type="application/pdf", headers=headers)


class ChartSaveRequest(BaseModel):
    message_id: str = Field(default="msg_0", max_length=120)
    title: str = Field(default="", max_length=200)
    chart_type: str = Field(default="svg", max_length=32)
    spec: Dict[str, Any] = Field(default_factory=dict)
    svg_markup: str = Field(default="", max_length=500_000)
    png_data_uri: str = Field(default="", max_length=1_500_000)


@router.post("/api/chats/{chat_id}/charts")
def api_chat_chart_save(chat_id: str, payload: ChartSaveRequest) -> Dict[str, Any]:
    return chart_store.save_chart(
        chat_id=chat_id,
        message_id=payload.message_id,
        title=payload.title,
        chart_type=payload.chart_type,
        spec=payload.spec,
        svg_markup=payload.svg_markup,
        png_data_uri=payload.png_data_uri,
    )


@router.get("/api/chats/{chat_id}/charts")
def api_chat_chart_list(chat_id: str) -> Dict[str, Any]:
    return {"chat_id": chat_id, "charts": chart_store.list_charts_for_chat(chat_id)}


@router.get("/api/media/fleet/status")
def api_media_fleet_status() -> Dict[str, Any]:
    return get_media_fleet_status()
