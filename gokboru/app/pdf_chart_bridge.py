"""Faz 63 — İstemci→Sunucu PDF Grafik Köprüsü (gokboru/app/pdf_chart_bridge.py).

Tarayıcıda çizilen JSXGraph / ECharts / Mermaid SVG çıktılarını (veya 2× PNG
data URI'lerini) XSS temizliğinden geçirip `pdf_engine.py`'nin doğrudan PDF
belgesine piksellenmeden gömebileceği güvenli varlık listesine dönüştürür.
"""

from __future__ import annotations

import base64
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

_SCRIPT_TAG_RE = re.compile(r"<script\b[^>]*>.*?&lt;/script&gt;", re.IGNORECASE | re.DOTALL)
_EVENT_ATTR_RE = re.compile(r"\s+on[a-z]+\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)", re.IGNORECASE)
_FOREIGN_OBJ_RE = re.compile(r"<foreignObject\b[^>]*>.*?&lt;/foreignObject&gt;", re.IGNORECASE | re.DOTALL)
_JS_HREF_RE = re.compile(r"(?:xlink:)?href\s*=\s*[\"']\s*javascript:[^\"']*[\"']", re.IGNORECASE)


@dataclass
class SanitizedPdfChart:
    title: str
    kind: str  # "svg" | "png"
    svg_markup: str = ""
    png_bytes: bytes = b""
    data_uri: str = ""


def sanitize_client_svg(raw_svg: str) -> str:
    """İstemciden gelen SVG'den &lt;script&gt;, on*=, javascript: ve &lt;foreignObject&gt; temizler."""
    txt = (raw_svg or "").strip()
    if "<svg" not in txt.lower():
        return ""
    txt = _SCRIPT_TAG_RE.sub("", txt)
    txt = _FOREIGN_OBJ_RE.sub("", txt)
    txt = _EVENT_ATTR_RE.sub("", txt)
    txt = _JS_HREF_RE.sub("", txt)
    return txt.strip()


def prepare_client_charts_for_pdf(
    chart_payloads: Sequence[Dict[str, Any]],
    *,
    max_charts: int = 8,
    max_svg_chars: int = 250_000,
) -> List[SanitizedPdfChart]:
    """İstemci grafik yüklerini PDF motoruna hazır güvenli varlık listesine çevirir."""
    out: List[SanitizedPdfChart] = []
    for item in list(chart_payloads or [])[:max_charts]:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "Grafik").strip()[:120]
        raw_svg = str(item.get("svg") or "").strip()
        if raw_svg and len(raw_svg) <= max_svg_chars:
            clean_svg = sanitize_client_svg(raw_svg)
            if clean_svg:
                b64 = base64.b64encode(clean_svg.encode("utf-8")).decode("ascii")
                out.append(
                    SanitizedPdfChart(
                        title=title,
                        kind="svg",
                        svg_markup=clean_svg,
                        data_uri=f"data:image/svg+xml;base64,{b64}",
                    )
                )
                continue

        raw_png_b64 = str(item.get("png_base64") or "").strip()
        if raw_png_b64:
            if "," in raw_png_b64 and raw_png_b64.startswith("data:image/png;base64,"):
                raw_png_b64 = raw_png_b64.split(",", 1)[1]
            try:
                raw_bytes = base64.b64decode(raw_png_b64, validate=True)
                if raw_bytes.startswith(b"\x89PNG\r\n\x1a\n") and len(raw_bytes) <= 4_000_000:
                    out.append(
                        SanitizedPdfChart(
                            title=title,
                            kind="png",
                            png_bytes=raw_bytes,
                            data_uri=f"data:image/png;base64,{raw_png_b64}",
                        )
                    )
            except Exception:
                continue
    return out
