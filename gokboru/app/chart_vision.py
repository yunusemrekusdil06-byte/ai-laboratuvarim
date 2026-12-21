"""GÖKBÖRÜ AI v8.1 — Referans Görsel Yapısal Analiz (Vision Blueprint) Modülü.

Dosya: gokboru/app/chart_vision.py
Amaç:
  Kullanıcı ders kitabı fotoğrafı veya şema yüklediğinde grafik çizmeden önce
  tek seferlik hızlı (2-6 sn) bir Vision analizi ile görselin yapısal geometrisini
  (eksen türü, eğrilerin kesin biçimi, teğetlik/kesişim noktaları, Türkçe etiketler
  ve `svg` vs `matplotlib` motor seçimi) JSON olarak çıkarır.

  Bu sayede:
  1. Kavramsal kitap diyagramları (Edgeworth kutusu, dalgalı/konveks-olmayan
     farksızlık eğrileri, sayısal ölçeği olmayan şemalar) yanlışlıkla Matplotlib'e
     atılmaz; doğrudan Vektör SVG motoruna yönlendirilir.
  2. Kodlayıcı/SVG zincirinde metin-tabanlı güçlü modeller (ör. 550B Ultra / 120B)
     bile fotoğrafı körlemesine değil, tam geometrik reçetesiyle çizer.
"""

from __future__ import annotations

import base64
import json
import re
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Sequence, Tuple


_BLUEPRINT_PROMPT = """Görev: Ekli ders kitabı/grafik görselini ve kullanıcı isteğini analiz et; YALNIZCA geçerli bir JSON nesnesi döndür.

JSON şeması (birebir bu anahtarları kullan):
{
  "diagram_mode": "svg" veya "matplotlib",
  "title": "Görseldeki ana başlık (Türkçe, yoksa kullanıcı isteğine uygun kısa başlık)",
  "frame_type": "edgeworth_box" | "cartesian_2axis" | "two_panel" | "schematic",
  "has_numeric_axes": true veya false,
  "axes_and_corners": [
    "Örn: Sol-alt köşe: A Tüketicisi, Sağ-üst köşe: B Tüketicisi, Sol dikey eksen: Gıda, Sağ dikey eksen: Gıda, Üst yatay eksen: Enerji, Alt yatay eksen: Enerji"
  ],
  "curves": [
    {
      "name": "Eğrinin veya doğrunun adı (ör. B1 Bütçe Doğrusu, A'nın Farksızlık Eğrisi)",
      "color_hint": "Görseldeki veya uygun akademik renk (ör. siyah, koyu bordo, lacivert)",
      "shape": "KESİN geometrik biçim: 'straight_line' | 'convex_to_origin' | 'concave_to_origin' | 'wavy_nonconvex' | 's_curve' | 'u_curve' | 'other'",
      "geometry_detail": "Eğrinin nereden başlayıp nereye gittiği, kaç kıvrımı/çukur/tepesi olduğu, hangi noktalarda hangi doğruya teğet olduğu veya kestiği (somut sol/sağ/üst/alt konumlarla)"
    }
  ],
  "key_points": [
    {
      "label": "Nokta etiketi (ör. Z, Y, E*, W)",
      "x_pct": 0-100 arası yatay göreli konum (0=sol kenar, 100=sağ kenar),
      "y_pct": 0-100 arası dikey göreli konum (0=alt kenar, 100=üst kenar),
      "relation": "Hangi eğrilerin teğetlik veya kesişim noktası olduğu"
    }
  ],
  "must_avoid": [
    "Çizimde kaçınılması gereken en kritik 1-2 hata (ör. 'Farksızlık eğrisini düz çizgi yapma', 'Z ve Y noktalarını aynı noktada çakıştırma')"
  ]
}

MOTOR SEÇİM KURALI (`diagram_mode`):
- "svg" seç: Sayısal eksen ölçeği olmayan kavramsal ders kitabı diyagramları, Edgeworth kutuları (4 kenarlı kutu), dalgalı/kıvrımlı/konveks-olmayan farksızlık veya eşürün eğrileri, dairesel akım, Venn, oyun ağacı, akış şemaları.
- "matplotlib" seç: Eksenlerde belirgin sayısal değerler/birimler, açık matematiksel fonksiyonlar (TPL/MPL/TC/MC/AC), veri tabloları, çubuk/pasta/histogram/dağılım/regresyon grafikleri.

KURAL: Yalnızca geçerli JSON yaz; markdown açıklaması ekleme."""


