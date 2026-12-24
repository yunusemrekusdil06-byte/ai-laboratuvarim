import asyncio
import hashlib
import io
import json
import re
import struct
import tempfile
import uuid
import zlib
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Union

from fastapi import APIRouter, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

try:
    import pymupdf as fitz
except ImportError:
    try:
        import fitz
    except ImportError:
        fitz = None

try:
    from app.pdf_engine import MultiModalRouter, PdfBuildResult, export_chat_report
except ImportError:
    from pdf_engine import MultiModalRouter, PdfBuildResult, export_chat_report  # type: ignore

try:
    from app.pdf_visuals import ChartEngine
except ImportError:
    from pdf_visuals import ChartEngine  # type: ignore

try:
    from app.media_pipeline import MediaAnalysisPipeline
except ImportError:
    try:
        from media_pipeline import MediaAnalysisPipeline  # type: ignore
    except ImportError:
        MediaAnalysisPipeline = None  # type: ignore


BASE_DIR = Path(__file__).resolve().parent.parent
UPLOADS_DIR = BASE_DIR / "uploads"
REPORTS_DIR = UPLOADS_DIR / "reports"
MEDIA_DIR = UPLOADS_DIR / "media"

MAX_UPLOAD_BYTES = 100 * 1024 * 1024
MAX_ATTACH_PDF_BYTES = 40 * 1024 * 1024
UPLOAD_CHUNK_BYTES = 1024 * 1024

SAFE_FILENAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")
PDF_CMD_RE = re.compile(r"^\s*/pdf(?:\s+(.*))?$", re.IGNORECASE | re.DOTALL)


def _get_allowed_roots(extra_roots: Optional[Sequence[Union[str, Path]]] = None) -> List[Path]:
    roots: List[Path] = [
        BASE_DIR.resolve(),
        UPLOADS_DIR.resolve(),
        Path.cwd().resolve(),
        Path(tempfile.gettempdir()).resolve(),
    ]
    for item in extra_roots or []:
        p = Path(item).resolve()
        if p not in roots:
            roots.append(p)
    return roots


def _sanitize_upload_filename(raw_name: Optional[str]) -> str:
    base = Path(raw_name or "dosya.bin").name
    cleaned = SAFE_FILENAME_RE.sub("_", base).strip("._") or "dosya.bin"
    if len(cleaned) > 96:
        cleaned = f"{Path(cleaned).stem[:72]}{Path(cleaned).suffix[:16]}"
    return cleaned


def _parse_json_list(raw_str: str) -> List[Any]:
    if not raw_str or not raw_str.strip():
        return []
    try:
        val = json.loads(raw_str)
        return val if isinstance(val, list) else []
    except json.JSONDecodeError:
        return []


def _build_media_prompt_hint(route_dict: Dict[str, Any]) -> str:
    meta = route_dict.get("metadata") or {}
    parts = [
        f"[MEDYA YÖNLENDİRME] Dosya: {route_dict.get('filename', 'dosya')} | Tür: {route_dict.get('modality', 'unknown')} | Strateji: {route_dict.get('route_strategy', '')}",
        f"Önerilen Katman: {route_dict.get('recommended_tier', 'alaz')} | Sağlayıcı: {route_dict.get('recommended_provider', 'auto')}",
    ]
    if meta.get("duration_sec") is not None:
        parts.append(f"Süre: {meta['duration_sec']} sn")
    if meta.get("width") and meta.get("height"):
        parts.append(f"Çözünürlük: {meta['width']}x{meta['height']}")
    if meta.get("page_count") is not None:
        parts.append(f"Sayfa: {meta['page_count']}")
    if route_dict.get("extracted_frames"):
        parts.append(f"Çıkarılan Kare: {len(route_dict['extracted_frames'])}")
    if route_dict.get("extracted_audio_path"):
        parts.append("Ses Kanalı: Whisper için hazırlandı")
    if route_dict.get("warnings"):
        parts.append("Uyarılar: " + " ; ".join(route_dict["warnings"]))
    return " | ".join(parts)


class ChartRenderRequest(BaseModel):
    spec: Dict[str, Any]


