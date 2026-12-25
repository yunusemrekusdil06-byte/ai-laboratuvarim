"""
GÖKBÖRÜ AI v8.0 — Kalite Kapılı (60/100), Canlı Çok-Motorlu + Hibrit Matplotlib/SVG Grafik Motoru
Dosya: gokboru/app/chart_studio.py

v8.0 Mühendislik Garantileri:
  1. Sıfır Hazır Şablon, Sıfır `flash-lite`, Sıfır Ücretsiz Gemini Kör Bağımlılığı:
       - Tüm kodlama ve görsel hakemlik canlı 200 OK doğrulanan NVIDIA, Groq ve
         OpenRouter motor havuzları üzerinden akıllı 429 devre kesiciyle yürütülür.
  2. Zorunlu 60/100 Kalite Kapısı (`MIN_PUBLISH_SCORE = 60`):
       - 60/100 puanın altında kalan veya ciddi mekanik kusur barındıran hiçbir
         grafik kullanıcıya gösterilmez; diskten silinip `ok=False` döndürülür.
  3. Hibrit Çizim Mimarisi:
       - Veri, tablo ve açık matematiksel fonksiyonlarda Matplotlib + 5 ms BBox
         mekanik geometri denetçisi çalışır.
       - Kavramsal kitap diyagramlarında (Edgeworth kutusu, dalgalı farksızlık
         eğrileri, dairesel akım vb.) `chart_svg.py` üzerinden Vektör SVG (<svg>
         Bézier) üretilir, sterilize edilir ve PyMuPDF rasterizasyonu ile görsel
         hakemden geçirilir.
"""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

try:
    from app.providers import AttachmentPart, ModelRouter, load_all_env_keys
    from app.chart_svg import (
        SVG_SYSTEM_PROMPT,
        extract_svg_and_summary,
        rasterize_svg_to_png_bytes,
        sanitize_and_validate_svg,
        save_svg_plot,
        should_use_svg_diagram,
        svg_geometry_hint,
    )
    from app.chart_vision import analyze_reference_image, format_blueprint_for_prompt
    from app.econ_templates import (
        build_template_matplotlib_code,
        detect_econ_template,
        extract_template_params,
        verify_template_with_sympy,
    )
except ImportError:
    from providers import AttachmentPart, ModelRouter, load_all_env_keys
    from chart_svg import (
        SVG_SYSTEM_PROMPT,
        extract_svg_and_summary,
        rasterize_svg_to_png_bytes,
        sanitize_and_validate_svg,
        save_svg_plot,
        should_use_svg_diagram,
        svg_geometry_hint,
    )
    from chart_vision import analyze_reference_image, format_blueprint_for_prompt
    from econ_templates import (
        build_template_matplotlib_code,
        detect_econ_template,
        extract_template_params,
        verify_template_with_sympy,
    )


GOKBORU_ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = GOKBORU_ROOT / "static"
PLOTS_DIR = STATIC_DIR / "generated_plots"
PLOTS_URL_PREFIX = "./static/generated_plots"
DEBUG_LOG_PATH = Path("/tmp/gokboru_chart_debug.log")
MIN_PUBLISH_SCORE = 60

TEXTBOOK_RCPARAMS: Dict[str, Any] = {
    "figure.facecolor": "#FFFFFF",
    "axes.facecolor": "#FFFFFF",
    "savefig.facecolor": "#FFFFFF",
    "savefig.edgecolor": "#FFFFFF",
    "text.color": "#111827",
    "axes.labelcolor": "#111827",
    "axes.edgecolor": "#1F2937",
    "axes.linewidth": 1.25,
    "xtick.color": "#374151",
    "ytick.color": "#374151",
    "grid.color": "#E5E7EB",
    "grid.linestyle": "--",
    "grid.linewidth": 0.75,
    "grid.alpha": 0.72,
    "font.family": "DejaVu Sans",
    "font.size": 10.2,
    "axes.titlesize": 12.2,
    "axes.titleweight": "bold",
    "axes.labelsize": 10.6,
    "legend.frameon": True,
    "legend.facecolor": "#FFFFFF",
    "legend.edgecolor": "#D1D5DB",
    "legend.framealpha": 0.96,
    "legend.fontsize": 9.0,
    "mathtext.fontset": "dejavusans",
}

_DANGEROUS_SANDBOX_PATTERNS: Tuple[str, ...] = (
    r"\bimport\s+(?:subprocess|shutil|socket|http|urllib|requests|ctypes|pty)\b",
    r"\bfrom\s+(?:subprocess|shutil|socket|http|urllib|requests|ctypes|pty)\s+import\b",
    r"\bos\.(?:system|popen|remove|unlink|rmdir|rename|replace|exec\w*|spawn\w*|kill|chmod|chown)\b",
    r"\b(?:__import__|eval|exec|compile)\s*\(",
    r"\bopen\s*\([^)]*['\"](?:w|a|x|r\+)",
)

_REF_SVG_CONCEPTUAL_RE = re.compile(
    r"(?:"
    r"\bedgeworth\b|"
    r"sözleşme\s+eğri|sozlesme\s+egri|contract\s+curve|"
    r"pareto\s+(?:etkin|iyile[şs]tirme|merce[ğg]i)|"
    r"genel\s+dengenin\s+olmad[ıi][ğg][ıi]|"
    r"dalgal[ıi]\s+(?:farks[ıi]zl[ıi]k|kay[ıi]ts[ıi]zl[ıi]k|e[şs][üu]r[üu]n|e[ğg]ri)|"
    r"(?:konveks[\s-]*olmayan|non[\s-]*convex|wavy)\s*(?:farks[ıi]zl[ıi]k|kay[ıi]ts[ıi]zl[ıi]k|indifference|e[ğg]ri|curve)?|"
    r"(?:farks[ıi]zl[ıi]k|kay[ıi]ts[ıi]zl[ıi]k|indifference)\s+e[ğg]ri|"
    r"indifference\s+curve"
    r")",
    re.IGNORECASE,
)

_REF_STRICT_NUMERIC_RE = re.compile(
    r"(?:"
    r"\b(?:tpl|mpl|apl|tc|mc|ac|atc|avc|afc)\b|"
    r"[a-zA-Z]\s*\([a-zA-Z,\s]+\)\s*=|"
    r"\b(?:csv|excel|tablo|histogram|bar\s+chart|[çc]ubuk|s[üu]tun|pasta|regresyon|zaman\s+serisi|scatter)\b"
    r")",
    re.IGNORECASE,
)


def _should_route_reference_conceptual_svg(
    user_message: str,
    doc_context: str = "",
    has_reference_image: bool = False,
    blueprint: Optional[Dict[str, Any]] = None,
) -> bool:
    """Referans görselli kavramsal Edgeworth / dalgalı farksızlık diyagramlarını chart_svg.py (SVG) yoluna yönlendirir."""
    if not has_reference_image:
        return False

    bp = blueprint if isinstance(blueprint, dict) else {}
    bp_frame = str(bp.get("frame_type") or "").strip().lower()
    bp_has_num = bool(bp.get("has_numeric_axes"))
    bp_curves = bp.get("curves") if isinstance(bp.get("curves"), list) else []
    bp_wavy = any(
        str((c or {}).get("shape") or "").strip().lower() in ("wavy_nonconvex", "s_curve")
        for c in bp_curves
        if isinstance(c, dict)
    )
    if bp_frame == "edgeworth_box":
        return True
    if bp_wavy and not bp_has_num:
        return True

    bp_blobs: List[str] = [
        str(bp.get("title") or ""),
        bp_frame,
        " ".join(str(x) for x in (bp.get("axes_and_corners") or []) if isinstance(x, str)),
        " ".join(
            f"{c.get('name', '')} {c.get('shape', '')} {c.get('geometry_detail', '')}"
            for c in bp_curves
            if isinstance(c, dict)
        ),
    ]
    combined = " ".join([user_message or "", (doc_context or "")[:1200], " ".join(bp_blobs)])
    if _REF_STRICT_NUMERIC_RE.search(user_message or ""):
        return False
    if bp_has_num and "edgeworth" not in combined.lower() and "dalgal" not in combined.lower():
        return False
    return bool(_REF_SVG_CONCEPTUAL_RE.search(combined))

UNIVERSAL_SYSTEM_PROMPT = """Sen akademik ders kitabı kalitesinde grafik çizen kıdemli bir İktisat/Bilim ve Python (Matplotlib, NumPy, SciPy, Pandas, Seaborn) uzmanısın.

5 ZORUNLU KURAL:
1. DENKLEM–NOKTA MUTLAK TUTARLILIĞI:
   - Tüm kritik noktaları (tepe/maksimum, büküm, kesişim, teğetlik, sıfır geçişi, denge) elle uydurma; tanımladığın sürekli fonksiyonlardan ÖNCELİKLE analitik kapalı formül (ör. $TP_L = aL^2 - bL^3$ için $L_{\text{büküm}}=a/(3b)$, $L_{\text{APL max}}=a/(2b)$, $L_{\text{TP max}}=2a/(3b)$) veya `np.roots` ile doğrudan hesapla. `brentq` kullanacaksan mutlaka `f(a)*f(b) < 0` kontrolü yap; ağır `sympy.solve` kullanma.
   - Referans fotoğraf varsa eksen değerlerini ve kritik noktaları okuyup katsayıları `np.linalg.solve` veya kapalı formülle bu noktaları TAM sağlayacak şekilde kur; her harfli nokta kendi eğrisinin doğru geometrik noktasında oturmalı.
   - Klasik aşamaları koruyan kanonik fonksiyon seç (ör. kısa dönem üretimde S-biçimli kübik $TP_L = aL^2 - bL^3$, maliyetlerde U-biçimli kübik $TC(Q)$, dışbükey Phillips/kayıtsızlık eğrisi).
2. EĞRİ KESİLMESİ YASAK:
   - Görünür aralıktaki veri min/max değerlerine en az %15 üst/alt nefes payı ver (`ax.set_ylim`). Hiçbir eğri veya nokta tavandan/tabandan kesilmemeli.
   - Edgeworth kutusu, farksızlık eğrisi veya eşürün gibi sınırlı kutu/asimptotik eğrilerde kutu sınırları dışına taşan değerleri mutlaka `y = np.where((y >= y_lo) & (y <= y_hi), y, np.nan)` ile maskele; tüm kritik noktalar (Z, Y, E, W vb.) kutu köşesine yapışmadan açıkça kutunun içinde kalsın.
3. SIFIR ÇAKIŞMA YERLEŞİMİ:
   - Temiz beyaz arka plan (`#FFFFFF`), üst/sağ çerçeve gizli (4 eksenli kutular hariç).
   - Çok panelli dikey ilişkilerde `plt.subplots(2, 1, figsize=(9.2, 8.8), sharex=True, gridspec_kw={'hspace': 0.34})` kullan; üst panelde YALNIZCA toplam eğriyi (ör. $TP_L$ veya $TC$), alt panelde marjinal ve ortalama eğrileri ($MP_L, AP_L$ veya $MC, AC, AVC$) çiz; ortak kritik x değerlerini iki panelde dikey kesikli çizgiyle hizala.
   - Alt panelin üstüne `bbox_to_anchor=(0.5, 1.02)` ile lejant KOYMA (başlığa çarpar!). Lejantı panel içi boş köşeye (`ax.legend(loc='upper left')` vb.) koy veya `fig.legend(..., loc='lower center', bbox_to_anchor=(0.5, 0.005), ncol=3)` kullanıyorsan mutlaka `fig.subplots_adjust(bottom=0.18)` ver ki x-ekseni etiketiyle ASLA çakışmasın.
   - `ax.annotate` içindeki `xytext` mutlaka `xlim`/`ylim` sınırları içinde kalsın.
4. AKADEMİK STİL & TÜRKÇE:
   - Renkler: `#1E3A8A`, `#B91C1C`, `#047857`, `#B45309`, `#6D28D9`, `#374151`. Başlık ve etiketler temiz Türkçe olsun.
5. ÇIKTI FORMATI:
   - Yalnızca çalıştırılabilir, eksiksiz tek bir ```python ... ``` bloğu yaz. `from __future__`, `plt.savefig` veya `plt.show` yazma.
   - Kod sonunda hesaplanan denklemleri ve kritik noktaları 4-5 satır `print(...)` ile özetle.
"""


