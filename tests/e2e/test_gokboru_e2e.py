"""GÖKBÖRÜ Faz 0 kırmızı kapısı: gerçek FastAPI/SQLite/SymPy/Matplotlib/PDF/JS; yalnızca dış AI/TTS stub'lı."""
from __future__ import annotations

import time

CHART = "talep ve arz grafiğini çiz"
IDLE = "state.isSubmittingMessage === false && !state.isStreaming && !document.getElementById('sendBtn').disabled"


def send(page, text, timeout=75000):
    """Mesajı gönder ve tur bitene (2 yeni mesaj + boşta UI) kadar bekle."""
    before = page.evaluate("state.messages.length")
    page.fill("#messageInput", text)
    page.click("#sendBtn")
    page.wait_for_function(f"state.messages.length >= {before + 2} && {IDLE}", timeout=timeout)


def assert_idle(page):
    assert page.evaluate("state.isSubmittingMessage") is False
    assert page.evaluate("document.getElementById('sendBtn').disabled") is False


def test_e2e_01_two_turns_sse_endurance(ctx):
    _, page, w = ctx
    t0 = time.time()
    send(page, "[MOCK:SLOW] uzun akış testi")  # ~32 sn SSE
    assert time.time() - t0 >= 30, "akış 30 sn+ sürmedi (stub devrede değil?)"
    assert_idle(page)
    send(page, "ikinci tur")
    assert_idle(page)
    aborts = page.evaluate("window.__aborts")
    assert aborts == [] and not [e for e in w.console_errors if "Abort" in e], f"AbortError: {aborts} {w.console_errors}"


def test_e2e_02_chart_integrity_and_lightbox(ctx):
    context, page, w = ctx
    send(page, CHART)
    img = page.locator("img[src*='generated_plots']").first
    img.wait_for(timeout=10000)
    page.wait_for_function("(() => { const i = document.querySelector(\"img[src*='generated_plots']\"); return i && i.complete; })()")
    assert page.evaluate("(() => { const i = document.querySelector(\"img[src*='generated_plots']\"); return [i.complete, i.naturalWidth]; })()")[1] > 0
    page.get_by_role("button", name="Tam Boy ↗").first.click()
    page.wait_for_selector("#gbChartLightbox:not([hidden])", timeout=5000)
    assert page.evaluate("document.querySelector('#gbLbImg').naturalWidth") > 0
    page.click("#gbLbClose")
    page.wait_for_selector("#gbChartLightbox", state="hidden", timeout=5000)
    assert len(context.pages) == 1 and not w.popups, "yeni sekme açıldı"


def test_e2e_03_pdf_magic_bytes_download(ctx):
    context, page, w = ctx
    send(page, CHART)
    with page.expect_download(timeout=90000) as dl:
        page.get_by_role("button", name="PDF İndir").first.click()
    path = dl.value.path()
    data = open(path, "rb").read()
    assert data[:5] == b"%PDF-", f"PDF magic byte yok: {data[:20]!r}"
    assert len(data) > 1000
    assert len(context.pages) == 1 and not w.popups, "boş popup sekmesi açıldı"


def test_e2e_04_atomic_tts_cancel(ctx):
    _, page, w = ctx
    send(page, "[MOCK:LONG] kısa bir cevap ver")
    page.get_by_role("button", name="Dinle").first.click()
    page.wait_for_function("window.__audios.some(a => !a.paused)", timeout=15000)
    old_count = page.evaluate("window.__audios.length")
    page.fill("#messageInput", "ikinci tur")
    page.click("#sendBtn")
    page.wait_for_timeout(1500)
    playing = page.evaluate("window.__audios.filter(a => !a.paused && !a.ended).length")
    assert playing == 0, f"Tur 2 gönderildi ama {playing} eski ses hâlâ çalıyor"
    assert not w.voice_inflight, f"eski prefetch iptal edilmedi: {[r.url for r in w.voice_inflight]}"
    assert page.evaluate("window.__audios.length") == old_count, "iptalden sonra yeni ses oluşturuldu"


def test_e2e_05_strict_mode_isolation_and_honest_badge(ctx):
    _, page, w = ctx
    page.click("#tierMenuTrigger")
    page.click("#tierOption_kun")
    assert page.evaluate("state.tier") == "kun"
    send(page, CHART)
    badge = page.locator(".gb-footer-model-badge").last.inner_text()
    assert page.evaluate("state.tier") == "kun", "grafikli turda katman değişti"
    assert page.locator("#activeTierLabel").inner_text().strip() == "Kün"
    assert badge.startswith("Kün") and not badge.startswith("Alaz"), f"rozet dürüst değil: {badge!r}"


def test_e2e_06_zero_console_errors_pageerrors_cdn(ctx):
    _, page, w = ctx
    send(page, "merhaba")
    send(page, CHART)
    assert w.console_errors == [], f"console.error: {w.console_errors}"
    assert w.page_errors == [], f"pageerror: {w.page_errors}"
    assert w.external == [], f"dış (CDN) istek: {w.external}"


def test_e2e_07_pdf_fts5_citation_and_kun_v2_flow(ctx, server):
    import fitz

    _, page, w = ctx
    # Gerçek küçük Türkçe PDF üret ve mevcut FastAPI /api/documents/upload ucuna yükle
    doc = fitz.open()
    pg = doc.new_page()
    pg.insert_text((72, 72), "Sayfa 1: Enflasyon hedeflemesi ve para politikasi analizi. IKTISAT raporu.")
    pdf_bytes = doc.tobytes()
    doc.close()

    page.click("#tierMenuTrigger")
    page.click("#tierOption_kun")
    assert page.evaluate("state.tier") == "kun"

    # Upload to active profile session so agent_core FTS5 finds it immediately
    resp = page.request.post(
        f"{server}/api/documents/upload",
        multipart={
            "file": {
                "name": "iktisat_e2e.pdf",
                "mimeType": "application/pdf",
                "buffer": pdf_bytes,
            },
            "profile_id": "yunus",
        },
    )
    assert resp.status == 200, f"PDF upload başarısız: {resp.status} {resp.text()}"

    send(page, "Yüklü PDF raporundaki enflasyon hedeflemesi ve iktisat analizini karşılaştır")
    last_msg = page.evaluate("state.messages[state.messages.length - 1]")
    assert "[s. 1]" in (last_msg.get("content") or ""), f"Beklenen [s. 1] atfı yok: {last_msg}"
    badge = page.locator(".gb-footer-model-badge").last.inner_text()
    assert badge.startswith("Kün"), f"Kün rozeti korunmadı: {badge!r}"
    assert w.console_errors == [], f"console.error: {w.console_errors}"
    assert w.page_errors == [], f"pageerror: {w.page_errors}"
