"""GÖKBÖRÜ AI v8.0 — Kavramsal Ders Kitabı Diyagramları için Vektör SVG Motoru (gokboru/app/chart_svg.py)."""

from __future__ import annotations

import math, re, uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SVG_SYSTEM_PROMPT = """Sen akademik ders kitabı kalitesinde vektör diyagram üreten kıdemli bir İktisat/Bilim görselleştirme ve SVG (Bézier) uzmanısın.

ZORUNLU KURALLAR:
1. ÇIKTI FORMATI & SVG KOORDİNAT SİSTEMİ:
   - Tek bir temiz ```svg ... ``` bloğu yaz.
   - Kök etiket mutlaka `xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 620" width="920" height="620"` olsun.
   - İlk eleman saf beyaz arka plan olsun: `<rect x="0" y="0" width="920" height="620" fill="#FFFFFF"/>`.
   - Ana başlık en üstte `x="460" y="38" text-anchor="middle" font-size="18" font-weight="bold" fill="#111827"` olsun; altındaki çizim en erken `y=95`'ten başlasın.
   - UNUTMA: SVG'de Y ekseni AŞAĞI doğru artar (y=0 üst kenar, y=620 alt kenar)!
     * Standart tek-tüketici / L-eksenli diyagramda orijin sol-alt `(110, 530)`, Y ekseni yukarı `(110, 95)`, X ekseni sağa `(830, 530)` gider.
     * Orijine dışbükey azalan eğri sol-üstten `(küçük x, küçük y)` sağ-alta `(büyük x, büyük y)` gider; kontrol noktası sol-alta `(küçük x, büyük y)` çekilir.
   - Blok DIŞINA 3-4 kısa satır halinde diyagramdaki eğrileri, kritik noktaları ve iktisadi mantığı özetle.
2. BÉZIER GEOMETRİ & TEĞETLİK KALİTESİ (KRİTİK!):
   - Pürüzsüz kübik/kuadratik Bézier eğrileri (`<path d="M ... C ...">` veya `Q`) kullan; kırık poligon çizme.
   - DOĞRUYA TAM TEĞETLİK FORMÜLÜ: Bir doğru `(x1, y1) -> (x2, y2)` üzerinde yön vektörü `(dx, dy) = (x2-x1, y2-y1)` iken, bir eğri bu doğru üzerindeki `P = (px, py)` noktasına TAM TEĞET olacaksa:
     * Eğri `P=(px, py)` noktasından geçmeli ve `P`'ye giren/çıkan kübik Bézier kontrol noktaları `P - t*(dx, dy)` ile `P + t*(dx, dy)` (doğrunun tam doğrultusunda!) olmalıdır.
     * Böylece eğri doğruyu kesip geçmez ve havada kalmaz; matematiksel olarak teğet olur.
   - KAPALI KUTU (EDGEWORTH vb.) SINIRLAMA: 4 kenarlı kutu diyagramında kutu `<rect x="120" y="115" width="680" height="400" .../>` ve `<defs><clipPath id="boxClip"><rect x="120" y="115" width="680" height="400"/></clipPath></defs>` tanımla; tüm iç eğrileri ve bütçe doğrusunu `<g clip-path="url(#boxClip)">...</g>` içine al ki hiçbir çizgi kutu dışına taşmasın.
   - Yalnızca kullanıcının veya referans görselin istediği diyagram öğelerini çiz; istenmeyen ekstra eksen, ikinci tüketici, sözleşme eğrisi veya ilgisiz harf ekleme.
3. METİN & SIFIR ÇAKIŞMA & AKADEMİK STİL:
   - Tüm `<text>` etiketlerinde koyu dolgu (`fill="#111827"` veya eğri rengi), `font-family="DejaVu Sans, Arial, sans-serif"`, `font-size="13"`-`"17"` kullan; `<text>` üzerine ASLA `stroke` veya `paint-order` koyma.
   - Tüm metinler `viewBox` içinde en az 26px iç boşlukla kalsın; etiketler birbirinden en az 28px uzakta dursun, çakışmasın.
   - Nokta harfleri (`Z`, `Y`, `E`, `W`) ve doğru/eğri adları (`B1` vb.) çizginin üstüne değmesin; noktadan 14-20px açık beyaz boşluğa yerleştirilsin.
   - Renk paleti: `#1E3A8A`, `#B91C1C`, `#047857`, `#B45309`, `#6D28D9`, `#111827`, `#4B5563`. Başlık ve etiketler temiz Türkçe olsun.
4. GÜVENLİK:
   - `<script>`, `<foreignObject>`, `on*` olayları, dış URL (`http://`, `https://`, `data:`) ve `<image>` KESİNLİKLE YASAKTIR.
"""


