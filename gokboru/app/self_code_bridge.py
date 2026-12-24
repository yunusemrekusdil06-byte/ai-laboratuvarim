"""
GÖKBÖRÜ AI — Blok G (Faz 27–30): Yönetici Salt-Okunur Canlı Kod Farkındalığı,
Sandbox Yama Önerisi (Unified Diff) & GitHub Dal / PR Köprüsü
Dosya: gokboru/app/self_code_bridge.py

Güvenlik Kuralları:
1. Yalnızca yönetici (Yunus Bey) oturumuyla çağrılabilir (main.py RBAC kilidi).
2. .env, *.db, backups/, gizli anahtarlar ve dizin dışına çıkış (..) kesinlikle yasaktır.
3. Yama önerisi canlı dosyaya yazmaz; AST doğrulaması + unified diff üretir.
4. GitHub köprüsü main / master / deploy/render-live dallarına doğrudan yazamaz ve ASLA otomatik birleştirme (auto-merge) yapmaz.
"""
from __future__ import annotations

import ast
import base64
import difflib
import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

APP_DIR = Path(__file__).resolve().parent
GOKBORU_ROOT = APP_DIR.parent
STATIC_DIR = GOKBORU_ROOT / "static"

PROTECTED_BRANCHES = {"main", "master", "deploy/render-live", "production", "prod"}
_BRANCH_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._/\-]{2,70}$")
_TOKEN_REDACT_RE = re.compile(r"(ghp_|github_pat_|Bearer\s+)[A-Za-z0-9_\-]{8,}")


def _scrub_secret(text: str) -> str:
    return _TOKEN_REDACT_RE.sub(lambda m: f"{m.group(1)}***REDACTED***", str(text or ""))


def _list_safe_source_files() -> List[Path]:
    files: List[Path] = []
    if APP_DIR.is_dir():
        files.extend(sorted(p for p in APP_DIR.glob("*.py") if p.is_file()))
    if STATIC_DIR.is_dir():
        files.extend(sorted(p for p in STATIC_DIR.glob("*.js") if p.is_file()))
    return files


def _extract_python_symbols(src: str) -> List[str]:
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []
    syms: List[str] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            syms.append(f"def {node.name}")
        elif isinstance(node, ast.ClassDef):
            syms.append(f"class {node.name}")
    return syms[:30]


# ---------------------------------------------------------------------------
# FAZ 27: Salt-Okunur Canlı Kod Farkındalığı (Manifest + Arama)
# ---------------------------------------------------------------------------
def build_live_code_manifest() -> Dict[str, Any]:
    """Yöneticiye canlı kod tabanının salt-okunur özet haritasını döndürür."""
    entries: List[Dict[str, Any]] = []
    total_lines = 0
    for path in _list_safe_source_files():
        rel = str(path.relative_to(GOKBORU_ROOT)).replace("\\", "/")
        raw = path.read_text(encoding="utf-8", errors="replace")
        line_count = len(raw.splitlines())
        total_lines += line_count
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]
        entries.append({
            "path": rel,
            "kind": "python" if path.suffix == ".py" else "javascript",
            "lines": line_count,
            "sha256_short": digest,
            "symbols": _extract_python_symbols(raw) if path.suffix == ".py" else [],
        })
    return {
        "ok": True,
        "read_only": True,
        "file_count": len(entries),
        "total_lines": total_lines,
        "files": entries,
    }


def search_live_code(query: str, max_hits: int = 25) -> Dict[str, Any]:
    """Salt-okunur canlı kaynak dosyalarında sembol veya metin arar."""
    q = (query or "").strip()
    if len(q) < 2:
        raise ValueError("Arama sorgusu en az 2 karakter olmalıdır.")
    q_low = q.lower()
    cap = max(1, min(50, int(max_hits)))
    hits: List[Dict[str, Any]] = []

    for path in _list_safe_source_files():
        rel = str(path.relative_to(GOKBORU_ROOT)).replace("\\", "/")
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        for idx, line in enumerate(lines, start=1):
            if q_low in line.lower():
                hits.append({
                    "path": rel,
                    "line": idx,
                    "snippet": line.strip()[:160],
                })
                if len(hits) >= cap:
                    return {"ok": True, "query": q, "count": len(hits), "truncated": True, "hits": hits}

    return {"ok": True, "query": q, "count": len(hits), "truncated": False, "hits": hits}


# ---------------------------------------------------------------------------
# FAZ 28: Sandbox Yama Önerisi (AST Doğrulamalı Unified Diff — Canlıya Yazmaz)
# ---------------------------------------------------------------------------
def generate_sandbox_patch_proposal(
    filename: str,
    new_content: str,
    rationale: str = "",
) -> Dict[str, Any]:
    """
    Önerilen Python kod değişikliğini canlıya YAZMADAN AST ile doğrular ve
    incelemeye hazır unified diff üretir.
    """
    safe_name = Path(filename).name
    if not safe_name.endswith(".py") or "/" in filename or "\\" in filename or ".." in filename:
        return {"ok": False, "stage": "validation", "message": f"Geçersiz dosya adı: {filename}"}

    target = (APP_DIR / safe_name).resolve()
    if target.parent != APP_DIR.resolve() or not target.is_file():
        return {"ok": False, "stage": "validation", "message": f"Kaynak dosya bulunamadı: {safe_name}"}

    try:
        ast.parse(new_content)
    except SyntaxError as exc:
        return {
            "ok": False,
            "stage": "ast_syntax",
            "message": f"AST sözdizimi hatası (Satır {exc.lineno}): {exc.msg}",
        }

    old_content = target.read_text(encoding="utf-8")
    diff_lines = list(
        difflib.unified_diff(
            old_content.splitlines(keepends=True),
            new_content.splitlines(keepends=True),
            fromfile=f"a/gokboru/app/{safe_name}",
            tofile=f"b/gokboru/app/{safe_name}",
            n=3,
        )
    )
    added = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))

    return {
        "ok": True,
        "applied": False,
        "filename": safe_name,
        "rationale": (rationale or "").strip()[:400],
        "has_changes": bool(diff_lines),
        "added_lines": added,
        "removed_lines": removed,
        "before_sha256": hashlib.sha256(old_content.encode("utf-8")).hexdigest()[:12],
        "after_sha256": hashlib.sha256(new_content.encode("utf-8")).hexdigest()[:12],
        "unified_diff": "".join(diff_lines),
    }