class PdfExportRequest(BaseModel):
    markdown_text: str = Field(..., min_length=1)
    title: str = Field(default="GÖKBÖRÜ AI Analiz Raporu", max_length=180)
    subtitle: str = Field(default="", max_length=240)
    author: str = Field(default="GÖKBÖRÜ AI", max_length=120)
    charts: List[Union[str, Dict[str, str]]] = Field(default_factory=list)
    chart_specs: List[Dict[str, Any]] = Field(default_factory=list)
    append_pdfs: List[Union[str, Dict[str, str]]] = Field(default_factory=list)
    insert_appendix_dividers: bool = True


def parse_pdf_slash_command(user_message: str) -> Optional[str]:
    if not user_message:
        return None
    m = PDF_CMD_RE.match(user_message.strip())
    if not m:
        return None
    return (m.group(1) or "").strip().strip('"').strip("'")


def process_pdf_slash_command(
    user_message: str,
    last_assistant_text: str,
    *,
    charts: Optional[Sequence[Union[str, Path, Dict[str, str]]]] = None,
    chart_specs: Optional[Sequence[Dict[str, Any]]] = None,
    append_pdfs: Optional[Sequence[Union[str, Path, Dict[str, str]]]] = None,
    author: str = "GÖKBÖRÜ AI",
    export_dir: Optional[Union[str, Path]] = None,
    allowed_image_roots: Optional[Sequence[Union[str, Path]]] = None,
) -> Dict[str, Any]:
    parsed_title = parse_pdf_slash_command(user_message)
    if parsed_title is None:
        return {"handled": False}

    source_md = (last_assistant_text or "").strip()
    if not source_md:
        return {
            "handled": True,
            "ok": False,
            "markdown_reply": "PDF'e dönüştürülecek önceki bir asistan yanıtı bulunamadı. Önce analiz üretip ardından `/pdf Başlık` komutunu kullanabilirsin.",
        }

    target_dir = Path(export_dir).resolve() if export_dir else REPORTS_DIR.resolve()
    result: PdfBuildResult = export_chat_report(
        markdown_text=source_md,
        export_dir=target_dir,
        title=parsed_title or "GÖKBÖRÜ AI Analiz Raporu",
        subtitle="GÖKBÖRÜ AI Akademik Raporu",
        author=author,
        charts=charts,
        chart_specs=chart_specs,
        append_pdfs=append_pdfs,
        allowed_image_roots=_get_allowed_roots(allowed_image_roots),
    )
    download_url = f"/api/reports/download/{result.filename}"
    kb = max(1, round(result.size_bytes / 1024))
    reply = (
        f"PDF raporu hazırlandı: **[{result.filename}]({download_url})**\n\n"
        f"- **Sayfa Sayısı:** {result.page_count} (Ek PDF: {result.appended_pdfs})\n"
        f"- **İşlenen LaTeX Formül:** {result.rendered_formulas}\n"
        f"- **Gömülü Grafik:** {result.embedded_charts} (Otomatik Çizilen: {result.generated_charts})\n"
        f"- **Boyut:** {kb} KB\n"
        f"- **İndirme Bağlantısı:** `{download_url}`"
    )
    return {
        "handled": True,
        "ok": True,
        "pdf_url": download_url,
        "markdown_reply": reply,
        "result": result.to_dict(),
    }




def _validate_pdf_attachment(dest: Path, orig_name: str) -> None:
    """Yüklenen ek PDF dosyasının gerçekten açılabilir, şifresiz ve en az 1 sayfalı olduğunu doğrular."""
    try:
        import fitz as _fitz  # type: ignore

        try:
            with _fitz.open(str(dest)) as _chk_doc:
                if getattr(_chk_doc, "needs_pass", False):
                    raise HTTPException(status_code=400, detail=f"Parola korumalı PDF eki birleştirilemez: {orig_name}")
                if len(_chk_doc) == 0:
                    raise HTTPException(status_code=400, detail=f"Boş PDF eki (0 sayfa): {orig_name}")
            return
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Bozuk veya okunamayan PDF eki ({orig_name}): {exc}") from exc
    except ImportError:
        pass

    try:
        from pypdf import PdfReader as _PdfReader  # type: ignore

        try:
            reader = _PdfReader(str(dest))
            if getattr(reader, "is_encrypted", False):
                raise HTTPException(status_code=400, detail=f"Parola korumalı PDF eki birleştirilemez: {orig_name}")
            if len(reader.pages) == 0:
                raise HTTPException(status_code=400, detail=f"Boş PDF eki (0 sayfa): {orig_name}")
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Bozuk veya okunamayan PDF eki ({orig_name}): {exc}") from exc
    except ImportError:
        pass


