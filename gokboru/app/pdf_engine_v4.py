"""Faz 14 — Modern Publication-Grade PDF Engine V4 (WeasyPrint + PyMuPDF fallback).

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
      content: "Yunus Emre Kuşdil · © 2026 Gökbörü AI";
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
    overflow-wrap: anywhere;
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


def _canvas_lines(text: str, font, size: float, width: float):
    """Wrap at spaces when possible, splitting oversized tokens by glyph width."""
    widths = {}
    for line in text.expandtabs(4).splitlines():
        start = 0
        while start < len(line):
            used = 0.0
            end = start
            boundary = start
            while end < len(line):
                char = line[end]
                if char not in widths:
                    widths[char] = font.text_length(char, fontsize=size)
                used += widths[char]
                if used > width and end > start:
                    break
                end += 1
                if char.isspace():
                    boundary = end
            if end < len(line) and boundary > start:
                end = boundary
            yield line[start:end]
            start = end
        if not line:
            yield ""


def _render_canvas_fallback(title: str, content_md: str, subtitle: str) -> bytes:
    """Render with the project's packaged Unicode fonts and PDF dependencies."""
    import pymupdf
    from matplotlib import get_data_path

    fonts = Path(get_data_path()) / "fonts" / "ttf"
    regular = pymupdf.Font(fontfile=str(fonts / "DejaVuSans.ttf"))
    bold = pymupdf.Font(fontfile=str(fonts / "DejaVuSans-Bold.ttf"))
    paper = pymupdf.paper_rect("a4")
    margin = 50
    heading = title or "GÖKBÖRÜ AI"
    with pymupdf.open() as document:
        document.set_metadata({"title": heading})
        writer = pymupdf.TextWriter(paper)
        y = margin
        for text, font, size, leading in (
            (heading, bold, 16, 23),
            (subtitle, regular, 11, 17),
            (content_md or "", regular, 10.5, 16),
        ):
            if not text:
                continue
            for line in _canvas_lines(text, font, size, paper.width - 2 * margin):
                if y + leading > paper.height - margin:
                    writer.write_text(document.new_page(width=paper.width, height=paper.height))
                    writer = pymupdf.TextWriter(paper)
                    y = margin
                if line:
                    writer.append((margin, y + size), line, font=font, fontsize=size)
                y += leading
            y += 8
        writer.write_text(document.new_page(width=paper.width, height=paper.height))
        document.subset_fonts()
        return document.tobytes(garbage=4, deflate=True)


def render_pdf_bytes_v4(title: str, content_md: str, subtitle: str = "") -> bytes:
    """Prefer editorial HTML when WeasyPrint is available."""
    try:
        from weasyprint import HTML  # type: ignore

        html_doc = _build_pdf_html_document(title, content_md, subtitle)
        return bytes(HTML(string=html_doc).write_pdf())
    except Exception:
        return _render_canvas_fallback(title, content_md, subtitle)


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
