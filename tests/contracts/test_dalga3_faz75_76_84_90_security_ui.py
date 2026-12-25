"""Dalga 3 — Blok IV & V İleri Fazlar (Faz 75–76, 84–85, 87–90) Sözleşme Testleri."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from gokboru.app.export_integrity_guard import build_export_envelope
from gokboru.app.rate_session_guard import (
    SlidingWindowLimiter,
    validate_upload_metadata,
    verify_csrf_token,
)

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
STATIC_DIR = REPO_ROOT / "gokboru" / "static"


def test_faz75_rate_limiter_csrf_and_upload_guard():
    lim = SlidingWindowLimiter(max_requests=2, window_sec=10.0, max_keys=16)
    assert lim.check("u1", 100.0).allowed is True
    assert lim.check("u1", 101.0).allowed is True
    d3 = lim.check("u1", 102.0)
    assert d3.allowed is False
    assert d3.retry_after_sec > 0.0
    # Pencere süresi dolunca tekrar izin verilir
    assert lim.check("u1", 111.0).allowed is True

    assert verify_csrf_token("tok-123", "tok-123") is True
    assert verify_csrf_token("tok-123", "tok-999") is False
    assert verify_csrf_token("", "tok-123") is False

    assert validate_upload_metadata("iktisat_notu.pdf", 2048)[0] is True
    assert validate_upload_metadata("../etc/passwd", 100)[0] is False
    assert validate_upload_metadata("payload.exe", 100)[0] is False
    assert validate_upload_metadata("dev.pdf", 20 * 1024 * 1024)[0] is False


def test_faz76_export_integrity_and_secret_redaction():
    raw = "Rapor özeti: sk-or-v1-1234567890abcdef ve Bearer secretTokenValue123456 — iletişim: test@example.com"
    env = build_export_envelope(raw, format_name="markdown", mask_emails=True)
    assert "sk-or-v1-" not in env.content
    assert "secretTokenValue123456" not in env.content
    assert "test@example.com" not in env.content
    assert env.redactions_applied == 3
    assert len(env.sha256) == 64
    assert env.sha256 == build_export_envelope(raw, format_name="markdown", mask_emails=True).sha256


def test_faz84_90_workspace_ui_v2_syntax_and_runtime():
    fpath = STATIC_DIR / "workspace_ui_v2.js"
    src = fpath.read_text(encoding="utf-8")
    assert not re.search(r"\b(?:eval\s*\(|new\s+Function\s*\(|innerHTML\s*=)", src)

    chk = subprocess.run(["node", "--check", str(fpath)], capture_output=True, text=True, check=False)
    assert chk.returncode == 0, chk.stderr

    node_script = f"""
    const ui = require({json.dumps(str(fpath))});

    const mob = ui.computeDrawerState(375, true);
    if (mob.mode !== "overlay" || !mob.showBackdrop || !mob.lockBodyScroll) throw new Error("mobile drawer fail");
    const desk = ui.computeDrawerState(1440, true);
    if (desk.mode !== "persistent" || desk.showBackdrop) throw new Error("desktop drawer fail");

    if (ui.resolveShortcut({{ key: "k", ctrlKey: true, targetTag: "TEXTAREA" }}) !== "toggle_command_palette")
      throw new Error("cmd+k fail");
    if (ui.resolveShortcut({{ key: "n", ctrlKey: true, shiftKey: true, targetTag: "TEXTAREA" }}) !== null)
      throw new Error("editable guard fail");
    if (ui.resolveShortcut({{ key: "Escape", targetTag: "INPUT" }}) !== "close_active_overlay")
      throw new Error("esc fail");

    const cmds = [
      {{ id: "pdf", label: "PDF Raporu İndir", keywords: "dışa aktar" }},
      {{ id: "chart", label: "Grafik Çiz", keywords: "iktisat" }},
    ];
    if (ui.filterCommands("disa aktar", cmds).length !== 1) throw new Error("tr command filter fail");

    const cites = ui.buildCitationDrawerItems([
      {{ title: "TCMB Raporu", url: "https://tcmb.gov.tr/a", domain: "tcmb.gov.tr" }},
      {{ title: "Kötü Link", url: "javascript:alert(1)" }},
    ]);
    if (cites.length !== 2 || cites[1].url !== "") throw new Error("citation url sanitize fail");

    const cb = ui.classifyCodeBlock("Python", Array(30).fill("x = 1").join("\\n"));
    if (cb.language !== "python" || !cb.collapsible || cb.lineCount !== 30) throw new Error("code block fail");

    console.log("DALGA3_UI_NODE_OK");
    """
    run = subprocess.run(["node", "-e", node_script], capture_output=True, text=True, check=False)
    assert run.returncode == 0, run.stderr
    assert "DALGA3_UI_NODE_OK" in run.stdout
