from __future__ import annotations

import ast
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
GOKBORU_DIR = REPO_ROOT / "gokboru"
if str(GOKBORU_DIR) not in sys.path:
    sys.path.insert(0, str(GOKBORU_DIR))

from app.econ_templates import (  # noqa: E402
    build_template_matplotlib_code,
    detect_econ_template,
    extract_template_params,
    verify_template_with_sympy,
)
from app.pdf_engine import (  # noqa: E402
    _clean_prose_escapes,
    _clean_report_title,
    _slugify_turkish,
)


def test_econ_templates_generate_valid_python_matplotlib_code_for_core_models():
    prompts = (
        ("Phillips eğrisi çiz", "phillips"),
        ("IS-LM dengesini göster", "islm"),
        ("Solow büyüme modeli grafiği çiz", "solow"),
    )
    for prompt, expected_hint in prompts:
        tpl = detect_econ_template(prompt)
        assert tpl is not None and expected_hint in tpl.lower(), f"Şablon bulunamadı: {prompt} -> {tpl}"
        params = extract_template_params(tpl, prompt)
        proof = verify_template_with_sympy(tpl, params)
        code = build_template_matplotlib_code(tpl, params, proof)
        assert isinstance(code, str) and len(code) > 100
        # Üretilen grafik kodu geçerli Python sözdizimine sahip olmalı
        ast.parse(code)


def test_pdf_engine_turkish_slug_title_and_escape_sanitization():
    slug = _slugify_turkish("Başabaş Noktası & Şehir İktisadı — 2026")
    assert slug.startswith("basabas_noktasi")
    assert "ş" not in slug and "İ" not in slug and " " not in slug

    title = _clean_report_title('  "Enflasyon Raporu\\nÖzet"  ')
    assert "Enflasyon Raporu" in title
    assert not title.startswith('"')

    prose = _clean_prose_escapes(r"Faiz oranı \%36 olarak açıklandı.")
    assert "%36" in prose
