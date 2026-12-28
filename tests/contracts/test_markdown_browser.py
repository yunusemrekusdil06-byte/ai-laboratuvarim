"""UI-MD-01 contract: Markdown list, code, table, and reopen parity across two engines (Node VM + headless Chrome)."""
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
MARKED_JS = STATIC / "vendor" / "marked.min.js"
PURIFY_JS = STATIC / "vendor" / "purify.min.js"
INDEX_HTML = STATIC / "index.html"

FIXTURE_MD = """## Gökbörü Markdown Doğrulama

- İlk madde
- İkinci madde

1. Sıralı bir
2. Sıralı iki

```python
print("gokboru-42")
```

| Gösterge | Değer |
|---|---:|
| Enflasyon | 42 |

<script>window.__xss = 1;</script>
<img src="x" onerror="window.__xss = 2">
[tehlike](javascript:void(0))
"""


def _extract_structure(html: str) -> dict:
    return {
        "ul": len(re.findall(r"<ul\b", html)),
        "ol": len(re.findall(r"<ol\b", html)),
        "pre_code": len(re.findall(r"<pre><code\b", html)),
        "table": len(re.findall(r"<table\b", html)),
        "thead": len(re.findall(r"<thead\b", html)),
        "tbody": len(re.findall(r"<tbody\b", html)),
        "has_turkish": ("İlk madde" in html and "Sıralı iki" in html and "Gösterge" in html),
        "has_code": "gokboru-42" in html,
        "has_script": bool(re.search(r"<script\b", html, re.I)),
        "has_onerror": bool(re.search(r"\bonerror\s*=", html, re.I)),
        "has_js_href": bool(re.search(r'href\s*=\s*["\']?\s*javascript:', html, re.I)),
    }


def _run_node_engine(markdown_text: str) -> dict:
    script = r"""
const fs = require('node:fs');
const vm = require('node:vm');
const markedSrc = fs.readFileSync(process.argv[1], 'utf8');
const md = process.argv[2];

const ctx = vm.createContext({ window: {} });
vm.runInContext(markedSrc, ctx);
const parser = ctx.marked || ctx.window.marked;
parser.setOptions({ breaks: true, gfm: true });

// First render and simulated chat close -> reopen re-render
const first = parser.parse(md);
const reopened = parser.parse(md);
if (first !== reopened) {
  throw new Error('Reopen render mismatch in Node VM');
}
console.log(JSON.stringify({ first, reopened }));
"""
    proc = subprocess.run(
        ["node", "-e", script, str(MARKED_JS), markdown_text],
        text=True,
        capture_output=True,
        check=True,
        timeout=30,
    )
    return json.loads(proc.stdout)


