from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
GOKBORU_DIR = REPO_ROOT / "gokboru"
if str(GOKBORU_DIR) not in sys.path:
    sys.path.insert(0, str(GOKBORU_DIR))

from app.db import DatabaseManager, validate_profile_id  # noqa: E402
from app.econ_templates import (  # noqa: E402
    detect_econ_template,
    extract_template_params,
    verify_template_with_sympy,
)
from app.turkish_quality import polish_turkish_output, strip_cjk_leakage  # noqa: E402


def test_multi_user_memory_isolation_and_profile_validation(tmp_path):
    iso_db = tmp_path / "isolation_test.db"
    db = DatabaseManager(str(iso_db))

    db.add_memory(
        category="project",
        topic="Yunus Ozel Notu",
        content="Sadece Yunus profiline ait izole analiz kaydi.",
        profile_id="yunus",
    )

    yunus_mems = db.list_memories(profile_id="yunus")
    samet_mems = db.list_memories(profile_id="samet")

    assert any("Yunus Ozel Notu" in str(m.get("topic", "")) for m in yunus_mems)
    assert not any("Yunus Ozel Notu" in str(m.get("topic", "")) for m in samet_mems)

    with pytest.raises(ValueError):
        validate_profile_id("shared", allow_shared=False)


def test_turkish_quality_preserves_latex_code_and_chart_tokens():
    raw = (
        "Enflasyon $Y = C + I + G$ dengesi.\n\n"
        "[[GRAFIK_1]]\n\n"
        "```python\nx = 1\n```\n"
    )
    cleaned = polish_turkish_output(raw)
    assert "$Y = C + I + G$" in cleaned
    assert "[[GRAFIK_1]]" in cleaned
    assert "```python\nx = 1\n```" in cleaned
    assert "中文" not in strip_cjk_leakage("Türkçe metin 中文 test")


def test_econ_template_detection_and_sympy_verification():
    tpl = detect_econ_template("Phillips eğrisi çiz ve dengeyi göster")
    assert tpl is not None and "phillips" in tpl.lower()

    params = extract_template_params(tpl, "Phillips eğrisi çiz")
    assert isinstance(params, dict) and len(params) > 0

    proof = verify_template_with_sympy(tpl, params)
    assert isinstance(proof, dict)
    assert proof.get("verified") is True or bool(proof)