def svg_geometry_hint(user_message: str, blueprint: Optional[Dict[str, Any]] = None) -> str:
    """Yalnızca ilgili diyagram türü istendiğinde kısa geometrik yerleşim ipucu üretir."""
    low = (user_message or "").lower()
    bp_frame = str((blueprint or {}).get("frame_type") or "").lower()
    has_bp = bool(blueprint)

    if bp_frame == "edgeworth_box" or (
        has_bp and ("edgeworth" in low or "pareto" in low)
    ):
        return (
            "GEOMETRİ İPUCU (4 Kenarlı Kutu / Edgeworth): Kutu `x=120 y=115 width=680 height=400` olsun; "
            "iç eğrileri ve bütçe doğrusunu `<clipPath id='boxClip'>` ile bu kutunun içine kırp. "
            "Köşe ve eksen etiketlerini kutu kenarlarının DIŞINA ferah boşlukla yerleştir (üst y=96, alt y=552, sol x=98, sağ x=816). "
            "Bütçe doğrusu üzerindeki her teğetlik noktasında (ör. Z, Y) Bézier kontrol noktalarını bütçe doğrusunun eğim vektörü doğrultusunda tut; "
            "referans reçetede olmayan ekstra öğe (ör. istenmemişse sözleşme eğrisi veya W) EKLEME."
        )
    if "edgeworth" in low or "sözleşme eğri" in low or "sozlesme egri" in low:
        return (
            "GEOMETRİ İPUCU (Edgeworth Kutusu): 4 kapalı kenarlı kutu `x=120 y=115 width=680 height=400` "
            "(O_A=(120,515) sol-alt, O_B=(800,115) sağ-üst; üst eksen etiketi y=96, alt eksen etiketi y=558). "
            "İç eğrileri `<clipPath id='boxClip'>` içine al. "
            "Sözleşme eğrisi (#047857) O_A'dan O_B'ye uzanan pürüzsüz diyagonal/S eğrisi olsun ve üstünde 3 teğetlik noktası bulunsun. "
            "Başlangıç donanımı W noktası sözleşme eğrisinin DIŞINDA (ör. sağ-altında) dursun; W'den geçen mavi U_A(W) ve kırmızı U_B(W) "
            "eğrileri W ve ikinci kesişim noktası arasında kapalı göz-biçimli Pareto iyileştirme merceğini (`fill='#10B981' fill-opacity='0.22'`) oluştursun."
        )
    if "dalgal" in low and ("farks" in low or "kay" in low):
        return (
            "GEOMETRİ İPUCU (Dalgalı Farksızlık Eğrisi): YALNIZCA tek tüketici L-ekseni (O=(110,530), X malı yatay, Y malı dikey). "
            "Eğriyi ardışık 2-3 kübik Bézier (`C`) segmentiyle belirgin biçimde dalgalı (hem dışbükey hem içbükey kıvrımlı) çiz; "
            "düz negatif eğimli bütçe doğrusunu (`<line>`) en az 2 ayrı teğetlik noktasında (`E₁`, `E₂`) eğriye tam teğet yerleştir "
            "(teğetlik noktalarında Bézier kontrol kollarını bütçe doğrusunun yön vektörü üzerinde hizala) ve bu noktaları koyu dairelerle işaretle."
        )
    if "dairesel ak" in low or "circular flow" in low:
        return (
            "GEOMETRİ İPUCU (Dairesel Akım): Sol/sağ kutular (Hanehalkları, Firmalar) ve üst/alt piyasalar (Mal/Hizmet, Üretim Faktörleri) "
            "etrafında saat yönünde reel akım (mavi) ve ters yönde parasal akım (yeşil/kırmızı) kavisli oklarını (<marker>) çakışmasız yerleştir."
        )
    return ""

