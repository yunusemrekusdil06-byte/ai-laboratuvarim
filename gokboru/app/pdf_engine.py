from __future__ import annotations

import os
import re
import struct
import tempfile
import zlib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

try:
    import pymupdf as fitz
except ImportError:
    try:
        import fitz
    except ImportError:
        fitz = None

try:
    from app.media_router import (
        AUDIO_EXTS,
        CODE_EXTS,
        DOC_EXTS,
        IMAGE_EXTS,
        VIDEO_EXTS,
        MediaRouteDecision,
        MultiModalRouter,
    )
    from app.pdf_visuals import (
        ChartEngine,
        LatexFormulaRenderer,
        RenderedFormula,
        is_complex_inline_math,
        latex_to_clean_unicode,
        parse_chart_block_json,
    )
except ImportError:
    from media_router import (  # type: ignore
        AUDIO_EXTS,
        CODE_EXTS,
        DOC_EXTS,
        IMAGE_EXTS,
        VIDEO_EXTS,
        MediaRouteDecision,
        MultiModalRouter,
    )
    from pdf_visuals import (  # type: ignore
        ChartEngine,
        LatexFormulaRenderer,
        RenderedFormula,
        is_complex_inline_math,
        latex_to_clean_unicode,
        parse_chart_block_json,
    )

BS = chr(92)
DLR = chr(36)
MD_FENCE = chr(96) * 3
OPEN_DISP_B = BS + chr(91)
CLOSE_DISP_B = BS + chr(93)
OPEN_INL_P = BS + "("
CLOSE_INL_P = BS + ")"
DISP_DLR = DLR * 2
PDF_IMAGE_EXTS = set(IMAGE_EXTS) | {".svg"}

TR_SLUG_MAP = str.maketrans({
    "ç": "c", "Ç": "c", "ğ": "g", "Ğ": "g", "ı": "i", "İ": "i",
    "ö": "o", "Ö": "o", "ş": "s", "Ş": "s", "ü": "u", "Ü": "u",
})


def _clean_report_title(raw_title: str) -> str:
    t = re.sub(r"\[\[GRAFIK_\d+\]\]", "", (raw_title or ""))
    t = t.replace(r"\%", "%").replace(BS + DLR, DLR).replace(r"\_", "_").replace(r"\*", "*")
    t = re.sub(r"(?:^|_)(?:agent|plot|gb)_[0-9a-zA-Z_\-]+|_[0-9a-f]{6,}", "", t)
    t = t.strip().strip('"').strip("'").strip("“”‘’").strip()
    return re.sub(r"\s+", " ", t) or "GÖKBÖRÜ AI Analiz Raporu"


def _slugify_turkish(text: str, max_len: int = 44) -> str:
    cleaned = _clean_report_title(text).translate(TR_SLUG_MAP).lower()
    return re.sub(r"[^a-z0-9]+", "_", cleaned).strip("_")[:max_len].strip("_") or "gokboru_rapor"


def _discover_unicode_fonts() -> Dict[str, Optional[str]]:
    dirs: List[Path] = [
        Path("/usr/share/fonts"), Path("/usr/local/share/fonts"),
        Path.home() / ".fonts", Path.home() / ".local/share/fonts",
        Path("C:/Windows/Fonts"), Path("/System/Library/Fonts"), Path("/Library/Fonts"),
    ]
    try:
        import matplotlib  # type: ignore
        mpl_ttf = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
        if mpl_ttf.exists():
            dirs.insert(0, mpl_ttf)
    except Exception:
        pass

    cands = {
        "regular": ["DejaVuSans.ttf", "LiberationSans-Regular.ttf", "NotoSans-Regular.ttf", "FreeSans.ttf", "arial.ttf"],
        "bold": ["DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "NotoSans-Bold.ttf", "FreeSansBold.ttf", "arialbd.ttf"],
        "italic": ["DejaVuSans-Oblique.ttf", "LiberationSans-Italic.ttf", "NotoSans-Italic.ttf", "FreeSansOblique.ttf", "ariali.ttf"],
        "mono": ["DejaVuSansMono.ttf", "LiberationMono-Regular.ttf", "NotoSansMono-Regular.ttf", "FreeMono.ttf", "cour.ttf"],
    }
    found: Dict[str, Optional[str]] = {"regular": None, "bold": None, "italic": None, "mono": None}
    indexed: Dict[str, str] = {}
    for base in dirs:
        if not base.exists():
            continue
        try:
            for root, _, files in os.walk(base):
                for fn in files:
                    low = fn.lower()
                    if low.endswith(".ttf") and low not in indexed:
                        indexed[low] = str(Path(root) / fn)
        except OSError:
            continue

    for slot, names in cands.items():
        for name in names:
            if name.lower() in indexed:
                found[slot] = indexed[name.lower()]
                break
    for slot in ("bold", "italic", "mono"):
        if not found[slot]:
            found[slot] = found["regular"]
    return found


@dataclass
class PdfChartSpec:
    path: str
    caption: str = ""


@dataclass
class PdfAttachmentSpec:
    path: str
    label: str = ""


@dataclass
class PdfBuildResult:
    output_path: str
    filename: str
    size_bytes: int
    page_count: int
    embedded_charts: int
    backend: str
    unicode_font_used: bool
    warnings: List[str] = field(default_factory=list)
    rendered_formulas: int = 0
    generated_charts: int = 0
    appended_pdfs: int = 0
    appended_pages: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "output_path": self.output_path,
            "filename": self.filename,
            "size_bytes": self.size_bytes,
            "page_count": self.page_count,
            "embedded_charts": self.embedded_charts,
            "backend": self.backend,
            "unicode_font_used": self.unicode_font_used,
            "warnings": self.warnings,
            "rendered_formulas": self.rendered_formulas,
            "generated_charts": self.generated_charts,
            "appended_pdfs": self.appended_pdfs,
            "appended_pages": self.appended_pages,
        }


_RE_INL_P = re.escape(OPEN_INL_P) + r".+?" + re.escape(CLOSE_INL_P)
_RE_INL_D = (
    r"(?<!" + re.escape(BS) + r")(?<!" + re.escape(DLR) + r")"
    + re.escape(DLR) + r"(?!\s)([^" + re.escape(DLR) + r"\n]+?)(?<!\s)"
    + re.escape(DLR) + r"(?!" + re.escape(DLR) + r")"
)
_RE_DISP_B = re.compile(re.escape(OPEN_DISP_B) + r"(.*?)" + re.escape(CLOSE_DISP_B), re.DOTALL)
_RE_DISP_D = re.compile(re.escape(DISP_DLR) + r"(.*?)" + re.escape(DISP_DLR), re.DOTALL)
_RE_CHART_SLOT = re.compile(r"\[\[GRAFIK_(\d+)\]\]")
_RE_CHART_SLOT_LINE = re.compile(r"^\[\[GRAFIK_(\d+)\]\]$")
_RE_INTERNAL_PLOT_STEM = re.compile(
    r"(?:^(?:agent|plot|svg|studio|gb|chart|fig|tmp|phillips|monopoly|tc_ac_mc|islm|adas|solow|edgeworth)_[0-9a-zA-Z_\-]+$|(?:^|_)(?:agent|plot|gb)_[0-9a-zA-Z_\-]+|_[0-9a-f]{6,})",
    re.IGNORECASE,
)
_RE_ESCAPED_MATH_PAIR = re.compile(r"\\\$([^$\n]{1,120}?)\\\$")
_RE_CODE_SPAN_SPLIT = re.compile(r"(`[^`\n]+`)")


