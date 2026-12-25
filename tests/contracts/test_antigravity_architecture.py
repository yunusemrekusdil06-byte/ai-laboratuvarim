"""
GÖKBÖRÜ AI — Faz 45: Google Antigravity Native Çalışma Alanı Mimari Sözleşme Testi
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VALID_TRIGGERS = {"always_on", "model_decision", "glob", "manual"}


def test_faz45_antigravity_root_agents_md_exists_and_complete() -> None:
    agents_md = ROOT / "AGENTS.md"
    assert agents_md.exists(), "Kök dizinde AGENTS.md bulunamadı!"
    txt = agents_md.read_text(encoding="utf-8")
    assert "deploy/render-live" in txt
    assert "python3 scripts/ast_guard.py" in txt
    assert "pytest tests/contracts/" in txt
    assert "gokboru/engineering_ledger/events.jsonl" in txt


def test_faz45_antigravity_flat_rules_have_valid_yaml_frontmatter() -> None:
    rules_dir = ROOT / ".agents" / "rules"
    assert rules_dir.is_dir(), ".agents/rules klasörü bulunamadı!"
    # Antigravity yalnızca düz (flat) .md dosyalarını tarar
    subdirs = [p for p in rules_dir.iterdir() if p.is_dir()]
    assert not subdirs, f".agents/rules içinde alt klasör olmamalıdır: {subdirs}"

    md_files = sorted(rules_dir.glob("*.md"))
    assert len(md_files) >= 3, "En az 3 Gökbörü Antigravity kural dosyası olmalı"
    for f in md_files:
        content = f.read_text(encoding="utf-8")
        assert content.startswith("---\n"), f"{f.name} YAML frontmatter ile başlamalı"
        fm_end = content.find("\n---\n", 4)
        assert fm_end > 4, f"{f.name} geçerli YAML frontmatter kapanışına sahip değil"
        fm = content[4:fm_end]
        m_trig = re.search(r"^trigger:\s*(\S+)\s*$", fm, re.MULTILINE)
        assert m_trig and m_trig.group(1) in VALID_TRIGGERS, f"{f.name} geçersiz trigger: {fm}"
        trig = m_trig.group(1)
        if trig == "glob":
            assert re.search(r"^globs?:", fm, re.MULTILINE), f"{f.name} glob trigger için globs tanımlamalı"
        if trig == "model_decision":
            assert re.search(r"^description:", fm, re.MULTILINE), f"{f.name} model_decision için description tanımlamalı"


def test_faz45_antigravity_release_skill_exists() -> None:
    skill_md = ROOT / ".agents" / "skills" / "gokboru-phase-release" / "SKILL.md"
    assert skill_md.exists(), "gokboru-phase-release/SKILL.md bulunamadı!"
    txt = skill_md.read_text(encoding="utf-8")
    assert "name: gokboru-phase-release" in txt
    assert "git push origin deploy/render-live" in txt