def _run_chrome_engine(markdown_text: str) -> dict:
    chrome = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
    assert chrome, "Headless Chromium/Chrome binary required for UI-MD-01 two-engine verification"
    md_json = json.dumps(markdown_text).replace("</", "<\\/")

    page_html = f"""<!doctype html>
<html lang="tr">
<head><meta charset="utf-8"><title>UI-MD-01</title></head>
<body>
<div id="first"></div>
<div id="reopened"></div>
<pre id="result"></pre>
<script src="{MARKED_JS.as_uri()}"></script>
<script src="{PURIFY_JS.as_uri()}"></script>
<script>
(function () {{
  const md = {md_json};
  window.marked.setOptions({{ breaks: true, gfm: true }});
  function renderSafe(src) {{
    const raw = window.marked.parse(src);
    if (!window.DOMPurify || window.DOMPurify.isSupported !== true) {{
      return "";
    }}
    return window.DOMPurify.sanitize(raw);
  }}
  const firstEl = document.getElementById("first");
  const reopenedEl = document.getElementById("reopened");
  firstEl.innerHTML = renderSafe(md);
  // Simulate closing chat view and reopening with identical stored Markdown
  reopenedEl.innerHTML = "";
  reopenedEl.innerHTML = renderSafe(md);
  document.getElementById("result").textContent = JSON.stringify({{
    first: firstEl.innerHTML,
    reopened: reopenedEl.innerHTML,
    xss: Boolean(window.__xss),
    equal: firstEl.innerHTML === reopenedEl.innerHTML,
    ul: firstEl.querySelectorAll("ul").length,
    ol: firstEl.querySelectorAll("ol").length,
    preCode: firstEl.querySelectorAll("pre code").length,
    table: firstEl.querySelectorAll("table").length,
    thead: firstEl.querySelectorAll("thead").length,
    tbody: firstEl.querySelectorAll("tbody").length
  }});
}})();
</script>
</body>
</html>
"""
    with tempfile.TemporaryDirectory(prefix="gb-uimd01-") as tmp:
        html_path = Path(tmp) / "fixture.html"
        html_path.write_text(page_html, encoding="utf-8")
        proc = subprocess.run(
            [
                chrome,
                "--headless=new",
                "--no-sandbox",
                "--disable-gpu",
                "--disable-dev-shm-usage",
                "--disable-background-networking",
                "--dump-dom",
                html_path.as_uri(),
            ],
            text=True,
            capture_output=True,
            check=True,
            timeout=30,
        )
    match = re.search(r'<pre id="result">(.*?)</pre>', proc.stdout, re.S)
    assert match, "Chrome did not emit #result JSON"
    raw_json = (
        match.group(1)
        .replace("&quot;", '"')
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&amp;", "&")
    )
    return json.loads(raw_json)


def test_ui_md_01_markdown_parity_and_reopen_in_two_engines():
    assert os.environ.get("GOKBORU_TEST_MODE") == "1"
    assert os.environ.get("GOKBORU_DB_GUARD") == "1"
    assert MARKED_JS.is_file() and PURIFY_JS.is_file() and INDEX_HTML.is_file()

    # Engine 1: Node.js V8 VM (raw parser structural check + reopen idempotency)
    node_out = _run_node_engine(FIXTURE_MD)
    assert node_out["first"] == node_out["reopened"]
    node_struct = _extract_structure(node_out["first"])
    assert node_struct["ul"] == 1
    assert node_struct["ol"] == 1
    assert node_struct["pre_code"] == 1
    assert node_struct["table"] == 1
    assert node_struct["thead"] == 1
    assert node_struct["tbody"] == 1
    assert node_struct["has_turkish"] is True
    assert node_struct["has_code"] is True

    # Engine 2: Real headless Chrome with marked.min.js + purify.min.js (zero network)
    chrome_out = _run_chrome_engine(FIXTURE_MD)
    assert chrome_out["equal"] is True
    assert chrome_out["xss"] is False
    assert chrome_out["ul"] == node_struct["ul"] == 1
    assert chrome_out["ol"] == node_struct["ol"] == 1
    assert chrome_out["preCode"] == node_struct["pre_code"] == 1
    assert chrome_out["table"] == node_struct["table"] == 1
    assert chrome_out["thead"] == node_struct["thead"] == 1
    assert chrome_out["tbody"] == node_struct["tbody"] == 1

    chrome_struct = _extract_structure(chrome_out["first"])
    assert chrome_struct["has_turkish"] is True
    assert chrome_struct["has_code"] is True
    assert chrome_struct["has_script"] is False
    assert chrome_struct["has_onerror"] is False
    assert chrome_struct["has_js_href"] is False


def test_ui_md_01_index_html_uses_marked_and_dompurify_pipeline():
    html = INDEX_HTML.read_text(encoding="utf-8")
    studio = (INDEX_HTML.parent / "studio.js").read_text(encoding="utf-8")
    assert "function renderMarkdownSafe(" in html
    assert "function renderSafeMarkdownHtml(" in html
    assert "studio.renderSafeMarkdownHtml(" in html
    assert "parser.parse(" in html
    assert "sanitizer.sanitize(" in html
    assert "parser.parse(" in studio
    assert "sanitizer.sanitize(" in studio
    assert "sanitizer.isSupported !== true" in studio