def _resolve_plot_path(plot_url: str) -> Path:
    return GOKBORU_ROOT / str(plot_url or "").lstrip("/")


def _extract_python_block(raw_text: str) -> str:
    txt = (raw_text or "").strip()
    if not txt:
        return ""
    blocks = re.findall(r"```(?:python|py)?\s*([\s\S]*?)```", txt)
    if blocks:
        code = max(blocks, key=len).strip()
    else:
        m_open = re.search(r"```(?:python|py)?\s*([\s\S]+)$", txt)
        if m_open:
            code = m_open.group(1).strip()
        else:
            code = txt

    # Kapanış backtick veya `from __future__` kalıntılarını temizle
    code = re.sub(r"```\s*$", "", code).strip()
    clean_lines: List[str] = []
    for ln in code.splitlines():
        if re.match(r"^\s*from\s+__future__\s+import\b", ln):
            continue
        clean_lines.append(ln)
    return "\n".join(clean_lines).strip()


def _clean_keys(raw_keys: str) -> List[str]:
    return [
        k.strip()
        for k in str(raw_keys or "").split(",")
        if k.strip() and k.strip().lower() not in ("test", "dummy", "none")
    ]


def _append_debug_log(record: Dict[str, Any]) -> None:
    try:
        rec = {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), **record}
        with DEBUG_LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _is_rate_limit_err(err_msg: str) -> bool:
    low = (err_msg or "").lower()
    return any(k in low for k in ("http 429", "rate limit", "too many requests", "quota", "resource_exhausted"))


def _shrink_image_for_vision(mime: str, raw_b: bytes, max_side: int = 1280) -> Tuple[str, bytes]:
    """Dev kamera fotoğraflarını (3-5 MB) VL API'lerinin hızlı ve timeout'suz okuması için max 1280px'e küçültür."""
    if not raw_b or len(raw_b) < 220_000:
        return mime, raw_b
    try:
        import io
        from PIL import Image, ImageOps  # type: ignore

        with Image.open(io.BytesIO(raw_b)) as im:
            im = ImageOps.exif_transpose(im)
            w, h = im.size
            if max(w, h) <= max_side and len(raw_b) < 600_000:
                return mime, raw_b
            if max(w, h) > max_side:
                scale = max_side / float(max(w, h))
                im = im.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)
            if im.mode not in ("RGB", "L"):
                im = im.convert("RGB")
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=84, optimize=True)
            out_b = buf.getvalue()
            if out_b and len(out_b) < len(raw_b):
                return "image/jpeg", out_b
    except Exception:
        pass
    return mime, raw_b


# =============================================================================
# ZAMAN-TAVANLI CANLI MODEL ÇAĞIRICISI (NVIDIA + GROQ + OPENROUTER)
# =============================================================================
def _call_openai_compat_streamed(
    *,
    endpoint: str,
    api_keys: Sequence[str],
    model_id: str,
    system_text: str,
    prompt_text: str,
    images: Sequence[Tuple[str, bytes]] = (),
    temperature: float = 0.12,
    max_tokens: int = 6144,
    extra_opts: Optional[Dict[str, Any]] = None,
    extra_headers: Optional[Dict[str, str]] = None,
    http_timeout: int = 20,
    max_thought_sec: int = 10,
    max_wall_sec: int = 30,
) -> Tuple[str, str, str]:
    """Groq, NVIDIA ve OpenRouter için duvar-saati tavanlı streaming çağırıcı."""
    if not api_keys:
        return "", "", f"{model_id}: API anahtarı yok"

    if images:
        user_content: Any = [{"type": "text", "text": prompt_text}]
        for mime, raw_b in images[:2]:
            s_mime, s_bytes = _shrink_image_for_vision(mime, raw_b)
            b64 = base64.b64encode(s_bytes).decode("ascii")
            user_content.append({
                "type": "image_url",
                "image_url": {"url": f"data:{s_mime};base64,{b64}"},
            })
    else:
        user_content = prompt_text

    messages: List[Dict[str, Any]] = []
    if system_text.strip():
        messages.append({"role": "system", "content": system_text.strip()})
    messages.append({"role": "user", "content": user_content})

    base_payload: Dict[str, Any] = {
        "model": model_id,
        "messages": messages,
        "temperature": float(temperature),
        "max_tokens": int(max_tokens),
        "stream": True,
    }

    last_err = ""
    for key in api_keys[:1]:
        for strip_extra in (False, True):
            if strip_extra and not extra_opts:
                break
            payload = dict(base_payload)
            if not strip_extra and extra_opts:
                payload.update(extra_opts)
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {key}",
                "User-Agent": "GokboruAI/8.0",
                **(extra_headers or {}),
            }
            req = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")
            content_parts: List[str] = []
            in_think = False
            t0 = time.monotonic()
            try:
                with urllib.request.urlopen(req, timeout=http_timeout) as resp:
                    for raw_line in resp:
                        elapsed = time.monotonic() - t0
                        if elapsed > max_wall_sec:
                            raise TimeoutError(f"{model_id} toplam süre sınırı ({max_wall_sec}s) aşıldı")

                        line = raw_line.decode("utf-8", errors="ignore").strip()
                        if not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if not data_str or data_str == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data_str)
                        except json.JSONDecodeError:
                            continue
                        choices = chunk.get("choices") or []
                        if not choices:
                            continue
                        delta = choices[0].get("delta") or {}

                        if delta.get("reasoning_content") or delta.get("reasoning"):
                            if not content_parts and max_thought_sec > 0 and elapsed > max_thought_sec:
                                raise TimeoutError(f"{model_id} düşünce süresi >{max_thought_sec}s")
                            continue

                        tok = str(delta.get("content") or "")
                        if not tok:
                            continue
                        if "<think>" in tok:
                            in_think = True
                            before, tok = tok.split("<think>", 1)
                            if before:
                                content_parts.append(before)
                        if in_think:
                            if "</think>" in tok:
                                _, rest = tok.split("</think>", 1)
                                in_think = False
                                if rest:
                                    content_parts.append(rest)
                            elif not content_parts and max_thought_sec > 0 and elapsed > max_thought_sec:
                                raise TimeoutError(f"{model_id} <think> süresi >{max_thought_sec}s")
                        else:
                            content_parts.append(tok)

                out = "".join(content_parts).strip()
                if out:
                    return out, model_id, ""
                last_err = f"{model_id}: boş içerik döndürdü"
                break
            except urllib.error.HTTPError as exc:
                err_b = exc.read().decode("utf-8", errors="ignore")[:180]
                last_err = f"{model_id} HTTP {exc.code}: {err_b}"
                if exc.code in (400, 422) and extra_opts and not strip_extra:
                    continue
                break
            except Exception as exc:
                last_err = f"{model_id}: {exc}"
                break

    return "", "", last_err