def build_faz5_router(
    reports_dir: Optional[Union[str, Path]] = None,
    media_dir: Optional[Union[str, Path]] = None,
    allowed_image_roots: Optional[Sequence[Union[str, Path]]] = None,
    media_pipeline: Optional[Any] = None,
) -> APIRouter:
    r_dir = Path(reports_dir).resolve() if reports_dir else REPORTS_DIR.resolve()
    m_dir = Path(media_dir).resolve() if media_dir else MEDIA_DIR.resolve()
    c_dir = (r_dir.parent / "charts").resolve()
    chart_engine = ChartEngine(dpi=200)
    v_ctx_dir = m_dir / "video_ctx"
    base_roots = _get_allowed_roots(allowed_image_roots)
    media_router = MultiModalRouter()
    pipeline = media_pipeline or (MediaAnalysisPipeline(router=media_router) if MediaAnalysisPipeline else None)

    api = APIRouter(prefix="/api", tags=["faz5-pdf-multimodal"])

    @api.post("/reports/pdf")
    def create_pdf_report_endpoint(payload: PdfExportRequest) -> Dict[str, Any]:
        r_dir.mkdir(parents=True, exist_ok=True)
        try:
            result = export_chat_report(
                markdown_text=payload.markdown_text,
                export_dir=r_dir,
                title=payload.title,
                subtitle=payload.subtitle,
                author=payload.author,
                charts=payload.charts,
                chart_specs=payload.chart_specs,
                append_pdfs=payload.append_pdfs,
                insert_appendix_dividers=payload.insert_appendix_dividers,
                allowed_image_roots=base_roots,
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"PDF üretilemedi: {exc}") from exc

        return {
            "ok": True,
            "download_url": f"/api/reports/download/{result.filename}",
            "report": result.to_dict(),
        }

    @api.post("/reports/pdf-with-attachments")
    async def create_pdf_with_attachments_endpoint(
        markdown_text: str = Form(...),
        title: str = Form(default="GÖKBÖRÜ AI Analiz Raporu"),
        subtitle: str = Form(default=""),
        author: str = Form(default="GÖKBÖRÜ AI"),
        charts_json: str = Form(default="[]"),
        chart_specs_json: str = Form(default="[]"),
        insert_appendix_dividers: bool = Form(default=True),
        attachments: List[UploadFile] = File(default=[]),
    ) -> Dict[str, Any]:
        if not markdown_text.strip():
            raise HTTPException(status_code=400, detail="PDF için metin boş olamaz.")

        r_dir.mkdir(parents=True, exist_ok=True)
        charts = _parse_json_list(charts_json)
        chart_specs = [x for x in _parse_json_list(chart_specs_json) if isinstance(x, dict)]

        with tempfile.TemporaryDirectory(prefix="gokboru_pdf_att_") as tmp_att:
            tmp_dir = Path(tmp_att).resolve()
            append_specs: List[Dict[str, str]] = []

            for idx, up in enumerate(attachments or [], start=1):
                orig_name = Path(up.filename or f"ek_{idx}.pdf").name
                safe_name = _sanitize_upload_filename(orig_name)
                if not safe_name.lower().endswith(".pdf"):
                    await up.close()
                    raise HTTPException(status_code=400, detail=f"Yalnızca PDF dosyaları eklenebilir: {orig_name}")

                dest = tmp_dir / f"{idx:02d}_{safe_name}"
                written = 0
                first_chunk = b""
                try:
                    with dest.open("wb") as fh:
                        while True:
                            chunk = await up.read(UPLOAD_CHUNK_BYTES)
                            if not chunk:
                                break
                            if not first_chunk:
                                first_chunk = chunk[:8]
                            written += len(chunk)
                            if written > MAX_ATTACH_PDF_BYTES:
                                raise HTTPException(status_code=413, detail=f"Ek PDF 40 MB sınırını aşıyor: {orig_name}")
                            fh.write(chunk)
                finally:
                    await up.close()

                if written < 8 or not first_chunk.startswith(b"%PDF"):
                    raise HTTPException(status_code=400, detail=f"Geçerli bir PDF dosyası değil: {orig_name}")

                _validate_pdf_attachment(dest, orig_name)

                append_specs.append({"path": str(dest), "label": Path(orig_name).stem})

            try:
                result = await asyncio.to_thread(
                    export_chat_report,
                    markdown_text,
                    r_dir,
                    title=title,
                    subtitle=subtitle,
                    author=author,
                    charts=charts,
                    chart_specs=chart_specs,
                    append_pdfs=append_specs,
                    insert_appendix_dividers=insert_appendix_dividers,
                    allowed_image_roots=[*base_roots, tmp_dir],
                )
            except Exception as exc:
                raise HTTPException(status_code=500, detail=f"Birleşik PDF üretilemedi: {exc}") from exc

        return {
            "ok": True,
            "download_url": f"/api/reports/download/{result.filename}",
            "report": result.to_dict(),
        }

    @api.get("/reports/list")
    def list_pdf_reports_endpoint(limit: int = 30) -> Dict[str, Any]:
        r_dir.mkdir(parents=True, exist_ok=True)
        pdfs = sorted(r_dir.glob("*.pdf"), key=lambda p: p.stat().st_mtime, reverse=True)[: max(1, min(100, int(limit)))]
        items = [
            {
                "filename": p.name,
                "size_bytes": p.stat().st_size,
                "updated_at": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds"),
                "download_url": f"/api/reports/download/{p.name}",
            }
            for p in pdfs
        ]
        return {"ok": True, "count": len(items), "reports": items}

    @api.get("/reports/download/{filename}")
    def download_pdf_report_endpoint(filename: str) -> FileResponse:
        if not filename or "/" in filename or "\\" in filename or ".." in filename or not filename.lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail="Geçersiz PDF dosya adı.")
        target = (r_dir / filename).resolve()
        if target.parent != r_dir.resolve() or not target.exists() or not target.is_file():
            raise HTTPException(status_code=404, detail="PDF raporu bulunamadı.")
        return FileResponse(path=str(target), media_type="application/pdf", filename=target.name)

    @api.post("/media/route")
    async def route_uploaded_media_endpoint(
        file: UploadFile = File(...),
        extract_video_context: bool = Form(default=True),
        max_video_frames: int = Form(default=6),
        analyze_media: bool = Form(default=False),
        user_focus: str = Form(default=""),
        language: str = Form(default="tr"),
    ) -> Dict[str, Any]:
        m_dir.mkdir(parents=True, exist_ok=True)
        clean_name = _sanitize_upload_filename(file.filename)
        saved_name = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}_{clean_name}"
        saved_path = (m_dir / saved_name).resolve()

        total_written = 0
        try:
            with saved_path.open("wb") as out_fh:
                while True:
                    chunk = await file.read(UPLOAD_CHUNK_BYTES)
                    if not chunk:
                        break
                    total_written += len(chunk)
                    if total_written > MAX_UPLOAD_BYTES:
                        out_fh.close()
                        saved_path.unlink(missing_ok=True)
                        raise HTTPException(status_code=413, detail="Dosya 100 MB sınırını aşıyor.")
                    out_fh.write(chunk)
        finally:
            await file.close()

        if total_written == 0:
            saved_path.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail="Boş dosya yüklenemez.")

        decision = media_router.route_file(saved_path)
        if decision.modality == "video" and extract_video_context:
            decision = media_router.prepare_video_context(
                saved_path, work_dir=v_ctx_dir, max_frames=max(1, min(12, int(max_video_frames))), extract_audio=True
            )

        route_dict = decision.to_dict()
        prompt_hint = _build_media_prompt_hint(route_dict)
        analysis_dict: Optional[Dict[str, Any]] = None
        if analyze_media is True and pipeline is not None:
            analysis_res = await asyncio.to_thread(
                pipeline.analyze_media,
                saved_path,
                work_dir=v_ctx_dir,
                user_focus=(user_focus if isinstance(user_focus, str) else ""),
                language=(language.strip() if isinstance(language, str) and language.strip() else "tr"),
                max_frames=max(1, min(12, int(max_video_frames))),
                decision=decision,
            )
            analysis_dict = analysis_res.to_dict()
            if analysis_res.prompt_context:
                prompt_hint = analysis_res.prompt_context

        return {
            "ok": True,
            "saved_filename": saved_name,
            "saved_path": str(saved_path),
            "saved_url": f"/api/uploads/media/{saved_name}",
            "route": route_dict,
            "analysis": analysis_dict,
            "prompt_hint": prompt_hint,
        }

    @api.post("/charts/render")
    async def render_chart_endpoint(payload: ChartRenderRequest) -> Dict[str, Any]:
        if not isinstance(payload.spec, dict) or not payload.spec:
            raise HTTPException(status_code=400, detail="Geçersiz grafik şeması.")
        c_dir.mkdir(parents=True, exist_ok=True)
        raw_key = json.dumps(payload.spec, sort_keys=True, ensure_ascii=False).encode("utf-8")
        digest = hashlib.sha256(raw_key).hexdigest()[:16]
        fname = f"chart_{digest}.png"
        target = (c_dir / fname).resolve()
        caption = str(payload.spec.get("caption") or payload.spec.get("title") or "Analitik Grafik").strip()
        if target.exists() and target.stat().st_size > 200:
            from_cache = True
        else:
            try:
                _, caption = await asyncio.to_thread(chart_engine.render_from_spec, payload.spec, target)
                from_cache = False
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"Grafik çizilemedi: {exc}") from exc
        return {"ok": True, "filename": fname, "image_url": f"/api/charts/image/{fname}", "caption": caption, "from_cache": from_cache}

    @api.get("/charts/image/{filename}")
    def get_chart_image_endpoint(filename: str) -> FileResponse:
        if not re.fullmatch(r"chart_[0-9a-f]{16}\.png", filename or ""):
            raise HTTPException(status_code=400, detail="Geçersiz grafik dosya adı.")
        target = (c_dir / filename).resolve()
        if target.parent != c_dir or not target.exists() or not target.is_file():
            raise HTTPException(status_code=404, detail="Grafik bulunamadı.")
        return FileResponse(path=str(target), media_type="image/png", filename=target.name)

    return api


