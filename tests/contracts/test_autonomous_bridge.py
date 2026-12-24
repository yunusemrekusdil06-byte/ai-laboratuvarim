from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_autonomous_bridge_files_exist_and_are_non_empty():
    required = (
        REPO_ROOT / ".github" / "workflows" / "gokboru-gate.yml",
        REPO_ROOT / ".github" / "ISSUE_TEMPLATE" / "autonomous-task.yml",
        REPO_ROOT / ".github" / "PULL_REQUEST_TEMPLATE.md",
        REPO_ROOT / ".agents" / "rules" / "autonomous_bridge.md",
    )
    for path in required:
        assert path.is_file(), f"Eksik otonom mimari dosyası: {path}"
        assert path.read_text(encoding="utf-8").strip(), f"Boş dosya: {path}"


def test_ci_gate_enforces_db_guard_ast_guard_and_contracts_without_write_perms():
    wf = (REPO_ROOT / ".github" / "workflows" / "gokboru-gate.yml").read_text(encoding="utf-8")
    assert "contents: read" in wf
    assert "contents: write" not in wf
    assert "GOKBORU_TEST_MODE" in wf
    assert "GOKBORU_DB_GUARD" in wf
    assert "python scripts/ast_guard.py" in wf
    assert "pytest tests/contracts/" in wf
    assert "git ls-files .env" in wf


def test_issue_and_pr_templates_enforce_zero_auto_merge_and_blue_team_rules():
    issue_tpl = (
        REPO_ROOT / ".github" / "ISSUE_TEMPLATE" / "autonomous-task.yml"
    ).read_text(encoding="utf-8")
    pr_tpl = (REPO_ROOT / ".github" / "PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")

    assert "otomatik merge YASAKTIR" in issue_tpl
    assert "Google Jules" in issue_tpl
    assert "scripts/ast_guard.py" in issue_tpl

    assert "[CEO ÖZETİ]" in pr_tpl
    assert "[BLUE TEAM DENETİM RAPORU]" in pr_tpl
    assert "Otomatik merge yok" in pr_tpl
