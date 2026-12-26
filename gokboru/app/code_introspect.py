"""Faz 13 — Dual-Layer Internal Code Introspection (Local Disk + GitHub API).

Provides Gökbörü's internal engine (and strictly verified admin sessions only)
with always-up-to-date read-only visibility into its own codebase:
  Layer 1: Instant local repository disk (Render always runs latest deploy commit)
  Layer 2: Live GitHub API via GITHUB_TOKEN (latest commits, branches, file diffs)

Security invariants:
  - Strictly read-only; never exposes secrets (.env, *key*, *secret*, *.db, *.pem)
  - Rejects path traversal (..) and paths outside repo root
  - Zero UI exposure; endpoints require verified admin OAuth session (HTTP 403 otherwise)
"""
from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_GITHUB_REPO = os.getenv("GOKBORU_GITHUB_REPO", "yunusemrekusdil06-byte/ai-laboratuvarim")

BLOCKED_BASENAMES = {
    ".env", ".env.local", ".env.production", ".env.development",
    "credentials.json", "token.json", "id_rsa", "id_ed25519",
}
BLOCKED_EXTENSIONS = {".db", ".sqlite", ".sqlite3", ".pem", ".key", ".p12", ".pfx", ".pyc"}
BLOCKED_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".pytest_cache"}


def _is_path_blocked(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/").strip("/")
    parts = [p for p in norm.split("/") if p]
    if not parts or any(p in ("..", ".") for p in parts):
        return True
    if any(p in BLOCKED_DIRS for p in parts):
        return True
    name_low = parts[-1].lower()
    if name_low in BLOCKED_BASENAMES:
        return True
    if any(tok in name_low for tok in ("secret", "apikey", "api_key", "private_key", ".env")):
        return True
    if Path(name_low).suffix in BLOCKED_EXTENSIONS:
        return True
    return False


def list_local_tree(prefix: str = "", limit: int = 200) -> Dict[str, Any]:
    """Layer 1: Return clean, secret-filtered file tree from live local repo."""
    base = REPO_ROOT
    if prefix:
        clean_prefix = prefix.replace("\\", "/").strip("/")
        if _is_path_blocked(clean_prefix + "/probe.txt"):
            raise PermissionError("Bu dizine erişim engellendi.")
        candidate = (REPO_ROOT / clean_prefix).resolve()
        if not str(candidate).startswith(str(REPO_ROOT.resolve())):
            raise PermissionError("Dizin sınırı aşıldı.")
        base = candidate

    files: List[str] = []
    if base.exists():
        for p in sorted(base.rglob("*")):
            if not p.is_file():
                continue
            rel = str(p.relative_to(REPO_ROOT)).replace("\\", "/")
            if _is_path_blocked(rel):
                continue
            files.append(rel)
            if len(files) >= max(1, min(limit, 500)):
                break
    return {"layer": "local_disk", "root": REPO_ROOT.name, "count": len(files), "files": files}


def read_local_file(rel_path: str, start_line: int = 1, end_line: int = 250) -> Dict[str, Any]:
    """Layer 1: Read a safe slice of a local repository source file."""
    if _is_path_blocked(rel_path):
        raise PermissionError("Güvenlik politikası gereği bu dosya okunamaz.")
    target = (REPO_ROOT / rel_path.strip("/")).resolve()
    if not str(target).startswith(str(REPO_ROOT.resolve())) or not target.is_file():
        raise FileNotFoundError(f"Dosya bulunamadı: {rel_path}")
    lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    s = max(1, int(start_line))
    e = min(len(lines), max(s, int(end_line)))
    if e - s > 400:
        e = s + 400
    return {
        "layer": "local_disk",
        "path": rel_path.strip("/"),
        "total_lines": len(lines),
        "start_line": s,
        "end_line": e,
        "content": "\n".join(lines[s - 1 : e]),
    }


def fetch_github_commits(
    repo: Optional[str] = None,
    branch: str = "deploy/render-live",
    limit: int = 10,
) -> Dict[str, Any]:
    """Layer 2: Query live GitHub commits using GITHUB_TOKEN with graceful fallback."""
    token = (os.getenv("GITHUB_TOKEN") or os.getenv("GITHUB_PAT") or "").strip()
    target_repo = (repo or DEFAULT_GITHUB_REPO).strip()
    if not token:
        return {
            "layer": "github_api",
            "configured": False,
            "repo": target_repo,
            "branch": branch,
            "commits": [],
            "note": "GITHUB_TOKEN tanımlı değil; yerel canlı disk katmanı (Layer 1) aktif.",
        }
    url = f"https://api.github.com/repos/{target_repo}/commits?sha={branch}&per_page={max(1, min(limit, 30))}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "Gokboru-AI-Introspect/4.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        commits = [
            {
                "sha": str(c.get("sha", ""))[:7],
                "message": str((c.get("commit") or {}).get("message", "")).splitlines()[0],
                "date": str(((c.get("commit") or {}).get("author") or {}).get("date", "")),
            }
            for c in (raw if isinstance(raw, list) else [])
        ]
        return {"layer": "github_api", "configured": True, "repo": target_repo, "branch": branch, "commits": commits}
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        return {
            "layer": "github_api",
            "configured": True,
            "repo": target_repo,
            "branch": branch,
            "commits": [],
            "error": str(exc),
        }


def fetch_github_file(rel_path: str, repo: Optional[str] = None, ref: str = "deploy/render-live") -> Dict[str, Any]:
    """Layer 2: Fetch a specific file from GitHub API, falling back to local disk."""
    if _is_path_blocked(rel_path):
        raise PermissionError("Güvenlik politikası gereği bu dosya okunamaz.")
    token = (os.getenv("GITHUB_TOKEN") or os.getenv("GITHUB_PAT") or "").strip()
    if not token:
        return read_local_file(rel_path)
    target_repo = (repo or DEFAULT_GITHUB_REPO).strip()
    url = f"https://api.github.com/repos/{target_repo}/contents/{rel_path.strip('/')}?ref={ref}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "Gokboru-AI-Introspect/4.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        decoded = base64.b64decode(data.get("content", "")).decode("utf-8", errors="replace")
        return {"layer": "github_api", "path": rel_path.strip("/"), "sha": data.get("sha", "")[:7], "content": decoded}
    except Exception:
        return read_local_file(rel_path)