faz5_router = build_faz5_router()


def register_faz5_routes(app: FastAPI) -> None:
    app.include_router(faz5_router)


def _find_route_endpoint(router: APIRouter, path: str, method: str) -> Any:
    for r in router.routes:
        if getattr(r, "path", None) == path and method.upper() in getattr(r, "methods", set()):
            return r.endpoint
    raise AssertionError(f"Route bulunamadı: {method} {path}")


def _make_sample_pdf_bytes(label: str) -> bytes:
    assert fitz is not None
    d = fitz.open()
    d.new_page().insert_text(fitz.Point(60, 80), label)
    data = d.tobytes()
    d.close()
    return data


def _make_test_mp4_bytes(duration_sec: int = 150) -> bytes:
    ftyp = struct.pack(">I4s4sI", 16, b"ftyp", b"isom", 512)
    mvhd_p = struct.pack(">BBHIIII", 0, 0, 0, 0, 0, 1000, duration_sec * 1000)
    return ftyp + struct.pack(">I4s", 8 + len(mvhd_p), b"mvhd") + mvhd_p


def _run_self_tests() -> None:
    BS = chr(92)
    with tempfile.TemporaryDirectory(prefix="gokboru_faz5_v6_") as tmp:
        td = Path(tmp)
        r_dir, m_dir = td / "reports", td / "media"
        router = build_faz5_router(reports_dir=r_dir, media_dir=m_dir, allowed_image_roots=[td])

        ep_pdf = _find_route_endpoint(router, "/api/reports/pdf", "POST")
        ep_att = _find_route_endpoint(router, "/api/reports/pdf-with-attachments", "POST")
        ep_list = _find_route_endpoint(router, "/api/reports/list", "GET")
        ep_dl = _find_route_endpoint(router, "/api/reports/download/{filename}", "GET")
        ep_media = _find_route_endpoint(router, "/api/media/route", "POST")

        # TEST 1: POST /api/reports/pdf (LaTeX + chart_specs)
        formula = BS + chr(91) + r"k^{*}=\left[\frac{(1-\tau)\beta}{\delta+\gamma}\right]^{\frac{1}{1-\alpha}}" + BS + chr(93)
        res1 = ep_pdf(PdfExportRequest(
            markdown_text=f"# Solow Özeti\n\n{formula}",
            title="Solow Raporu",
            chart_specs=[{"type": "bar", "title": "Büyüme", "labels": ["2025", "2026"], "values": [3.5, 4.2]}],
        ))
        assert res1["ok"] is True and res1["report"]["rendered_formulas"] >= 1 and res1["report"]["generated_charts"] == 1

        # TEST 2: POST /api/reports/pdf-with-attachments (2 ek PDF + geçersiz dosya reddi)
        att1 = UploadFile(file=io.BytesIO(_make_sample_pdf_bytes("Ek Belge Bir")), filename="ek_tablo.pdf")
        att2 = UploadFile(file=io.BytesIO(_make_sample_pdf_bytes("Ek Belge Iki")), filename="ek_grafik.pdf")
        res2 = asyncio.run(ep_att(
            markdown_text="# Birleşik Rapor\n\nEk belgeler aşağıdadır.",
            title="Ekli Rapor", subtitle="Test", author="Yunus Emre Kuşdil",
            charts_json="[]", chart_specs_json="[]", insert_appendix_dividers=True,
            attachments=[att1, att2],
        ))
        assert res2["ok"] is True and res2["report"]["appended_pdfs"] == 2 and res2["report"]["page_count"] == 5

        bad_att = UploadFile(file=io.BytesIO(b"sahte icerik"), filename="bozuk.pdf")
        bad_caught = False
        try:
            asyncio.run(ep_att(
                markdown_text="# Test", title="T", subtitle="", author="A",
                charts_json="[]", chart_specs_json="[]", insert_appendix_dividers=True,
                attachments=[bad_att],
            ))
        except HTTPException as exc:
            bad_caught = exc.status_code == 400
        assert bad_caught is True

        # TEST 3: İndirme + Path Traversal Koruması
        dl = ep_dl(res1["report"]["filename"])
        assert isinstance(dl, FileResponse) and dl.media_type == "application/pdf"
        trav_blocked = False
        try:
            ep_dl("../gizli.pdf")
        except HTTPException as exc:
            trav_blocked = exc.status_code == 400
        assert trav_blocked is True

        # TEST 4: MP4 medya yönlendirme
        m_resp = asyncio.run(ep_media(
            file=UploadFile(file=io.BytesIO(_make_test_mp4_bytes(150)), filename="ders.mp4"),
            extract_video_context=True, max_video_frames=4, analyze_media=False, user_focus="", language="tr",
        ))
        assert m_resp["ok"] is True and m_resp["route"]["modality"] == "video" and m_resp["route"]["recommended_tier"] == "kun"

        # TEST 5: /pdf komutu
        cmd_ok = process_pdf_slash_command("/pdf Solow", f"## Özet\n\n{formula}", export_dir=r_dir, allowed_image_roots=[td])
        assert cmd_ok["handled"] is True and cmd_ok["ok"] is True and "İşlenen LaTeX Formül" in cmd_ok["markdown_reply"]

        # TEST 6: Liste + OpenAPI rotaları
        lst = ep_list(limit=10)
        assert lst["ok"] is True and lst["count"] == 3
        test_app = FastAPI()
        register_faz5_routes(test_app)
        paths = set(test_app.openapi().get("paths", {}).keys())
        for exp in ("/api/reports/pdf", "/api/reports/pdf-with-attachments", "/api/reports/list", "/api/reports/download/{filename}", "/api/media/route"):
            assert exp in paths, f"Eksik route: {exp}"

        print("PDF YENİLEME — PART 3A (faz5_routes.py — EK PDF BİRLEŞTİRME + LATEX/CHART API) TÜM TESTLER GEÇTİ (6/6)!")


if __name__ == "__main__":
    _run_self_tests()
# === DOSYA SONU ===
