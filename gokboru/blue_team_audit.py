"""
GÖKBÖRÜ AI — Mekanik Blue Team Denetçisi
Dosya: gokboru/blue_team_audit.py

Her faz sonunda çalıştırılır. Sözlü kontrol yerine kodu, göbek bağlarını,
JS fonksiyon çakışmalarını, ölü dosyaları, veritabanı hijyenini, Git/.env güvenliğini
ve yerel statik dosyaları çevrimdışı denetler.

Kullanım:
    .venv/bin/python -B gokboru/blue_team_audit.py --strict --test-db PATH

Bu sürüm çevrimdışıdır; canlı kontroller atlandığında strict başarısızdır.
"""

from __future__ import annotations

import argparse
import ast
import re
import sqlite3
import subprocess
import sys
from contextlib import closing
from collections import Counter
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parent        # gokboru/
REPO_ROOT = ROOT.parent                       # /workspaces/ai-laboratuvarim
APP_DIR = ROOT / "app"
STATIC_DIR = ROOT / "static"
# Support the documented direct-script invocation from repository root.
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from gokboru.app.db_guard import DatabaseGuardError
from scripts.wal_guard import capture, test_guard, unchanged


class AuditReport:
    def __init__(self) -> None:
        self.passes: List[str] = []
        self.warnings: List[str] = []
        self.failures: List[str] = []

    def ok(self, msg: str) -> None:
        self.passes.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)

    def fail(self, msg: str) -> None:
        self.failures.append(msg)