def _normalize_inline_math_dollars(text: str) -> str:
    """Kod parçacıklarına dokunmadan `\\$D=AR\\$`, `\\$MR\\$` gibi kaçışlı matematik çiftlerini `$...$` yapar."""
    if not text or (BS + DLR not in text):
        return text
    parts = _RE_CODE_SPAN_SPLIT.split(text)
    for idx in range(0, len(parts), 2):
        seg = parts[idx]
        if BS + DLR in seg:
            seg = _RE_ESCAPED_MATH_PAIR.sub(lambda m: f"{DLR}{m.group(1).strip()}{DLR}", seg)
        parts[idx] = seg
    return "".join(parts)


def _clean_prose_escapes(text: str) -> str:
    if not text:
        return text
    t = _RE_CHART_SLOT.sub("", text)
    return (
        t.replace(r"\%", "%")
        .replace(BS + DLR, DLR)
        .replace(r"\_", "_")
        .replace(r"\*", "*")
    )


class PdfReportEngine:
    PAGE_W, PAGE_H = 595.28, 841.89
    MARGIN_X, MARGIN_TOP, MARGIN_BOTTOM = 50.0, 56.0, 52.0

    COLOR_NAVY = (0.07, 0.13, 0.24)
    COLOR_NAVY_SOFT = (0.14, 0.22, 0.36)
    COLOR_GOLD = (0.76, 0.60, 0.16)
    COLOR_TEXT = (0.12, 0.15, 0.19)
    COLOR_MUTED = (0.42, 0.47, 0.54)
    COLOR_RULE = (0.84, 0.87, 0.91)
    COLOR_BG_SOFT = (0.96, 0.97, 0.985)
    COLOR_BG_MATH = (0.975, 0.98, 0.992)
    COLOR_BG_BOXED = (0.992, 0.98, 0.938)
    COLOR_BG_CODE = (0.945, 0.955, 0.97)
    COLOR_BG_QUOTE = (0.985, 0.975, 0.94)
    COLOR_WHITE = (1.0, 1.0, 1.0)

    _RE_BOLD_SPAN = r"\*\*(?:(?!\*\*)[^\n])+\*\*"
    _RE_ITAL_SPAN = r"(?<!\*)\*(?!\*)(?:(?!\*)[^\n]|(?:\$[^$\n]+\$))+\*(?!\*)"
    INLINE_PATTERN = re.compile(rf"(`[^`\n]+`|{_RE_INL_P}|{_RE_INL_D}|{_RE_BOLD_SPAN}|{_RE_ITAL_SPAN})")
    INNER_MATH_PATTERN = re.compile(rf"({_RE_INL_P}|{_RE_INL_D})")
    IMG_LINE_PATTERN = re.compile(r"^\s*!\x5b([^\x5d]*)\x5d\(([^)]+)\)\s*$")
    LINK_PATTERN = re.compile(r"\x5b([^\x5d]+)\x5d\(([^)]+)\)")

    def __init__(self, allowed_image_roots: Optional[Sequence[Union[str, Path]]] = None) -> None:
        self.fonts = _discover_unicode_fonts()
        default_roots = [Path.cwd(), Path(tempfile.gettempdir())]
        self.allowed_image_roots = [Path(r).resolve() for r in (allowed_image_roots or default_roots)]
        self.formula_renderer = LatexFormulaRenderer(dpi=300)
        self.chart_engine = ChartEngine(dpi=240)

    @staticmethod
    def _is_within(child: Path, root: Path) -> bool:
        try:
            child.relative_to(root)
            return True
        except ValueError:
            return False

    def _resolve_allowed_file(self, raw_path: str, allowed_exts: set[str]) -> Optional[Path]:
        cleaned = raw_path.strip().strip('"').strip("'")
        if not cleaned or cleaned.startswith(("http://", "https://", "data:")):
            return None
        p = Path(cleaned)
        cands: List[Path] = [p] if p.is_absolute() else [Path.cwd() / p, Path.cwd() / "gokboru" / p]
        stripped = cleaned.lstrip("/")
        if stripped.startswith("api/uploads/"):
            rel = stripped[len("api/uploads/") :]
            cands.extend([Path.cwd() / "gokboru" / "uploads" / rel, Path.cwd() / "uploads" / rel])
        elif stripped.startswith("api/reports/download/"):
            fn = stripped[len("api/reports/download/") :]
            cands.append(Path.cwd() / "gokboru" / "uploads" / "reports" / fn)
        elif stripped.startswith("static/"):
            cands.extend([
                Path.cwd() / "gokboru" / stripped,
                Path.cwd() / stripped,
                Path(__file__).resolve().parent.parent / stripped,
            ])

        for cand in cands:
            try:
                res = cand.resolve()
            except OSError:
                continue
            if res.exists() and res.is_file() and res.suffix.lower() in allowed_exts:
                if any(self._is_within(res, root) for root in self.allowed_image_roots):
                    return res
        return None

    @classmethod
    def _clean_plain_inline(cls, text: str) -> str:
        t = _normalize_inline_math_dollars(cls.LINK_PATTERN.sub(r"\1", text))
        t = re.sub(_RE_INL_P, lambda m: latex_to_clean_unicode(m.group(0)), t)
        t = re.sub(_RE_INL_D, lambda m: latex_to_clean_unicode(m.group(0)), t)
        t = re.sub(r"\*\*(?:(?!\*\*)[^\n])+\*\*", lambda m: m.group(0)[2:-2], t)
        t = re.sub(r"`([^`\n]+)`", r"\1", t)
        t = re.sub(r"\*([^*\n]+)\*", r"\1", t)
        return _clean_prose_escapes(t).strip()

    def _emit_styled_with_inner_math(
        self,
        inner_text: str,
        style: str,
        fontsize: float,
        tokens: List[Tuple[str, Any]],
    ) -> int:
        hits = 0
        pos = 0
        for mm in self.INNER_MATH_PATTERN.finditer(inner_text):
            if mm.start() > pos:
                tokens.append((style, _clean_prose_escapes(inner_text[pos : mm.start()])))
            m_seg = mm.group(0)
            if is_complex_inline_math(m_seg):
                rf = self.formula_renderer.render(m_seg, fontsize=fontsize * 1.05, display=False, color=self.COLOR_NAVY)
                if rf.png_bytes:
                    tokens.append(("math_img", rf))
                    hits += 1
                else:
                    tokens.append((style, rf.fallback_text))
            else:
                tokens.append((style, latex_to_clean_unicode(m_seg)))
            pos = mm.end()
        if pos < len(inner_text):
            tokens.append((style, _clean_prose_escapes(inner_text[pos:])))
        return hits

    def _tokenize_inline(self, text: str, fontsize: float = 10.0) -> Tuple[List[Tuple[str, Any]], int]:
        cleaned = _normalize_inline_math_dollars(_RE_CHART_SLOT.sub("", self.LINK_PATTERN.sub(r"\1", text)))
        tokens: List[Tuple[str, Any]] = []
        hits, pos = 0, 0
        for m in self.INLINE_PATTERN.finditer(cleaned):
            if m.start() > pos:
                tokens.append(("regular", _clean_prose_escapes(cleaned[pos : m.start()])))
            seg = m.group(0)
            is_math = (
                (seg.startswith(OPEN_INL_P) and seg.endswith(CLOSE_INL_P))
                or (seg.startswith(DLR) and seg.endswith(DLR) and len(seg) >= 3)
            )
            if seg.startswith("`") and seg.endswith("`"):
                tokens.append(("mono", seg[1:-1]))
            elif is_math:
                if is_complex_inline_math(seg):
                    rf = self.formula_renderer.render(seg, fontsize=fontsize * 1.05, display=False, color=self.COLOR_NAVY)
                    if rf.png_bytes:
                        tokens.append(("math_img", rf))
                        hits += 1
                    else:
                        tokens.append(("italic", rf.fallback_text))
                else:
                    tokens.append(("italic", latex_to_clean_unicode(seg)))
            elif seg.startswith("**") and seg.endswith("**"):
                hits += self._emit_styled_with_inner_math(seg[2:-2], "bold", fontsize, tokens)
            elif seg.startswith("*") and seg.endswith("*"):
                hits += self._emit_styled_with_inner_math(seg[1:-1], "italic", fontsize, tokens)
            else:
                tokens.append(("regular", _clean_prose_escapes(seg)))
            pos = m.end()
        if pos < len(cleaned):
            tokens.append(("regular", _clean_prose_escapes(cleaned[pos:])))
        return (tokens or [("regular", "")]), hits

    @staticmethod
    def _preprocess_display_math(markdown_text: str) -> str:
        out: List[str] = []
        buf: List[str] = []
        in_fence = False

        def flush() -> None:
            if not buf:
                return
            chunk = "\n".join(buf)
            chunk = _RE_DISP_B.sub(lambda m: f"\n\n{OPEN_DISP_B}{m.group(1).strip()}{CLOSE_DISP_B}\n\n", chunk)
            chunk = _RE_DISP_D.sub(lambda m: f"\n\n{DISP_DLR}{m.group(1).strip()}{DISP_DLR}\n\n", chunk)
            chunk = _RE_CHART_SLOT.sub(lambda m: f"\n\n[[GRAFIK_{m.group(1)}]]\n\n", chunk)
            out.append(chunk)
            buf.clear()

        for ln in markdown_text.replace("\r\n", "\n").split("\n"):
            if ln.strip().startswith(MD_FENCE):
                flush()
                in_fence = not in_fence
                out.append(ln)
            elif in_fence:
                out.append(ln)
            else:
                buf.append(ln)
        flush()
        return "\n".join(out)

    @classmethod
    def _parse_markdown_blocks(cls, markdown_text: str) -> List[Dict[str, Any]]:
        lines = cls._preprocess_display_math(markdown_text).split("\n")
        blocks: List[Dict[str, Any]] = []
        i, n = 0, len(lines)
        while i < n:
            line, stripped = lines[i], lines[i].strip()
            if not stripped:
                i += 1
                continue
            if stripped.startswith(MD_FENCE):
                lang = stripped[3:].strip().lower()
                code_lines: List[str] = []
                i += 1
                while i < n and not lines[i].strip().startswith(MD_FENCE):
                    code_lines.append(lines[i])
                    i += 1
                if i < n:
                    i += 1
                if lang in ("chart", "grafik", "json-chart", "gokboru-chart"):
                    spec = parse_chart_block_json("\n".join(code_lines))
                    if spec is not None:
                        blocks.append({"type": "chart", "spec": spec})
                        continue
                blocks.append({"type": "code", "lang": lang, "lines": code_lines})
                continue
            if stripped.startswith(OPEN_DISP_B) or stripped.startswith(DISP_DLR):
                end_d = CLOSE_DISP_B if stripped.startswith(OPEN_DISP_B) else DISP_DLR
                mlines = [stripped]
                if not (len(stripped) > len(end_d) * 2 and stripped.endswith(end_d)):
                    i += 1
                    while i < n:
                        mlines.append(lines[i].strip())
                        if lines[i].strip().endswith(end_d):
                            break
                        i += 1
                blocks.append({"type": "math", "latex": "\n".join(mlines)})
                i += 1
                continue
            if (
                stripped.startswith(OPEN_INL_P) and stripped.endswith(CLOSE_INL_P)
                and stripped.count(OPEN_INL_P) == 1 and is_complex_inline_math(stripped)
            ):
                blocks.append({"type": "math", "latex": stripped})
                i += 1
                continue
            slot_m = _RE_CHART_SLOT_LINE.match(stripped)
            if slot_m:
                blocks.append({"type": "chart_slot", "index": max(0, int(slot_m.group(1)) - 1)})
                i += 1
                continue
            if re.match(r"^([-*_])\1{2,}$", stripped):
                blocks.append({"type": "hr"})
                i += 1
                continue
            img_m = cls.IMG_LINE_PATTERN.match(stripped)
            if img_m:
                blocks.append({"type": "image", "caption": img_m.group(1).strip(), "path": img_m.group(2).strip()})
                i += 1
                continue
            h_m = re.match(r"^(#{1,4})\s+(.+)$", stripped)
            if h_m:
                blocks.append({"type": "heading", "level": len(h_m.group(1)), "text": h_m.group(2).strip()})
                i += 1
                continue
            if stripped.startswith("|") and i + 1 < n and re.match(r"^\s*\|[\s:\-\|]+\|\s*$", lines[i + 1].strip()):
                header = [c.strip() for c in stripped.strip("|").split("|")]
                i += 2
                rows: List[List[str]] = []
                while i < n and lines[i].strip().startswith("|"):
                    r = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                    rows.append((r + [""] * len(header))[: len(header)])
                    i += 1
                blocks.append({"type": "table", "header": header, "rows": rows})
                continue
            if stripped.startswith(">"):
                ql: List[str] = []
                while i < n and lines[i].strip().startswith(">"):
                    ql.append(re.sub(r"^\s*>\s?", "", lines[i]))
                    i += 1
                blocks.append({"type": "quote", "text": " ".join(x.strip() for x in ql if x.strip())})
                continue
            if re.match(r"^\s*([-*•]|\d+[\.\)])\s+(.+)$", line):
                items: List[Tuple[str, str]] = []
                while i < n:
                    m_ul = re.match(r"^\s*[-*•]\s+(.+)$", lines[i])
                    m_ol = re.match(r"^\s*(\d+)[\.\)]\s+(.+)$", lines[i])
                    if m_ul:
                        items.append(("•", m_ul.group(1).strip()))
                        i += 1
                    elif m_ol:
                        items.append((f"{m_ol.group(1)}.", m_ol.group(2).strip()))
                        i += 1
                    else:
                        break
                blocks.append({"type": "list", "items": items})
                continue
            pl = [stripped]
            i += 1
            while i < n:
                nxt = lines[i].strip()
                if (
                    not nxt or nxt.startswith((MD_FENCE, "#", ">", "|", OPEN_DISP_B, DISP_DLR))
                    or (nxt.startswith(OPEN_INL_P) and nxt.endswith(CLOSE_INL_P) and nxt.count(OPEN_INL_P) == 1 and is_complex_inline_math(nxt))
                    or re.match(r"^([-*_])\1{2,}$", nxt) or cls.IMG_LINE_PATTERN.match(nxt) or _RE_CHART_SLOT_LINE.match(nxt)
                    or re.match(r"^\s*([-*•]|\d+[\.\)])\s+", lines[i])
                ):
                    break
                pl.append(nxt)
                i += 1
            blocks.append({"type": "paragraph", "text": " ".join(pl)})
        return blocks

    def _build_font_objects(self) -> Tuple[Dict[str, Any], Dict[str, str], bool]:
        if fitz is None:
            raise RuntimeError("PDF üretimi için PyMuPDF (pymupdf) kurulu olmalıdır.")
        use_u = bool(self.fonts.get("regular"))
        if use_u:
            return (
                {k: fitz.Font(fontfile=self.fonts[k]) for k in ("regular", "bold", "italic", "mono")},
                {"regular": "gb_reg", "bold": "gb_bold", "italic": "gb_ital", "mono": "gb_mono"},
                True,
            )
        return (
            {"regular": fitz.Font("helv"), "bold": fitz.Font("hebo"), "italic": fitz.Font("heit"), "mono": fitz.Font("cour")},
            {"regular": "helv", "bold": "hebo", "italic": "heit", "mono": "cour"},
            False,
        )

    @staticmethod
    def _inline_math_dims(rf: RenderedFormula, fontsize: float, max_w: float) -> Tuple[float, float]:
        scale = min(1.0, (fontsize * 2.25) / max(rf.height_pt, 1.0), (max_w * 0.92) / max(rf.width_pt, 1.0))
        return rf.width_pt * scale, rf.height_pt * scale

    @classmethod
    def _wrap_tokens(
        cls, tokens: List[Tuple[str, Any]], font_objs: Dict[str, Any], fontsize: float, max_w: float
    ) -> List[List[Tuple[str, Any]]]:
        lines: List[List[Tuple[str, Any]]] = []
        cur: List[Tuple[str, Any]] = []
        cur_w = 0.0

        def mw_txt(st: str, txt: str) -> float:
            return float(font_objs[st].text_length(txt, fontsize=(fontsize * 0.91 if st == "mono" else fontsize)))

        def flush() -> None:
            nonlocal cur, cur_w
            if cur:
                if cur[-1][0] != "math_img" and isinstance(cur[-1][1], str):
                    cur[-1] = (cur[-1][0], cur[-1][1].rstrip())
                lines.append(cur)
            cur, cur_w = [], 0.0

        for st, val in tokens:
            if st == "math_img":
                w, _ = cls._inline_math_dims(val, fontsize, max_w)
                if cur and cur_w + w + 3.0 > max_w:
                    flush()
                cur.append(("math_img", val))
                cur_w += w + 3.0
                continue
            for piece in re.findall(r"\S+\s*|\s+", str(val)):
                if not cur:
                    piece = piece.lstrip()
                    if not piece:
                        continue
                pw = mw_txt(st, piece)
                if cur_w + pw <= max_w:
                    cur.append((st, piece))
                    cur_w += pw
                    continue
                if cur:
                    flush()
                    piece = piece.lstrip()
                    if not piece:
                        continue
                    pw = mw_txt(st, piece)
                    if pw <= max_w:
                        cur.append((st, piece))
                        cur_w = pw
                        continue
                buf = ""
                for ch in piece:
                    if mw_txt(st, buf + ch) <= max_w or not buf:
                        buf += ch
                    else:
                        cur.append((st, buf))
                        flush()
                        buf = ch
                if buf:
                    cur.append((st, buf))
                    cur_w = mw_txt(st, buf)
        if cur:
            flush()
        return lines or [[("regular", "")]]

    @staticmethod
    def _wrap_plain(text: str, font_obj: Any, fontsize: float, max_w: float) -> List[str]:
        words = text.split()
        if not words:
            return [""]
        lines, cur = [], ""
        for w in words:
            trial = f"{cur} {w}".strip()
            if float(font_obj.text_length(trial, fontsize=fontsize)) <= max_w:
                cur = trial
            else:
                if cur:
                    lines.append(cur)
                if float(font_obj.text_length(w, fontsize=fontsize)) <= max_w:
                    cur = w
                else:
                    buf = ""
                    for ch in w:
                        if float(font_obj.text_length(buf + ch, fontsize=fontsize)) <= max_w or not buf:
                            buf += ch
                        else:
                            lines.append(buf)
                            buf = ch
                    cur = buf
        if cur:
            lines.append(cur)
        return lines

    def generate_pdf(
        self,
        markdown_text: str,
        output_path: Union[str, Path],
        title: str = "GÖKBÖRÜ AI Analiz Raporu",
        subtitle: str = "",
        author: str = "GÖKBÖRÜ AI",
        charts: Optional[Sequence[Union[str, Path, Dict[str, str], PdfChartSpec]]] = None,
        chart_specs: Optional[Sequence[Dict[str, Any]]] = None,
        append_pdfs: Optional[Sequence[Union[str, Path, Dict[str, str], PdfAttachmentSpec]]] = None,
        insert_appendix_dividers: bool = True,
    ) -> PdfBuildResult:
        if fitz is None:
            raise RuntimeError("PyMuPDF (pymupdf) kurulu değil. Kurulum: pip install pymupdf")

        clean_title = _clean_report_title(title)
        subtitle = _clean_prose_escapes(subtitle or "").strip()
        author = _clean_prose_escapes(author or "GÖKBÖRÜ AI").strip() or "GÖKBÖRÜ AI"
        out_path = Path(output_path).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        font_objs, font_names, use_u = self._build_font_objects()
        warnings: List[str] = [] if use_u else ["Unicode TTF font bulunamadı; standart fonta düşüldü."]

        doc = fitz.open()
        content_w = self.PAGE_W - 2 * self.MARGIN_X
        bottom_limit = self.PAGE_H - self.MARGIN_BOTTOM
        date_str = datetime.now().strftime("%d.%m.%Y %H:%M")

        page: Any = None
        y = self.MARGIN_TOP
        fig_no = rendered_formulas = generated_charts = 0
        embedded_paths: set[str] = set()
        toc: List[List[Any]] = [[1, clean_title, 1]]

        def reg_fonts(p: Any) -> None:
            if use_u:
                for slot, fn in font_names.items():
                    if self.fonts.get(slot):
                        p.insert_font(fontname=fn, fontfile=self.fonts[slot])

        def new_page() -> None:
            nonlocal page, y
            page = doc.new_page(width=self.PAGE_W, height=self.PAGE_H)
            reg_fonts(page)
            y = self.MARGIN_TOP

        def ensure(h: float) -> None:
            if y + h > bottom_limit:
                new_page()

        def line_metrics(lt: List[Tuple[str, Any]], fs: float, base_lh: float, mw: float) -> Tuple[float, float]:
            max_h = max((self._inline_math_dims(v, fs, mw)[1] for st, v in lt if st == "math_img"), default=0.0)
            if max_h > base_lh * 0.85:
                lh = max_h + 5.0
                return lh, (lh + fs * 0.65) / 2.0
            return base_lh, fs + 1.5

        def draw_rich(lt: List[Tuple[str, Any]], x0: float, top_y: float, boff: float, fs: float, mw: float, col: Tuple[float, float, float] = self.COLOR_TEXT) -> None:
            cx, by = x0, top_y + boff
            mid_y = by - fs * 0.34
            for st, val in lt:
                if st == "math_img":
                    w, h = self._inline_math_dims(val, fs, mw)
                    page.insert_image(fitz.Rect(cx + 1.0, mid_y - h / 2.0, cx + 1.0 + w, mid_y + h / 2.0), stream=val.png_bytes, keep_proportion=True)
                    cx += w + 3.0
                    continue
                txt = str(val)
                if not txt:
                    continue
                efs = fs * 0.91 if st == "mono" else fs
                page.insert_text(fitz.Point(cx, by), txt, fontname=font_names[st], fontsize=efs, color=(self.COLOR_NAVY if st == "mono" else col))
                cx += float(font_objs[st].text_length(txt, fontsize=efs))

        def draw_math(raw_latex: str) -> None:
            nonlocal y, rendered_formulas
            rf = self.formula_renderer.render(raw_latex, fontsize=12.4, display=True, color=self.COLOR_NAVY)
            if rf.png_bytes:
                rendered_formulas += 1
                tag_r = 36.0 if rf.tag else 0.0
                sc = min(1.0, (content_w - 28.0 - tag_r) / max(rf.width_pt, 1.0), 155.0 / max(rf.height_pt, 1.0))
                dw, dh = rf.width_pt * sc, rf.height_pt * sc
                pad_y = 9.0 if rf.boxed else 7.0
                bh = dh + 2 * pad_y
                ensure(bh + 10.0)
                if rf.boxed:
                    bw = min(content_w - tag_r - 8.0, dw + 26.0)
                    bx = self.MARGIN_X + (content_w - tag_r - bw) / 2.0
                    page.draw_rect(fitz.Rect(bx, y, bx + bw, y + bh), color=self.COLOR_GOLD, fill=self.COLOR_BG_BOXED, width=1.1)
                else:
                    page.draw_rect(fitz.Rect(self.MARGIN_X, y, self.PAGE_W - self.MARGIN_X, y + bh), color=self.COLOR_BG_MATH, fill=self.COLOR_BG_MATH, width=0)
                    page.draw_rect(fitz.Rect(self.MARGIN_X, y, self.MARGIN_X + 2.4, y + bh), color=self.COLOR_NAVY_SOFT, fill=self.COLOR_NAVY_SOFT, width=0)
                ex = self.MARGIN_X + (content_w - tag_r - dw) / 2.0
                page.insert_image(fitz.Rect(ex, y + pad_y, ex + dw, y + pad_y + dh), stream=rf.png_bytes, keep_proportion=True)
                if rf.tag:
                    tlbl = f"({rf.tag})"
                    tw = float(font_objs["regular"].text_length(tlbl, fontsize=9.5))
                    page.insert_text(fitz.Point(self.PAGE_W - self.MARGIN_X - tw - 6.0, y + bh / 2.0 + 3.2), tlbl, fontname=font_names["regular"], fontsize=9.5, color=self.COLOR_MUTED)
                y += bh + 9.0
            else:
                for fl in self._wrap_plain(rf.fallback_text, font_objs["italic"], 10.5, content_w - 20.0):
                    ensure(15.0)
                    fw = float(font_objs["italic"].text_length(fl, fontsize=10.5))
                    page.insert_text(fitz.Point(self.MARGIN_X + max(0.0, (content_w - fw) / 2.0), y + 11.0), fl, fontname=font_names["italic"], fontsize=10.5, color=self.COLOR_NAVY)
                    y += 15.0
                y += 6.0

        def embed_img(resolved: Path, caption: str = "") -> None:
            nonlocal y, fig_no
            is_svg = resolved.suffix.lower() == ".svg"
            svg_pdf_bytes: Optional[bytes] = None
            svg_png_fallback: Optional[bytes] = None
            try:
                idoc = fitz.open(str(resolved))
                try:
                    iw, ih = float(idoc[0].rect.width), float(idoc[0].rect.height)
                    if is_svg and iw > 0 and ih > 0:
                        try:
                            svg_pdf_bytes = idoc.convert_to_pdf()
                        except Exception:
                            svg_png_fallback = idoc[0].get_pixmap(dpi=200, alpha=False).tobytes("png")
                finally:
                    idoc.close()
            except Exception as exc:
                warnings.append(f"Görsel okunamadı ({resolved.name}): {exc}")
                return
            if iw <= 0 or ih <= 0:
                return
            if is_svg and not svg_pdf_bytes and not svg_png_fallback:
                warnings.append(f"SVG görseli işlenemedi ({resolved.name}).")
                return
            sc = min((content_w - 14.0) / iw, 315.0 / ih, 1.0)
            dw, dh = iw * sc, ih * sc
            ensure(dh + 38.0)
            ix = self.MARGIN_X + (content_w - dw) / 2.0
            page.draw_rect(fitz.Rect(ix - 4, y, ix + dw + 4, y + dh + 8), color=self.COLOR_RULE, fill=self.COLOR_WHITE, width=0.7)
            target_rect = fitz.Rect(ix, y + 4, ix + dw, y + 4 + dh)
            if is_svg:
                embedded_ok = False
                if svg_pdf_bytes:
                    try:
                        sdoc = fitz.open("pdf", svg_pdf_bytes)
                        try:
                            page.show_pdf_page(target_rect, sdoc, 0, keep_proportion=True)
                            embedded_ok = True
                        finally:
                            sdoc.close()
                    except Exception:
                        embedded_ok = False
                if not embedded_ok:
                    if svg_png_fallback is None:
                        try:
                            rdoc = fitz.open(str(resolved))
                            try:
                                svg_png_fallback = rdoc[0].get_pixmap(dpi=200, alpha=False).tobytes("png")
                            finally:
                                rdoc.close()
                        except Exception as exc:
                            warnings.append(f"SVG görseli işlenemedi ({resolved.name}): {exc}")
                            return
                    page.insert_image(target_rect, stream=svg_png_fallback, keep_proportion=True)
            else:
                page.insert_image(target_rect, filename=str(resolved), keep_proportion=True)
            y += dh + 14.0
            fig_no += 1
            embedded_paths.add(str(resolved))
            clean_cap = _clean_prose_escapes((caption or "").strip())
            if clean_cap and _RE_INTERNAL_PLOT_STEM.search(clean_cap):
                clean_cap = ""
            if clean_cap:
                cap_t = f"Şekil {fig_no}: {clean_cap}"
            elif _RE_INTERNAL_PLOT_STEM.search(resolved.stem):
                cap_t = f"Şekil {fig_no}: {clean_title}" if clean_title else f"Şekil {fig_no}"
            else:
                cap_t = f"Şekil {fig_no}: {_clean_prose_escapes(resolved.stem.replace('_', ' '))}"
            for cl in self._wrap_plain(cap_t, font_objs["italic"], 8.8, content_w):
                cw = float(font_objs["italic"].text_length(cl, fontsize=8.8))
                page.insert_text(fitz.Point(self.MARGIN_X + max(0.0, (content_w - cw) / 2.0), y + 7.5), cl, fontname=font_names["italic"], fontsize=8.8, color=self.COLOR_MUTED)
                y += 12.0
            y += 9.0

        def embed_spec(spec: Dict[str, Any], cdir: Path) -> None:
            nonlocal generated_charts
            try:
                rp, cap = self.chart_engine.render_from_spec(spec, cdir / f"chart_{generated_charts + 1}.png")
                generated_charts += 1
                embed_img(rp, cap)
            except Exception as exc:
                warnings.append(f"Otomatik grafik çizilemedi: {exc}")

        with tempfile.TemporaryDirectory(prefix="gokboru_pdf_charts_") as ctmp:
            cdir = Path(ctmp)
            new_page()
            t_lines = self._wrap_plain(clean_title, font_objs["bold"], 15.5, content_w - 28.0)[:2]
            bh = 54.0 + len(t_lines) * 18.0 + (15.0 if subtitle else 0.0)
            page.draw_rect(fitz.Rect(self.MARGIN_X, y - 6, self.PAGE_W - self.MARGIN_X, y + bh), color=self.COLOR_NAVY, fill=self.COLOR_NAVY, width=0)
            page.draw_rect(fitz.Rect(self.MARGIN_X, y + bh - 3.5, self.PAGE_W - self.MARGIN_X, y + bh), color=self.COLOR_GOLD, fill=self.COLOR_GOLD, width=0)
            ty = y + 17.0
            for tl in t_lines:
                page.insert_text(fitz.Point(self.MARGIN_X + 14.0, ty), tl, fontname=font_names["bold"], fontsize=15.5, color=self.COLOR_WHITE)
                ty += 19.5
            if subtitle:
                sub_l = self._wrap_plain(subtitle.strip(), font_objs["regular"], 9.3, content_w - 28.0)[0]
                page.insert_text(fitz.Point(self.MARGIN_X + 14.0, ty + 1.0), sub_l, fontname=font_names["regular"], fontsize=9.3, color=(0.82, 0.87, 0.94))
            page.insert_text(fitz.Point(self.MARGIN_X + 14.0, y + bh - 12.0), f"{author}  •  {date_str}", fontname=font_names["regular"], fontsize=8.3, color=(0.89, 0.79, 0.46))
            y += bh + 18.0

            pre_charts: List[Tuple[Optional[Path], str]] = []
            for item in charts or []:
                rp_s, cap_s = (item.path, item.caption) if isinstance(item, PdfChartSpec) else ((str(item.get("path", "")), str(item.get("caption", ""))) if isinstance(item, dict) else (str(item), ""))
                rp = self._resolve_allowed_file(rp_s, PDF_IMAGE_EXTS)
                if rp is None:
                    warnings.append(f"Harici grafik bulunamadı: {rp_s}")
                    pre_charts.append((None, cap_s))
                else:
                    pre_charts.append((rp, cap_s))

            for blk in self._parse_markdown_blocks(markdown_text):
                bt = blk["type"]
                if bt == "chart_slot":
                    sidx = int(blk.get("index", 0))
                    if 0 <= sidx < len(pre_charts):
                        rp_slot, cap_slot = pre_charts[sidx]
                        if rp_slot is not None and str(rp_slot) not in embedded_paths:
                            embed_img(rp_slot, cap_slot)
                    continue
                if bt == "hr":
                    ensure(16.0)
                    page.draw_line(fitz.Point(self.MARGIN_X, y + 6.0), fitz.Point(self.PAGE_W - self.MARGIN_X, y + 6.0), color=self.COLOR_RULE, width=0.8)
                    y += 14.0
                elif bt == "math":
                    draw_math(blk["latex"])
                elif bt == "chart":
                    embed_spec(blk["spec"], cdir)
                elif bt == "heading":
                    lvl = int(blk["level"])
                    fs = {1: 14.2, 2: 12.2, 3: 10.8}.get(lvl, 10.2)
                    lh = fs * 1.42
                    ch = self._clean_plain_inline(blk["text"])
                    hl = self._wrap_plain(ch, font_objs["bold"], fs, content_w)
                    ensure(len(hl) * lh + 40.0)
                    y += 7.0 if lvl <= 2 else 4.0
                    if lvl <= 2:
                        toc.append([lvl + 1, ch[:70], len(doc)])
                    for hln in hl:
                        page.insert_text(fitz.Point(self.MARGIN_X, y + fs), hln, fontname=font_names["bold"], fontsize=fs, color=self.COLOR_NAVY)
                        y += lh
                    if lvl <= 2:
                        page.draw_line(fitz.Point(self.MARGIN_X, y + 1.5), fitz.Point(self.MARGIN_X + (content_w if lvl == 1 else 155.0), y + 1.5), color=(self.COLOR_GOLD if lvl == 1 else self.COLOR_RULE), width=(1.1 if lvl == 1 else 0.7))
                        y += 8.0
                    else:
                        y += 3.5
                elif bt == "paragraph":
                    toks, hits = self._tokenize_inline(blk["text"], 10.0)
                    rendered_formulas += hits
                    for lt in self._wrap_tokens(toks, font_objs, 10.0, content_w):
                        lh, boff = line_metrics(lt, 10.0, 15.2, content_w)
                        ensure(lh)
                        draw_rich(lt, self.MARGIN_X, y, boff, 10.0, content_w)
                        y += lh
                    y += 6.5
                elif bt == "list":
                    for bullet, itxt in blk["items"]:
                        toks, hits = self._tokenize_inline(itxt, 9.8)
                        rendered_formulas += hits
                        for idx_l, lt in enumerate(self._wrap_tokens(toks, font_objs, 9.8, content_w - 17.0)):
                            lh, boff = line_metrics(lt, 9.8, 14.8, content_w - 17.0)
                            ensure(lh)
                            if idx_l == 0:
                                page.insert_text(fitz.Point(self.MARGIN_X + 3.0, y + boff), bullet, fontname=font_names["bold"], fontsize=9.8, color=(self.COLOR_GOLD if bullet == "•" else self.COLOR_NAVY))
                            draw_rich(lt, self.MARGIN_X + 17.0, y, boff, 9.8, content_w - 17.0)
                            y += lh
                        y += 3.0
                    y += 5.5
                elif bt == "quote":
                    toks, hits = self._tokenize_inline(blk["text"], 9.6)
                    rendered_formulas += hits
                    wr = self._wrap_tokens(toks, font_objs, 9.6, content_w - 22.0)
                    mets = [line_metrics(lt, 9.6, 14.6, content_w - 22.0) for lt in wr]
                    qbh = sum(m[0] for m in mets) + 12.0
                    ensure(qbh + 6.0)
                    page.draw_rect(fitz.Rect(self.MARGIN_X, y, self.PAGE_W - self.MARGIN_X, y + qbh), color=self.COLOR_BG_QUOTE, fill=self.COLOR_BG_QUOTE, width=0)
                    page.draw_rect(fitz.Rect(self.MARGIN_X, y, self.MARGIN_X + 3.2, y + qbh), color=self.COLOR_GOLD, fill=self.COLOR_GOLD, width=0)
                    qy = y + 6.0
                    for lt, (lh, boff) in zip(wr, mets):
                        draw_rich(lt, self.MARGIN_X + 12.0, qy, boff, 9.6, content_w - 22.0, self.COLOR_NAVY)
                        qy += lh
                    y += qbh + 8.5
                elif bt == "code":
                    exp: List[str] = []
                    for cl in (blk["lines"] or [""]):
                        exp.extend([""] if not cl else self._wrap_plain(cl.replace("\t", "    "), font_objs["mono"], 8.4, content_w - 18.0))
                    for st_i in range(0, len(exp), 38):
                        part = exp[st_i : st_i + 38]
                        cbh = len(part) * 12.2 + 12.0
                        ensure(cbh + 6.0)
                        page.draw_rect(fitz.Rect(self.MARGIN_X, y, self.PAGE_W - self.MARGIN_X, y + cbh), color=self.COLOR_RULE, fill=self.COLOR_BG_CODE, width=0.5)
                        cy = y + 6.0
                        for pln in part:
                            page.insert_text(fitz.Point(self.MARGIN_X + 9.0, cy + 8.4), pln, fontname=font_names["mono"], fontsize=8.4, color=self.COLOR_NAVY)
                            cy += 12.2
                        y += cbh + 8.0
                elif bt == "table":
                    hdr = [self._clean_plain_inline(c) for c in blk["header"]]
                    rws = [[self._clean_plain_inline(c) for c in r] for r in blk["rows"]]
                    nc = max(1, len(hdr))
                    wts = [max(6, min(42, max([len(hdr[c])] + [len(r[c]) for r in rws if c < len(r)]))) for c in range(nc)]
                    cws = [content_w * (w / float(sum(wts))) for w in wts]

                    def draw_row(cells: List[str], is_h: bool, zeb: bool) -> None:
                        nonlocal y
                        wc = [self._wrap_plain(cells[k] if k < len(cells) else "", font_objs["bold" if is_h else "regular"], 8.8, max(20.0, cws[k] - 11.0)) for k in range(nc)]
                        rh = max(len(x) for x in wc) * 12.5 + 9.6
                        if y + rh > bottom_limit:
                            new_page()
                            if not is_h:
                                draw_row(hdr, True, False)
                        bg = self.COLOR_NAVY if is_h else (self.COLOR_BG_SOFT if zeb else self.COLOR_WHITE)
                        fg = self.COLOR_WHITE if is_h else self.COLOR_TEXT
                        cx = self.MARGIN_X
                        for k in range(nc):
                            page.draw_rect(fitz.Rect(cx, y, cx + cws[k], y + rh), color=self.COLOR_RULE, fill=bg, width=0.5)
                            tyc = y + 4.8
                            for ltxt in wc[k]:
                                page.insert_text(fitz.Point(cx + 5.5, tyc + 8.8), ltxt, fontname=font_names["bold" if is_h else "regular"], fontsize=8.8, color=fg)
                                tyc += 12.5
                            cx += cws[k]
                        y += rh

                    ensure(46.0)
                    draw_row(hdr, True, False)
                    for ri, rw in enumerate(rws):
                        draw_row(rw, False, ri % 2 == 1)
                    y += 10.0
                elif bt == "image":
                    rp = self._resolve_allowed_file(blk["path"], PDF_IMAGE_EXTS)
                    if rp is None:
                        warnings.append(f"Görsel bulunamadı/dışında: {blk['path']}")
                    else:
                        embed_img(rp, blk.get("caption", ""))

            ex_imgs: List[Tuple[Path, str]] = [
                (rp, cap_s) for rp, cap_s in pre_charts if rp is not None and str(rp) not in embedded_paths
            ]

            if ex_imgs or chart_specs:
                ensure(54.0)
                y += 6.0
                toc.append([2, "Ek Grafikler ve Görsel Analizler", len(doc)])
                page.insert_text(fitz.Point(self.MARGIN_X, y + 12.5), "Ek Grafikler ve Görsel Analizler", fontname=font_names["bold"], fontsize=12.5, color=self.COLOR_NAVY)
                y += 18.0
                page.draw_line(fitz.Point(self.MARGIN_X, y), fitz.Point(self.PAGE_W - self.MARGIN_X, y), color=self.COLOR_GOLD, width=0.9)
                y += 10.0
                for sp in chart_specs or []:
                    embed_spec(sp, cdir)
                for rp, cap in ex_imgs:
                    embed_img(rp, cap)

        main_pages = len(doc)
        stitle = clean_title[:58] + ("…" if len(clean_title) > 58 else "")
        for pno in range(1, main_pages + 1):
            p = doc[pno - 1]
            if pno > 1:
                p.insert_text(fitz.Point(self.MARGIN_X, 30.0), stitle, fontname=font_names["regular"], fontsize=8.0, color=self.COLOR_MUTED)
                p.draw_line(fitz.Point(self.MARGIN_X, 36.0), fitz.Point(self.PAGE_W - self.MARGIN_X, 36.0), color=self.COLOR_RULE, width=0.5)
            p.draw_line(fitz.Point(self.MARGIN_X, self.PAGE_H - 36.0), fitz.Point(self.PAGE_W - self.MARGIN_X, self.PAGE_H - 36.0), color=self.COLOR_RULE, width=0.5)
            p.insert_text(fitz.Point(self.MARGIN_X, self.PAGE_H - 22.0), f"{author} — Analitik Rapor", fontname=font_names["regular"], fontsize=8.0, color=self.COLOR_MUTED)
            lbl = f"Sayfa {pno} / {main_pages}"
            lw = float(font_objs["regular"].text_length(lbl, fontsize=8.0))
            p.insert_text(fitz.Point(self.PAGE_W - self.MARGIN_X - lw, self.PAGE_H - 22.0), lbl, fontname=font_names["regular"], fontsize=8.0, color=self.COLOR_MUTED)

        appended_pdfs = appended_pages = 0
        for att in append_pdfs or []:
            rp_s, albl = (att.path, att.label) if isinstance(att, PdfAttachmentSpec) else ((str(att.get("path", "")), str(att.get("label", ""))) if isinstance(att, dict) else (str(att), ""))
            rpdf = self._resolve_allowed_file(rp_s, {".pdf"})
            if rpdf is None:
                warnings.append(f"Ek PDF bulunamadı/izinli dizin dışında: {rp_s}")
                continue
            try:
                edoc = fitz.open(str(rpdf))
                epgs = len(edoc)
                if epgs == 0:
                    edoc.close()
                    continue
                ltxt = (albl or rpdf.stem).strip()
                if insert_appendix_dividers:
                    dv = doc.new_page(width=self.PAGE_W, height=self.PAGE_H)
                    reg_fonts(dv)
                    toc.append([1, f"Ek {appended_pdfs + 1}: {ltxt[:55]}", len(doc)])
                    by = 265.0
                    dv.draw_rect(fitz.Rect(self.MARGIN_X, by, self.PAGE_W - self.MARGIN_X, by + 125.0), color=self.COLOR_NAVY, fill=self.COLOR_NAVY, width=0)
                    dv.draw_rect(fitz.Rect(self.MARGIN_X, by + 121.0, self.PAGE_W - self.MARGIN_X, by + 125.0), color=self.COLOR_GOLD, fill=self.COLOR_GOLD, width=0)
                    dv.insert_text(fitz.Point(self.MARGIN_X + 18.0, by + 32.0), f"EK BELGE {appended_pdfs + 1}", fontname=font_names["bold"], fontsize=10.0, color=(0.90, 0.80, 0.45))
                    for di, dl in enumerate(self._wrap_plain(ltxt, font_objs["bold"], 16.0, content_w - 36.0)[:2]):
                        dv.insert_text(fitz.Point(self.MARGIN_X + 18.0, by + 62.0 + di * 22.0), dl, fontname=font_names["bold"], fontsize=16.0, color=self.COLOR_WHITE)
                    dv.insert_text(fitz.Point(self.MARGIN_X + 18.0, by + 108.0), f"Kaynak: {rpdf.name}  •  {epgs} Sayfa", fontname=font_names["regular"], fontsize=8.8, color=(0.82, 0.87, 0.94))
                else:
                    toc.append([1, f"Ek {appended_pdfs + 1}: {ltxt[:55]}", len(doc) + 1])
                doc.insert_pdf(edoc)
                edoc.close()
                appended_pdfs += 1
                appended_pages += epgs
            except Exception as exc:
                warnings.append(f"Ek PDF birleştirilemedi ({rpdf.name}): {exc}")

        try:
            doc.set_toc(toc)
        except Exception:
            pass
        total_pages = len(doc)
        # PDF Magic-Byte (%PDF-) ve Garbage Collection ile güvenli kayıt
        doc.set_metadata({"title": clean_title, "author": author, "subject": subtitle or "GÖKBÖRÜ AI", "creator": "GÖKBÖRÜ AI PDF Engine v6.0"})
        doc.save(str(out_path), deflate=True, garbage=3, clean=True)
        doc.close()

        if out_path.exists() and out_path.stat().st_size > 100:
            with out_path.open("rb") as f_pdf:
                if f_pdf.read(5) != b"%PDF-":
                    warnings.append("Üretilen PDF geçerli bir başlığa sahip değil.")

        return PdfBuildResult(
            output_path=str(out_path), filename=out_path.name, size_bytes=out_path.stat().st_size,
            page_count=total_pages, embedded_charts=fig_no, backend="pymupdf+matplotlib",
            unicode_font_used=use_u, warnings=warnings, rendered_formulas=rendered_formulas,
            generated_charts=generated_charts, appended_pdfs=appended_pdfs, appended_pages=appended_pages,
        )


