"""Loopback-only acceptance of guarded test routes and initial static assets.

No production routes, secrets, real DB, browser execution or live provider
calls. Static files are copied into a private allowlisted staging directory.
Run from the repository root with .venv/bin/python -B scripts/isolated_http_acceptance.py.
"""
from __future__ import annotations

import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shutil
import socket
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "gokboru" / "static"


class AssetRefs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        ref = attrs.get("src" if tag == "script" else "href") if tag in ("script", "link") else None
        if ref:
            url = urlsplit(ref)
            if url.scheme or url.netloc:
                raise ValueError("External initial asset")
            path = url.path.lstrip("/")
            if path.startswith("static/"):
                self.refs.add(path.removeprefix("static/"))


MIMES = {
    ".html": {"text/html"}, ".css": {"text/css"},
    ".js": {"text/javascript", "application/javascript"},
    ".woff": {"font/woff", "application/font-woff"},
    ".woff2": {"font/woff2", "application/font-woff2"},
    ".ttf": {"font/ttf", "application/x-font-ttf", "application/font-sfnt"},
}


def stage_assets(source: Path, dest: Path) -> dict[str, str]:
    parser = AssetRefs()
    index = source / "index.html"
    if index.is_symlink() or not index.is_file():
        raise ValueError("Missing or unsafe index.html")
    parser.feed(index.read_text(encoding="utf-8"))
    if not parser.refs:
        raise ValueError("No initial static assets")
    pending = set(parser.refs) | {"index.html"}
    hashes = {}
    while pending:
        name = pending.pop()
        if name in hashes:
            continue
        relative = Path(name)
        src = source / relative
        if (relative.is_absolute() or ".." in relative.parts or src.is_symlink()
                or not src.resolve().is_relative_to(source.resolve())
                or not src.is_file() or relative.suffix not in MIMES):
            raise ValueError("Missing or unsafe static asset: " + name)
        if relative.suffix == ".css":
            for raw in re.findall(r"url\(([^)]+)\)", src.read_text(encoding="utf-8")):
                raw = raw.strip().strip("'\"")
                if raw.startswith("data:"):
                    continue
                url = urlsplit(raw)
                if url.scheme or url.netloc or url.path.startswith("/"):
                    raise ValueError("External or absolute CSS asset")
                pending.add((relative.parent / url.path).as_posix())
        dst = dest / relative
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        hashes[name] = hashlib.sha256(dst.read_bytes()).hexdigest()
    return hashes


def run() -> dict:
    if not __debug__:
        raise RuntimeError("Acceptance assertions must not be disabled")
    with patch.object(sys, "path", [str(ROOT / "gokboru"), str(ROOT), *sys.path]):
        return _run()


def _run() -> dict:
    import httpx
    import uvicorn
    from fastapi.staticfiles import StaticFiles
    from app import main, providers
    from scripts.wal_guard import capture, unchanged
    from gokboru.blue_team_audit import AuditReport, check_database_hygiene

    with tempfile.TemporaryDirectory(prefix="gokboru-http-") as work, tempfile.TemporaryDirectory(prefix="gokboru-home-") as home:
        root = Path(work)
        env = {"GOKBORU_DB_MODE": "test", "GOKBORU_TEST_DB_ROOT": work,
               "HOME": home, "PATH": os.defpath, "MPLBACKEND": "Agg"}
        with patch.dict(os.environ, env, clear=True), patch.object(main, "load_all_env_keys", side_effect=AssertionError("key loader")), patch.object(providers, "load_all_env_keys", side_effect=AssertionError("key loader")), patch.object(providers.urllib.request, "urlopen", side_effect=AssertionError("network")):
            with patch.object(main.DatabaseManager, "_seed_default_users"), patch.object(main.DatabaseManager, "_seed_yunus_isolated_profile"):
                db = main.DatabaseManager(str(root / "synthetic.db"))
            try:
                db.create_user("Sentetik Kullanıcı", user_id="synthetic")
                before = capture(db.db_path)
                api = main.create_app(db=db)
                hashes = stage_assets(STATIC, root / "assets")
                # Test harness only; the production factory and guarded allowlist remain unchanged.
                api.mount("/static", StaticFiles(directory=root / "assets"), name="acceptance-static")
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
                    listener.bind(("127.0.0.1", 0))
                    port = listener.getsockname()[1]
                    original_connect = socket.socket.connect
                    original_connect_ex = socket.socket.connect_ex

                    def only_local(original):
                        def connect(sock, address):
                            if address != ("127.0.0.1", port):
                                raise AssertionError("Non-acceptance network")
                            return original(sock, address)
                        return connect

                    server = uvicorn.Server(uvicorn.Config(api, log_level="critical", access_log=False, lifespan="on"))
                    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
                    with patch.object(socket.socket, "connect", only_local(original_connect)), patch.object(socket.socket, "connect_ex", only_local(original_connect_ex)):
                        thread.start()
                        try:
                            deadline = time.monotonic() + 10
                            while not server.started and thread.is_alive() and time.monotonic() < deadline:
                                time.sleep(0.02)
                            if not server.started:
                                raise RuntimeError("Loopback server did not start")
                            with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=5) as client:
                                health = client.get("/api/health")
                                assert health.status_code == 200 and health.json()["execution_mode"] == "test"
                                assert health.json()["providers"] == {}
                                models = client.get("/api/models")
                                assert models.status_code == 200 and {t["id"] for t in models.json()["tiers"]} == {"yalin", "alaz", "kun"}
                                profiles = client.get("/api/profiles")
                                assert profiles.status_code == 200 and profiles.json() == {"profiles": db.list_profiles()}
                                assert len(profiles.json()["profiles"]) == 1
                                for name, digest in sorted(hashes.items()):
                                    res = client.get("/static/" + name)
                                    assert res.status_code == 200, name
                                    assert res.headers["content-type"].split(";")[0] in MIMES[Path(name).suffix], name
                                    assert hashlib.sha256(res.content).hexdigest() == digest, name
                                for path in ("/", "/api/manifest", "/docs", "/api/reports/list"):
                                    assert client.get(path).status_code == 404
                                for path in ("/api/chat", "/api/users", "/api/reports/pdf"):
                                    assert client.post(path, json={}).status_code == 404
                                assert client.get("/static/missing.js").status_code == 404
                        finally:
                            server.should_exit = True
                            thread.join(10)
                            if thread.is_alive():
                                raise RuntimeError("Loopback server did not stop")
                if not unchanged(before, capture(db.db_path)):
                    raise RuntimeError("Read-only HTTP changed synthetic DB")
                report = AuditReport()
                check_database_hygiene(report, db.db_path)
                assert not report.failures and not report.warnings and len(report.passes) == 2
                return {"status": "PASS", "http_api": 3, "http_static": len(hashes),
                        "blocked_routes": 8, "synthetic_db_unchanged": True,
                        "synthetic_db_hygiene": 2, "live_provider_calls": 0}
            finally:
                db.close()


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False))