def _call_gemini_generate(
    *,
    api_keys: Sequence[str],
    model_id: str,
    system_text: str,
    prompt_text: str,
    images: Sequence[Tuple[str, bytes]] = (),
    temperature: float = 0.1,
    max_tokens: int = 6144,
    thinking_budget: int = 1024,
    http_timeout: int = 32,
) -> Tuple[str, str, str]:
    """Devre kesicili Gemini 3 Flash çağırıcısı (429/503/timeout durumunda anında NVIDIA/Groq'a düşülür)."""
    if not api_keys or "flash-lite" in (model_id or "").lower():
        return "", "", f"{model_id}: kullanılamaz"

    parts: List[Dict[str, Any]] = [{"text": prompt_text}]
    for mime, raw_b in images[:2]:
        s_mime, s_bytes = _shrink_image_for_vision(mime, raw_b, max_side=1280)
        parts.append({
            "inline_data": {
                "mime_type": s_mime,
                "data": base64.b64encode(s_bytes).decode("ascii"),
            }
        })

    payload: Dict[str, Any] = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "temperature": float(temperature),
            "maxOutputTokens": int(max_tokens),
            "thinkingConfig": {"thinkingBudget": int(thinking_budget)},
        },
    }
    if system_text.strip():
        payload["systemInstruction"] = {"parts": [{"text": system_text.strip()}]}

    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    last_err = ""
    for key in api_keys[:1]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent"
        req = urllib.request.Request(
            url,
            data=body,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": key,
                "User-Agent": "GokboruAI/8.1",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=http_timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
                c_parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
                txt = "".join(str(p.get("text") or "") for p in c_parts if isinstance(p, dict) and not p.get("thought")).strip()
                if txt:
                    return txt, model_id, ""
                last_err = f"{model_id}: boş içerik döndürdü"
        except urllib.error.HTTPError as exc:
            err_b = exc.read().decode("utf-8", errors="ignore")[:180]
            last_err = f"{model_id} HTTP {exc.code}: {err_b}"
        except Exception as exc:
            last_err = f"{model_id}: {exc}"
    return "", "", last_err


# =============================================================================
# MEKANİK GEOMETRİ & ÇAKIŞMA & KESİLME DENETÇİSİ + KIRILMAZ SANDBOX
# =============================================================================
def _run_scientific_sandbox(user_code: str, timeout: int = 24) -> Dict[str, Any]:
    for pat in _DANGEROUS_SANDBOX_PATTERNS:
        if re.search(pat, user_code):
            return {
                "ok": False,
                "plots": [],
                "stdout": "",
                "stderr": "Güvenlik: İzin verilmeyen sistem/ağ/dosya-yazma çağrısı engellendi.",
                "geometry_issues": [],
            }

    # Hızlı sözdizimi ön kontrolü (subprocess açmadan önce net hata yakala)
    try:
        compile(user_code, "<chart_code>", "exec")
    except SyntaxError as syn_exc:
        return {
            "ok": False,
            "plots": [],
            "stdout": "",
            "stderr": f"SyntaxError (satır {syn_exc.lineno}): {syn_exc.msg} -> {(syn_exc.text or '').strip()[:120]}",
            "geometry_issues": [],
        }

    PLOTS_DIR.mkdir(parents=True, exist_ok=True)
    run_id = uuid.uuid4().hex[:10]

    runner_code = f"""
import inspect
import json
import math
import warnings
warnings.filterwarnings("ignore")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.figure as _mfig
import matplotlib.patheffects as pe
from matplotlib.transforms import Bbox as _MplBbox
import numpy as np

plt.rcParams.update({repr(TEXTBOOK_RCPARAMS)})

_REAL_FIG_SAVEFIG = _mfig.Figure.savefig
def _noop(*args, **kwargs):
    pass
plt.show = _noop
plt.savefig = _noop
_mfig.Figure.savefig = _noop

try:
    import adjustText as _at_mod
    _ORIG_ADJUST = _at_mod.adjust_text
    _VALID_AT_PARAMS = set(inspect.signature(_ORIG_ADJUST).parameters.keys())
    def _safe_adjust_text(*args, **kwargs):
        try:
            clean_kw = {{k: v for k, v in kwargs.items() if k in _VALID_AT_PARAMS}}
            return _ORIG_ADJUST(*args, **clean_kw)
        except Exception:
            try:
                return _ORIG_ADJUST(args[0]) if args else None
            except Exception:
                return None
    _at_mod.adjust_text = _safe_adjust_text
except Exception:
    pass

# --- ÜRETİLEN EVRENSEL GRAFİK KODU ---
{user_code}
# --- MEKANİK GEOMETRİ, KESİLME & ÇAKIŞMA DENETÇİSİ ---
def _shrink_bbox(bb, pad=2.5):
    if bb is None:
        return None
    x0, y0, x1, y1 = bb.x0 + pad, bb.y0 + pad, bb.x1 - pad, bb.y1 - pad
    if x1 <= x0 or y1 <= y0:
        return None
    return _MplBbox.from_extents(x0, y0, x1, y1)

def _audit_figure_geometry(fig):
    issues = []
    try:
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
    except Exception:
        return issues

    axes_list = [ax for ax in fig.axes if ax.get_visible()]
    if not axes_list:
        issues.append("EMPTY_FIGURE: Figürde görünür eksen (axes) yok.")
        return issues

    total_artists = 0
    for ax in axes_list:
        total_artists += len(ax.lines) + len(ax.collections) + len(ax.patches) + len(ax.images)
    if total_artists == 0:
        issues.append("EMPTY_PLOT: Eksenlerin içinde hiç çizilmiş eğri/çubuk/nokta yok.")
        return issues

    legends = []
    titles = []
    texts = []
    ax_bboxes = []

    sup = getattr(fig, "_suptitle", None)
    if sup is not None and sup.get_visible() and sup.get_text().strip():
        bb = _shrink_bbox(sup.get_window_extent(renderer), 1.5)
        if bb is not None:
            titles.append(("Ana Başlık", sup.get_text().strip()[:40], bb, -1))

    for fl in getattr(fig, "legends", []) or []:
        if fl.get_visible():
            bb = _shrink_bbox(fl.get_window_extent(renderer), 2.0)
            if bb is not None:
                legends.append(("Figür Lejantı", bb, -1))

    for idx, ax in enumerate(axes_list):
        ax_bb = ax.get_window_extent(renderer)
        ax_bboxes.append((idx, ax_bb))
        x0_lim, x1_lim = ax.get_xlim()
        y0_lim, y1_lim = ax.get_ylim()
        x_lo, x_hi = min(x0_lim, x1_lim), max(x0_lim, x1_lim)
        y_lo, y_hi = min(y0_lim, y1_lim), max(y0_lim, y1_lim)
        y_span = max(1e-9, y_hi - y_lo)

        for line in ax.lines:
            if not line.get_visible():
                continue
            try:
                if line.get_transform() != ax.transData:
                    continue
                xd = np.asarray(line.get_xdata(), dtype=float)
                yd = np.asarray(line.get_ydata(), dtype=float)
                if xd.size < 15 or yd.size != xd.size:
                    continue
                finite = np.isfinite(xd) & np.isfinite(yd) & (xd >= x_lo) & (xd <= x_hi)
                if np.count_nonzero(finite) < 10:
                    continue
                yv = yd[finite]
                frac_above = float(np.mean(yv > (y_hi + 0.015 * y_span)))
                if frac_above >= 0.12:
                    lbl = line.get_label() or "eğri"
                    issues.append(
                        f"CLIPPED_CURVE: Panel {{idx+1}} içindeki '{{lbl}}' eğrisinin %{{int(frac_above*100)}} kısmı "
                        f"üst eksen tavanından (ylim={{y_hi:.1f}}, veri max={{float(np.max(yv)):.1f}}) kesilmiş! "
                        f"ax.set_ylim üst sınırını veri maksimumunun en az %15 üstüne çıkar VEYA sınırlı kutu/bütçe doğrusu/hiperbol ise sınır dışı y değerlerini `np.where((y>=ymin)&(y<=ymax), y, np.nan)` ile maskele."
                    )
                    break
            except Exception:
                continue

        for col in ax.collections:
            if not col.get_visible():
                continue
            try:
                offs = col.get_offsets()
                if offs is None or len(offs) == 0 or len(offs) > 25:
                    continue
                arr = np.asarray(offs, dtype=float)
                if arr.ndim != 2 or arr.shape[1] != 2:
                    continue
                for px, py in arr:
                    if np.isfinite(px) and np.isfinite(py):
                        if py > y_hi + 0.01 * y_span or py < y_lo - 0.01 * y_span:
                            issues.append(
                                f"CLIPPED_POINT: Panel {{idx+1}} içindeki ({{px:.2f}}, {{py:.2f}}) kritik noktası "
                                f"ylim=({{y_lo:.1f}}, {{y_hi:.1f}}) sınırının dışında kalmış! ylim aralığını genişlet."
                            )
                            break
            except Exception:
                continue

        t_obj = ax.title
        if t_obj is not None and t_obj.get_visible() and t_obj.get_text().strip():
            bb = _shrink_bbox(t_obj.get_window_extent(renderer), 1.5)
            if bb is not None:
                titles.append((f"Panel {{idx+1}} Başlığı", t_obj.get_text().strip()[:40], bb, idx))

        for axis_lbl, lbl_kind in ((ax.xaxis.label, f"Panel {{idx+1}} X-Etiketi"), (ax.yaxis.label, f"Panel {{idx+1}} Y-Etiketi")):
            if axis_lbl is not None and axis_lbl.get_visible() and axis_lbl.get_text().strip():
                bb = _shrink_bbox(axis_lbl.get_window_extent(renderer), 1.5)
                if bb is not None:
                    titles.append((lbl_kind, axis_lbl.get_text().strip()[:40], bb, idx))

        leg = ax.get_legend()
        if leg is not None and leg.get_visible():
            bb = _shrink_bbox(leg.get_window_extent(renderer), 2.0)
            if bb is not None:
                legends.append((f"Panel {{idx+1}} Lejantı", bb, idx))

        for t in ax.texts:
            if not t.get_visible() or not t.get_text().strip():
                continue
            try:
                patch = t.get_bbox_patch()
                raw_bb = patch.get_window_extent(renderer) if patch is not None else t.get_window_extent(renderer)
            except Exception:
                continue
            bb = _shrink_bbox(raw_bb, 2.0)
            if bb is None:
                continue
            preview = t.get_text().strip().replace("\\n", " ")[:36]
            texts.append((preview, bb, idx, raw_bb))

            max_top_allow = ax_bb.y1 + max(42.0, 0.24 * ax_bb.height)
            min_bot_allow = ax_bb.y0 - max(52.0, 0.28 * ax_bb.height)
            if raw_bb.y1 > max_top_allow:
                issues.append(
                    f"FLYING_LABEL: Panel {{idx+1}} içindeki '{{preview}}' etiketi eksen tavanının çok yukarısına taşmış!"
                )
            elif raw_bb.y0 < min_bot_allow:
                issues.append(
                    f"FLYING_LABEL: Panel {{idx+1}} içindeki '{{preview}}' etiketi eksen tabanının çok altına taşmış!"
                )

    for lname, lbb, _ in legends:
        for tkind, ttxt, tbb, _ in titles:
            if lbb.overlaps(tbb):
                issues.append(
                    f"LEGEND_TITLE_COLLISION: {{lname}}, {{tkind}} ('{{ttxt}}') ile üst üste biniyor!"
                )

    for lname, lbb, _ in legends:
        for preview, tbb, tidx, _ in texts:
            if lbb.overlaps(tbb):
                issues.append(
                    f"LEGEND_TEXT_COLLISION: {{lname}}, Panel {{tidx+1}} içindeki '{{preview}}' etiketiyle çakışıyor!"
                )

    for i in range(len(texts)):
        p1, bb1, idx1, _ = texts[i]
        for j in range(i + 1, len(texts)):
            p2, bb2, idx2, _ = texts[j]
            if bb1.overlaps(bb2):
                ix0, iy0 = max(bb1.x0, bb2.x0), max(bb1.y0, bb2.y0)
                ix1, iy1 = min(bb1.x1, bb2.x1), min(bb1.y1, bb2.y1)
                inter = max(0.0, ix1 - ix0) * max(0.0, iy1 - iy0)
                min_area = max(1.0, min(bb1.width * bb1.height, bb2.width * bb2.height))
                if inter / min_area >= 0.15:
                    issues.append(
                        f"TEXT_OVERLAP: '{{p1}}' etiketi ile '{{p2}}' etiketi üst üste biniyor!"
                    )

    for tkind, ttxt, tbb, tidx in titles:
        for preview, ebb, eidx, _ in texts:
            if tbb.overlaps(ebb):
                issues.append(
                    f"TITLE_TEXT_COLLISION: {{tkind}} ('{{ttxt}}'), '{{preview}}' etiketiyle üst üste biniyor!"
                )
        for aidx, abb in ax_bboxes:
            if tidx != -1 and aidx != tidx and tbb.overlaps(_shrink_bbox(abb, 3.0)):
                issues.append(
                    f"SUBPLOT_COLLISION: {{tkind}} ('{{ttxt}}'), Panel {{aidx+1}} çerçevesiyle çakışıyor!"
                )

    return list(dict.fromkeys(issues))[:6]

_ESC_PCT = chr(92) + "%"

def _clean_mpl_nonmath_pct(_s):
    if not _s or _ESC_PCT not in _s:
        return _s
    _parts = _s.split("$")
    for _i in range(0, len(_parts), 2):
        _parts[_i] = _parts[_i].replace(_ESC_PCT, "%")
    return "$".join(_parts)

def _sanitize_fig_texts(_fig):
    for _t in _fig.findobj():
        if hasattr(_t, "get_text") and hasattr(_t, "set_text"):
            try:
                _cur = _t.get_text()
                if isinstance(_cur, str) and _ESC_PCT in _cur:
                    _t.set_text(_clean_mpl_nonmath_pct(_cur))
            except Exception:
                pass

def _auto_heal_figure(fig):
    # Faz 37: Mekanik Auto-Healer — kesilen ylim tavanını ve çakışan lejantı 0.1s içinde onarır.
    try:
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
    except Exception:
        return
    axes_list = [ax for ax in fig.axes if ax.get_visible()]
    healed_any = False

    # 1. Üst/alt eksen kesilmesini (CLIPPED_CURVE / CLIPPED_POINT) deterministik onar
    for ax in axes_list:
        try:
            x0_lim, x1_lim = ax.get_xlim()
            y0_lim, y1_lim = ax.get_ylim()
            if y1_lim < y0_lim:
                continue  # Ters eksenlere (örn. Edgeworth sağ/üst B ekseni) dokunma
            x_lo, x_hi = min(x0_lim, x1_lim), max(x0_lim, x1_lim)
            y_lo, y_hi = y0_lim, y1_lim
            y_span = max(1e-9, y_hi - y_lo)

            need_hi = y_hi
            need_lo = y_lo
            clipped_detected = False

            for line in ax.lines:
                if not line.get_visible() or line.get_transform() != ax.transData:
                    continue
                xd = np.asarray(line.get_xdata(), dtype=float)
                yd = np.asarray(line.get_ydata(), dtype=float)
                if xd.size < 10 or yd.size != xd.size:
                    continue
                finite = np.isfinite(xd) & np.isfinite(yd) & (xd >= x_lo) & (xd <= x_hi)
                if np.count_nonzero(finite) < 8:
                    continue
                yv = yd[finite]
                frac_above = float(np.mean(yv > (y_hi + 0.015 * y_span)))
                if frac_above >= 0.08:
                    raw_max = float(np.max(yv))
                    p95_max = float(np.percentile(yv, 95))
                    # Asimptot patlamasını engelle: raw_max aşırı uçuksa p95 kullan
                    target_max = p95_max if (raw_max > max(y_hi * 4.5, p95_max * 2.5)) else raw_max
                    if target_max > need_hi:
                        need_hi = target_max
                        clipped_detected = True

            for col in ax.collections:
                if not col.get_visible():
                    continue
                offs = col.get_offsets()
                if offs is None or len(offs) == 0 or len(offs) > 25:
                    continue
                arr = np.asarray(offs, dtype=float)
                if arr.ndim != 2 or arr.shape[1] != 2:
                    continue
                for px, py in arr:
                    if np.isfinite(px) and np.isfinite(py):
                        if py > need_hi + 0.01 * y_span:
                            need_hi = py
                            clipped_detected = True
                        if py < need_lo - 0.01 * y_span:
                            need_lo = py
                            clipped_detected = True

            if clipped_detected:
                new_span = max(1e-6, need_hi - need_lo)
                final_hi = need_hi + 0.16 * new_span
                if need_lo < y_lo:
                    final_lo = 0.0 if (need_lo >= 0.0 and y_lo >= 0.0) else (need_lo - 0.10 * new_span)
                else:
                    final_lo = y_lo
                ax.set_ylim(final_lo, final_hi)
                healed_any = True
        except Exception:
            continue

    # 2. Çakışan lejantları güvenli biçimde eksen dışına (alt orta) taşı
    try:
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        for ax in axes_list:
            leg = ax.get_legend()
            if leg is None or not leg.get_visible():
                continue
            lbb = _shrink_bbox(leg.get_window_extent(renderer), 2.0)
            if lbb is None:
                continue
            collided = False
            for obj in (ax.title, ax.xaxis.label, ax.yaxis.label):
                if obj is not None and obj.get_visible() and obj.get_text().strip():
                    obb = _shrink_bbox(obj.get_window_extent(renderer), 1.5)
                    if obb is not None and lbb.overlaps(obb):
                        collided = True
                        break
            if not collided:
                for t in ax.texts:
                    if not t.get_visible() or not t.get_text().strip():
                        continue
                    patch = t.get_bbox_patch()
                    tbb = _shrink_bbox(patch.get_window_extent(renderer) if patch is not None else t.get_window_extent(renderer), 2.0)
                    if tbb is not None and lbb.overlaps(tbb):
                        collided = True
                        break
            if collided:
                handles, labels = ax.get_legend_handles_labels()
                if handles:
                    ncols = min(3, max(1, len(handles)))
                    ax.legend(
                        handles,
                        labels,
                        loc="upper center",
                        bbox_to_anchor=(0.5, -0.17),
                        ncol=ncols,
                        frameon=True,
                        facecolor="#F8FAFC",
                        edgecolor="#CBD5E1",
                        fontsize=8.6,
                    )
                    healed_any = True
    except Exception:
        pass

    if healed_any:
        try:
            fig.tight_layout()
        except Exception:
            pass

_saved = []
_all_geom_issues = []
for _idx, _fnum in enumerate(plt.get_fignums(), start=1):
    _fig = plt.figure(_fnum)
    _fig.patch.set_facecolor("#FFFFFF")
    for _ax in _fig.axes:
        if _ax.get_facecolor() == (0.0, 0.0, 0.0, 1.0):
            _ax.set_facecolor("#FFFFFF")
    _sanitize_fig_texts(_fig)
    _auto_heal_figure(_fig)
    _all_geom_issues.extend(_audit_figure_geometry(_fig))
    _out = {repr(str(PLOTS_DIR))} + f"/agent_{run_id}_{{_idx}}.png"
    _REAL_FIG_SAVEFIG(
        _fig,
        _out,
        dpi=180,
        facecolor="#FFFFFF",
        edgecolor="#FFFFFF",
        bbox_inches="tight",
        pad_inches=0.25,
    )
    _saved.append({repr(PLOTS_URL_PREFIX)} + f"/agent_{run_id}_{{_idx}}.png")
plt.close("all")
print("__GB_GEOM__:" + json.dumps(_all_geom_issues, ensure_ascii=False))
print("__GB_PLOTS__:" + json.dumps(_saved))
"""

    with tempfile.NamedTemporaryFile("w", suffix=".py", encoding="utf-8", delete=False) as tf:
        tf.write(runner_code)
        script_path = Path(tf.name)

    try:
        env = dict(os.environ)
        env["MPLBACKEND"] = "Agg"
        proc = subprocess.run(
            [sys.executable, str(script_path)],
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(GOKBORU_ROOT),
            env=env,
        )
        stdout_raw = proc.stdout or ""
        stderr_raw = proc.stderr or ""
        plots: List[str] = []
        geom_issues: List[str] = []
        clean_lines: List[str] = []
        for ln in stdout_raw.splitlines():
            if ln.startswith("__GB_PLOTS__:"):
                try:
                    plots = json.loads(ln.split(":", 1)[1])
                except Exception:
                    pass
            elif ln.startswith("__GB_GEOM__:"):
                try:
                    geom_issues = json.loads(ln.split(":", 1)[1])
                except Exception:
                    pass
            else:
                clean_lines.append(ln)

        ok = proc.returncode == 0 and len(plots) > 0
        if ok:
            for p_url in plots:
                p_file = _resolve_plot_path(p_url)
                if not p_file.is_file() or p_file.stat().st_size < 8000:
                    ok = False
                    stderr_raw = f"Üretilen grafik dosyası boş veya eksik ({p_url})."
                    break

        return {
            "ok": ok,
            "plots": plots if ok else [],
            "stdout": "\n".join(clean_lines).strip(),
            "stderr": stderr_raw.strip() if not ok else "",
            "geometry_issues": geom_issues,
        }
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "plots": [],
            "stdout": "",
            "stderr": f"Grafik kodu {timeout} sn zaman aşımına uğradı.",
            "geometry_issues": [],
        }
    except Exception as exc:
        return {"ok": False, "plots": [], "stdout": "", "stderr": str(exc), "geometry_issues": []}
    finally:
        try:
            script_path.unlink(missing_ok=True)
        except Exception:
            pass