def export_chat_report(
    markdown_text: str,
    export_dir: Union[str, Path],
    title: str = "GÖKBÖRÜ AI Analiz Raporu",
    subtitle: str = "",
    author: str = "GÖKBÖRÜ AI",
    charts: Optional[Sequence[Union[str, Path, Dict[str, str], PdfChartSpec]]] = None,
    chart_specs: Optional[Sequence[Dict[str, Any]]] = None,
    append_pdfs: Optional[Sequence[Union[str, Path, Dict[str, str], PdfAttachmentSpec]]] = None,
    insert_appendix_dividers: bool = True,
    allowed_image_roots: Optional[Sequence[Union[str, Path]]] = None,
) -> PdfBuildResult:
    target_dir = Path(export_dir).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    out_file = target_dir / f"{_slugify_turkish(title)}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    return PdfReportEngine(allowed_image_roots=allowed_image_roots).generate_pdf(
        markdown_text=markdown_text, output_path=out_file, title=title, subtitle=subtitle,
        author=author, charts=charts, chart_specs=chart_specs,
        append_pdfs=append_pdfs, insert_appendix_dividers=insert_appendix_dividers,
    )


def _disp(expr: str) -> str:
    return OPEN_DISP_B + expr + CLOSE_DISP_B


def _inl(expr: str) -> str:
    return OPEN_INL_P + expr + CLOSE_INL_P