_SVG_STRONG_PATTERNS: Tuple[str, ...] = (
    r"\bedgeworth\b",
    r"sözleşme\s+eğri|sozlesme\s+egri|contract\s+curve",
    r"pareto\s+etkin\s+tahsis|pareto\s+(?:iyile[şs]tirme\s+)?merce[ğg]i",
    r"genel\s+dengenin\s+olmad[ıi][ğg][ıi]",
    r"dalgal[ıi]\s+(?:farks[ıi]zl[ıi]k|kay[ıi]ts[ıi]zl[ıi]k|e[şs][üu]r[üu]n)",
    r"dairesel\s+ak[ıi]m|circular\s+flow",
    r"ak[ıi][şs]\s+(?:[şs]emas[ıi]|diyagram[ıi])|flowchart",
    r"kavram\s+haritas[ıi]|venn\s+(?:[şs]emas[ıi]|diyagram[ıi])",
    r"oyun\s+a[ğg]ac[ıi]|karar\s+a[ğg]ac[ıi]|extensive\s+form",
    r"\bsvg\b|vekt[öo]r\s+(?:grafik|diyagram|[çc]izim)",
)

_SVG_CONCEPTUAL_PATTERNS: Tuple[str, ...] = (
    r"farks[ıi]zl[ıi]k\s+e[ğg]ri|kay[ıi]ts[ıi]zl[ıi]k\s+e[ğg]ri|indifference\s+curve",
    r"e[şs][üu]r[üu]n\s+e[ğg]ri|isoquant",
    r"b[üu]k[üu]k\s+talep|kinked\s+demand",
    r"kavramsal\s+(?:grafik|diyagram|[şs]ema)|[şs]ematik\s+(?:grafik|diyagram)",
)

_MATPLOTLIB_DATA_OR_MATH_PATTERNS: Tuple[str, ...] = (
    r"\b(?:tpl|mpl|apl|tc|mc|ac|atc|avc|afc)\b",
    r"[a-zA-Z]\s*\([a-zA-Z,\s]+\)\s*=",
    r"\b(?:y|q|p|tc|tp|u|f)\s*=\s*[-+0-9a-zA-Z\.\(\)]+[\^\*\+\-/]",
    r"\b(?:csv|excel|tablo|histogram|bar\s+chart|[çc]ubuk|s[üu]tun|pasta|regresyon|zaman\s+serisi|scatter|da[ğg][ıi]l[ıi]m|korelasyon)\b",
    r"\b(?:tcmb|fred|enflasyon|t[üu]fe|gsyh|dolar|kur|faiz\s+oran[ıi]\s+verisi)\b",
)

_FORBIDDEN_TAGS = {
    "script", "foreignobject", "iframe", "object", "embed", "image",
    "audio", "video", "animate", "animatetransform", "animatemotion", "set", "handler",
}
_DRAW_TAGS = {"path", "line", "polyline", "polygon", "circle", "ellipse", "rect"}
_UNSAFE_URL_RE = re.compile(r"(?:javascript:|vbscript:|data:|https?://|file://)", re.IGNORECASE)
_TRANSLATE_RE = re.compile(r"translate\(\s*([+-]?\d+(?:\.\d+)?)(?:[\s,]+([+-]?\d+(?:\.\d+)?))?\s*\)")


def should_use_svg_diagram(
    user_message: str,
    doc_context: str = "",
    has_reference_image: bool = False,
    blueprint: Optional[Dict[str, Any]] = None,
) -> bool:
    """Kavramsal ders kitabı diyagramlarında True, veri/açık denklemde False döndürür."""
    if isinstance(blueprint, dict):
        bp_mode = str(blueprint.get("diagram_mode") or "").strip().lower()
        if bp_mode == "svg":
            return True
        if bp_mode == "matplotlib":
            return False

    low = (user_message or "").lower()
    if any(re.search(pat, low) for pat in _SVG_STRONG_PATTERNS):
        return True
    if any(re.search(pat, low) for pat in _MATPLOTLIB_DATA_OR_MATH_PATTERNS):
        return False
    if has_reference_image:
        return False
    if len(re.findall(r"\b\d+(?:[.,]\d+)?\b", low)) >= 4:
        return False
    return any(re.search(pat, low) for pat in _SVG_CONCEPTUAL_PATTERNS)


def extract_svg_and_summary(raw_text: str) -> Tuple[str, str]:
    """Model yanıtından <svg>...</svg> bloğunu ve kısa özet metnini ayırır."""
    txt = (raw_text or "").strip()
    if not txt:
        return "", ""
    fenced = re.findall(r"```(?:svg|xml)?\s*(<svg[\s\S]*?</svg>)\s*```", txt, flags=re.IGNORECASE)
    if fenced:
        svg_code = max(fenced, key=len).strip()
        summary = re.sub(r"```(?:svg|xml)?\s*<svg[\s\S]*?</svg>\s*```", "", txt, flags=re.IGNORECASE).strip()
    else:
        m = re.search(r"(<svg\b[\s\S]*?</svg>)", txt, flags=re.IGNORECASE)
        svg_code = m.group(1).strip() if m else ""
        summary = (txt[:m.start()] + "\n" + txt[m.end():]).strip() if m else ""
    summary_lines = [ln.strip() for ln in summary.splitlines() if ln.strip() and not ln.strip().startswith("```")]
    return svg_code, "\n".join(summary_lines[:6]).strip()


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1].lower() if "}" in tag else tag.lower()


