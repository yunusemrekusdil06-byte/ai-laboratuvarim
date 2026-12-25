"""Faz 77 — Antigravity Blue Team Mekanik Kapıları (gokboru/app/blue_team_gates.py).

Her faz kapanışında ve commit öncesinde çalışan deterministik mekanik denetim:
1. `models.json` içinde rastgele `openrouter/free` kimliği yasağı.
2. Yeni v2 statik JS motorlarında dinamik kod yürütme / `expr-eval` yasağı.
3. Yapılandırma ve kaynak dosyalarda gizli API anahtarı sızıntısı taraması.
4. `engineering_ledger/events.jsonl` şema bütünlüğü doğrulaması.
5. `gokboru/app/*.py` dosyalarında `subprocess.*(..., shell=True)` AST yasağı.
"""

from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple

_V2_STATIC_JS_FILES = (
    "math_safe.js",
    "theory_solver.js",
    "theory_engine_v2.js",
    "data_chart_v2.js",
    "label_layout.js",
    "diagram_and_3d_v2.js",
    "math_svg_v2.js",
)

_FORBIDDEN_JS_RE = re.compile(r"\b(?:eval\s*\(|new\s+Function\s*\(|expr-eval\b)")
_SECRET_LEAK_RE = re.compile(r"(?:sk-or-v1-[A-Za-z0-9]{16,}|gsk_[A-Za-z0-9]{16,}|AIzaSy[A-Za-z0-9_\-]{20,})")
_REQUIRED_LEDGER_KEYS = ("date", "phase", "root_cause", "resolution", "permanent_rule")


@dataclass(frozen=True)
class GateCheckResult:
    name: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class BlueTeamGateReport:
    all_passed: bool
    checks: Tuple[GateCheckResult, ...]


def _check_no_random_openrouter_free(repo_root: Path) -> GateCheckResult:
    cfg = repo_root / "gokboru" / "config" / "models.json"
    if not cfg.exists():
        return GateCheckResult("no_random_openrouter_free", False, "gokboru/config/models.json bulunamadı")
    text = cfg.read_text(encoding="utf-8")
    if '"openrouter/free"' in text:
        return GateCheckResult("no_random_openrouter_free", False, "rastgele openrouter/free kimliği tespit edildi")
    return GateCheckResult("no_random_openrouter_free", True, "models.json temiz")


def _check_v2_static_js_safe(repo_root: Path) -> GateCheckResult:
    static_dir = repo_root / "gokboru" / "static"
    violations: List[str] = []
    checked = 0
    for fname in _V2_STATIC_JS_FILES:
        fpath = static_dir / fname
        if not fpath.exists():
            continue
        checked += 1
        src = fpath.read_text(encoding="utf-8")
        if _FORBIDDEN_JS_RE.search(src):
            violations.append(fname)
    if violations:
        return GateCheckResult("v2_static_js_safe", False, f"yasaklı JS kalıbı: {', '.join(violations)}")
    return GateCheckResult("v2_static_js_safe", True, f"{checked} v2 JS dosyası temiz")


def _check_no_secret_leaks(repo_root: Path) -> GateCheckResult:
    targets: List[Path] = []
    for sub in ("gokboru/app", "gokboru/config", "scripts"):
        d = repo_root / sub
        if d.exists():
            for p in d.rglob("*"):
                if p.is_file() and p.suffix in (".py", ".json", ".js", ".md"):
                    targets.append(p)
    leaks: List[str] = []
    for p in targets:
        try:
            txt = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if _SECRET_LEAK_RE.search(txt):
            leaks.append(str(p.relative_to(repo_root)))
    if leaks:
        return GateCheckResult("no_secret_leaks", False, f"anahtar sızıntısı: {', '.join(leaks)}")
    return GateCheckResult("no_secret_leaks", True, f"{len(targets)} dosya tarandı, sızıntı yok")


def _check_ledger_integrity(repo_root: Path) -> GateCheckResult:
    ledger = repo_root / "engineering_ledger" / "events.jsonl"
    if not ledger.exists():
        return GateCheckResult("ledger_integrity", False, "engineering_ledger/events.jsonl bulunamadı")
    lines = [ln.strip() for ln in ledger.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not lines:
        return GateCheckResult("ledger_integrity", False, "events.jsonl boş")
    for idx, ln in enumerate(lines, start=1):
        try:
            obj = json.loads(ln)
        except json.JSONDecodeError as exc:
            return GateCheckResult("ledger_integrity", False, f"satır {idx} geçersiz JSON: {exc}")
        missing = [k for k in _REQUIRED_LEDGER_KEYS if k not in obj]
        if missing:
            return GateCheckResult("ledger_integrity", False, f"satır {idx} eksik anahtar: {', '.join(missing)}")
    return GateCheckResult("ledger_integrity", True, f"{len(lines)} geçerli defter kaydı")


def _check_no_subprocess_shell_true(repo_root: Path) -> GateCheckResult:
    app_dir = repo_root / "gokboru" / "app"
    if not app_dir.exists():
        return GateCheckResult("no_subprocess_shell_true", False, "gokboru/app bulunamadı")
    hits: List[str] = []
    count = 0
    for pyf in sorted(app_dir.glob("*.py")):
        count += 1
        tree = ast.parse(pyf.read_text(encoding="utf-8"), filename=str(pyf))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                for kw in node.keywords:
                    if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                        hits.append(pyf.name)
    if hits:
        return GateCheckResult("no_subprocess_shell_true", False, f"shell=True tespit edildi: {', '.join(sorted(set(hits)))}")
    return GateCheckResult("no_subprocess_shell_true", True, f"{count} Python modülü temiz")


def run_blue_team_gates(repo_root: Path) -> BlueTeamGateReport:
    root = Path(repo_root).resolve()
    checks = (
        _check_no_random_openrouter_free(root),
        _check_v2_static_js_safe(root),
        _check_no_secret_leaks(root),
        _check_ledger_integrity(root),
        _check_no_subprocess_shell_true(root),
    )
    return BlueTeamGateReport(all_passed=all(c.passed for c in checks), checks=checks)