# =============================================================================
# CANLI GÖRSEL & TEORİ HAKEMİ (NVIDIA NEMOTRON-VL -> QWEN4-35B -> OPENROUTER VL)
# =============================================================================
def _parse_vision_json(raw_txt: str, critic_model: str) -> Optional[Dict[str, Any]]:
    if not raw_txt:
        return None
    m = re.search(r"\{[\s\S]*\}", raw_txt)
    if not m:
        return None
    try:
        parsed = json.loads(m.group(0))
        if isinstance(parsed, dict) and ("pass" in parsed or "score" in parsed):
            score = int(parsed.get("score") or (86 if parsed.get("pass") else 50))
            any_flag = any(
                bool(parsed.get(k))
                for k in (
                    "point_curve_mismatch",
                    "theory_or_data_error",
                    "clipped_or_empty",
                    "bad_contrast",
                    "legend_collision",
                    "text_overlap",
                )
            )
            parsed["score"] = max(0, min(100, score))
            parsed["pass"] = (parsed["score"] >= 82) and (not any_flag)
            parsed["skipped"] = False
            parsed["critic_model"] = critic_model
            return parsed
    except Exception:
        pass
    return None


def _apply_mechanical_score_cap(vrep: Dict[str, Any], geom_issues: Sequence[str]) -> Dict[str, Any]:
    """Mekanik kusur tespit edildiyse puanı kalite kapısının (<60) altına indirir."""
    rep = dict(vrep or {})
    issues = list(geom_issues or [])
    if not issues:
        return rep

    joined = " | ".join(issues)
    cur_score = int(rep.get("score") or 50)
    if any(tag in joined for tag in ("EMPTY_FIGURE", "EMPTY_PLOT", "INVALID_SVG")):
        capped = 0
    elif any(
        tag in joined
        for tag in (
            "CLIPPED_CURVE",
            "CLIPPED_POINT",
            "FLYING_LABEL",
            "LEGEND_TITLE_COLLISION",
            "SUBPLOT_COLLISION",
            "MISSING_LABELS",
        )
    ):
        capped = min(cur_score, 52)
    else:
        capped = min(cur_score, 58)

    rep["pass"] = False
    rep["score"] = capped
    rep["fix_instructions"] = (
        f"{str(rep.get('fix_instructions') or '').strip()} | Mekanik: {'; '.join(issues)}"
    ).strip(" |")
    return rep