def _parse_float(val: Optional[str], default: Optional[float] = 0.0) -> Optional[float]:
    if val is None:
        return default
    try:
        num = float(re.sub(r"(?:px|pt|em|rem|%)$", "", str(val).strip(), flags=re.IGNORECASE))
        return num if math.isfinite(num) else None
    except ValueError:
        return None


def _parse_translate(transform: str) -> Tuple[float, float]:
    dx = dy = 0.0
    for m in _TRANSLATE_RE.finditer(transform or ""):
        dx += _parse_float(m.group(1), 0.0) or 0.0
        dy += (_parse_float(m.group(2), 0.0) or 0.0) if m.group(2) else 0.0
    return dx, dy


def _err(msg: str) -> Dict[str, Any]:
    return {"ok": False, "svg": "", "error": msg, "geometry_issues": ["INVALID_SVG"]}


def sanitize_and_validate_svg(svg_raw: str) -> Dict[str, Any]:
    """SVG'yi güvenlik ve mekanik geometri açısından doğrular ve temizler."""
    raw = (svg_raw or "").strip()
    if not raw or "<svg" not in raw.lower():
        return _err("Geçerli <svg> bloğu bulunamadı.")
    if re.search(r"<!(?:DOCTYPE|ENTITY)\b", raw, flags=re.IGNORECASE):
        return _err("Güvenlik: DOCTYPE/ENTITY içeren SVG reddedildi.")
    if re.search(r"\b(?:NaN|Infinity|-Infinity)\b", raw):
        return _err("SVG koordinatlarında NaN/Infinity tespit edildi.")

    try:
        ET.register_namespace("", "http://www.w3.org/2000/svg")
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        return _err(f"SVG XML sözdizimi hatası: {exc}")
    if _local_tag(root.tag) != "svg":
        return _err("Kök eleman <svg> değil.")

    vb_parts = [p for p in re.split(r"[\s,]+", (root.attrib.get("viewBox") or root.attrib.get("viewbox") or "").strip()) if p]
    if len(vb_parts) == 4:
        nums = [_parse_float(p, None) for p in vb_parts]
        if any(n is None for n in nums):
            return _err("Geçersiz viewBox koordinatları.")
        vx, vy, vw, vh = [float(n) for n in nums]  # type: ignore[arg-type]
    else:
        vx, vy = 0.0, 0.0
        vw = _parse_float(root.attrib.get("width"), 920.0) or 920.0
        vh = _parse_float(root.attrib.get("height"), 620.0) or 620.0
        root.set("viewBox", f"0 0 {int(vw)} {int(vh)}")

    if not (200.0 <= vw <= 4000.0 and 160.0 <= vh <= 4000.0):
        return _err(f"Uygunsuz SVG boyutu: {vw}x{vh}")
    root.set("width", str(int(round(vw))))
    root.set("height", str(int(round(vh))))

    draw_count = 0
    text_boxes: List[Tuple[str, float, float, float, float]] = []
    issues: List[str] = []

    def _walk(elem: ET.Element, ox: float, oy: float, in_defs: bool) -> None:
        nonlocal draw_count
        tx, ty = _parse_translate(elem.attrib.get("transform", ""))
        cx, cy = ox + tx, oy + ty

        for child in list(elem):
            ltag = _local_tag(child.tag)
            if ltag in _FORBIDDEN_TAGS:
                elem.remove(child)
                continue

            for k in list(child.attrib.keys()):
                lk = k.split("}", 1)[-1].lower()
                v = str(child.attrib.get(k) or "")
                if lk.startswith("on"):
                    del child.attrib[k]
                elif lk in ("href", "src", "style") and _UNSAFE_URL_RE.search(re.sub(r"\s+", "", v)):
                    del child.attrib[k]

            child_in_defs = in_defs or ltag in ("defs", "marker", "clippath", "pattern")
            if not child_in_defs:
                if ltag in _DRAW_TAGS:
                    is_bg_rect = (
                        ltag == "rect"
                        and (_parse_float(child.attrib.get("width"), 0.0) or 0.0) >= vw * 0.92
                        and (_parse_float(child.attrib.get("height"), 0.0) or 0.0) >= vh * 0.92
                    )
                    if not is_bg_rect:
                        draw_count += 1
                elif ltag == "text":
                    # PyMuPDF paint-order="stroke" desteklemediği için text stroke'unu temizle (beyaz hale yazıyı gizlemesin)
                    for sk in ("stroke", "stroke-width", "stroke-linejoin", "paint-order"):
                        child.attrib.pop(sk, None)
                    if not child.attrib.get("fill") or str(child.attrib.get("fill")).strip().lower() in ("none", "#fff", "#ffffff", "white"):
                        child.set("fill", "#111827")
                    txt_val = "".join(child.itertext()).strip()
                    if txt_val:
                        px = _parse_float(child.attrib.get("x"), None)
                        py = _parse_float(child.attrib.get("y"), None)
                        if px is not None and py is not None:
                            gx, gy = cx + px, cy + py
                            if gx < vx - 14 or gx > vx + vw + 14 or gy < vy - 10 or gy > vy + vh + 14:
                                issues.append(f"FLYING_LABEL: '{txt_val[:30]}' etiketi viewBox dışına taşmış ({gx:.0f}, {gy:.0f})!")
                            fs = _parse_float(child.attrib.get("font-size"), 13.0) or 13.0
                            est_w = max(14.0, len(txt_val) * fs * 0.52)
                            est_h = max(10.0, fs * 1.05)
                            anchor = (child.attrib.get("text-anchor") or "start").strip().lower()
                            x0 = gx - est_w / 2.0 if anchor == "middle" else (gx - est_w if anchor == "end" else gx)
                            text_boxes.append((txt_val[:30], x0, gy - est_h, x0 + est_w, gy))

            _walk(child, cx, cy, child_in_defs)

    _walk(root, 0.0, 0.0, False)

    if draw_count < 3:
        issues.append(f"EMPTY_PLOT: SVG içinde yeterli çizim öğesi yok ({draw_count} adet).")
    if len(text_boxes) < 2:
        issues.append(f"MISSING_LABELS: SVG içinde yeterli başlık/eksen etiketi yok ({len(text_boxes)} adet).")

    for i in range(len(text_boxes)):
        t1, x0a, y0a, x1a, y1a = text_boxes[i]
        for j in range(i + 1, len(text_boxes)):
            t2, x0b, y0b, x1b, y1b = text_boxes[j]
            ix = max(0.0, min(x1a, x1b) - max(x0a, x0b))
            iy = max(0.0, min(y1a, y1b) - max(y0a, y0b))
            inter = ix * iy
            if inter > 0:
                min_a = max(1.0, min((x1a - x0a) * (y1a - y0a), (x1b - x0b) * (y1b - y0b)))
                if inter / min_a >= 0.35:
                    issues.append(f"TEXT_OVERLAP: '{t1}' ile '{t2}' metin etiketleri çakışıyor!")

    clean_svg = ET.tostring(root, encoding="unicode")
    if "xmlns=" not in clean_svg[:140]:
        clean_svg = clean_svg.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1)

    return {
        "ok": True, "svg": clean_svg, "error": "",
        "geometry_issues": list(dict.fromkeys(issues))[:6],
        "draw_count": draw_count, "text_count": len(text_boxes),
    }


def rasterize_svg_to_png_bytes(svg_text: str, dpi: int = 150) -> Optional[bytes]:
    """Görsel hakemin SVG'yi gerçek pikselleriyle incelemesi için PNG baytına çevirir."""
    try:
        import pymupdf  # type: ignore
        doc = pymupdf.open(stream=svg_text.encode("utf-8"), filetype="svg")
        try:
            return doc[0].get_pixmap(dpi=dpi, alpha=False).tobytes("png")
        finally:
            doc.close()
    except Exception:
        return None


def save_svg_plot(svg_text: str, plots_dir: Path, url_prefix: str) -> Tuple[Path, str]:
    """Sterilize SVG dosyasını diske yazar ve (Path, URL) döndürür."""
    plots_dir.mkdir(parents=True, exist_ok=True)
    fname = f"svg_{uuid.uuid4().hex[:10]}.svg"
    out_path = plots_dir / fname
    out_path.write_text(svg_text, encoding="utf-8")
    return out_path, f"{url_prefix}/{fname}"
