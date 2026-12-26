"""Canlı V2 Kablolama & Entegrasyon Sözleşme Testleri (FastAPI TestClient + index.html + JS)."""

from __future__ import annotations

import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from gokboru.app.main import app

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
STATIC_DIR = REPO_ROOT / "gokboru" / "static"


def test_v2_live_api_endpoints_end_to_end():
    client = TestClient(app)

    r_status = client.get("/api/v2/status")
    assert r_status.status_code == 200
    st = r_status.json()
    assert st["v2_wired"] is True
    assert st["certified"] is True
    assert st["phases_certified"] == 55
    assert st["blue_team_passed"] is True

    r_route = client.post("/api/v2/route/preview", json={"message": "IS-LM eğrisini çiz", "tier": "kun"})
    assert r_route.status_code == 200
    rt = r_route.json()
    assert rt["task_type"] == "chart_theory"
    assert rt["llm_calls_used"] == 0
    assert rt["mode_stages"] == ["plan", "tools", "critic", "synthesis"]

    r_chart = client.post(
        "/api/v2/chart-spec/validate",
        json={
            "raw_spec": (
                '{"engine":"theory","title":"Arz-Talep","x_label":"Q","y_label":"P",'
                '"curves":[{"id":"d","label":"D","expr":"100 - 2*x"},{"id":"s","label":"S","expr":"10 + x"}]}'
            )
        },
    )
    assert r_chart.status_code == 200
    assert r_chart.json()["valid"] is True

    r_canvas = client.post(
        "/api/v2/canvas/sanitize",
        json={"html": "<script>fetch('https://evil.example')</script><p>Test</p>", "title": "Deneme"},
    )
    assert r_canvas.status_code == 200
    cv = r_canvas.json()
    assert cv["safe"] is False
    assert "network_exfil" in cv["violations"]
    assert cv["sandbox_attr"] == "allow-scripts"
    assert "Content-Security-Policy" in cv["document_html"]

    r_svg = client.post(
        "/api/v2/pdf/sanitize-svg",
        json={"svg": '<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script><circle cx="10" cy="10" r="5"/></svg>'},
    )
    assert r_svg.status_code == 200
    assert r_svg.json()["ok"] is True
    assert "<script" not in r_svg.json()["svg"].lower()


def test_v2_assets_linked_in_index_html_and_syntax_ok():
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    expected_assets = (
        "design_tokens_v2.css",
        "flagship_ui_v2.css",
        "math_safe.js",
        "theory_solver.js",
        "theory_engine_v2.js",
        "data_chart_v2.js",
        "label_layout.js",
        "diagram_and_3d_v2.js",
        "math_svg_v2.js",
        "composer_ux_v2.js",
        "stream_ux_v2.js",
        "workspace_ui_v2.js",
        "v2_bootstrap.js",
    )
    for asset in expected_assets:
        assert asset in html, f"index.html içinde eksik v2 varlığı: {asset}"
        assert (STATIC_DIR / asset).exists(), f"static dizininde eksik dosya: {asset}"

    chk = subprocess.run(["node", "--check", str(STATIC_DIR / "v2_bootstrap.js")], capture_output=True, text=True, check=False)
    assert chk.returncode == 0, chk.stderr
