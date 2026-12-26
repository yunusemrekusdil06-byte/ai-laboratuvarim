"""Faz 14 — Modern Publication-Grade PDF Engine V4 (WeasyPrint + ReportLab fallback).

Replaces legacy plain-text PDF dumps with clean, Swiss-editorial typography,
100% native Turkish UTF-8 support (ğ, ü, ş, ı, İ, ö, ç), structured tables,
callout cards, executive header/footer, and Canvas artifact metadata.
"""
from __future__ import annotations

import html
import re
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

ARTIFACTS_DIR = Path(__file__).resolve().parents[1] / "data" / "canvas_pdfs"
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)


def _markdown_to_editorial_html(md_text: str) -> str:
    """Convert Markdown prose/headings/bullets/tables into clean editorial HTML."""
    lines = (md_text or "").replace("\r\n", "\n").split("\n")
    out: List[str] = []
    in_ul = False
    in_table = False
    table_rows: List[List[str]] = []

    def flush_ul() -> None:
        nonlocal in_ul
        if in_ul:
            out.append("</ul>")
            in_ul = False

    def flush_table() -> None:
        nonlocal in_table, table_rows
        if not in_table:
            return
        if table_rows:
            out.append("<table><thead><tr>")
            for cell in table_rows[0]:
                out.append(f"<th>{_inline_fmt(cell)}</th>")
            out.append("</tr></thead><tbody>")
            for row in table_rows[1:]:
                if all(set(c.strip()) <= {"-", ":", " "} for c in row):
                    continue
                out.append("<tr>" + "".join(f"<td>{_inline_fmt(c)}</td>" for c in row) + "</tr>")
            out.append("</tbody></table>")
        table_rows = []
        in_table = False

    def _inline_fmt(s: str) -> str:
        esc = html.escape(s.strip())
        esc = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", esc)
        esc = re.sub(r"`([^`]+)`", r"<code>\1</code>", esc)
        return esc

    for raw in lines:
        s = raw.strip()
        if not s:
            flush_ul()
            flush_table()
            continue
        if "|" in s and s.startswith("|") and s.endswith("|"):
            flush_ul()
            in_table = True
            cells = [c.strip() for c in s.strip("|").split("|")]
            table_rows.append(cells)
            continue
        flush_table()
        if s.startswith("### "):
            flush_ul()
            out.append(f"<h3>{_inline_fmt(s[4:])}</h3>")
        elif s.startswith("## "):
            flush_ul()
            out.append(f"<h2>{_inline_fmt(s[3:])}</h2>")
        elif s.startswith("# "):
            flush_ul()
            out.append(f"<h1>{_inline_fmt(s[2:])}</h1>")
        elif s.startswith("> "):
            flush_ul()
            out.append(f"<blockquote>{_inline_fmt(s[2:])}</blockquote>")
        elif re.match(r"^[-*•]\s+", s):
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            item_txt = re.sub(r'^[-*•]\s+', '', s)
            out.append(f'<li>{_inline_fmt(item_txt)}</li>')
        else:
            flush_ul()
            out.append(f"<p>{_inline_fmt(s)}</p>")

    flush_ul()
    flush_table()
    return "\n".join(out) or "<p>İçerik hazırlanmıştır.</p>"


def _build_pdf_html_document(title: str, content_md: str, subtitle: str = "") -> str:
    body_html = _markdown_to_editorial_html(content_md)
    safe_title = html.escape(title or "GÖKBÖRÜ AI Raporu")
    safe_sub = html.escape(subtitle or "GÖKBÖRÜ AI · Analitik Belge")
    date_str = time.strftime("%d.%m.%Y")
    return f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8" />