def _shrink_jpeg(mime: str, raw_b: bytes, max_side: int = 1024) -> Tuple[str, bytes]:
    if not raw_b:
        return mime, raw_b
    try:
        import io
        from PIL import Image, ImageOps  # type: ignore

        with Image.open(io.BytesIO(raw_b)) as im:
            im = ImageOps.exif_transpose(im)
            w, h = im.size
            if max(w, h) > max_side:
                scale = max_side / float(max(w, h))
                im = im.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)
            if im.mode not in ("RGB", "L"):
                im = im.convert("RGB")
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=82, optimize=True)
            out_b = buf.getvalue()
            if out_b:
                return "image/jpeg", out_b
    except Exception:
        pass
    return mime, raw_b


def _extract_json_obj(raw_txt: str) -> Optional[Dict[str, Any]]:
    txt = (raw_txt or "").strip()
    if not txt:
        return None
    m = re.search(r"\{[\s\S]*\}", txt)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
        if isinstance(obj, dict) and ("diagram_mode" in obj or "curves" in obj):
            return obj
    except Exception:
        pass
    return None


def _call_nv_vision_json(
    api_key: str,
    model_id: str,
    prompt: str,
    mime: str,
    img_b64: str,
    timeout: int = 18,
) -> Tuple[Optional[Dict[str, Any]], str]:
    payload = {
        "model": model_id,
        "messages": [
            {"role": "system", "content": "Yalnızca geçerli JSON nesnesi döndür."},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{img_b64}"}},
                ],
            },
        ],
        "temperature": 0.0,
        "max_tokens": 1400,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    req = urllib.request.Request(
        "https://integrate.api.nvidia.com/v1/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "GokboruAI/8.1",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8", errors="ignore"))
            txt = str(((body.get("choices") or [{}])[0].get("message") or {}).get("content") or "")
            parsed = _extract_json_obj(txt)
            if parsed is not None:
                return parsed, f"nvidia/{model_id}"
            return None, f"{model_id}: geçersiz JSON"
    except urllib.error.HTTPError as exc:
        err_b = exc.read().decode("utf-8", errors="ignore")[:140]
        return None, f"{model_id} HTTP {exc.code}: {err_b}"
    except Exception as exc:
        return None, f"{model_id}: {exc}"