# ---------------------------------------------------------------------------
# FAZ 29-30: GitHub Dal & Taslak PR Köprüsü (Sıfır Auto-Merge)
# ---------------------------------------------------------------------------
def _validate_feature_branch(branch_name: str) -> str:
    clean = (branch_name or "").strip()
    if not clean or clean.lower() in PROTECTED_BRANCHES:
        raise ValueError(f"Korumalı dala doğrudan işlem yapılamaz: {clean or '(boş)'}")
    if ".." in clean or not _BRANCH_RE.match(clean):
        raise ValueError(f"Geçersiz GitHub dal adı: {clean}")
    return clean


def _github_api_request(
    method: str,
    url: str,
    token: str,
    payload: Optional[Dict[str, Any]] = None,
    timeout_s: float = 10.0,
) -> Dict[str, Any]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
            "User-Agent": "GokboruAI-BlueTeam-Bridge/1.0",
        },
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="ignore")[:200]
        raise RuntimeError(_scrub_secret(f"GitHub API HTTP {exc.code}: {err_body}")) from exc
    except Exception as exc:
        raise RuntimeError(_scrub_secret(f"GitHub API hatası: {exc}")) from exc


def create_github_pr_proposal(
    branch_name: str,
    title: str,
    body: str,
    file_changes: Sequence[Dict[str, str]],
    base_branch: str = "main",
    repo: str = "",
    github_token: str = "",
    dry_run: bool = True,
) -> Dict[str, Any]:
    """
    Yönetici onayıyla yeni bir özellik dalı ve TASLAK (draft=True, zero auto-merge)
    GitHub Pull Request önerisi oluşturur. `dry_run=True` iken hiçbir ağ çağrısı yapmadan
    planlanan dal/dosya/PR özetini döndürür.
    """
    clean_branch = _validate_feature_branch(branch_name)
    clean_title = (title or "").strip()[:140]
    if not clean_title:
        raise ValueError("PR başlığı boş olamaz.")
    if not file_changes:
        raise ValueError("En az bir dosya değişikliği belirtilmelidir.")

    validated_files: List[Dict[str, str]] = []
    for item in file_changes:
        rel_path = str(item.get("path") or "").strip().lstrip("/")
        content = str(item.get("content") or "")
        if not rel_path or ".." in rel_path or rel_path.startswith(".env") or rel_path.endswith(".db"):
            raise ValueError(f"Güvenlik nedeniyle yasaklı dosya yolu: {rel_path}")
        if rel_path.endswith(".py"):
            try:
                ast.parse(content)
            except SyntaxError as exc:
                raise ValueError(f"AST hatası ({rel_path}, satır {exc.lineno}): {exc.msg}") from exc
        validated_files.append({"path": rel_path, "content": content})

    target_repo = (repo or os.environ.get("GITHUB_REPOSITORY") or "yunusemrekusdil06-byte/ai-laboratuvarim").strip()
    token = (github_token or os.environ.get("GITHUB_TOKEN") or "").strip()

    if dry_run or not token:
        return {
            "ok": True,
            "dry_run": True,
            "auto_merge": False,
            "draft": True,
            "repo": target_repo,
            "base_branch": base_branch,
            "head_branch": clean_branch,
            "title": clean_title,
            "file_count": len(validated_files),
            "files": [f["path"] for f in validated_files],
            "token_configured": bool(token),
            "message": (
                "Önizleme (dry_run) doğrulandı; canlı GitHub çağrısı yapılmadı."
                if dry_run
                else "GITHUB_TOKEN tanımlı olmadığı için önizleme modunda döndü."
            ),
        }

    api_base = f"https://api.github.com/repos/{target_repo}"
    ref_data = _github_api_request("GET", f"{api_base}/git/ref/heads/{base_branch}", token)
    base_sha = str((ref_data.get("object") or {}).get("sha") or "")
    if not base_sha:
        raise RuntimeError("Temel dal SHA bilgisi alınamadı.")

    _github_api_request(
        "POST",
        f"{api_base}/git/refs",
        token,
        payload={"ref": f"refs/heads/{clean_branch}", "sha": base_sha},
    )

    for fitem in validated_files:
        b64_content = base64.b64encode(fitem["content"].encode("utf-8")).decode("ascii")
        _github_api_request(
            "PUT",
            f"{api_base}/contents/{fitem['path']}",
            token,
            payload={
                "message": f"chore(gokboru-bridge): update {fitem['path']}",
                "content": b64_content,
                "branch": clean_branch,
            },
        )

    pr_data = _github_api_request(
        "POST",
        f"{api_base}/pulls",
        token,
        payload={
            "title": clean_title,
            "head": clean_branch,
            "base": base_branch,
            "body": (body or "").strip(),
            "draft": True,
        },
    )
    return {
        "ok": True,
        "dry_run": False,
        "auto_merge": False,
        "draft": True,
        "repo": target_repo,
        "head_branch": clean_branch,
        "pr_number": pr_data.get("number"),
        "pr_url": pr_data.get("html_url", ""),
    }