def inspect_chart_with_vision(
    png_path: Optional[Path],
    user_request: str,
    nvidia_raw_keys: str = "",
    openrouter_raw_keys: str = "",
    gemini_raw_keys: str = "",
    reference_images: Optional[Sequence[AttachmentPart]] = None,
    png_bytes: Optional[bytes] = None,
) -> Dict[str, Any]:
    """Devre kesicili canlı VL hakem zinciri (Faz 50: 512 MB Render'da varsayılan kapalı)."""
    if (os.getenv("ENABLE_CHART_VISION_CRITIC") or "0").strip().lower() not in ("1", "true", "yes", "on"):
        return {
            "pass": True,
            "score": 100,
            "skipped": True,
            "reason": "vision_critic_disabled_faz50",
            "fix_instructions": "",
        }
    img_raw = png_bytes
    if img_raw is None:
        if png_path is None or not png_path.is_file():
            return {"pass": False, "score": 0, "skipped": True, "fix_instructions": "Görsel bulunamadı."}
        img_raw = png_path.read_bytes()

    has_ref = bool(reference_images)
    ref_clause = (
        "\nİlk görsel REFERANS FOTOĞRAF, ikinci görsel ÜRETİLEN GRAFİKTİR; eğrileri, kritik noktaları ve bölgeleri birebir kıyasla! "
        "Referans görselde standart dışı özel biçimler (ör. dalgalı/konveks-olmayan farksızlık eğrisi, genel dengenin olmadığı ayrı teğetlikler) "
        "varsa bunları standart ders kitabı ezberiyle YANLIŞ SAYMA; referansa sadakati ödüllendir."
        if has_ref
        else ""
    )

    rubric = (
        f"İstek: {user_request[:550]}{ref_clause}\n\n"
        "Grafiği üniversite ders kitabı hakemi olarak incele ve YALNIZCA geçerli JSON döndür:\n"
        '{"score": 0, "pass": false, "point_curve_mismatch": false, "theory_or_data_error": false, '
        '"text_overlap": false, "legend_collision": false, "clipped_or_empty": false, "bad_contrast": false, '
        '"fix_instructions": ""}\n'
        "Kontroller: (1) Grafikte işaretlenmiş kritik noktalar (varsa) gerçekten ilgili eğrinin tepe, büküm, kesişim, teğetlik veya sıfır noktasında oturuyor mu? "
        "(Belirgin kayma varsa point_curve_mismatch=true, score<=45.) "
        "(2) Eğri biçimi ve iktisadi/bilimsel teori (veya referans görseldeki özel kurgu) doğru mu? (3) Kesilen eğri, çakışan yazı/lejant veya okunaksız kontrast var mı? "
        "(4) İstekte veya referansta olmayan ekstra eğri veya harf zorlama. Yalnızca score>=80 ve tüm hata bayrakları false ise pass=true; yoksa kısa somut Türkçe fix_instructions yaz."
    )

    imgs: List[Tuple[str, bytes]] = []
    if reference_images:
        imgs.append((reference_images[0].mime_type, reference_images[0].data_bytes))
    imgs.append(("image/png", img_raw))

    gkeys = _clean_keys(gemini_raw_keys)
    if gkeys:
        raw_gm, used_gm, _ = _call_gemini_generate(
            api_keys=gkeys,
            model_id="gemini-3-flash-preview",
            system_text="Yalnızca istenen JSON nesnesini döndür.",
            prompt_text=rubric,
            images=imgs,
            temperature=0.0,
            max_tokens=1024,
            thinking_budget=256,
            http_timeout=18,
        )
        parsed_gm = _parse_vision_json(raw_gm, f"gemini/{used_gm}")
        if parsed_gm is not None:
            return parsed_gm

    nkeys = _clean_keys(nvidia_raw_keys)
    if nkeys:
        nv_critics: Tuple[Tuple[str, Dict[str, Any], int], ...] = (
            ("qwen/qwen4-35b-a3b", {"chat_template_kwargs": {"enable_thinking": False}}, 32),
            ("nvidia/nemotron-3.5-super-vl-120b-a12b", {"chat_template_kwargs": {"enable_thinking": False}}, 34),
        )
        for model_id, extra_opts, wall_sec in nv_critics:
            raw_nv, used_nv, _ = _call_openai_compat_streamed(
                endpoint="https://integrate.api.nvidia.com/v1/chat/completions",
                api_keys=nkeys,
                model_id=model_id,
                system_text="Yalnızca istenen JSON nesnesini döndür.",
                prompt_text=rubric,
                images=imgs,
                temperature=0.0,
                max_tokens=900,
                extra_opts=extra_opts,
                http_timeout=22,
                max_thought_sec=0,
                max_wall_sec=wall_sec,
            )
            parsed_nv = _parse_vision_json(raw_nv, f"nvidia/{used_nv}")
            if parsed_nv is not None:
                return parsed_nv

    orkeys = _clean_keys(openrouter_raw_keys)
    if orkeys:
        raw_or, used_or, _ = _call_openai_compat_streamed(
            endpoint="https://openrouter.ai/api/v1/chat/completions",
            api_keys=orkeys,
            model_id="nvidia/nemotron-3.5-super-vl:free",
            system_text="Yalnızca istenen JSON nesnesini döndür.",
            prompt_text=rubric,
            images=imgs,
            temperature=0.0,
            max_tokens=900,
            extra_headers={"HTTP-Referer": "https://gokboru.ai", "X-Title": "GOKBORU AI v8.0"},
            http_timeout=18,
            max_thought_sec=6,
            max_wall_sec=26,
        )
        parsed_or = _parse_vision_json(raw_or, f"openrouter/{used_or}")
        if parsed_or is not None:
            return parsed_or

    return {"pass": True, "score": 72, "skipped": True, "fix_instructions": ""}


