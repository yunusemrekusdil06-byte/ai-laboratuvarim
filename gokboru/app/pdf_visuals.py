from __future__ import annotations

import ast
import io
import json
import math
import re
import struct
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    HAS_MATPLOTLIB = True
except ImportError:
    plt = None  # type: ignore
    np = None  # type: ignore
    HAS_MATPLOTLIB = False

BS = chr(92)
DLR = chr(36)

# ---------------------------------------------------------------------------
# 1. AKADEMİK LATEX -> 300 DPI STIX GÖRSEL & UNICODE MOTORU
# ---------------------------------------------------------------------------

UNICODE_SYMBOLS: Dict[str, str] = {
    r"\alpha": "α", r"\beta": "β", r"\gamma": "γ", r"\delta": "δ",
    r"\epsilon": "ε", r"\varepsilon": "ε", r"\zeta": "ζ", r"\eta": "η",
    r"\theta": "θ", r"\lambda": "λ", r"\mu": "μ", r"\nu": "ν",
    r"\xi": "ξ", r"\pi": "π", r"\rho": "ρ", r"\sigma": "σ",
    r"\tau": "τ", r"\phi": "φ", r"\varphi": "φ", r"\chi": "χ",
    r"\psi": "ψ", r"\omega": "ω",
    r"\Gamma": "Γ", r"\Delta": "Δ", r"\Theta": "Θ", r"\Lambda": "Λ",
    r"\Pi": "Π", r"\Sigma": "Σ", r"\Phi": "Φ", r"\Psi": "Ψ", r"\Omega": "Ω",
    r"\equiv": "≡", r"\approx": "≈", r"\neq": "≠", r"\ne": "≠",
    r"\leq": "≤", r"\le": "≤", r"\geq": "≥", r"\ge": "≥",
    r"\pm": "±", r"\times": "×", r"\cdot": "·", r"\infty": "∞",
    r"\partial": "∂", r"\nabla": "∇", r"\sum": "∑", r"\prod": "∏",
    r"\int": "∫", r"\rightarrow": "→", r"\to": "→", r"\leftarrow": "←",
    r"\Rightarrow": "⇒", r"\implies": "⇒", r"\Leftrightarrow": "⇔",
    r"\iff": "⇔", r"\in": "∈", r"\notin": "∉", r"\subset": "⊂",
    r"\forall": "∀", r"\exists": "∃", r"\ldots": "…", r"\dots": "…",
    r"\cdots": "⋯",
}

COMPLEX_MATH_RE = re.compile(
    r"\\(?:frac|dfrac|tfrac|cfrac|sqrt|sum|int|prod|lim|dot|ddot|hat|bar|tilde|vec|"
    r"boxed|left|right|Big|big|overline|underline|begin|partial|nabla|infty|equiv)"
    r"|[\^_]"
)


@dataclass
class RenderedFormula:
    png_bytes: Optional[bytes]
    width_pt: float
    height_pt: float
    tag: str = ""
    boxed: bool = False
    fallback_text: str = ""


