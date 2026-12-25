"""Blok II (Faz 59–63) Sözleşme Testleri: ECharts SVG, 8-Yönlü AABB, Mermaid/3D, MathJax SVG & PDF Köprüsü."""

from __future__ import annotations

import base64
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "gokboru"))

from app.pdf_chart_bridge import prepare_client_charts_for_pdf, sanitize_client_svg  # noqa: E402


def test_faz59_62_js_syntax_and_aabb_zero_overlap() -> None:
    static_dir = REPO_ROOT / "gokboru" / "static"
    for name in ("label_layout.js", "data_chart_v2.js", "diagram_and_3d_v2.js", "math_svg_v2.js"):
        fpath = static_dir / name
        assert fpath.is_file(), f"Eksik JS dosyası: {name}"
        subprocess.run(["node", "--check", str(fpath)], check=True)

    # Faz 60: Aynı noktaya yığılan 4 etiketi sıfır çakışmayla yerleştirme testi (gerçek Node.js)
    js_test = r"""
const LL = require('./gokboru/static/label_layout.js');
const labels = [
  { text: 'E* (30, 40)', x: 250, y: 200 },
  { text: 'Talep (D)', x: 250, y: 200 },
  { text: 'Arz (S)', x: 250, y: 200 },
  { text: 'Vergi E1', x: 250, y: 200 },
];
const placed = LL.resolveLabelCollisions(labels, { x_min: 0, x_max: 680, y_min: 0, y_max: 400 });
for (let i = 0; i < placed.length; i++) {
  if (!placed[i].collision_free) throw new Error('Cakisma cozulemedi: ' + i);
  for (let j = i + 1; j < placed.length; j++) {
    const a = { x: placed[i].placed_x, y: placed[i].placed_y, w: placed[i].w, h: placed[i].h };
    const b = { x: placed[j].placed_x, y: placed[j].placed_y, w: placed[j].w, h: placed[j].h };
    if (LL.intersects(a, b, 1)) throw new Error('AABB cakisiyor: ' + i + ',' + j);
  }
}
console.log('AABB_ZERO_OVERLAP_OK');
"""
    proc = subprocess.run(["node", "-e", js_test], cwd=str(REPO_ROOT), capture_output=True, text=True, check=True)
    assert "AABB_ZERO_OVERLAP_OK" in proc.stdout


def test_faz63_pdf_chart_bridge_xss_sanitization_and_png() -> None:
    dirty_svg = (
        '<svg viewBox="0 0 100 100" onload="alert(1)">'
        '<script>evil()</script>'
        '<foreignObject><div>bad</div></foreignObject>'
        '<a href="javascript:alert(2)"><circle cx="50" cy="50" r="20"/></a>'
        "</svg>"
    )
    clean = sanitize_client_svg(dirty_svg)
    assert "<script" not in clean.lower()
    assert "onload=" not in clean.lower()
    assert "foreignobject" not in clean.lower()
    assert "javascript:" not in clean.lower()
    assert "<circle" in clean

    fake_png = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32).decode("ascii")
    ready = prepare_client_charts_for_pdf(
        [
            {"title": "IS-LM Dengesi", "svg": dirty_svg},
            {"title": "Enflasyon Serisi", "png_base64": f"data:image/png;base64,{fake_png}"},
        ]
    )
    assert len(ready) == 2
    assert ready[0].kind == "svg" and ready[0].data_uri.startswith("data:image/svg+xml;base64,")
    assert ready[1].kind == "png" and ready[1].png_bytes.startswith(b"\x89PNG\r\n\x1a\n")