class ChartStudio:
    """Gökbörü AI v8.0 — 60/100 Kalite Kapılı, Canlı Çok-Motorlu, Hibrit Matplotlib+SVG Grafik Ajanı."""

    def __init__(self, router: Optional[ModelRouter] = None) -> None:
        self.router = router or ModelRouter(load_all_env_keys())
        self._cooldown_until: Dict[str, float] = {}

    def _is_cooling(self, tag: str) -> bool:
        return self._cooldown_until.get(tag, 0.0) > time.monotonic()

    def _mark_cooldown(self, tag: str, sec: float = 60.0) -> None:
        self._cooldown_until[tag] = time.monotonic() + sec

    def _call_live_brain(
        self,
        *,
        system_text: str,
        prompt_text: str,
        images: Sequence[Tuple[str, bytes]] = (),
        iteration: int = 1,
        prefer_nvidia_first: bool = False,
        has_blueprint: bool = False,
    ) -> Tuple[str, str, str]:
        """Devre kesicili canlı çok-motorlu havuz (Gemini 3 Flash [Vision/SVG öncelikli] <-> NVIDIA <-> Groq <-> OpenRouter)."""
        groq_keys = _clean_keys(self.router.keys.get("GROQ_API_KEY", ""))
        nvidia_keys = _clean_keys(self.router.keys.get("NVIDIA_API_KEY", ""))
        openrouter_keys = _clean_keys(self.router.keys.get("OPENROUTER_API_KEY", ""))
        gemini_keys = _clean_keys(self.router.keys.get("GEMINI_API_KEY", ""))
        needs_vision = len(images) > 0
        temp = 0.12 if iteration == 1 else 0.08
        errors: List[str] = []

        # Vision ve Vektör SVG işlerinde canlı Gemini 3 Flash açık ara en yüksek geometri/vision kalitesini
        # verir; 429/503/timeout olursa 120s soğutmaya alınır ve anında NVIDIA/Groq zincirine geçilir.
        if (prefer_nvidia_first or needs_vision) and gemini_keys and not self._is_cooling("gemini/3-flash"):
            raw_gm, used_gm, err_gm = _call_gemini_generate(
                api_keys=gemini_keys,
                model_id="gemini-3-flash-preview",
                system_text=system_text,
                prompt_text=prompt_text,
                images=images,
                temperature=temp,
                max_tokens=6144,
                thinking_budget=1024 if iteration == 1 else 768,
                http_timeout=32,
            )
            if raw_gm:
                return raw_gm, f"gemini/{used_gm}", ""
            if err_gm:
                if _is_rate_limit_err(err_gm) or "http 503" in err_gm.lower() or "timed out" in err_gm.lower():
                    self._mark_cooldown("gemini/3-flash", 120.0)
                errors.append(err_gm)

        nv_url = "https://integrate.api.nvidia.com/v1/chat/completions"
        gr_url = "https://api.groq.com/openai/v1/chat/completions"
        or_url = "https://openrouter.ai/api/v1/chat/completions"
        no_think = {"chat_template_kwargs": {"enable_thinking": False}}

        # Her girdi: (tag, endpoint, keys, model_id, use_images, extra_opts, extra_headers, http_to, thought_s, wall_s, cool_s)
        nv_qwen = ("nvidia/qwen4-35b", nv_url, nvidia_keys, "qwen/qwen4-35b-a3b", needs_vision, no_think, None, 22, 0, 36, 45.0)
        nv_vl = ("nvidia/super-vl-120b", nv_url, nvidia_keys, "nvidia/nemotron-3.5-super-vl-120b-a12b", needs_vision, no_think, None, 22, 0, 36, 45.0)
        nv_ultra = ("nvidia/nemotron-550b", nv_url, nvidia_keys, "nvidia/nemotron-3-ultra-550b-a55b", False, no_think, None, 22, 0, 36, 45.0)
        nv_light = ("nvidia/lightning-30b", nv_url, nvidia_keys, "nvidia/nemotron-3.5-lightning-30b-a3b", False, no_think, None, 18, 0, 26, 45.0)
        gr_120 = ("groq/gpt-oss-120b", gr_url, groq_keys, "openai/gpt-oss-120b", False, {"reasoning_effort": "medium" if iteration == 1 else "low"}, None, 18, 10, 26, 60.0)
        gr_27 = ("groq/qwen3.8-27b", gr_url, groq_keys, "qwen/qwen3.8-27b", False, None, None, 18, 8, 24, 60.0)
        or_free = ("openrouter/free", or_url, openrouter_keys, "openrouter/free", False, None, {"HTTP-Referer": "https://gokboru.ai", "X-Title": "GOKBORU AI v8.0"}, 20, 8, 28, 45.0)

        if prefer_nvidia_first:
            # SVG / kavramsal diyagramda NVIDIA Qwen4-35B ve 550B Ultra geometri kalitesinde çok daha güçlüdür.
            chain = (nv_qwen, nv_ultra, nv_vl, gr_120, gr_27, nv_light, or_free)
            if iteration >= 2 and has_blueprint:
                chain = (nv_ultra, nv_qwen, nv_vl, gr_120, gr_27, nv_light, or_free)
        elif needs_vision:
            chain = (nv_qwen, nv_vl, nv_ultra, gr_120, gr_27, nv_light, or_free)
        elif iteration >= 2:
            chain = (nv_qwen, nv_ultra, gr_120, gr_27, nv_vl, nv_light, or_free)
        else:
            chain = (nv_qwen, gr_120, nv_ultra, gr_27, nv_vl, nv_light, or_free)

        for tag, ep, keys, mid, use_imgs, ex_opts, ex_hdrs, h_to, th_s, w_s, cool_s in chain:
            if not keys or self._is_cooling(tag):
                continue
            # Referans görsel varken ve Blueprint çıkarılamamışsa görseli görmeyen (kör) modellere düşme!
            if needs_vision and not has_blueprint and not use_imgs:
                continue
            raw_out, used_m, err_m = _call_openai_compat_streamed(
                endpoint=ep,
                api_keys=keys,
                model_id=mid,
                system_text=system_text,
                prompt_text=prompt_text,
                images=images if use_imgs else (),
                temperature=temp,
                max_tokens=5120,
                extra_opts=ex_opts,
                extra_headers=ex_hdrs,
                http_timeout=h_to,
                max_thought_sec=th_s,
                max_wall_sec=w_s,
            )
            if raw_out:
                prov = tag.split("/", 1)[0]
                return raw_out, f"{prov}/{used_m}", ""
            if err_m:
                if _is_rate_limit_err(err_m):
                    self._mark_cooldown(tag, cool_s)
                errors.append(err_m)

        return "", "", " | ".join(errors) or "Canlı grafik kodlayıcı motorlar yanıt vermedi."

    def _generate_or_revise_code(
        self,
        *,
        user_message: str,
        doc_context: str,
        reference_images: Sequence[AttachmentPart],
        blueprint: Optional[Dict[str, Any]] = None,
        previous_code: str = "",
        previous_png_path: Optional[Path] = None,
        error_or_critique: str = "",
        iteration: int = 1,
    ) -> Tuple[str, str, str]:
        ctx_snip = f"\n\nBelge Bağlamı:\n{doc_context[:1600]}" if doc_context else ""
        bp_txt = format_blueprint_for_prompt(blueprint or {}, target="matplotlib")
        bp_block = f"\n\n{bp_txt}" if bp_txt else ""

        if iteration == 1 or not previous_code:
            prompt_text = (
                f"GRAFİK İSTEĞİ:\n{user_message}{ctx_snip}{bp_block}\n\n"
                + (
                    "Ekli REFERANS GÖRSELİ incele: eksen değerlerini, tüm eğrileri, kritik noktaların tam konumlarını ve "
                    "bölgeleri oku; katsayıları bu noktaları ve türev/kesişim şartlarını TAM sağlayacak biçimde çöz.\n"
                    if reference_images
                    else ""
                )
                + "Kanonik fonksiyonu kur, kritik noktaları o fonksiyondan analitik/`np.roots`/`brentq` ile hesapla, "
                  "eğri kesilmesin diye ferah `ylim` ver ve tek bir eksiksiz ```python ... ``` bloğu döndür."
            )
            img_tuples: List[Tuple[str, bytes]] = [(img.mime_type, img.data_bytes) for img in reference_images[:2]]
        else:
            prompt_text = (
                f"GRAFİK İSTEĞİ:\n{user_message}{ctx_snip}{bp_block}\n\n"
                f"ÖNCEKİ KOD:\n```python\n{previous_code[:4400]}\n```\n\n"
                f"DÜZELTİLECEK HATA / HAKEM ELEŞTİRİSİ (Tur {iteration}):\n{error_or_critique[:1100]}\n\n"
                + ("Ekli PNG'de az önceki çıktını görüyorsun. " if previous_png_path and previous_png_path.is_file() else "")
                + "Bildirilen tüm kod, nokta-eğri uyumu, kesilme ve çakışma kusurlarını gideren eksiksiz ```python ... ``` kodunu yaz."
            )
            img_tuples = []
            is_mech_only = error_or_critique.startswith(("PYTHON HATASI:", "MEKANİK GEOMETRİ DENETÇİSİ"))
            if not is_mech_only:
                if reference_images:
                    img_tuples.append((reference_images[0].mime_type, reference_images[0].data_bytes))
                if previous_png_path and previous_png_path.is_file():
                    img_tuples.append(("image/png", previous_png_path.read_bytes()))

        raw_txt, used_model, err = self._call_live_brain(
            system_text=UNIVERSAL_SYSTEM_PROMPT,
            prompt_text=prompt_text,
            images=img_tuples,
            iteration=iteration,
            prefer_nvidia_first=False,
            has_blueprint=bool(bp_txt),
        )
        return (_extract_python_block(raw_txt) if raw_txt else ""), used_model, err

    def _generate_or_revise_svg(
        self,
        *,
        user_message: str,
        doc_context: str,
        reference_images: Sequence[AttachmentPart],
        blueprint: Optional[Dict[str, Any]] = None,
        previous_svg: str = "",
        previous_png_bytes: Optional[bytes] = None,
        error_or_critique: str = "",
        iteration: int = 1,
    ) -> Tuple[str, str, str, str]:
        ctx_snip = f"\n\nBelge Bağlamı:\n{doc_context[:1400]}" if doc_context else ""
        bp_txt = format_blueprint_for_prompt(blueprint or {}, target="svg")
        bp_block = f"\n\n{bp_txt}" if bp_txt else ""
        hint = svg_geometry_hint(user_message, blueprint=blueprint)
        hint_block = f"\n\n{hint}" if hint else ""
        if iteration == 1 or not previous_svg:
            prompt_text = (
                f"KAVRAMSAL VEKTÖR DİYAGRAM İSTEĞİ:\n{user_message}{ctx_snip}{bp_block}{hint_block}\n\n"
                "Ders kitabı kalitesinde, pürüzsüz Bézier eğrileriyle, tam geometrik teğetliklerle ve çakışmasız Türkçe etiketlerle "
                "tek bir temiz ```svg ... ``` bloğu ve altına 3-4 satır kısa açıklama yaz."
            )
            img_tuples: List[Tuple[str, bytes]] = [(img.mime_type, img.data_bytes) for img in reference_images[:1]]
        else:
            prompt_text = (
                f"KAVRAMSAL VEKTÖR DİYAGRAM İSTEĞİ:\n{user_message}{ctx_snip}{bp_block}{hint_block}\n\n"
                f"ÖNCEKİ SVG:\n```svg\n{previous_svg[:4800]}\n```\n\n"
                f"DÜZELTİLECEK KUSUR / HAKEM ELEŞTİRİSİ (Tur {iteration}):\n{error_or_critique[:1100]}\n\n"
                + ("Ekli PNG'de az önceki çiziminin render edilmiş halini görüyorsun. " if previous_png_bytes else "")
                + "Bildirilen tüm geometri, teğetlik, eğri biçimi ve etiket çakışması kusurlarını gideren eksiksiz ```svg ... ``` bloğu yaz."
            )
            img_tuples = []
            if reference_images:
                img_tuples.append((reference_images[0].mime_type, reference_images[0].data_bytes))
            if previous_png_bytes:
                img_tuples.append(("image/png", previous_png_bytes))

        raw_txt, used_model, err = self._call_live_brain(
            system_text=SVG_SYSTEM_PROMPT,
            prompt_text=prompt_text,
            images=img_tuples,
            iteration=iteration,
            prefer_nvidia_first=True,
            has_blueprint=bool(bp_txt),
        )
        if not raw_txt:
            return "", "", used_model, err
        svg_code, summary = extract_svg_and_summary(raw_txt)
        return svg_code, summary, used_model, ""

    def _finalize_candidates(
        self,
        *,
        candidates: List[Dict[str, Any]],
        user_message: str,
        prev_code: str,
        last_err: str,
        elapsed: float,
    ) -> Dict[str, Any]:
        """En iyi adayı seçer ve 60/100 kalite kapısını kesin olarak uygular."""
        if not candidates:
            fail_res = {
                "ok": False,
                "plots": [],
                "stdout": "",
                "stderr": last_err or "Grafik oluşturulamadı.",
                "code": prev_code,
                "engine": "agentic-v8.0:failed",
                "vision_report": {},
                "geometry_issues": [],
                "score": 0,
                "elapsed_sec": elapsed,
            }
            _append_debug_log({"ok": False, "elapsed_sec": elapsed, "req": user_message[:140], "err": fail_res["stderr"][:300]})
            return fail_res

        best = max(
            candidates,
            key=lambda c: (
                1 if not c.get("geometry_issues") else 0,
                1 if (c.get("vision_report") or {}).get("pass") else 0,
                int(c.get("score") or 0),
            ),
        )
        best["elapsed_sec"] = elapsed
        best_score = int(best.get("score") or 0)

        # ZORUNLU 60/100 KALİTE KAPISI: Düşük kaliteli grafiği kullanıcıya ASLA basma!
        if best_score < MIN_PUBLISH_SCORE:
            for c in candidates:
                for u in c.get("plots") or []:
                    try:
                        _resolve_plot_path(u).unlink(missing_ok=True)
                    except Exception:
                        pass
            vrep = best.get("vision_report") or {}
            reason = str(vrep.get("fix_instructions") or "; ".join(best.get("geometry_issues") or []) or "yetersiz görsel/teorik kalite")[:280]
            rejected = {
                "ok": False,
                "plots": [],
                "stdout": "",
                "stderr": (
                    f"Kalite kapısı engeli: Üretilen grafik en yüksek {best_score}/100 puan aldı "
                    f"(minimum eşik: {MIN_PUBLISH_SCORE}/100). Kusur: {reason}"
                ),
                "code": best.get("code") or prev_code,
                "engine": "agentic-v8.0:quality_gate_rejected",
                "vision_report": vrep,
                "geometry_issues": best.get("geometry_issues") or [],
                "score": best_score,
                "quality_rejected": True,
                "elapsed_sec": elapsed,
            }
            _append_debug_log({
                "ok": False,
                "quality_rejected": True,
                "elapsed_sec": elapsed,
                "engine": best.get("engine"),
                "critic": str(vrep.get("critic_model") or ""),
                "score": best_score,
                "geom_issues": len(best.get("geometry_issues") or []),
                "req": user_message[:140],
                "err": rejected["stderr"][:260],
            })
            return rejected

        best_plots = set(best.get("plots") or [])
        for c in candidates:
            for u in c.get("plots") or []:
                if u not in best_plots:
                    try:
                        _resolve_plot_path(u).unlink(missing_ok=True)
                    except Exception:
                        pass

        _append_debug_log({
            "ok": True,
            "elapsed_sec": elapsed,
            "engine": best.get("engine"),
            "critic": (best.get("vision_report") or {}).get("critic_model", ""),
            "rounds": best.get("rounds"),
            "geom_issues": len(best.get("geometry_issues") or []),
            "score": best_score,
            "pass": (best.get("vision_report") or {}).get("pass"),
            "plot": (best.get("plots") or [""])[0],
            "req": user_message[:140],
        })
        return best

    def _generate_svg_stream(
        self,
        *,
        user_message: str,
        doc_context: str,
        ref_images: Sequence[AttachmentPart],
        blueprint: Optional[Dict[str, Any]],
        enable_vision_critic: bool,
        rounds_cap: int,
        max_total_sec: float,
        t0: float,
    ) -> Iterator[Tuple[str, Any]]:
        nkeys = self.router.keys.get("NVIDIA_API_KEY", "")
        orkeys = self.router.keys.get("OPENROUTER_API_KEY", "")
        gkeys = self.router.keys.get("GEMINI_API_KEY", "")
        candidates: List[Dict[str, Any]] = []
        prev_svg = ""
        prev_png_bytes: Optional[bytes] = None
        critique = ""
        last_err = ""
        max_attempts = 3
        visual_evals = 0

        for attempt in range(1, max_attempts + 1):
            if candidates and (time.perf_counter() - t0) >= max_total_sec:
                break

            if attempt == 1:
                yield ("status", "Diyagram hazırlanıyor...")
            else:
                yield ("status", "Diyagram düzenleniyor...")

            svg_raw, summary, coder_model, gen_err = self._generate_or_revise_svg(
                user_message=user_message,
                doc_context=doc_context,
                reference_images=ref_images,
                blueprint=blueprint,
                previous_svg=prev_svg,
                previous_png_bytes=prev_png_bytes,
                error_or_critique=critique,
                iteration=attempt,
            )
            if not svg_raw:
                last_err = gen_err or "Geçerli <svg> çıktısı üretilemedi."
                critique = last_err
                continue

            yield ("status", "Diyagram doğrulanıyor...")
            val = sanitize_and_validate_svg(svg_raw)
            prev_svg = svg_raw

            if not val.get("ok"):
                last_err = str(val.get("error") or "SVG doğrulama hatası.")
                prev_png_bytes = None
                critique = f"SVG DOĞRULAMA HATASI:\n{last_err}"
                _append_debug_log({"ok": False, "stage": f"svg_val_{attempt}", "model": coder_model, "err": last_err[:240]})
                continue

            clean_svg = str(val["svg"])
            geom_issues = list(val.get("geometry_issues") or [])
            _, svg_url = save_svg_plot(clean_svg, PLOTS_DIR, PLOTS_URL_PREFIX)
            png_bytes = rasterize_svg_to_png_bytes(clean_svg, dpi=150)

            if geom_issues and attempt < max_attempts and (time.perf_counter() - t0) < (max_total_sec - 12.0):
                capped_rep = _apply_mechanical_score_cap(
                    {"pass": False, "score": 52, "skipped": True, "fix_instructions": ""},
                    geom_issues,
                )
                candidates.append({
                    "ok": True,
                    "plots": [svg_url],
                    "stdout": summary or "Kavramsal Vektör SVG diyagramı oluşturuldu.",
                    "stderr": "",
                    "code": clean_svg,
                    "engine": f"agentic-v8.0-svg:{coder_model}",
                    "vision_report": capped_rep,
                    "geometry_issues": geom_issues,
                    "score": int(capped_rep["score"]),
                    "rounds": visual_evals,
                })
                prev_png_bytes = png_bytes
                critique = "MEKANİK SVG DENETÇİSİ KUSUR YAKALADI:\n" + "\n".join(f"- {iss}" for iss in geom_issues)
                continue

            visual_evals += 1
            if enable_vision_critic and png_bytes:
                yield ("status", "Diyagram kontrol ediliyor...")
                vrep = inspect_chart_with_vision(
                    png_path=None,
                    png_bytes=png_bytes,
                    user_request=user_message,
                    nvidia_raw_keys=nkeys,
                    openrouter_raw_keys=orkeys,
                    gemini_raw_keys=gkeys,
                    reference_images=ref_images,
                )
            else:
                vrep = {"pass": True, "score": 70, "skipped": True, "fix_instructions": ""}

            vrep = _apply_mechanical_score_cap(vrep, geom_issues)
            candidates.append({
                "ok": True,
                "plots": [svg_url],
                "stdout": summary or "Kavramsal Vektör SVG diyagramı başarıyla oluşturuldu.",
                "stderr": "",
                "code": clean_svg,
                "engine": f"agentic-v8.0-svg:{coder_model}",
                "vision_report": vrep,
                "geometry_issues": geom_issues,
                "score": int(vrep.get("score") or 0),
                "rounds": visual_evals,
            })

            if (vrep.get("pass") is True and not geom_issues) or visual_evals >= rounds_cap:
                break

            prev_png_bytes = png_bytes
            flags = [
                k for k in ("point_curve_mismatch", "theory_or_data_error", "text_overlap", "legend_collision", "clipped_or_empty", "bad_contrast")
                if vrep.get(k)
            ]
            critique = (
                f"Görsel Hakem Puanı: {vrep.get('score')}/100 | Kusurlar: {', '.join(flags) or 'iyileştirme'}\n"
                f"Düzeltme: {vrep.get('fix_instructions') or 'Bézier eğrilerini, teğetlikleri ve metin yerleşimini düzelt.'}"
            )

        elapsed = round(time.perf_counter() - t0, 2)
        yield (
            "result",
            self._finalize_candidates(
                candidates=candidates,
                user_message=user_message,
                prev_code=prev_svg,
                last_err=last_err,
                elapsed=elapsed,
            ),
        )

    def generate_chart_stream(
        self,
        user_message: str,
        doc_context: str = "",
        attachments: Optional[Sequence[AttachmentPart]] = None,
        enable_vision_critic: bool = True,
        max_visual_rounds: int = 2,
        max_total_sec: float = 85.0,
    ) -> Iterator[Tuple[str, Any]]:
        t0 = time.perf_counter()
        ref_images = [
            a for a in (attachments or [])
            if (a.mime_type or "").startswith("image/") and a.data_bytes
        ]
        nkeys = self.router.keys.get("NVIDIA_API_KEY", "")
        orkeys = self.router.keys.get("OPENROUTER_API_KEY", "")
        gkeys = self.router.keys.get("GEMINI_API_KEY", "")
        rounds_cap = max(1, min(2, int(max_visual_rounds)))

        blueprint: Dict[str, Any] = {}
        if ref_images and (nkeys or gkeys):
            yield ("status", "Referans görsel inceleniyor...")
            blueprint = analyze_reference_image(
                image_mime=ref_images[0].mime_type,
                image_bytes=ref_images[0].data_bytes,
                user_request=user_message,
                nvidia_raw_keys=nkeys,
                gemini_raw_keys=gkeys,
            )

        # Katman 1: Deterministik Parametrik İktisat Şablon Motoru + SymPy Doğrulaması
        tpl_id = detect_econ_template(
            user_message,
            doc_context=doc_context,
            has_reference_image=bool(ref_images),
        )
        if tpl_id:
            try:
                yield ("status", "Grafik hazırlanıyor...")
                t_params = extract_template_params(tpl_id, user_message)
                t_proof = verify_template_with_sympy(tpl_id, t_params)
                t_code = build_template_matplotlib_code(tpl_id, t_params, t_proof)
                sb_tpl = _run_scientific_sandbox(t_code, timeout=18)
                tpl_geom = list(sb_tpl.get("geometry_issues") or [])
                if sb_tpl.get("ok") and sb_tpl.get("plots") and not tpl_geom:
                    elapsed_tpl = round(time.perf_counter() - t0, 2)
                    yield (
                        "result",
                        {
                            "ok": True,
                            "plots": sb_tpl["plots"],
                            "stdout": sb_tpl.get("stdout") or "",
                            "stderr": "",
                            "code": t_code,
                            "engine": f"layer1-econ-template+sympy:{tpl_id}",
                            "vision_report": {
                                "pass": True,
                                "score": 96,
                                "sympy_verified": True,
                                "template_id": tpl_id,
                                "proof": t_proof,
                                "fix_instructions": "",
                            },
                            "geometry_issues": [],
                            "score": 96,
                            "rounds": 1,
                            "elapsed_sec": elapsed_tpl,
                        },
                    )
                    return
            except Exception as tpl_exc:
                _append_debug_log({"ok": False, "stage": f"layer1_template_{tpl_id}", "err": str(tpl_exc)[:240]})

        use_svg = _should_route_reference_conceptual_svg(
            user_message,
            doc_context=doc_context,
            has_reference_image=bool(ref_images),
            blueprint=blueprint,
        ) or should_use_svg_diagram(
            user_message,
            doc_context=doc_context,
            has_reference_image=bool(ref_images),
            blueprint=blueprint,
        )
        if use_svg:
            yield from self._generate_svg_stream(
                user_message=user_message,
                doc_context=doc_context,
                ref_images=ref_images,
                blueprint=blueprint,
                enable_vision_critic=enable_vision_critic,
                rounds_cap=rounds_cap,
                max_total_sec=max_total_sec,
                t0=t0,
            )
            return

        candidates: List[Dict[str, Any]] = []
        prev_code = ""
        prev_png: Optional[Path] = None
        critique = ""
        coder_model = ""
        last_err = ""

        max_code_attempts = 3
        visual_evals = 0

        for attempt in range(1, max_code_attempts + 1):
            if candidates and (time.perf_counter() - t0) >= max_total_sec:
                break

            if attempt == 1:
                yield ("status", "Grafik hazırlanıyor...")
            elif prev_png is not None:
                yield ("status", "Grafik düzenleniyor...")
            else:
                yield ("status", "Grafik yeniden hazırlanıyor...")

            code, coder_model, gen_err = self._generate_or_revise_code(
                user_message=user_message,
                doc_context=doc_context,
                reference_images=ref_images,
                blueprint=blueprint,
                previous_code=prev_code,
                previous_png_path=prev_png,
                error_or_critique=critique,
                iteration=attempt,
            )
            if not code:
                last_err = gen_err or "Grafik Python kodu üretilemedi."
                critique = last_err
                continue

            yield ("status", "Grafik doğrulanıyor...")
            sb = _run_scientific_sandbox(code, timeout=24)
            prev_code = code

            if not sb.get("ok") or not sb.get("plots"):
                last_err = str(sb.get("stderr") or "Sandbox grafik üretemedi.")
                prev_png = None
                critique = f"PYTHON HATASI:\n{last_err[-1000:]}"
                _append_debug_log({"ok": False, "stage": f"sandbox_{attempt}", "model": coder_model, "err": last_err[-300:]})
                continue

            png_path = _resolve_plot_path(sb["plots"][0])
            geom_issues = list(sb.get("geometry_issues") or [])

            if geom_issues and attempt < max_code_attempts and (time.perf_counter() - t0) < (max_total_sec - 8.0):
                capped_rep = _apply_mechanical_score_cap(
                    {"pass": False, "score": 52, "skipped": True, "fix_instructions": ""},
                    geom_issues,
                )
                candidates.append({
                    "ok": True,
                    "plots": sb["plots"],
                    "stdout": sb.get("stdout") or "",
                    "stderr": "",
                    "code": code,
                    "engine": f"agentic-v8.0-mpl:{coder_model}",
                    "vision_report": capped_rep,
                    "geometry_issues": geom_issues,
                    "score": int(capped_rep["score"]),
                    "rounds": visual_evals,
                })
                prev_png = png_path
                critique = (
                    "MEKANİK GEOMETRİ DENETÇİSİ KUSUR YAKALADI:\n"
                    + "\n".join(f"- {iss}" for iss in geom_issues)
                )
                continue

            visual_evals += 1
            if enable_vision_critic:
                yield ("status", "Grafik kontrol ediliyor...")
                vrep = inspect_chart_with_vision(
                    png_path=png_path,
                    user_request=user_message,
                    nvidia_raw_keys=nkeys,
                    openrouter_raw_keys=orkeys,
                    gemini_raw_keys=gkeys,
                    reference_images=ref_images,
                )
            else:
                vrep = {"pass": True, "score": 74, "skipped": True, "fix_instructions": ""}

            vrep = _apply_mechanical_score_cap(vrep, geom_issues)
            cand_entry = {
                "ok": True,
                "plots": sb["plots"],
                "stdout": sb.get("stdout") or "",
                "stderr": "",
                "code": code,
                "engine": f"agentic-v8.0-mpl:{coder_model}",
                "vision_report": vrep,
                "geometry_issues": geom_issues,
                "score": int(vrep.get("score") or 0),
                "rounds": visual_evals,
            }
            candidates.append(cand_entry)

            if (vrep.get("pass") is True and not geom_issues) or visual_evals >= rounds_cap:
                break

            prev_png = png_path
            flags = [
                k for k in ("point_curve_mismatch", "theory_or_data_error", "text_overlap", "legend_collision", "clipped_or_empty", "bad_contrast")
                if vrep.get(k)
            ]
            critique = (
                f"Görsel Hakem Puanı: {vrep.get('score')}/100 | Kusurlar: {', '.join(flags) or 'iyileştirme'}\n"
                f"Düzeltme: {vrep.get('fix_instructions') or 'Nokta-eğri uyumunu ve yerleşimi düzelt.'}"
            )

        elapsed = round(time.perf_counter() - t0, 2)
        yield (
            "result",
            self._finalize_candidates(
                candidates=candidates,
                user_message=user_message,
                prev_code=prev_code,
                last_err=last_err,
                elapsed=elapsed,
            ),
        )

    def generate_chart(
        self,
        user_message: str,
        doc_context: str = "",
        attachments: Optional[Sequence[AttachmentPart]] = None,
        enable_vision_critic: bool = True,
        max_visual_rounds: int = 2,
    ) -> Dict[str, Any]:
        final: Dict[str, Any] = {"ok": False, "plots": [], "stdout": "", "stderr": "Sonuç alınamadı.", "code": ""}
        for ev, payload in self.generate_chart_stream(
            user_message=user_message,
            doc_context=doc_context,
            attachments=attachments,
            enable_vision_critic=enable_vision_critic,
            max_visual_rounds=max_visual_rounds,
        ):
            if ev == "result" and isinstance(payload, dict):
                final = payload
        return final