def _call_gemini_vision_json(
    api_key: str,
    prompt: str,
    mime: str,
    img_b64: str,
    timeout: int = 20,
) -> Tuple[Optional[Dict[str, Any]], str]:
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-3-flash-preview:generateContent"
    )
    payload = {
        "systemInstruction": {"parts": [{"text": "Yalnızca geçerli JSON nesnesi döndür."}]},
        "contents": [{
            "parts": [
                {"text": prompt},
                {"inline_data": {"mime_type": mime, "data": img_b64}},
            ]
        }],
        "generationConfig": {
            "temperature": 0.0,
            "maxOutputTokens": 2048,
            "thinkingConfig": {"thinkingBudget": 512},
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
            "User-Agent": "GokboruAI/8.1",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8", errors="ignore"))
            parts = ((body.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
            txt = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict) and not p.get("thought"))
            parsed = _extract_json_obj(txt)
            if parsed is not None:
                return parsed, "gemini/gemini-3-flash-preview"
            return None, "gemini-3-flash-preview: geçersiz JSON"
    except urllib.error.HTTPError as exc:
        err_b = exc.read().decode("utf-8", errors="ignore")[:140]
        return None, f"gemini-3-flash-preview HTTP {exc.code}: {err_b}"
    except Exception as exc:
        return None, f"gemini-3-flash-preview: {exc}"


def analyze_reference_image(
    image_mime: str,
    image_bytes: bytes,
    user_request: str,
    nvidia_raw_keys: str = "",
    gemini_raw_keys: str = "",
) -> Dict[str, Any]:
    """Referans görselden yapısal geometri reçetesi (Vision Blueprint) çıkarır.

    Önce canlı Gemini 3 Flash (429/503/hata olursa anında NVIDIA Qwen4-35B ve
    Nemotron Super-VL-120B yedeklerine düşer — tek sağlayıcıya kör bağımlılık yok).
    """
    nkeys = [k.strip() for k in str(nvidia_raw_keys or "").split(",") if k.strip()]
    gkeys = [k.strip() for k in str(gemini_raw_keys or "").split(",") if k.strip()]
    if (not nkeys and not gkeys) or not image_bytes:
        return {}

    s_mime, s_bytes = _shrink_jpeg(image_mime or "image/jpeg", image_bytes, max_side=1280)
    img_b64 = base64.b64encode(s_bytes).decode("ascii")
    prompt = f"KULLANICI İSTEĞİ: {user_request[:450]}\n\n{_BLUEPRINT_PROMPT}"

    t0 = time.perf_counter()
    attempts: List[Tuple[str, str]] = []
    if gkeys:
        attempts.append(("gemini", gkeys[0]))
    if nkeys:
        attempts.append(("nvidia:qwen/qwen4-35b-a3b", nkeys[0]))
        attempts.append(("nvidia:nvidia/nemotron-3.5-super-vl-120b-a12b", nkeys[0]))

    for target, key in attempts:
        if target == "gemini":
            parsed, info = _call_gemini_vision_json(key, prompt, s_mime, img_b64, timeout=18)
        else:
            model_id = target.split(":", 1)[1]
            parsed, info = _call_nv_vision_json(key, model_id, prompt, s_mime, img_b64, timeout=22)

        if parsed:
            mode = str(parsed.get("diagram_mode") or "").strip().lower()
            frame = str(parsed.get("frame_type") or "").strip().lower()
            has_num = bool(parsed.get("has_numeric_axes"))
            curves = parsed.get("curves") if isinstance(parsed.get("curves"), list) else []
            has_wavy = any(
                str((c or {}).get("shape") or "").lower() in ("wavy_nonconvex", "s_curve")
                for c in curves if isinstance(c, dict)
            )
            if frame in ("edgeworth_box", "schematic") or (has_wavy and not has_num):
                mode = "svg"
            elif mode not in ("svg", "matplotlib"):
                mode = "matplotlib" if has_num else "svg"

            parsed["diagram_mode"] = mode
            parsed["analyzer_model"] = info
            parsed["elapsed_sec"] = round(time.perf_counter() - t0, 2)
            return parsed

    return {}


def format_blueprint_for_prompt(blueprint: Dict[str, Any], target: str = "svg") -> str:
    """Vision Blueprint sözlüğünü kodlayıcı/SVG modeli için net geometrik yönergeye çevirir."""
    if not blueprint or not isinstance(blueprint, dict):
        return ""

    lines: List[str] = ["=== REFERANS GÖRSEL GEOMETRİ REÇETESİ (BİREBİR UY!) ==="]
    title = str(blueprint.get("title") or "").strip()
    frame = str(blueprint.get("frame_type") or "").strip()
    if title:
        lines.append(f"- Başlık: {title}")
    if frame:
        lines.append(f"- Çerçeve Türü: {frame}")

    axes = blueprint.get("axes_and_corners")
    if isinstance(axes, list) and axes:
        lines.append("- Eksenler ve Köşeler: " + " | ".join(str(a).strip() for a in axes[:8] if str(a).strip()))

    curves = blueprint.get("curves")
    if isinstance(curves, list) and curves:
        lines.append("- Eğriler ve Doğrular:")
        for c in curves[:8]:
            if not isinstance(c, dict):
                continue
            cname = str(c.get("name") or "Eğri").strip()
            color = str(c.get("color_hint") or "").strip()
            shape = str(c.get("shape") or "").strip()
            detail = str(c.get("geometry_detail") or "").strip()
            lines.append(f"  * {cname} [{shape}, renk: {color}]: {detail}")

    pts = blueprint.get("key_points")
    if isinstance(pts, list) and pts:
        lines.append("- Kritik Noktalar:")
        for p in pts[:8]:
            if not isinstance(p, dict):
                continue
            lbl = str(p.get("label") or "").strip()
            rel = str(p.get("relation") or "").strip()
            try:
                xp = max(5.0, min(95.0, float(p.get("x_pct"))))
                yp = max(5.0, min(95.0, float(p.get("y_pct"))))
                if target == "svg":
                    # Kutu içi: x in [120, 800], y in [115, 515] (SVG y aşağı artar!)
                    sx = int(round(120 + (xp / 100.0) * 680))
                    sy = int(round(515 - (yp / 100.0) * 400))
                    coord_txt = f"(yaklaşık SVG x={sx}, y={sy}; kutu x={xp:.0f}%, y={yp:.0f}%)"
                else:
                    coord_txt = f"(göreli x={xp:.0f}%, y={yp:.0f}%)"
            except Exception:
                coord_txt = ""
            lines.append(f"  * Nokta {lbl} {coord_txt}: {rel}")

    avoid = blueprint.get("must_avoid")
    if isinstance(avoid, list) and avoid:
        lines.append("- KESİNLİKLE KAÇIN: " + "; ".join(str(x).strip() for x in avoid[:4] if str(x).strip()))

    return "\n".join(lines)