<style>
  @page {{
    size: A4;
    margin: 22mm 20mm 22mm 20mm;
    @top-left {{
      content: "GÖKBÖRÜ AI";
      font-family: "DejaVu Sans", "Inter", sans-serif;
      font-size: 8pt;
      font-weight: 700;
      letter-spacing: 0.14em;
      color: #6b7280;
    }}
    @top-right {{
      content: "{date_str}";
      font-family: "DejaVu Sans", sans-serif;
      font-size: 8pt;
      color: #6b7280;
    }}
    @bottom-left {{
      content: "Yunus Emre Kuşdili · © 2026 Gökbörü AI";
      font-family: "DejaVu Sans", sans-serif;
      font-size: 8pt;
      color: #9ca3af;
    }}
    @bottom-right {{
      content: "Sayfa " counter(page) " / " counter(pages);
      font-family: "DejaVu Sans", sans-serif;
      font-size: 8pt;
      color: #6b7280;
    }}
  }}
  body {{
    font-family: "DejaVu Sans", "Helvetica Neue", Arial, sans-serif;
    font-size: 10.5pt;
    line-height: 1.65;
    color: #18181b;
    margin: 0;
  }}
  .doc-hero {{
    border-bottom: 1.5pt solid #18181b;
    padding-bottom: 12pt;
    margin-bottom: 18pt;
  }}
  .doc-kicker {{
    font-size: 8pt;
    font-weight: 700;
    letter-spacing: 0.16em;
    text-transform: uppercase;
    color: #52525b;
    margin-bottom: 6pt;
  }}
  .doc-title {{
    font-size: 20pt;
    font-weight: 700;
    line-height: 1.22;
    color: #09090b;
    margin: 0;
  }}
  h1, h2, h3 {{
    color: #09090b;
    page-break-after: avoid;
    margin-top: 16pt;
    margin-bottom: 6pt;
  }}
  h1 {{ font-size: 15pt; }}
  h2 {{ font-size: 12.5pt; border-bottom: 0.6pt solid #e4e4e7; padding-bottom: 3pt; }}
  h3 {{ font-size: 11pt; color: #27272a; }}
  p {{ margin: 0 0 9pt 0; }}
  ul {{ margin: 0 0 10pt 0; padding-left: 16pt; }}
  li {{ margin-bottom: 4pt; }}
  blockquote {{
    margin: 10pt 0;
    padding: 9pt 12pt;
    background: #f4f4f5;
    border-left: 2.5pt solid #18181b;
    color: #27272a;
    border-radius: 3pt;
  }}
  code {{
    font-family: "DejaVu Sans Mono", monospace;
    font-size: 9pt;
    background: #f4f4f5;
    padding: 1pt 4pt;
    border-radius: 3pt;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    margin: 12pt 0;
    font-size: 9.2pt;
  }}
  th {{
    background: #18181b;
    color: #ffffff;
    text-align: left;
    padding: 6.5pt 8pt;
    font-weight: 600;
  }}
  td {{
    padding: 6pt 8pt;
    border-bottom: 0.6pt solid #e4e4e7;
    vertical-align: top;
  }}
  tr:nth-child(even) td {{
    background: #fafafa;
  }}
</style>
</head>
<body>
  <div class="doc-hero">
    <div class="doc-kicker">{safe_sub}</div>
    <h1 class="doc-title">{safe_title}</h1>
  </div>
  {body_html}
</body>
</html>"""


def render_pdf_bytes_v4(title: str, content_md: str, subtitle: str = "") -> bytes:
    """Render modern editorial PDF bytes using WeasyPrint (ReportLab fallback)."""
    html_doc = _build_pdf_html_document(title, content_md, subtitle)
    try:
        from weasyprint import HTML  # type: ignore

        return bytes(HTML(string=html_doc).write_pdf())
    except Exception:
        # Clean ReportLab fallback
        import io
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas

        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=A4)
        c.setTitle(title or "GÖKBÖRÜ AI")
        y = 790
        c.setFont("Helvetica-Bold", 15)
        c.drawString(50, y, (title or "GOKBORU AI")[:85])
        y -= 28
        c.setFont("Helvetica", 10.5)
        for ln in (content_md or "").splitlines():
            if y < 60:
                c.showPage()
                y = 790
                c.setFont("Helvetica", 10.5)
            c.drawString(50, y, ln[:96])
            y -= 15
        c.save()
        return buf.getvalue()


def create_canvas_pdf_artifact(title: str, content_md: str, subtitle: str = "") -> Dict[str, Any]:
    """Generate and persist a modern PDF artifact ready for Gemini-style Canvas Card rendering."""
    doc_id = f"pdf_{uuid.uuid4().hex[:12]}"
    safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", (title or "gokboru_rapor").lower()).strip("_")[:48] or "gokboru_rapor"
    filename = f"{safe_slug}.pdf"
    pdf_bytes = render_pdf_bytes_v4(title, content_md, subtitle)
    out_path = ARTIFACTS_DIR / f"{doc_id}.pdf"
    out_path.write_bytes(pdf_bytes)
    return {
        "id": doc_id,
        "kind": "pdf",
        "title": title or "GÖKBÖRÜ AI Belgesi",
        "filename": filename,
        "size_bytes": len(pdf_bytes),
        "download_url": f"/api/canvas/pdf/{doc_id}?download=1",
        "preview_url": f"/api/canvas/pdf/{doc_id}",
        "created_at": int(time.time()),
    }


def resolve_canvas_pdf_path(doc_id: str) -> Optional[Path]:
    if not re.fullmatch(r"pdf_[a-f0-9]{12}", doc_id or ""):
        return None
    p = (ARTIFACTS_DIR / f"{doc_id}.pdf").resolve()
    if not str(p).startswith(str(ARTIFACTS_DIR.resolve())) or not p.is_file():
        return None
    return p