def check_python_syntax_and_imports(rep: AuditReport) -> None:
    py_files = sorted(APP_DIR.glob("*.py"))
    failed_compile = []
    for pf in py_files:
        try:
            compile(pf.read_bytes(), str(pf), "exec")
        except (SyntaxError, ValueError, OSError) as exc:
            failed_compile.append(f"{pf.name}: {exc}")
    if failed_compile:
        for e in failed_compile:
            rep.fail(f"Sözdizimi hatası -> {e}")
        return
    elif not py_files:
        rep.fail("Python kapsamı boş.")
        return
    else:
        rep.ok(f"Tüm app/*.py dosyaları ({len(py_files)} adet) sözdizimi testinden geçti.")

    # Göbek bağı kontrolü: main.py'nin app.agent_core'dan çektiği semboller gerçekten var mı?
    if not all((APP_DIR / name).is_file() for name in ("main.py", "agent_core.py")):
        rep.fail("main.py veya agent_core.py eksik.")
        return
    main_src = (APP_DIR / "main.py").read_text(encoding="utf-8", errors="ignore")
    agent_tree = ast.parse((APP_DIR / "agent_core.py").read_text(encoding="utf-8", errors="ignore"))
    agent_defs = set()
    for node in agent_tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            agent_defs.add(node.name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    agent_defs.add(t.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            agent_defs.add(node.target.id)

    main_tree = ast.parse(main_src)
    missing_syms = []
    for node in ast.walk(main_tree):
        if isinstance(node, ast.ImportFrom) and node.module in ("app.agent_core", "agent_core"):
            for alias in node.names:
                if alias.name not in agent_defs:
                    missing_syms.append(alias.name)
    if missing_syms:
        rep.fail(f"main.py -> agent_core.py kopuk göbek bağı: {missing_syms}")
    else:
        rep.ok("main.py <-> agent_core.py import sözleşmesi %100 uyumlu.")

    # Kullanılmayan ölü app/*.py tespiti
    orphan_mods = []
    for pf in py_files:
        stem = pf.stem
        if stem in ("__init__", "main"):
            continue
        other_text = "\n".join(
            p.read_text(encoding="utf-8", errors="ignore") for p in py_files if p != pf
        )
        if f"app.{stem}" not in other_text and f"import {stem}" not in other_text and f"from {stem}" not in other_text:
            orphan_mods.append(pf.name)
    if orphan_mods:
        rep.warn(f"Hiçbir yerden import edilmeyen (ölü/bekleyen) modüller: {orphan_mods} (Faz 3/4'te temizlenecek)")
    else:
        rep.ok("app/ içinde kullanılmayan ölü Python modülü yok.")


def check_dead_patch_files(rep: AuditReport) -> None:
    stray = []
    for p in sorted(ROOT.iterdir()):
        if p.name.startswith((".backup", "fix_", "upgrade_")) or p.name in ("apply_part3b.py", "diag_tts_yt.py"):
            stray.append(p.name)
    if (STATIC_DIR / "voice_lab.html").is_file():
        stray.append("static/voice_lab.html")
    if stray:
        rep.fail(f"Klasörde hâlâ eski çöp/yama artıkları duruyor: {stray}")
    else:
        rep.ok("Eski fix_*/upgrade_*/.backup_* çöp dosya ve klasörleri tamamen temiz.")


def check_frontend_duplicates(rep: AuditReport) -> None:
    idx_path = STATIC_DIR / "index.html"
    if not idx_path.is_file():
        rep.fail("static/index.html bulunamadı!")
        return
    src = idx_path.read_text(encoding="utf-8", errors="ignore")
    fn_names = re.findall(r"(?:async\s+)?function\s+([A-Za-z0-9_]+)\s*\(", src)
    win_names = re.findall(r"window\.([A-Za-z0-9_]+)\s*=\s*(?:async\s+)?function\b", src)
    counts = Counter(fn_names + win_names)
    dups = {k: v for k, v in counts.items() if v > 1}
    if dups:
        rep.warn(f"index.html içinde üst üste binen JS fonksiyonları (Faz 3 refactoring hedefi): {dups}")
    else:
        rep.ok("index.html içinde mükerrer JS fonksiyon tanımı yok.")


def check_git_and_security(rep: AuditReport) -> None:
    gi = REPO_ROOT / ".gitignore"
    gi_txt = gi.read_text(encoding="utf-8", errors="ignore") if gi.is_file() else ""
    missing_gi = [x for x in (".env", "*.db") if x not in gi_txt]
    if missing_gi:
        rep.fail(f".gitignore içinde kritik güvenlik kuralları eksik: {missing_gi}")
    else:
        rep.ok(".gitignore içinde .env ve *.db koruması aktif.")

    try:
        proc = subprocess.run(
            ["git", "ls-files", ".env", "gokboru/.env", "gokboru/gokboru.db"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode != 0:
            rep.fail("Git güvenlik taraması başarısız.")
            return
        tracked = [ln.strip() for ln in (proc.stdout or "").splitlines() if ln.strip()]
        if tracked:
            rep.fail(f"GÜVENLİK ALARMI: Hassas dosyalar Git takibinde -> {tracked}")
        else:
            rep.ok("Git güvenlik taraması temiz (.env ve gokboru.db repoda yok).")
    except Exception as exc:
        rep.warn(f"Git güvenlik taraması çalıştırılamadı: {exc}")


def check_database_hygiene(rep: AuditReport, db_path: str | None = None) -> None:
    if db_path is None:
        rep.warn("DB hijyeni çalıştırılmadı: açık izole test DB yolu gerekli.")
        return
    try:
        guard = test_guard(db_path)
        path = Path(guard.path)
        before = capture(path)
        # Immutable SQLite deliberately ignores WAL. Never use it on a live
        # or uncheckpointed database; fail closed if any sidecar exists.
        if any(before["files"][suffix] is not None for suffix in ("-wal", "-shm", "-journal")):
            raise DatabaseGuardError("Test database must be closed and checkpointed")
        guard.verify(path)
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as conn:
            conn.execute("PRAGMA query_only=ON")
            bad_mems = conn.execute(
                """
                SELECT COUNT(*) FROM memories
                WHERE profile_id='yunus' AND status='active'
                  AND (lower(topic) LIKE '%econchess%' OR lower(content) LIKE '%agents.py%' OR lower(content) LIKE '%double penalty%')
                """
            ).fetchone()[0]
            bad_lessons = conn.execute(
                """
                SELECT COUNT(*) FROM lessons_learned
                WHERE profile_id='yunus' AND active=1
                  AND (lower(rule_text) LIKE '%sabit genişlikli%' OR lower(rule_text) LIKE '%text bloğu%')
                """
            ).fetchone()[0]
        if not unchanged(before, capture(path)):
            raise DatabaseGuardError("Test database changed during audit")
    except (DatabaseGuardError, OSError, sqlite3.Error, ValueError) as exc:
        rep.fail(f"DB denetimi reddedildi veya tamamlanamadı: {type(exc).__name__}")
        return

    if bad_mems:
        rep.fail(f"İzole test DB: uygunsuz aktif hafıza sayısı = {bad_mems}.")
    else:
        rep.ok("İzole test DB: hafıza hijyeni temiz.")
    if bad_lessons:
        rep.fail(f"İzole test DB: uygunsuz aktif kural sayısı = {bad_lessons}.")
    else:
        rep.ok("İzole test DB: kural hijyeni temiz.")


def check_ledger_and_live_server(rep: AuditReport) -> None:
    ev_file = ROOT / "engineering_ledger" / "events.jsonl"
    sum_file = ROOT / "engineering_ledger" / "LESSONS_SUMMARY.md"
    if ev_file.is_file() and sum_file.is_file():
        rep.ok("Mühendislik Veri Defteri dosyaları mevcut (güncellik doğrulanmadı).")
    else:
        rep.fail("Mühendislik Veri Defteri (events.jsonl / LESSONS_SUMMARY.md) eksik!")

    # No HTTP requests or provider imports in this offline audit. Live
    # verification requires a later, separately isolated test-server harness.
    rep.warn("Canlı HTTP ve DecisionGate kontrolleri çalıştırılmadı: izole canlı test gerekli.")


def check_static_assets(rep: AuditReport) -> None:
    """Offline CDN, SVG and local asset existence checks; no HTTP requests."""
    import re as _re
    idx = STATIC_DIR / "index.html"
    if not idx.is_file():
        rep.fail("static/index.html bulunamadı!")
        return
    html = idx.read_text(encoding="utf-8")
    cdn = sorted(set(_re.findall(r'(?:src|href)="(https?://(?!www\.w3\.org)[^"]+)"', html)))
    if cdn:
        rep.fail(f"Harici CDN bağımlılığı (Side Panel'de kırılır): {cdn[:4]}")
    else:
        rep.ok("index.html içinde harici CDN bağımlılığı yok.")
    all_nowh = [
        html[:m.start()].count("\n") + 1
        for m in _re.finditer(r"<svg\b[^>]*>", html)
        if "width=" not in m.group(0) and "height=" not in m.group(0)
    ]
    if all_nowh:
        rep.fail(f"width/height olmayan inline SVG satırları: {all_nowh[:8]}")
    else:
        rep.ok("Tüm inline <svg> etiketlerinde açık width/height var.")
    refs = _re.findall(r'<(?:link|script)[^>]*(?:href|src)="(/?static/[^"]+)"', html)
    errs = []
    for ref in refs:
        asset = ROOT / ref.lstrip("/").split("?", 1)[0]
        if (".." in asset.parts or not asset.resolve().is_relative_to(STATIC_DIR.resolve())
                or not asset.is_file()):
            errs.append(ref)
    if errs:
        rep.fail(f"Eksik veya geçersiz yerel statik dosya sayısı: {len(errs)}.")
    elif not refs:
        rep.warn("Yerel statik CSS/JS referansı bulunamadı.")
    else:
        rep.ok(f"{len(refs)} yerel statik dosya mevcut.")
    rep.warn("Statik HTTP durum kodu ve Content-Type kontrolleri çalıştırılmadı.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Offline Gökbörü audit")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--test-db", help="Explicit closed, checkpointed synthetic database")
    args = parser.parse_args(argv)
    strict = args.strict
    rep = AuditReport()
    check_python_syntax_and_imports(rep)
    check_dead_patch_files(rep)
    check_frontend_duplicates(rep)
    check_git_and_security(rep)
    check_database_hygiene(rep, args.test_db)
    check_ledger_and_live_server(rep)
    check_static_assets(rep)
    if strict and rep.warnings:
        # Fallback maskeleme yasağı: uyarılar sessizce geçmez, hata sayılır.
        rep.failures.extend(f"[strict] {w}" for w in rep.warnings)
        rep.warnings.clear()

    print("==================================================================")
    print("         GÖKBÖRÜ AI — BLUE TEAM MEKANİK DENETİM RAPORU")
    print("==================================================================")
    for p in rep.passes:
        print(f"  [GEÇTİ ✅] {p}")
    for w in rep.warnings:
        print(f"  [UYARI ⚠️] {w}")
    for f in rep.failures:
        print(f"  [HATA  ❌] {f}")
    print("------------------------------------------------------------------")
    print(f"ÖZET: {len(rep.passes)} Geçti | {len(rep.warnings)} Uyarı | {len(rep.failures)} Kritik Hata")
    print("==================================================================")
    if rep.failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
