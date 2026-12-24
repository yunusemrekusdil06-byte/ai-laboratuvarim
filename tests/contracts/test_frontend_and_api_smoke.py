from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
GOKBORU_DIR = REPO_ROOT / "gokboru"
STATIC_DIR = GOKBORU_DIR / "static"
if str(GOKBORU_DIR) not in sys.path:
    sys.path.insert(0, str(GOKBORU_DIR))

from app.db import DatabaseManager  # noqa: E402
from app.main import create_app  # noqa: E402


def test_all_first_party_frontend_js_files_pass_node_syntax_check():
    node_bin = shutil.which("node")
    assert node_bin is not None, "node bulunamadı"
    js_files = sorted(p for p in STATIC_DIR.glob("*.js") if p.is_file())
    assert len(js_files) >= 5
    for js_file in js_files:
        proc = subprocess.run(
            [node_bin, "--check", str(js_file)],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        assert proc.returncode == 0, f"JS sözdizimi hatası ({js_file.name}): {proc.stderr}"


def test_fastapi_isolated_app_core_endpoints_return_200(tmp_path):
    iso_db = tmp_path / "api_smoke.db"
    iso_uploads = tmp_path / "uploads"
    app = create_app(db=DatabaseManager(str(iso_db)), uploads_dir=iso_uploads)
    client = TestClient(app)

    r_home = client.get("/")
    assert r_home.status_code == 200
    assert "text/html" in r_home.headers.get("content-type", "")

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    body = r_health.json()
    assert body.get("status") == "ok"
    assert body.get("manifest_ready") is True

    r_voice = client.get("/api/voice/status")
    assert r_voice.status_code == 200
    vbody = r_voice.json()
    assert "tts_chain" in vbody and len(vbody["tts_chain"]) == 3