def _run_self_tests() -> None:
    with tempfile.TemporaryDirectory(prefix="gokboru_pdf_v6_") as tmp:
        td = Path(tmp)
        solow_json = (
            '{"type":"function","title":"Solow Kararlı Durum ve Başabaş Noktası",'
            '"xlabel":"İşçi Başına Sermaye (k)","ylabel":"Çıktı ve Yatırım","x_range":[0.05,14.0],'
            '"params":{"alpha":0.4,"beta":0.35,"tau":0.15,"delta":0.05,"gamma":0.03},'
            '"curves":[{"label":"y = k^α","expr":"k**alpha"},{"label":"(1-τ)βk^α","expr":"(1-tau)*beta*(k**alpha)"},'
            '{"label":"Başabaş (δ+γ)k","expr":"(delta+gamma)*k","style":"--"}],'
            '"vlines":[{"x":8.95}],"annotations":[{"x":8.95,"y":0.716,"label":"k* (Kararlı Durum)"}]}'
        )
        solow_md = (
            "## Solow Büyüme Modelinin Temel Denklemi\n\n"
            f"Üretim fonksiyonu {_disp(r'Y=K^{\alpha}\,(AL)^{1-\alpha},\qquad 0<\alpha<1')} olsun. "
            f"Tasarruf {_inl(r'\beta')}, vergi {_inl(r'\tau')}, amortisman {_inl(r'\delta')}, nüfus {_inl(r'\gamma')} ile gösterilsin.\n\n"
            f"{_disp(r'\dot K \;=\;(1-\tau)\,\beta\, Y\;-\;\delta K \tag{1}')}\n"
            f"{_inl(r'k \equiv \dfrac{K}{A L}')} ve {_inl(r'y \equiv \dfrac{Y}{A L}=k^{\alpha}')} ile:\n"
            f"{_disp(r'\dot k \;=\;(1-\tau)\,\beta\,k^{\alpha}\;-\;(\delta+\gamma)\,k \tag{2}')}\n"
            f"Kararlı durumda {_inl(r'\dot k=0')} koyarsak:\n"
            f"{_disp(r'\boxed{\;k^{*}=\left[\frac{(1-\tau)\,\beta}{\delta+\gamma}\right]^{\frac{1}{1-\alpha}}\;}\tag{3}')}\n\n"
            f"{MD_FENCE}chart\n{solow_json}\n{MD_FENCE}\n\n"
            f"| Parametre | Sembol | Değer |\n| :--- | :---: | :---: |\n| Sermaye Payı | {_inl(r'\alpha')} | 0.40 |\n| Vergi Oranı | {_inl(r'\tau')} | 0.15 |\n"
        )

        # TEST 1 & 2: Solow LaTeX + Chart JSON + Türkçe temiz dosya adı & 0 ham LaTeX sızıntısı
        res = export_chat_report(
            solow_md, td / "out", title='"Başabaş noktası formülünü LaTeX kesirli olarak',
            subtitle="GÖKBÖRÜ AI — Akademik PDF v6", author="Yunus Emre Kuşdil", allowed_image_roots=[td],
        )
        assert res.filename.startswith("basabas_noktasi_"), res.filename
        assert res.rendered_formulas >= 6 and res.generated_charts == 1 and res.embedded_charts == 1
        vdoc = fitz.open(res.output_path)
        txt = "\n".join(p.get_text("text") for p in vdoc)
        imgs = sum(len(p.get_images(full=True)) for p in vdoc)
        vdoc.close()
        assert imgs >= 6 and "Başabaş noktası" in txt and "Şekil 1" in txt and "(3)" in txt
        for bad in (r"\frac", r"\dfrac", r"\boxed", r"\tag", OPEN_DISP_B, OPEN_INL_P):
            assert bad not in txt, f"Ham LaTeX sızdı: {bad}"

        # TEST 3: Ekstra PDF Birleştirme + Ayırıcı + TOC
        ex = td / "ek_makale.pdf"
        ed = fitz.open()
        for n in (1, 2):
            ed.new_page().insert_text(fitz.Point(60, 80), f"Ek Makale Sayfa {n}")
        ed.save(str(ex))
        ed.close()
        mres = export_chat_report(
            "# Ana Rapor\n\nEk belge aşağıda yer alır.", td / "out", title="Birleşik Dosya",
            append_pdfs=[{"path": str(ex), "label": "TCMB Enflasyon Özeti"}], allowed_image_roots=[td],
        )
        assert mres.appended_pdfs == 1 and mres.appended_pages == 2 and mres.page_count == 4
        mdoc = fitz.open(mres.output_path)
        assert len(mdoc.get_toc()) >= 2 and "EK BELGE 1" in mdoc[1].get_text("text")
        mdoc.close()

        # TEST 4: İzinli dizin dışı ek PDF engeli
        sres = export_chat_report("# Güvenlik", td / "out", append_pdfs=["/etc/passwd"], allowed_image_roots=[td])
        assert sres.appended_pdfs == 0 and len(sres.warnings) >= 1

        # TEST 5: Harici chart_specs ile grafik üretimi
        cres = export_chat_report(
            "# Veri Özeti", td / "out",
            chart_specs=[{"type": "bar", "title": "Çeyreklik Büyüme", "labels": ["Q1", "Q2"], "values": [3.2, 4.1]}],
            allowed_image_roots=[td],
        )
        assert cres.generated_charts == 1 and cres.embedded_charts == 1

        # TEST 6: MultiModalRouter re-export kontrolü
        assert MultiModalRouter is not None and MediaRouteDecision is not None

        # TEST 7: Vektör SVG gömme (Markdown görseli + harici charts parametresi)
        svg_file = td / "edgeworth_test.svg"
        svg_file.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 420" width="640" height="420">'
            '<rect x="0" y="0" width="640" height="420" fill="#FFFFFF"/>'
            '<rect x="80" y="70" width="480" height="280" fill="none" stroke="#111827" stroke-width="2"/>'
            '<path d="M 80 350 C 220 260 400 160 560 70" fill="none" stroke="#047857" stroke-width="3"/>'
            '<text x="320" y="38" text-anchor="middle" font-size="16" fill="#111827">Edgeworth SVG Testi</text>'
            '</svg>',
            encoding="utf-8",
        )
        svg_res = export_chat_report(
            f"# Vektör Diyagram\n\n![Edgeworth Kutusu]({svg_file})\n",
            td / "out",
            title="SVG Gömme Testi",
            allowed_image_roots=[td],
        )
        assert svg_res.embedded_charts == 1 and not svg_res.warnings, svg_res.warnings
        sdoc = fitz.open(svg_res.output_path)
        assert len(sdoc) == 1 and len(sdoc[0].get_drawings()) >= 2 and "Edgeworth SVG Testi" in sdoc[0].get_text("text")
        sdoc.close()

        print(
            "PDF YENİLEME — PART 2B (pdf_engine.py — 300 DPI LATEX + GRAFİK + VEKTÖR SVG + EK PDF BİRLEŞTİRME) "
            f"TÜM TESTLER GEÇTİ (7/7)! [Formulas={res.rendered_formulas}, Charts={res.generated_charts}, MergedPages={mres.page_count}]"
        )


if __name__ == "__main__":
    _run_self_tests()
# === DOSYA SONU ===
