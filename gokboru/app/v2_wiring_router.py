"""Canlı V2 Kablolama Yönlendiricisi (gokboru/app/v2_wiring_router.py).

Blok II–VI'daki tüm yeni güvenlik, grafik, yönlendirme ve kanarya modüllerini
mevcut uç noktalara dokunmadan `/api/v2/*` altında canlıya bağlar.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Dict

from fastapi import APIRouter
from pydantic import BaseModel

from gokboru.app.canary_probe import get_current_process_rss_mb
from gokboru.app.canvas_sandbox_guard import audit_canvas_html, wrap_safe_canvas_document
from gokboru.app.chart_spec_v2 import validate_or_repair_chart_spec_v2
from gokboru.app.fast_router_v2 import deterministic_chat_title, route_query_zero_llm
from gokboru.app.master_certification_v100 import certify_faz100_master_plan
from gokboru.app.mode_pipelines import get_physical_mode_spec
from gokboru.app.pdf_chart_bridge import sanitize_client_svg

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

router = APIRouter(prefix="/api/v2", tags=["v2-core"])


class ChartSpecRequest(BaseModel):
    raw_spec: str


class CanvasSanitizeRequest(BaseModel):
    html: str
    title: str = "Gökbörü Canvas"


class PdfSvgRequest(BaseModel):
    svg: str


class RoutePreviewRequest(BaseModel):
    message: str
    tier: str = "alaz"
    has_documents: bool = False


@router.get("/status")
def v2_status() -> Dict[str, Any]:
    cert = certify_faz100_master_plan(REPO_ROOT, today=date(2026, 12, 25))
    return {
        "status": "ok",
        "v2_wired": True,
        "rss_mb": get_current_process_rss_mb(),
        "certified": cert.certified,
        "phases_certified": cert.total_phases_certified,
        "blue_team_passed": cert.blue_team_passed,
    }


@router.post("/chart-spec/validate")
def v2_validate_chart_spec(req: ChartSpecRequest) -> Dict[str, Any]:
    spec, err, repaired = validate_or_repair_chart_spec_v2(req.raw_spec)
    return {
        "valid": spec is not None,
        "repaired": repaired,
        "error": err or "",
        "spec": spec.model_dump() if spec is not None else None,
    }


@router.post("/canvas/sanitize")
def v2_sanitize_canvas(req: CanvasSanitizeRequest) -> Dict[str, Any]:
    audit = audit_canvas_html(req.html)
    wrapped = wrap_safe_canvas_document(req.html, title=req.title)
    return {
        "safe": audit.safe,
        "violations": list(audit.violations),
        "sandbox_attr": audit.sandbox_attr,
        "csp": audit.csp,
        "document_html": wrapped,
    }


@router.post("/pdf/sanitize-svg")
def v2_sanitize_pdf_svg(req: PdfSvgRequest) -> Dict[str, Any]:
    clean_svg = sanitize_client_svg(req.svg)
    return {"ok": bool(clean_svg), "svg": clean_svg}


@router.post("/route/preview")
def v2_route_preview(req: RoutePreviewRequest) -> Dict[str, Any]:
    decision = route_query_zero_llm(req.message, has_documents=req.has_documents)
    mode = get_physical_mode_spec(req.tier)
    return {
        "task_type": decision.task_type,
        "needs_chart": decision.needs_chart,
        "chart_engine": decision.chart_engine,
        "llm_calls_used": decision.llm_calls_used,
        "title": deterministic_chat_title(req.message),
        "mode_stages": list(mode.stages),
        "target_ttft_sec": mode.target_ttft_sec,
    }
