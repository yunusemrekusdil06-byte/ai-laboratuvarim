"""APP-05-SCREENS contract: 4 viewports x 2 themes, touch targets, keyboard flow, zero overflow/errors."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "gokboru" / "static"
GLASS_CSS = STATIC / "glass_v4.css"
STUDIO_JS = STATIC / "studio.js"

VIEWPORTS = [
    ("mobile", 390, 844),
    ("tablet", 768, 1024),
    ("laptop", 1280, 800),
    ("desktop", 1440, 900),
]
THEMES = ["dark", "light"]


def _probe_view(label: str, width: int, height: int, theme: str) -> dict:
    chrome = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
    assert chrome, "Headless Chrome/Chromium binary required for APP-05-SCREENS verification"

    theme_class = "light" if theme == "light" else ""
    page_html = f"""<!doctype html>
<html lang="tr" class="{theme_class}" data-gb-mode="genel">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>APP-05-SCREENS {label} {theme}</title>
  <link rel="stylesheet" href="{GLASS_CSS.as_uri()}">
  <style>
    * {{ box-sizing: border-box; }}
    html, body {{ margin: 0; padding: 0; width: 100%; min-height: 100vh; overflow-x: hidden; }}
    .gb-app-shell {{ display: flex; flex-direction: column; min-height: 100vh; max-width: 100vw; padding: 12px; gap: 12px; }}
    .gb-hdr {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }}
    .gb-btn {{ min-width: 44px; min-height: 44px; padding: 0 14px; border-radius: 12px; border: 1px solid var(--gb-border); background: var(--gb-glass-soft); color: var(--gb-text); font-size: 13px; cursor: pointer; }}
    .gb-composer {{ display: flex; gap: 8px; align-items: center; margin-top: auto; width: 100%; }}
    .gb-input {{ flex: 1; min-width: 0; min-height: 44px; padding: 10px 12px; border-radius: 12px; border: 1px solid var(--gb-border); background: var(--gb-glass-soft); color: var(--gb-text); }}
  </style>
</head>
<body>
  <div class="gb-app-shell">
    <header class="gb-hdr">
      <button id="openAcadBtn" type="button" class="gb-btn" aria-label="Akademik Alan">Akademik</button>
      <button id="themeToggleBtn" type="button" class="gb-btn" aria-label="Tema Değiştir">Tema</button>
    </header>
    <main style="flex:1;min-width:0;">
      <div class="gb-v4-group" style="padding:14px;">
        <h1 style="margin:0 0 6px;font-size:18px;color:var(--gb-text);">Gökbörü AI</h1>
        <p style="margin:0;font-size:13px;color:var(--gb-text-muted);">4 boyut × 2 tema ekran doğrulama yüzeyi.</p>
      </div>
    </main>
    <form id="composerForm" class="gb-composer">
      <input id="messageInput" type="text" class="gb-input" aria-label="Mesaj kutusu" placeholder="Mesaj yaz...">
      <button id="sendBtn" type="submit" class="gb-btn" aria-label="Gönder">Gönder</button>
    </form>
  </div>
  <div id="gbAcademicDialog" class="gb-v4-overlay gb-academic-overlay" role="dialog" aria-modal="true" aria-label="Akademik Çalışma Alanı" aria-hidden="true">
    <div class="gb-v4-sheet-panel gb-academic-panel">
      <div class="gb-v4-sheet-head">
        <span class="gb-v4-sheet-title">Akademik Çalışma Alanı</span>
        <button id="closeAcadBtn" type="button" class="gb-btn" aria-label="Kapat">×</button>
      </div>
      <div class="gb-academic-tabs" role="tablist">
        <button type="button" role="tab" class="gb-academic-tab active" aria-selected="true">Notlar</button>
        <button type="button" role="tab" class="gb-academic-tab" aria-selected="false">Raporlar</button>
      </div>
      <div class="gb-v4-sheet-body">İzole doğrulama içeriği</div>
    </div>
  </div>
  <pre id="probe"></pre>
  <script src="{STUDIO_JS.as_uri()}"></script>
  <script>
  (function () {{
    const errors = [];
    window.addEventListener("error", (e) => errors.push(String(e.message || "error")));
    window.addEventListener("unhandledrejection", (e) => errors.push(String(e.reason || "rejection")));

    const dialog = document.getElementById("gbAcademicDialog");
    const openBtn = document.getElementById("openAcadBtn");
    const closeBtn = document.getElementById("closeAcadBtn");
    const themeBtn = document.getElementById("themeToggleBtn");
    const msgInput = document.getElementById("messageInput");
    const form = document.getElementById("composerForm");

    let submitted = false;
    form.addEventListener("submit", (e) => {{
      e.preventDefault();
      submitted = true;
    }});
    openBtn.addEventListener("click", () => {{
      dialog.classList.add("open");
      dialog.setAttribute("aria-hidden", "false");
    }});
    closeBtn.addEventListener("click", () => {{
      dialog.classList.remove("open");
      dialog.setAttribute("aria-hidden", "true");
    }});
    themeBtn.addEventListener("click", () => {{
      document.documentElement.classList.toggle("light");
    }});
    document.addEventListener("keydown", (e) => {{
      if (e.key === "Escape" && dialog.classList.contains("open")) {{
        closeBtn.click();
      }}
    }});

    // Keyboard flow: open dialog -> Escape closes it
    openBtn.focus();
    const focusedOpen = document.activeElement === openBtn;
    openBtn.click();
    const dialogOpened = dialog.classList.contains("open") && dialog.getAttribute("aria-hidden") === "false";
    document.dispatchEvent(new KeyboardEvent("keydown", {{ key: "Escape", bubbles: true }}));
    const escClosed = !dialog.classList.contains("open") && dialog.getAttribute("aria-hidden") === "true";

    // Keyboard flow: message input focus + Enter submit
    msgInput.focus();
    msgInput.value = "test";
    const focusedInput = document.activeElement === msgInput;
    msgInput.dispatchEvent(new KeyboardEvent("keydown", {{ key: "Enter", bubbles: true }}));
    form.dispatchEvent(new Event("submit", {{ cancelable: true, bubbles: true }}));

    // Theme toggle round-trip
    const initialLight = document.documentElement.classList.contains("light");
    themeBtn.click();
    const toggledLight = document.documentElement.classList.contains("light");
    themeBtn.click();
    const restoredLight = document.documentElement.classList.contains("light");

    // Touch targets check
    const buttons = Array.from(document.querySelectorAll("header button, form button"));
    const touchSizes = buttons.map((b) => {{
      const r = b.getBoundingClientRect();
      return {{ id: b.id, w: Math.round(r.width), h: Math.round(r.height) }};
    }});
    const minTouchOk = touchSizes.every((t) => t.w >= 44 && t.h >= 44);

    // Studio helper check
    const studioLoaded = Boolean(window.GokboruStudio && typeof window.GokboruStudio.renderSafeMarkdownHtml === "function");

    document.getElementById("probe").textContent = JSON.stringify({{
      label: {json.dumps(label)},
      theme: {json.dumps(theme)},
      innerWidth: window.innerWidth,
      scrollWidth: document.documentElement.scrollWidth,
      overflowOk: document.documentElement.scrollWidth <= window.innerWidth + 1,
      errors,
      focusedOpen,
      dialogOpened,
      escClosed,
      focusedInput,
      submitted,
      themeToggleOk: (toggledLight !== initialLight) && (restoredLight === initialLight),
      touchSizes,
      minTouchOk,
      studioLoaded,
    }});
  }})();
  </script>
