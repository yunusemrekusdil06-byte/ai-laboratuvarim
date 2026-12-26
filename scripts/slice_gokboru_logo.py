#!/usr/bin/env python3
"""Faz 7 — Gerçek Piksel 8 Katmanlı GÖKBÖRÜ Logo Dilimleyici (scripts/slice_gokboru_logo.py).

Kural:
  - Sahte HTML/CSS font veya SVG/Canvas kavis YASAK.
  - Kaynak metalik GÖKBÖRÜ görselini PIL + NumPy ile yumuşak alpha maskesiyle
    8 gerçek piksel şeffaf WebP katmanına böler:
      7 harf (G, Ö, K, B, Ö, R, Ü — 3 çift camgöbeği kurt gözü dahil)
      + 8. katman gerçek metalik alt kavis.
  - Yatay vadi (y_split) ve 6 dikey vadi tespitiyle sıfır piksel kaymasıyla
    manifest.json + logo_header.webp + PWA icon-192.png / icon-512.png üretir.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from PIL import Image


def soft_black_to_alpha(rgb: np.ndarray, low: float = 32.0, high: float = 72.0) -> np.ndarray:
    """Saf siyah arka planı yumuşak geçişli şeffaf alfa kanalına çevirir."""
    rgb_f = rgb.astype(np.float32)
    lum = np.max(rgb_f, axis=2)
    blue_boost = np.clip((rgb_f[:, :, 2] - rgb_f[:, :, 0]) * 1.4, 0.0, 60.0)
    alpha = np.clip((lum + blue_boost - low) / max(1.0, (high - low)), 0.0, 1.0)
    # Hafif gamma ile mavi göz parıltısını ve gümüş kenarları koru
    alpha = np.power(alpha, 0.85)
    rgba = np.zeros((rgb.shape[0], rgb.shape[1], 4), dtype=np.uint8)
    rgba[:, :, :3] = rgb
    rgba[:, :, 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
    return rgba


def find_y_split(alpha: np.ndarray) -> int:
    """Harfler ile alt metalik kavis arasındaki yatay karanlık vadiyi bulur."""
    row_energy = alpha.astype(np.float32).mean(axis=1)
    h = len(row_energy)
    # Alt %58 ile %86 arasında en karanlık satır
    y0 = int(h * 0.56)
    y1 = int(h * 0.88)
    valley_idx = y0 + int(np.argmin(row_energy[y0:y1]))
    return valley_idx


def find_7_letter_spans(alpha_top: np.ndarray) -> List[Tuple[int, int]]:
    """Üst şeritteki 7 harfin (G Ö K B Ö R Ü) dikey sütun aralıklarını bulur."""
    col_energy = alpha_top.astype(np.float32).max(axis=0)
    active = col_energy > 22.0
    spans: List[Tuple[int, int]] = []
    in_seg = False
    start = 0
    for x, flag in enumerate(active):
        if flag and not in_seg:
            start = x
            in_seg = True
        elif not flag and in_seg:
            if x - start >= 12:
                spans.append((start, x))
            in_seg = False
    if in_seg and len(active) - start >= 12:
        spans.append((start, len(active)))

    # Eğer tam 7 segment bulunmazsa 6 minimum vadiyle böl
    if len(spans) != 7:
        w = alpha_top.shape[1]
        col_sum = alpha_top.astype(np.float32).sum(axis=0)
        cuts = [0]
        step = w / 7.0
        for i in range(1, 7):
            c_est = int(round(i * step))
            lo = max(cuts[-1] + 15, c_est - int(step * 0.35))
            hi = min(w - 15, c_est + int(step * 0.35))
            cut = lo + int(np.argmin(col_sum[lo:hi]))
            cuts.append(cut)
        cuts.append(w)
        spans = [(cuts[i], cuts[i + 1]) for i in range(7)]
    return spans


def tight_bbox(alpha: np.ndarray, pad: int = 4) -> Tuple[int, int, int, int]:
    ys, xs = np.where(alpha > 10)
    if len(xs) == 0 or len(ys) == 0:
        return 0, 0, alpha.shape[1], alpha.shape[0]
    h, w = alpha.shape
    return (
        max(0, int(xs.min()) - pad),
        max(0, int(ys.min()) - pad),
        min(w, int(xs.max()) + 1 + pad),
        min(h, int(ys.max()) + 1 + pad),
    )


def detect_cyan_eye_box(rgb_crop: np.ndarray) -> Dict[str, float] | None:
    """Ö/Ü harfi üzerindeki camgöbeği kurt gözü çiftinin piksel kutusunu bulur."""
    r = rgb_crop[:, :, 0].astype(np.float32)
    g = rgb_crop[:, :, 1].astype(np.float32)
    b = rgb_crop[:, :, 2].astype(np.float32)
    # Gözler harfin üst %42'sinde yer alır ve mavi/camgöbeği baskındır
    top_h = max(10, int(rgb_crop.shape[0] * 0.44))
    cyan_mask = (b[:top_h, :] - r[:top_h, :] > 26) & (b[:top_h, :] > 70)
    ys, xs = np.where(cyan_mask)
    if len(xs) < 12:
        return None
    return {
        "x": int(xs.min()),
        "y": int(ys.min()),
        "w": int(xs.max() - xs.min() + 1),
        "h": int(ys.max() - ys.min() + 1),
    }


def slice_logo(src_path: Path, out_dir: Path) -> Dict[str, object]:
    out_dir.mkdir(parents=True, exist_ok=True)
    im = Image.open(src_path).convert("RGB")
    rgb = np.asarray(im)
    rgba = soft_black_to_alpha(rgb)

    # Master sıkı kırpma
    mx0, my0, mx1, my1 = tight_bbox(rgba[:, :, 3], pad=6)
    master_rgba = rgba[my0:my1, mx0:mx1]
    master_rgb = rgb[my0:my1, mx0:mx1]
    H, W = master_rgba.shape[:2]

    # Yatay vadi: üstte 7 harf + gözler, altta metalik kavis
    y_split = find_y_split(master_rgba[:, :, 3])
    top_rgba = master_rgba[:y_split, :]
    top_rgb = master_rgb[:y_split, :]
    bot_rgba = master_rgba[y_split:, :]

    spans = find_7_letter_spans(top_rgba[:, :, 3])
    chars = ["G", "Ö", "K", "B", "Ö", "R", "Ü"]
    ids = ["G", "O1", "K", "B", "O2", "R", "U"]

    layers: List[Dict[str, object]] = []
    wolf_eyes: List[Dict[str, object]] = []

    for idx, ((sx0, sx1), ch, lid) in enumerate(zip(spans, chars, ids)):
        # Göz parıltısını kesmemek için hafif yatay marj (komşu harfe taşmadan)
        pad_l = max(0, sx0 - 4) if idx == 0 else max((spans[idx - 1][1] + sx0) // 2, sx0 - 6)
        pad_r = min(W, sx1 + 4) if idx == 6 else min((sx1 + spans[idx + 1][0]) // 2, sx1 + 6)
        sub = top_rgba[:, pad_l:pad_r]
        lx0, ly0, lx1, ly1 = tight_bbox(sub[:, :, 3], pad=2)
        crop = sub[ly0:ly1, lx0:lx1]

        gx = pad_l + lx0
        gy = ly0
        gw = lx1 - lx0
        gh = ly1 - ly0

        fname = f"layer_{idx}_{lid}.webp"
        Image.fromarray(crop, mode="RGBA").save(out_dir / fname, format="WEBP", quality=95, method=6)

        has_eyes = ch in ("Ö", "Ü")
        eye_rel = None
        if has_eyes:
            eye_box = detect_cyan_eye_box(top_rgb[gy : gy + gh, gx : gx + gw])
            if eye_box:
                eye_rel = {
                    "layer_id": lid,
                    "x_pct": round((gx + eye_box["x"]) / W * 100.0, 4),
                    "y_pct": round((gy + eye_box["y"]) / H * 100.0, 4),
                    "w_pct": round(eye_box["w"] / W * 100.0, 4),
                    "h_pct": round(eye_box["h"] / H * 100.0, 4),
                }
                wolf_eyes.append(eye_rel)

        layers.append(
            {
                "id": lid,
                "char": ch,
                "kind": "letter",
                "has_eyes": has_eyes,
                "x": gx,
                "y": gy,
                "w": gw,
                "h": gh,
                "x_pct": round(gx / W * 100.0, 4),
                "y_pct": round(gy / H * 100.0, 4),
                "w_pct": round(gw / W * 100.0, 4),
                "h_pct": round(gh / H * 100.0, 4),
                "src": f"/static/splash_assets/{fname}",
            }
        )

    # 8. katman: gerçek metalik alt kavis
    ax0, ay0, ax1, ay1 = tight_bbox(bot_rgba[:, :, 3], pad=2)
    arc_crop = bot_rgba[ay0:ay1, ax0:ax1]
    arc_fname = "layer_7_arc.webp"
    Image.fromarray(arc_crop, mode="RGBA").save(out_dir / arc_fname, format="WEBP", quality=95, method=6)

    layers.append(
        {
            "id": "arc",
            "char": "ARC",
            "kind": "arc",
            "has_eyes": False,
            "x": ax0,
            "y": y_split + ay0,
            "w": ax1 - ax0,
            "h": ay1 - ay0,
            "x_pct": round(ax0 / W * 100.0, 4),
            "y_pct": round((y_split + ay0) / H * 100.0, 4),
            "w_pct": round((ax1 - ax0) / W * 100.0, 4),
            "h_pct": round((ay1 - ay0) / H * 100.0, 4),
            "src": f"/static/splash_assets/{arc_fname}",
        }
    )

    # Header / Login için tek parça yüksek kaliteli şeffaf logo_header.webp
    header_im = Image.fromarray(master_rgba, mode="RGBA")
    header_im.thumbnail((720, 320), Image.Resampling.LANCZOS)
    header_im.save(out_dir / "logo_header.webp", format="WEBP", quality=95, method=6)

    # PWA kare ikonlar (icon-192.png & icon-512.png — saf OLED #000000 zemin)
    for size in (192, 512):
        sq = Image.new("RGBA", (size, size), (0, 0, 0, 255))
        fg = Image.fromarray(master_rgba, mode="RGBA")
        fg.thumbnail((int(size * 0.88), int(size * 0.88)), Image.Resampling.LANCZOS)
        ox = (size - fg.width) // 2
        oy = (size - fg.height) // 2
        sq.alpha_composite(fg, (ox, oy))
        sq.convert("RGB").save(out_dir / f"icon-{size}.png", format="PNG", optimize=True)

    manifest = {
        "version": "v4-real-pixel-8layer",
        "width": W,
        "height": H,
        "y_split": y_split,
        "header_src": "/static/splash_assets/logo_header.webp",
        "layers": layers,
        "wolf_eyes": wolf_eyes,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    src = Path(sys.argv[1])
    out = Path(sys.argv[2])
    res = slice_logo(src, out)
    print(f"SLICED OK: master={res['width']}x{res['height']} y_split={res['y_split']} layers={len(res['layers'])} wolf_eyes={len(res['wolf_eyes'])}")
    for lyr in res["layers"]:
        print(f"  - {lyr['id']:3s} ({lyr['char']}): x={lyr['x']} y={lyr['y']} w={lyr['w']} h={lyr['h']}")