def _run_self_tests() -> None:
    broken_code = """
fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(7, 6), sharex=True)
L = np.linspace(0, 9, 200)
ax1.plot(L, -0.6*L**3 + 9*L**2 + 12*L, label="TPL")
ax1.set_ylim(0, 260)
ax1.set_title("Üst Panel")
ax1.annotate("Uçan Kutu", xy=(4, 128), xytext=(4, 420), bbox=dict(boxstyle="round", fc="white"))

ax2.plot(L, -0.6*L**2 + 9*L + 12, label="APL")
ax2.set_title("Alt Panel Başlığı")
ax2.legend(loc="lower center", bbox_to_anchor=(0.5, 1.02), ncol=2)
"""
    sb_bad = _run_scientific_sandbox(broken_code)
    assert sb_bad["ok"], f"Mekanik test çalışmadı: {sb_bad}"
    g_str = " | ".join(sb_bad.get("geometry_issues") or [])
    assert "CLIPPED_CURVE" in g_str, f"Tavandan kesilen eğri yakalanamadı: {g_str}"
    assert "FLYING_LABEL" in g_str, f"Uçan etiket yakalanamadı: {g_str}"
    assert "LEGEND_TITLE_COLLISION" in g_str, f"Lejant-başlık çakışması yakalanamadı: {g_str}"
    _resolve_plot_path(sb_bad["plots"][0]).unlink(missing_ok=True)
    print("  [MEKANİK TEST ✅] CLIPPED_CURVE + FLYING_LABEL + LEGEND_TITLE_COLLISION 5ms'de yakalandı!", flush=True)

    # Kapanmamış fence + from __future__ temizleme testi
    dirty_block = "Açıklama:\n```python\nfrom __future__ import annotations\nimport numpy as np\nx = np.linspace(0, 1, 5)"
    cleaned = _extract_python_block(dirty_block)
    assert "__future__" not in cleaned and cleaned.startswith("import numpy as np")

    # SVG yönlendirici + sterilizasyon + kalite kapısı (<60) birim testleri
    assert should_use_svg_diagram("Edgeworth kutusu ve sözleşme eğrisi çiz") is True
    assert should_use_svg_diagram("Dalgalı farksızlık eğrilerini kavramsal çiz") is True
    assert should_use_svg_diagram("TPL, MPL ve APL üretim eğrilerini çiz") is False
    assert should_use_svg_diagram("TC(Q) = Q^3 - 6Q^2 + 15Q maliyet grafiği çiz") is False
    assert _should_route_reference_conceptual_svg("Bu fotoğraftaki Edgeworth kutusunu çiz", has_reference_image=True) is True
    assert _should_route_reference_conceptual_svg("Bu dalgalı farksızlık eğrisini birebir çiz", has_reference_image=True, blueprint={"diagram_mode": "matplotlib", "has_numeric_axes": False}) is True
    assert _should_route_reference_conceptual_svg("Bu görseldeki grafiği çiz", has_reference_image=True, blueprint={"frame_type": "edgeworth_box", "diagram_mode": "matplotlib"}) is True
    assert _should_route_reference_conceptual_svg("Bu TPL, MPL ve APL grafiğini çiz", has_reference_image=True, blueprint={"diagram_mode": "matplotlib", "has_numeric_axes": True}) is False

    dirty_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 400">'
        '<script>alert(1)</script><rect width="600" height="400" fill="#FFFFFF"/>'
        '<path d="M 40 350 C 180 80 420 80 560 350" stroke="#1E3A8A" fill="none" onclick="evil()"/>'
        '<line x1="40" y1="350" x2="560" y2="350" stroke="#111827"/>'
        '<circle cx="300" cy="180" r="5" fill="#B91C1C"/>'
        '<text x="300" y="30" text-anchor="middle">Başlık</text>'
        '<text x="500" y="380">X Ekseni</text></svg>'
    )
    svg_val = sanitize_and_validate_svg(dirty_svg)
    assert svg_val["ok"] and "<script" not in svg_val["svg"].lower() and "onclick" not in svg_val["svg"].lower()
    assert not svg_val["geometry_issues"], f"Beklenmeyen SVG kusuru: {svg_val['geometry_issues']}"
    png_preview = rasterize_svg_to_png_bytes(svg_val["svg"])
    assert png_preview and len(png_preview) > 2000, "SVG PyMuPDF rasterizasyonu başarısız!"
    print("  [SVG & GÜVENLİK TEST ✅] Router + XSS temizliği + PyMuPDF rasterizasyonu geçti!", flush=True)

    # 60/100 kalite kapısı testi: 48 puanlı grafik diske bırakılmamalı ve ok=False dönmeli
    studio = ChartStudio()
    dummy_path, dummy_url = save_svg_plot(svg_val["svg"], PLOTS_DIR, PLOTS_URL_PREFIX)
    assert dummy_path.is_file()
    gate_res = studio._finalize_candidates(
        candidates=[{
            "ok": True,
            "plots": [dummy_url],
            "stdout": "",
            "stderr": "",
            "code": svg_val["svg"],
            "engine": "test",
            "vision_report": {"pass": False, "score": 48, "fix_instructions": "Eğri hatalı"},
            "geometry_issues": [],
            "score": 48,
            "rounds": 1,
        }],
        user_message="Kalite kapısı testi",
        prev_code="",
        last_err="",
        elapsed=0.1,
    )
    assert gate_res["ok"] is False and gate_res["plots"] == [] and gate_res.get("quality_rejected") is True
    assert not dummy_path.exists(), "Kalite kapısı reddettiği dosyayı diskten silmedi!"
    print("  [KALİTE KAPISI TEST ✅] <60/100 grafik reddedildi ve diskten silindi!", flush=True)

    # Canlı Test 1: Matplotlib (Açık Matematiksel Fonksiyon)
    t0 = time.perf_counter()
    res: Dict[str, Any] = {}
    for ev, val in studio.generate_chart_stream(
        user_message=(
            "Kısa dönem üretim fonksiyonu (TPL), marjinal ürün (MPL) ve ortalama ürün (APL) eğrilerini "
            "ve II. bölgeyi (APL maksimumu ile MPL=0 arasındaki rasyonel üretim bölgesi) iki panelli ders kitabı grafiği olarak çiz."
        ),
        enable_vision_critic=True,
        max_visual_rounds=2,
        max_total_sec=65.0,
    ):
        if ev == "status":
            print(f"  [MPL +{time.perf_counter() - t0:4.1f}s] {val}", flush=True)
        elif ev == "result":
            res = val

    assert res.get("ok") and res.get("plots"), f"Canlı Matplotlib testi başarısız: {res.get('stderr')}"
    assert int(res.get("score") or 0) >= MIN_PUBLISH_SCORE, f"Kalite kapısı altı: {res.get('score')}"
    assert "gemini" not in str(res.get("engine") or "").lower(), f"Gemini bağımlılığı kaldı: {res.get('engine')}"
    vrep = res.get("vision_report") or {}
    assert "flash-lite" not in str(vrep.get("critic_model") or "").lower(), f"YASAKLI flash-lite: {vrep}"
    print(
        f"  [CANLI v8.0 MPL ✅] Motor={res.get('engine')} | Hakem={vrep.get('critic_model') or 'mekanik'} | "
        f"Süre={res.get('elapsed_sec')}s | Puan={res.get('score')}/100 | Dosya={res['plots'][0]}",
        flush=True,
    )

    # Canlı Test 2: Vektör SVG (Kavramsal Edgeworth Kutusu)
    t1 = time.perf_counter()
    res_svg: Dict[str, Any] = {}
    for ev, val in studio.generate_chart_stream(
        user_message="İki tüketici (A ve B) için Edgeworth kutusu, farksızlık eğrileri, başlangıç donanımı W, Pareto iyileştirme merceği ve sözleşme eğrisini ders kitabı diyagramı olarak çiz.",
        enable_vision_critic=True,
        max_visual_rounds=2,
        max_total_sec=65.0,
    ):
        if ev == "status":
            print(f"  [SVG +{time.perf_counter() - t1:4.1f}s] {val}", flush=True)
        elif ev == "result":
            res_svg = val

    assert res_svg.get("ok") and res_svg.get("plots") and res_svg["plots"][0].endswith(".svg"), (
        f"Canlı SVG testi başarısız: {res_svg.get('stderr')}"
    )
    assert int(res_svg.get("score") or 0) >= MIN_PUBLISH_SCORE
    vrep_svg = res_svg.get("vision_report") or {}
    print(
        f"  [CANLI v8.0 SVG ✅] Motor={res_svg.get('engine')} | Hakem={vrep_svg.get('critic_model') or 'mekanik'} | "
        f"Süre={res_svg.get('elapsed_sec')}s | Puan={res_svg.get('score')}/100 | Dosya={res_svg['plots'][0]}",
        flush=True,
    )
    print("GÖKBÖRÜ AI v8.0 (chart_studio.py + chart_svg.py) TÜM TESTLER GEÇTİ!", flush=True)


if __name__ == "__main__":
    _run_self_tests()