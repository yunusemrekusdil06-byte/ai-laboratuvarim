"""GÖKBÖRÜ E2E: gerçek uvicorn + gerçek Chromium. Yalnızca dış AI/TTS HTTP çıkışı stub'lıdır
(GOKBORU_MOCK_EXTERNAL_AI=1 -> gokboru/app/mock_external.py). `page.route` ile API SAHTELENMEZ."""
from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
PORT = int(os.environ.get("GOKBORU_E2E_PORT", "8765"))
BASE = f"http://127.0.0.1:{PORT}"

# Her sayfa yüklenmeden önce: Audio örneklerini ve AbortError'ları kaydet (gözlem, sahtekârlık yok).
INIT_JS = """
window.__audios = []; window.__aborts = [];
const _A = window.Audio;
window.Audio = function (...a) { const el = new _A(...a); window.__audios.push(el); return el; };
window.Audio.prototype = _A.prototype;
window.addEventListener('unhandledrejection', e => {
  const r = e.reason; if (r && (r.name === 'AbortError' || /abort/i.test(String(r.message||r)))) window.__aborts.push(String(r.message||r));
});
"""


@pytest.fixture(scope="session")
def server():
    assert os.environ.get("GOKBORU_MOCK_EXTERNAL_AI") == "1", "GOKBORU_MOCK_EXTERNAL_AI=1 zorunlu (0 TL LLM maliyeti)."
    env = dict(os.environ, GOKBORU_MOCK_EXTERNAL_AI="1")
    log = open(ROOT / "tests" / "e2e" / ".server.log", "w")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--app-dir", "gokboru", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
    for _ in range(60):
        try:
            urllib.request.urlopen(BASE + "/api/health", timeout=2)
            break
        except Exception:
            time.sleep(0.5)
    else:
        proc.kill()
        pytest.fail("sunucu başlamadı")
    yield BASE
    proc.terminate()
    proc.wait(timeout=10)


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


class Watch:
    def __init__(self):
        self.console_errors, self.page_errors, self.external, self.popups = [], [], [], []
        self.voice_inflight: dict = {}


@pytest.fixture()
def ctx(browser, server):
    context = browser.new_context(accept_downloads=True)
    context.add_init_script(INIT_JS)
    page = context.new_page()
    w = Watch()
    page.on("console", lambda m: w.console_errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: w.page_errors.append(str(e)))

    def on_req(r):
        if not r.url.startswith((server, "data:", "blob:", "about:")):
            w.external.append(r.url)
        if "/api/voice" in r.url:
            w.voice_inflight[r] = True

    def done(r):
        w.voice_inflight.pop(r, None)

    page.on("request", on_req)
    page.on("requestfinished", done)
    page.on("requestfailed", done)
    context.on("page", lambda p: w.popups.append(p) if p is not page else None)
    page.goto(server + "/")
    page.wait_for_function("typeof state !== 'undefined' && state.backendOnline === true", timeout=15000)
    yield context, page, w
    context.close()