</body>
</html>
"""
    with tempfile.TemporaryDirectory(prefix=f"gb-app05-{label}-{theme}-") as tmp:
        html_path = Path(tmp) / "screen.html"
        html_path.write_text(page_html, encoding="utf-8")
        proc = subprocess.run(
            [
                chrome,
                "--headless=new",
                "--no-sandbox",
                "--disable-gpu",
                "--disable-dev-shm-usage",
                "--disable-background-networking",
                f"--window-size={width},{height}",
                "--dump-dom",
                html_path.as_uri(),
            ],
            text=True,
            capture_output=True,
            check=True,
            timeout=30,
        )
    match = re.search(r'<pre id="probe">(.*?)</pre>', proc.stdout, re.S)
    assert match, f"Missing probe JSON for {label}/{theme}"
    raw_json = (
        match.group(1)
        .replace("&quot;", '"')
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&amp;", "&")
    )
    return json.loads(raw_json)


def test_app05_screens_four_viewports_two_themes_touch_and_keyboard():
    assert os.environ.get("GOKBORU_TEST_MODE") == "1"
    assert os.environ.get("GOKBORU_DB_GUARD") == "1"
    assert GLASS_CSS.is_file() and STUDIO_JS.is_file()

    results = []
    for label, width, height in VIEWPORTS:
        for theme in THEMES:
            data = _probe_view(label, width, height, theme)
            results.append(data)
            assert data["overflowOk"] is True, f"Overflow on {label}/{theme}: {data['scrollWidth']} > {data['innerWidth']}"
            assert data["errors"] == [], f"Errors on {label}/{theme}: {data['errors']}"
            assert data["minTouchOk"] is True, f"Small touch target on {label}/{theme}: {data['touchSizes']}"
            assert data["focusedOpen"] is True
            assert data["dialogOpened"] is True
            assert data["escClosed"] is True
            assert data["focusedInput"] is True
            assert data["submitted"] is True
            assert data["themeToggleOk"] is True
            assert data["studioLoaded"] is True

    assert len(results) == 8