def _read_png_size(png_bytes: bytes) -> Tuple[int, int]:
    if len(png_bytes) >= 24 and png_bytes[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack(">II", png_bytes[16:24])
        return int(w), int(h)
    return 0, 0


def _extract_balanced_macro(expr: str, macro: str) -> Tuple[str, bool]:
    token = f"{BS}{macro}{{"
    idx = expr.find(token)
    if idx == -1:
        return expr, False
    start = idx + len(token)
    depth = 1
    pos = start
    while pos < len(expr) and depth > 0:
        if expr[pos] == "{" and (pos == 0 or expr[pos - 1] != BS):
            depth += 1
        elif expr[pos] == "}" and (pos == 0 or expr[pos - 1] != BS):
            depth -= 1
        pos += 1
    if depth != 0:
        return expr.replace(token, "", 1), True
    inner = expr[start : pos - 1]
    cleaned = (expr[:idx] + inner + expr[pos:]).strip()
    return cleaned, True


def _replace_text_macros(expr: str) -> str:
    out = expr
    for macro in ("text", "textbf", "textit", "operatorname"):
        pattern = re.compile(rf"\\{macro}\{{([^{{}}]*)\}}")
        while True:
            m = pattern.search(out)
            if not m:
                break
            inner = m.group(1).strip().replace(" ", BS + " ")
            out = out[: m.start()] + f"{BS}mathrm{{{inner}}}" + out[m.end() :]
    return out


def normalize_latex(raw_latex: str) -> Tuple[str, str, bool]:
    """
    LLM çıktılarını Matplotlib mathtext (STIX) uyumlu temiz LaTeX'e dönüştürür.
    Dönüş: (temiz_latex, denklem_etiketi, kutulu_mu)
    """
    s = (raw_latex or "").strip()
    delims = (
        (BS + "[", BS + "]"),
        (BS + "(", BS + ")"),
        (BS + DLR, BS + DLR),
        (DLR * 2, DLR * 2),
        (DLR, DLR),
    )
    for left, right in delims:
        if s.startswith(left) and s.endswith(right) and len(s) >= len(left) + len(right):
            s = s[len(left) : len(s) - len(right)].strip()
            break
    s = s.replace(BS + DLR, "")

    tag = ""
    tag_m = re.search(r"\\tag\*?\{([^}]+)\}", s)
    if tag_m:
        tag = tag_m.group(1).strip()
        s = re.sub(r"\\tag\*?\{[^}]+\}", "", s).strip()

    s, is_boxed = _extract_balanced_macro(s, "boxed")
    s = re.sub(r"\\(?:begin|end)\{(?:aligned|align\*?|equation\*?|gather\*?|split)\}", "", s)
    s = s.replace("&", " ")

    s = re.sub(r"\\(?:displaystyle|textstyle|scriptstyle|scriptscriptstyle)\b", "", s)
    s = re.sub(r"\\(?:dfrac|tfrac|cfrac)\b", r"\\frac", s)
    s = re.sub(r"\\(?:implies)\b", r"\\Rightarrow", s)
    s = re.sub(r"\\(?:iff)\b", r"\\Leftrightarrow", s)
    s = re.sub(r"\\(?:dots)\b", r"\\ldots", s)
    s = re.sub(r"\\qquad\b", r"\\quad\\quad ", s)
    s = re.sub(r"\\!", "", s)

    s = re.sub(r"\\(?:Biggl|biggl|Bigl|bigl)\s*([(|{]|\x5b)", r"\\left\1", s)
    s = re.sub(r"\\(?:Biggr|biggr|Bigr|bigr)\s*([)|}]|\x5d)", r"\\right\1", s)
    s = re.sub(r"\\(?:Bigg|bigg|Big|big)\s*([()|{}]|\x5b|\x5d)", r"\1", s)

    s = re.sub(r"\\(dot|ddot|hat|bar|tilde|vec)\s+([A-Za-z])", r"\\\1{\2}", s)
    s = _replace_text_macros(s)

    if len(re.findall(r"\\left\b", s)) != len(re.findall(r"\\right\b", s)):
        s = re.sub(r"\\(?:left|right)\s*", "", s)

    s = re.sub(r"(?<!\\)%", r"\\%", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s, tag, is_boxed


def latex_to_clean_unicode(raw_latex: str) -> str:
    s, tag, _ = normalize_latex(raw_latex)
    s = s.replace(r"\%", "%").replace(BS + DLR, "").replace(DLR, "").replace(BS + " ", " ")
    for _ in range(4):
        new_s = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"(\1)/(\2)", s)
        if new_s == s:
            break
        s = new_s
    s = re.sub(r"\\dot\{([A-Za-z])\}", lambda m: m.group(1) + "\u0307", s)
    s = re.sub(r"\\mathrm\{([^{}]*)\}", lambda m: m.group(1).replace(BS + " ", " "), s)
    for k, v in sorted(UNICODE_SYMBOLS.items(), key=lambda kv: -len(kv[0])):
        s = re.sub(re.escape(k) + r"(?![A-Za-z])", v, s)
    s = re.sub(r"\\(?:left|right|quad|,|;|:)\s*", " ", s)
    s = s.replace("^{", "^").replace("_{", "_").replace("{", "").replace("}", "")
    s = s.replace("-", "−")
    s = re.sub(r"\s+", " ", s).strip()
    return f"{s} ({tag})" if tag else s


def is_complex_inline_math(raw_latex: str) -> bool:
    s, _, is_boxed = normalize_latex(raw_latex)
    if not s:
        return False
    if is_boxed or COMPLEX_MATH_RE.search(s):
        return True
    return bool(re.search(r"\\|[A-Za-z]|[\^_=<>+\-*/]", s))


class LatexFormulaRenderer:
    """Matplotlib STIX mathtext motoru ile 300 DPI akademik denklem görseli üretir."""

    def __init__(self, dpi: int = 300) -> None:
        self.dpi = dpi
        self._cache: Dict[Tuple[str, float, bool], RenderedFormula] = {}

    def _render_single_try(
        self, lines: List[str], fontsize: float, color: Tuple[float, float, float], pad_inches: float = 0.03
    ) -> bytes:
        assert plt is not None
        fig = plt.figure(figsize=(0.01, 0.01), dpi=self.dpi)
        fig.patch.set_alpha(0.0)
        rc = {"mathtext.fontset": "stix", "font.family": "STIXGeneral"}
        with plt.rc_context(rc):
            n = len(lines)
            for idx, ln in enumerate(lines):
                y_pos = 1.0 - (idx + 0.5) / max(1, n)
                fig.text(
                    0.5,
                    y_pos,
                    f"{DLR}{ln}{DLR}",
                    fontsize=fontsize,
                    color=color,
                    ha="center",
                    va="center",
                )
            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=self.dpi, transparent=True, bbox_inches="tight", pad_inches=pad_inches)
        plt.close(fig)
        return buf.getvalue()

    def render(
        self,
        raw_latex: str,
        fontsize: float = 12.0,
        display: bool = True,
        color: Tuple[float, float, float] = (0.07, 0.13, 0.24),
    ) -> RenderedFormula:
        clean, tag, is_boxed = normalize_latex(raw_latex)
        cache_key = (f"{clean}||{tag}||{is_boxed}", round(fontsize, 2), display)
        if cache_key in self._cache:
            return self._cache[cache_key]

        fallback = latex_to_clean_unicode(raw_latex)
        if not HAS_MATPLOTLIB or not clean:
            res = RenderedFormula(None, 0.0, 0.0, tag=tag, boxed=is_boxed, fallback_text=fallback)
            self._cache[cache_key] = res
            return res

        raw_lines = [p.strip() for p in re.split(r"\\\\", clean) if p.strip()] or [clean]
        attempts = [
            raw_lines,
            [re.sub(r"\\(?:left|right|quad|,|;|:)\s*", " ", ln) for ln in raw_lines],
        ]
        png_bytes: Optional[bytes] = None
        for cand_lines in attempts:
            try:
                png_bytes = self._render_single_try(cand_lines, fontsize=fontsize, color=color, pad_inches=(0.03 if display else 0.012))
                break
            except Exception:
                continue

        if png_bytes:
            px_w, px_h = _read_png_size(png_bytes)
            pt_w = px_w * 72.0 / self.dpi
            pt_h = px_h * 72.0 / self.dpi
            res = RenderedFormula(png_bytes, pt_w, pt_h, tag=tag, boxed=is_boxed, fallback_text=fallback)
        else:
            res = RenderedFormula(None, 0.0, 0.0, tag=tag, boxed=is_boxed, fallback_text=fallback)

        self._cache[cache_key] = res
        return res


