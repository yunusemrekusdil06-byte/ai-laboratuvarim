"""Blok II (Faz 54–58) Sözleşme Testleri: Sıfır-OOM Hibrit Grafik Motoru v2.

Kapsam:
- Faz 54: chart-spec-v2 Pydantic v2 şeması + en fazla 1 turlu JSON onarımı
- Faz 55: math_safe.js (sıfır eval / new Function / expr-eval, gerçek Node.js çalıştırma)
- Faz 56 & 58: theory_engine_v2.js sözdizimi, etkileşimli sürgüler ve SVG dışa aktarım kancası
- Faz 57: theory_solver.js gerçek Node.js 1D kesişim (Arz-Talep + vergi kayması) ve +%15 sınır hesabı
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "gokboru"))

from app.chart_spec_v2 import (  # noqa: E402
    ChartSpecV2,
    is_safe_math_expression,
    validate_or_repair_chart_spec_v2,
)


def test_faz54_chart_spec_v2_schema_and_single_repair() -> None:
    valid_theory = {
        "engine": "theory",
        "title": "Arz ve Talep Dengesi (Vergi Etkisi)",
        "x_label": "Miktar (Q)",
        "y_label": "Fiyat (P)",
        "bounds": {"x_min": 0, "x_max": 60, "y_min": 0, "y_max": 120},
        "curves": [
            {"id": "demand", "label": "Talep (D)", "expr": "100 - 2*Q", "color": "#38bdf8"},
            {"id": "supply", "label": "Arz (S)", "expr": "10 + Q + tax", "color": "#f59e0b"},
        ],
        "sliders": [{"name": "tax", "label": "Birim Vergi (t)", "min": 0, "max": 30, "step": 1, "default": 0}],
        "intersections": [{"curve_a": "demand", "curve_b": "supply", "label": "E*"}],
    }
    spec, err, repaired = validate_or_repair_chart_spec_v2(valid_theory)
    assert err is None
    assert repaired is False
    assert isinstance(spec, ChartSpecV2)
    assert spec.schema_version == "chart-spec-v2"

    # Güvensiz ifade reddedilmeli
    assert is_safe_math_expression("100 - 2*Q + sin(Q)") is True
    assert is_safe_math_expression("eval('alert(1)')") is False
    assert is_safe_math_expression("window.location") is False
    assert is_safe_math_expression("constructor.constructor('return 1')()") is False

    # 1 turlu JSON onarımı çalışmalı
    broken = '{"engine": "theory", "title": "Bozuk"'
    spec2, err2, repaired2 = validate_or_repair_chart_spec_v2(
        broken,
        repair_fn=lambda _raw, _e: json.dumps(valid_theory),
    )
    assert err2 is None
    assert repaired2 is True
    assert spec2 is not None and spec2.engine == "theory"


def test_faz55_58_js_syntax_security_and_node_runtime_solver() -> None:
    static_dir = REPO_ROOT / "gokboru" / "static"
    for name in ("math_safe.js", "theory_solver.js", "theory_engine_v2.js"):
        fpath = static_dir / name
        assert fpath.is_file(), f"Eksik JS dosyası: {name}"
        subprocess.run(["node", "--check", str(fpath)], check=True)

    # Güvenlik anayasası: math_safe.js içinde eval / new Function / expr-eval çağrısı olmamalı
    ms_src = (static_dir / "math_safe.js").read_text(encoding="utf-8")
    assert "new Function(" not in ms_src
    assert "eval(" not in ms_src
    assert "require('expr-eval')" not in ms_src

    # Gerçek Node.js yürütme testi: Arz-Talep kesişimi + vergi sürgüsü kayması + XSS reddi
    js_check = r"""
const MathSafe = require('./gokboru/static/math_safe.js');
const Solver = require('./gokboru/static/theory_solver.js');

// 1) Güvenli hesaplama
const v = MathSafe.evaluateExpression('100 - 2*Q + sqrt(9)', { Q: 10 });
if (Math.abs(v - 83) > 1e-9) throw new Error('Yanlis sonuc: ' + v);

// 2) Enjeksiyon reddi
if (MathSafe.isSafeExpression("constructor('return process')()")) {
  throw new Error('Guvenlik acigi: constructor kabul edildi');
}

// 3) Arz-Talep: 100 - 2*Q = 10 + Q => Q*=30, P*=40
const r0 = Solver.findIntersections('100 - 2*Q', '10 + Q + tax', 0, 60, { tax: 0 });
if (r0.length !== 1 || Math.abs(r0[0].x - 30) > 1e-4 || Math.abs(r0[0].y - 40) > 1e-4) {
  throw new Error('Baz denge hatali: ' + JSON.stringify(r0));
}

// 4) Sürgü kayması (tax = 9): 100 - 2*Q = 19 + Q => Q*=27, P*=46
const r1 = Solver.findIntersections('100 - 2*Q', '10 + Q + tax', 0, 60, { tax: 9 });
if (r1.length !== 1 || Math.abs(r1[0].x - 27) > 1e-4 || Math.abs(r1[0].y - 46) > 1e-4) {
  throw new Error('Vergi dengesi hatali: ' + JSON.stringify(r1));
}

// 5) +%15 otomatik kenar boşluğu
const b = Solver.computeAutoBounds(
  [{ expr: '100 - 2*Q' }, { expr: '10 + Q' }],
  { x_min: 0, x_max: 50, y_min: 0, y_max: 100 },
  {},
  0.15
);
if (b.x_max <= 50 || b.y_max <= 100) throw new Error('Otomatik +15% margin yok');
console.log('NODE_SOLVER_OK');
"""
    proc = subprocess.run(
        ["node", "-e", js_check],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    assert "NODE_SOLVER_OK" in proc.stdout

    # Faz 58 sürgü ve Faz 63 SVG dışa aktarım kancası doğrulaması
    eng_src = (static_dir / "theory_engine_v2.js").read_text(encoding="utf-8")
    assert 'inp.type = "range"' in eng_src
    assert "getSvgMarkup" in eng_src
