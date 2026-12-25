"""Blok V Kritik Mobil/UX Sözleşme Testleri (Faz 81–83, 86, 91–94)."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
STATIC_DIR = REPO_ROOT / "gokboru" / "static"


def _hex_to_rel_luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))

    def _lin(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def _contrast_ratio(c1: str, c2: str) -> float:
    l1 = _hex_to_rel_luminance(c1)
    l2 = _hex_to_rel_luminance(c2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def test_faz81_82_83_design_tokens_css_wcag_and_mobile():
    css = (STATIC_DIR / "design_tokens_v2.css").read_text(encoding="utf-8")

    # Sıfır harici CDN / font import
    assert "@import" not in css
    assert "http://" not in css and "https://" not in css

    # Faz 82: 100dvh, safe-area-inset, overflow-x: clip
    assert "100dvh" in css
    assert "safe-area-inset-bottom" in css
    assert "overflow-x: clip" in css

    # Faz 83: 44px dokunma hedefi, :focus-visible, prefers-reduced-motion, açık tema
    assert "--gb-touch-min: 44px" in css
    assert ":focus-visible" in css
    assert "prefers-reduced-motion: reduce" in css
    assert '[data-theme="light"]' in css

    # Faz 81 & 83: Koyu ve Açık tema WCAG AA (>= 4.5:1) matematiksel kontrast doğrulaması
    assert _contrast_ratio("#f1f5f9", "#0b0f17") >= 4.5
    assert _contrast_ratio("#cbd5e1", "#121826") >= 4.5
    assert _contrast_ratio("#0f172a", "#f8fafc") >= 4.5
    assert _contrast_ratio("#334155", "#ffffff") >= 4.5
    assert _contrast_ratio("#04131f", "#38bdf8") >= 4.5
    assert _contrast_ratio("#ffffff", "#0369a1") >= 4.5


def test_faz86_91_94_js_syntax_security_and_runtime():
    for fname in ("composer_ux_v2.js", "stream_ux_v2.js"):
        fpath = STATIC_DIR / fname
        src = fpath.read_text(encoding="utf-8")
        assert not re.search(r"\b(?:eval\s*\(|new\s+Function\s*\(|innerHTML\s*=)", src), f"Güvensiz kalıp: {fname}"
        chk = subprocess.run(["node", "--check", str(fpath)], capture_output=True, text=True, check=False)
        assert chk.returncode == 0, f"node --check başarısız ({fname}): {chk.stderr}"

    node_script = f"""
    const comp = require({json.dumps(str(STATIC_DIR / "composer_ux_v2.js"))});
    const ux = require({json.dumps(str(STATIC_DIR / "stream_ux_v2.js"))});

    if (comp.computeTextareaHeight(20) !== 44) throw new Error("min height fail");
    if (comp.computeTextareaHeight(96) !== 96) throw new Error("mid height fail");
    if (comp.computeTextareaHeight(500) !== 180) throw new Error("max height fail");

    if (comp.buildComposerSubmitDecision({{ key: "Enter", isComposing: true }}, false).shouldSubmit)
      throw new Error("IME guard fail");
    if (comp.buildComposerSubmitDecision({{ key: "Enter", shiftKey: true }}, false).shouldSubmit)
      throw new Error("shift+enter fail");
    if (comp.buildComposerSubmitDecision({{ key: "Enter" }}, true).shouldSubmit)
      throw new Error("mobile enter fail");
    if (!comp.buildComposerSubmitDecision({{ key: "Enter" }}, false).shouldSubmit)
      throw new Error("desktop enter fail");

    const badge = comp.formatTierBadge("kun", "alaz");
    if (!badge.downgraded || !badge.notice.includes("Alaz")) throw new Error("tier badge fail");

    if (!ux.shouldAutoScroll(950, 500, 1480)) throw new Error("bottom scroll fail");
    if (ux.shouldAutoScroll(400, 500, 1480)) throw new Error("scrolled-up lock fail");

    if (!ux.getStageLabel("tools").includes("doğrulanıyor")) throw new Error("stage label fail");

    const recInt = ux.buildRecoveryBannerState("interrupted", true);
    if (!recInt.visible || !recInt.canRetry) throw new Error("interrupted recovery fail");
    const recOff = ux.buildRecoveryBannerState("complete", false);
    if (!recOff.visible || recOff.severity !== "warn") throw new Error("offline recovery fail");
    if (ux.buildRecoveryBannerState("complete", true).visible) throw new Error("healthy banner fail");

    if (!ux.needsHorizontalScrollGuard(640, 375)) throw new Error("overflow guard true fail");
    if (ux.needsHorizontalScrollGuard(360, 375)) throw new Error("overflow guard false fail");

    console.log("BLOK5_NODE_OK");
    """
    run = subprocess.run(["node", "-e", node_script], capture_output=True, text=True, check=False)
    assert run.returncode == 0, f"Node runtime fail: {run.stderr}"
    assert "BLOK5_NODE_OK" in run.stdout