# ---------------------------------------------------------------------------
# 2. YAYIN KALİTESİNDE YERLEŞİK MATPLOTLIB GRAFİK MOTORU (ChartEngine)
# ---------------------------------------------------------------------------

CHART_PALETTE = ["#12213D", "#C29929", "#0F766E", "#B91C1C", "#4F46E5", "#64748B"]

SAFE_NP_FUNCS = {
    "sin": lambda x: np.sin(x),
    "cos": lambda x: np.cos(x),
    "tan": lambda x: np.tan(x),
    "exp": lambda x: np.exp(x),
    "log": lambda x: np.log(np.maximum(x, 1e-9)),
    "ln": lambda x: np.log(np.maximum(x, 1e-9)),
    "log10": lambda x: np.log10(np.maximum(x, 1e-9)),
    "sqrt": lambda x: np.sqrt(np.maximum(x, 0.0)),
    "abs": lambda x: np.abs(x),
    "min": lambda a, b: np.minimum(a, b),
    "max": lambda a, b: np.maximum(a, b),
}


def safe_eval_curve(expr: str, x_vals: Any, params: Optional[Dict[str, float]] = None) -> Any:
    tree = ast.parse(expr.replace("^", "**"), mode="eval")
    env: Dict[str, Any] = {
        "x": x_vals, "k": x_vals, "q": x_vals, "p": x_vals,
        "y": x_vals, "t": x_vals, "l": x_vals, "r": x_vals,
        "pi": math.pi, "e": math.e,
    }
    for pk, pv in (params or {}).items():
        if isinstance(pv, (int, float)) and not isinstance(pv, bool):
            env[str(pk)] = float(pv)

    def _eval(node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return float(node.value)
        if isinstance(node, ast.Name) and node.id in env:
            return env[node.id]
        if isinstance(node, ast.UnaryOp):
            val = _eval(node.operand)
            if isinstance(node.op, ast.UAdd):
                return +val
            if isinstance(node.op, ast.USub):
                return -val
        if isinstance(node, ast.BinOp):
            left, right = _eval(node.left), _eval(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                return left / right
            if isinstance(node.op, ast.Pow):
                return np.power(left, right)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in SAFE_NP_FUNCS:
            return SAFE_NP_FUNCS[node.func.id](*[_eval(a) for a in node.args])
        raise ValueError(f"İzin verilmeyen ifade: {ast.dump(node)}")

    res = _eval(tree)
    if np.ndim(res) == 0:
        return np.full_like(x_vals, float(res), dtype=float)
    return np.asarray(res, dtype=float)


class ChartEngine:
    """
    Markdown chart JSON bloklarından 240 DPI yayın kalitesinde PNG grafik üretir.
    Türler: function (iktisadi/matematiksel eğriler), line, bar, scatter.
    """

    def __init__(self, dpi: int = 240) -> None:
        self.dpi = dpi

    def render_from_spec(self, spec: Dict[str, Any], out_path: Path) -> Tuple[Path, str]:
        if not HAS_MATPLOTLIB or plt is None or np is None:
            raise RuntimeError("Grafik çizimi için matplotlib ve numpy kurulu olmalıdır.")

        ctype = str(spec.get("type", "line")).lower().strip()
        title = str(spec.get("title", "")).strip()
        xlabel = str(spec.get("xlabel", "")).strip()
        ylabel = str(spec.get("ylabel", "")).strip()
        caption = str(spec.get("caption") or title or "Analitik Grafik").strip()

        rc = {
            "font.family": "DejaVu Sans",
            "axes.edgecolor": "#CBD5E1",
            "axes.linewidth": 0.9,
            "grid.color": "#E2E8F0",
            "grid.linestyle": "--",
            "grid.linewidth": 0.7,
        }
        with plt.rc_context(rc):
            fig, ax = plt.subplots(figsize=(6.8, 3.9), dpi=self.dpi)
            fig.patch.set_facecolor("#FFFFFF")
            ax.set_facecolor("#FAFBFD")

            if ctype == "function":
                xr = spec.get("x_range") or [0.05, 10.0]
                x_vals = np.linspace(float(xr[0]), float(xr[1]), 320)
                params = spec.get("params") if isinstance(spec.get("params"), dict) else {}
                for idx, curve in enumerate(spec.get("curves") or []):
                    y_vals = safe_eval_curve(str(curve["expr"]), x_vals, params=params)
                    col = str(curve.get("color") or CHART_PALETTE[idx % len(CHART_PALETTE)])
                    ax.plot(
                        x_vals, y_vals,
                        label=str(curve.get("label") or f"Eğri {idx + 1}"),
                        color=col,
                        linestyle=str(curve.get("style", "-")),
                        linewidth=float(curve.get("width", 2.2)),
                    )

            elif ctype == "line":
                x_raw = spec.get("x") or spec.get("labels") or []
                series = spec.get("series") or []
                if not series and isinstance(spec.get("y"), list):
                    series = [{"label": ylabel or "Değer", "values": spec["y"]}]
                for idx, s_item in enumerate(series):
                    vals = [float(v) for v in (s_item.get("values") or [])]
                    xs = x_raw if len(x_raw) == len(vals) else list(range(1, len(vals) + 1))
                    col = str(s_item.get("color") or CHART_PALETTE[idx % len(CHART_PALETTE)])
                    ax.plot(
                        xs, vals, marker="o", markersize=4.5, linewidth=2.1,
                        color=col, label=str(s_item.get("label") or f"Seri {idx + 1}"),
                    )

            elif ctype == "bar":
                labels = [str(x) for x in (spec.get("labels") or spec.get("x") or [])]
                series = spec.get("series") or []
                if not series and isinstance(spec.get("values"), list):
                    series = [{"label": ylabel or "Değer", "values": spec["values"]}]
                n_ser = max(1, len(series))
                x_pos = np.arange(len(labels))
                bw = 0.72 / n_ser
                for idx, s_item in enumerate(series):
                    vals = [float(v) for v in (s_item.get("values") or [])]
                    offset = (idx - (n_ser - 1) / 2.0) * bw
                    col = str(s_item.get("color") or CHART_PALETTE[idx % len(CHART_PALETTE)])
                    bars = ax.bar(x_pos + offset, vals, width=bw * 0.92, color=col, label=str(s_item.get("label") or ""))
                    for b in bars:
                        h = b.get_height()
                        ax.text(b.get_x() + b.get_width() / 2.0, h, f"{h:g}", ha="center", va="bottom", fontsize=7.5, color="#334155")
                ax.set_xticks(x_pos)
                ax.set_xticklabels(labels, fontsize=8.5)

            elif ctype == "scatter":
                xs = np.asarray([float(v) for v in (spec.get("x") or [])], dtype=float)
                ys = np.asarray([float(v) for v in (spec.get("y") or [])], dtype=float)
                ax.scatter(xs, ys, color=CHART_PALETTE[0], s=36, alpha=0.85, edgecolors="#FFFFFF", linewidth=0.5, label=str(spec.get("label") or "Gözlem"))
                if spec.get("trendline") and len(xs) >= 2:
                    slope, intercept = np.polyfit(xs, ys, 1)
                    x_line = np.linspace(float(xs.min()), float(xs.max()), 100)
                    y_pred = slope * xs + intercept
                    ss_res = float(np.sum((ys - y_pred) ** 2))
                    ss_tot = float(np.sum((ys - np.mean(ys)) ** 2)) or 1.0
                    r2 = 1.0 - ss_res / ss_tot
                    ax.plot(x_line, slope * x_line + intercept, color=CHART_PALETTE[1], linestyle="--", linewidth=1.8, label=f"EKK Doğrusu (R²={r2:.2f})")
            else:
                raise ValueError(f"Desteklenmeyen grafik türü: {ctype}")

            for vl in spec.get("vlines") or []:
                ax.axvline(float(vl["x"]), color=str(vl.get("color", "#64748B")), linestyle=":", linewidth=1.2)
            for hl in spec.get("hlines") or []:
                ax.axhline(float(hl["y"]), color=str(hl.get("color", "#64748B")), linestyle=":", linewidth=1.2)
            for ann in spec.get("annotations") or []:
                ax_x, ax_y = float(ann["x"]), float(ann["y"])
                ax.scatter([ax_x], [ax_y], color="#B91C1C", s=46, zorder=6)
                ax.annotate(
                    str(ann.get("label", "")),
                    xy=(ax_x, ax_y), xytext=(10, 12), textcoords="offset points",
                    fontsize=8.2, fontweight="bold", color="#12213D",
                    bbox={"boxstyle": "round,pad=0.28", "facecolor": "#FEF9E7", "edgecolor": "#C29929", "linewidth": 0.9},
                    arrowprops={"arrowstyle": "->", "color": "#B91C1C", "lw": 1.0},
                )

            if title:
                ax.set_title(title, fontsize=11.0, fontweight="bold", color="#12213D", pad=10)
            if xlabel:
                ax.set_xlabel(xlabel, fontsize=9.2, color="#334155")
            if ylabel:
                ax.set_ylabel(ylabel, fontsize=9.2, color="#334155")
            ax.grid(True, alpha=0.85)
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            _, leg_labels = ax.get_legend_handles_labels()
            if any(leg_labels):
                ax.legend(frameon=True, facecolor="#FFFFFF", edgecolor="#E2E8F0", fontsize=8.3, loc="best")

            out_path.parent.mkdir(parents=True, exist_ok=True)
            fig.tight_layout()
            fig.savefig(str(out_path), dpi=self.dpi, facecolor=fig.get_facecolor())
            plt.close(fig)

        return out_path, caption


def parse_chart_block_json(raw_block: str) -> Optional[Dict[str, Any]]:
    try:
        data = json.loads(raw_block.strip())
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        return None


def _disp(expr: str) -> str:
    return BS + "[" + expr + BS + "]"


def _inl(expr: str) -> str:
    return BS + "(" + expr + BS + ")"


def _run_self_tests() -> None:
    assert HAS_MATPLOTLIB, "matplotlib kurulu değil! Kurulum: pip install matplotlib numpy"

    # TEST 1: normalize_latex
    c1, t1, b1 = normalize_latex(_disp(r"\boxed{\;k^{*}=\left[\frac{(1-\tau)\,\beta}{\delta+\gamma}\right]^{\frac{1}{1-\alpha}}\;}\tag{3}"))
    assert t1 == "3" and b1 is True and r"\boxed" not in c1 and r"\tag" not in c1

    c2, t2, _ = normalize_latex(_disp(r"\dot K \;=\;(1-\tau)\,\beta\, Y\;-\;\delta K \tag{1}"))
    assert t2 == "1" and r"\dot{K}" in c2

    # TEST 2: Solow denklemleri -> 300 DPI STIX PNG
    renderer = LatexFormulaRenderer(dpi=300)
    solow_formulas = [
        _disp(r"Y=K^{\alpha}\,(AL)^{1-\alpha},\qquad 0<\alpha<1"),
        _disp(r"\dot K \;=\;(1-\tau)\,\beta\, Y\;-\;\delta K \tag{1}"),
        _disp(r"\dot k \;=\;(1-\tau)\,\beta\,k^{\alpha}\;-\;(\delta+\gamma)\,k \tag{2}"),
        _disp(r"\boxed{\;k^{*}=\left[\frac{(1-\tau)\,\beta}{\delta+\gamma}\right]^{\frac{1}{1-\alpha}}\;}\tag{3}"),
        _inl(r"\displaystyle k^{*}=\Bigl[\frac{(1-\tau)\beta}{\delta+\gamma}\Bigr]^{1/(1-\alpha)}"),
        _inl(r"k \equiv \dfrac{K}{A L}"),
    ]
    for f in solow_formulas:
        rf = renderer.render(f, fontsize=12.0, display=True)
        assert rf.png_bytes is not None and len(rf.png_bytes) > 800, f"LaTeX render başarısız: {f}"
        assert rf.width_pt > 10.0 and rf.height_pt > 6.0

    # TEST 3: Satır içi basit Unicode + karmaşık PNG ayrımı
    assert is_complex_inline_math(_inl(r"\alpha")) is True and is_complex_inline_math(_inl("42")) is False
    assert latex_to_clean_unicode(_inl(r"(1-\tau)\beta")) == "(1−τ)β"
    assert is_complex_inline_math(_inl(r"k \equiv \dfrac{K}{AL}")) is True

    # TEST 4: ChartEngine — Solow Kararlı Durum & Başabaş Noktası Grafiği
    with tempfile.TemporaryDirectory(prefix="gokboru_pdf_vis_") as tmp:
        ce = ChartEngine(dpi=240)
        solow_png = Path(tmp) / "solow_denge.png"
        solow_spec = {
            "type": "function",
            "title": "Solow Büyüme Modeli: Kararlı Durum ve Başabaş Noktası",
            "xlabel": "İşçi Başına Sermaye (k)",
            "ylabel": "Çıktı ve Yatırım",
            "x_range": [0.05, 14.0],
            "params": {"alpha": 0.4, "beta": 0.35, "tau": 0.15, "delta": 0.05, "gamma": 0.03},
            "curves": [
                {"label": "Üretim: y = k^α", "expr": "k**alpha"},
                {"label": "Yatırım: (1-τ)β·k^α", "expr": "(1-tau)*beta*(k**alpha)"},
                {"label": "Başabaş: (δ+γ)k", "expr": "(delta+gamma)*k", "style": "--"},
            ],
            "vlines": [{"x": 8.95}],
            "annotations": [{"x": 8.95, "y": 0.716, "label": "k* (Başabaş / Kararlı Durum)"}],
        }
        out_p, cap = ce.render_from_spec(solow_spec, solow_png)
        assert out_p.exists() and out_p.stat().st_size > 10000 and "Solow" in cap

        # TEST 5: EKK Trend Çizgisi + AST Güvenliği
        ols_png = Path(tmp) / "ols.png"
        ce.render_from_spec(
            {"type": "scatter", "title": "Enflasyon vs Faiz", "x": [10, 20, 30, 40], "y": [14, 24, 33, 45], "trendline": True},
            ols_png,
        )
        assert ols_png.exists() and ols_png.stat().st_size > 8000

        blocked = False
        try:
            safe_eval_curve("__import__('os').system('echo hack')", np.array([1.0, 2.0]))
        except ValueError:
            blocked = True
        assert blocked is True, "AST güvenlik engeli çalışmadı!"

    print("PDF YENİLEME — PART 1 (pdf_visuals.py — 300 DPI STIX LATEX + MATPLOTLIB CHART ENGINE) TÜM TESTLER GEÇTİ (5/5)!")


if __name__ == "__main__":
    _run_self_tests()
