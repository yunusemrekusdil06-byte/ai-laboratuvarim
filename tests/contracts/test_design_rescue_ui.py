"""DESIGN-RESCUE-01: static gates plus reproducible real-page browser acceptance.

Run the browser checks explicitly with:
    python -m pip install playwright
    python -m playwright install chromium firefox
    python tests/contracts/test_design_rescue_ui.py /tmp/design-rescue
The actual app HTML, scripts and styles are loaded; only API data and network are isolated.
CHROMIUM_EXECUTABLE may point to an installed Chromium-compatible binary.
"""
from __future__ import annotations

import json
import mimetypes
import os
from pathlib import Path
from urllib.parse import urlsplit

STATIC = Path(__file__).resolve().parents[2] / "gokboru" / "static"


def test_single_shell_state_and_original_emblem():
    html = (STATIC / "index.html").read_text()
    design = (STATIC / "design01_faz1.js").read_text()
    glass = (STATIC / "glass_ui_v4.js").read_text()
    assert html.count('id="welcomeGreeting"') == 1
    assert "gokboru_shape_transparent.webp" in html
    assert (STATIC / "splash_assets/gokboru_shape_transparent.webp").stat().st_size > 0
    assert "design01_g_emblem.webp" not in html + design + glass
    assert "d01DesktopMenuBtn" not in design + glass
    assert 'rightGroup.appendChild(menuBtn)' in design
    assert 'global.GbGlassV4.setLeftDrawerOpen(desktop.matches)' in design
    assert 'sb.inert = !open' in glass
    assert 'window.renderWelcomeOrMessages()' in glass
    assert 'return isVerifiedAdmin();' in glass
    assert design.count('label: "Dokümanlar"') == 1


def test_responsive_shell_declares_reference_geometry():
    css = (STATIC / "design01_faz1.css").read_text()
    for rule in ('--d01-header-height: 74px', '--d01-sidebar-width: 286px',
                 'max-width: 760px', 'grid-template-areas: "header header" "sidebar chat"',
                 'width: 260px', 'height: 260px', 'width: 164px'):
        assert rule in css
    assert "--d01-plus-active-bg: #303034;" in css
    assert "--d01-plus-active-bg: var(--d01-surface-hover);" in css
    assert ".d01-composer-host:has(#plusPopoverMenu:not(.hidden)) #uploadBtn" in css
    assert 'html[data-theme="dark"] body.d01-active .d01-welcome-g' in css
    assert 'html[data-theme="dark"] body.d01-active .gb-welcome-heading-v4' in css
    assert "width: 264px" in css and "font-size: 42px !important" in css


def test_d12_light_shell_uses_flat_surface_tokens():
    css = (STATIC / "design01_faz1.css").read_text()
    light = css.split('html[data-theme="light"],',1)[1].split("}",1)[0]
    for token in ("--d01-composer-shadow", "--d01-composer-filter",
                  "--d01-plus-shadow", "--d01-plus-filter", "--d01-tier-filter"):
        assert f"{token}: none;" in light
    assert "--d01-glass: #ffffff;" in light
    assert "body.d01-active .d01-composer-region" in css
    assert "#composerBox:focus-within" in css


def test_f09_plus_control_has_single_expanded_state():
    html = (STATIC / "index.html").read_text()
    design = (STATIC / "design01_faz1.js").read_text()
    assert 'aria-controls="plusPopoverMenu" aria-expanded="false"' in html
    assert html.count("function setPlusMenuOpen(") == 1
    assert "trigger.setAttribute('aria-expanded', String(open))" in html
    assert "global.closePlusMenu()" in design
    assert "restoreFocus ?? menu?.contains(document.activeElement)" in html
    assert "closePlusMenu(true)" in html



def test_f09_tier_control_has_single_expanded_state():
    html = (STATIC / "index.html").read_text()
    assert 'aria-controls="tierDropdownMenu" aria-expanded="false"' in html
    assert html.count("function setTierMenuOpen(") == 1
    assert "trigger.setAttribute('aria-expanded', String(open))" in html
    assert "opt.setAttribute('aria-pressed', String(active))" in html
    assert "closeTierMenu(true)" in html
    assert "isTierLocked(tier)" in html


def test_f09_feedback_dialog_and_single_submission_guard():
    html = (STATIC / "index.html").read_text()
    assert '<dialog id="feedbackModal" aria-labelledby="feedbackTitle"' in html
    assert "m.showModal();" in html and "if (m.open) m.close();" in html
    assert "if (!modal.open || feedbackSubmitting) return;" in html
    assert "feedbackSubmitting = true;" in html
    assert "button.disabled = true;" in html
    assert 'id="feedbackStatus" role="status"' in html
    assert "finally {\n        feedbackSubmitting = false;" in html


def test_f09_confirm_dialog_consumes_action_once():
    html = (STATIC / "index.html").read_text()
    assert '<dialog id="confirmModal" aria-labelledby="confirmTitle"' in html
    assert 'id="confirmCancelBtn" type="button" autofocus' in html
    assert "confirmDialog.showModal();" in html
    assert "if (!confirmDialog.open || confirmInFlight || !pendingConfirmFn) return;" in html
    assert "const fn = pendingConfirmFn;\n      pendingConfirmFn = null;" in html
    assert 'id="confirmStatus" role="status"' in html
    assert "confirmDialog.addEventListener('cancel'" in html


def test_f09_pin_control_tracks_pending_and_acknowledgement():
    html = (STATIC / "index.html").read_text()
    assert "const pendingChatPins = new Set();" in html
    assert "if (pendingChatPins.has(key)) return;" in html
    assert "pendingChatPins.delete(key);" in html
    assert 'data-chat-pin aria-label=' in html
    assert 'aria-busy="${pinPending}"' in html
    assert "result?.updated !== true || Number(result.id) !== id" in html
    assert "seq !== chatListLoadSeq || profileId !== state.activeProfileId" in html


def assert_flat_light_surfaces(page, selectors):
    values = page.evaluate("""ss => ss.map(s => {
      const el=document.querySelector(s), c=getComputedStyle(el);
      return [s,c.backgroundImage,c.boxShadow,c.backdropFilter];
    })""", selectors)
    assert all(v[1:] == ["none", "none", "none"] for v in values), values


CHATS = [{"id": i, "title": title, "created_at": "2026-12-28",
          "updated_at": "2026-12-28", "is_pinned": False}
         for i, title in enumerate(("Q1 Makro Analiz", "TCMB Enflasyon Özeti",
                                    "Not Defteri Mimarisi"), 1)]


def fixture_route(route):
    url = urlsplit(route.request.url)
    path = url.path
    if url.hostname != "gokboru.test":
        route.abort()
        return
    if path == "/":
        file = STATIC / "index.html"
    elif path.startswith("/static/"):
        file = (STATIC / path.removeprefix("/static/")).resolve()
        if not file.is_relative_to(STATIC):
            route.abort()
            return
    elif path in ("/not-defteri", "/eklentiler", "/veri-ekonomi"):
        file = STATIC / (path[1:].replace("-", "_") + ".html")
    else:
        data = {
            "/api/health": {"status": "ok", "profiles": [{"id": "probe", "name": "Fixture",
                            "is_admin": False, "has_pin": False}]},
            "/auth/me": {"authenticated": False, "is_admin": False},
            "/api/quota/status": {"locked_tiers": ["kun"],
                                  "lock_messages": {"kun": "Kün için hesap oluşturun"}},
            "/api/chats": {"chats": CHATS},
            "/api/chats/1/messages": {
                "messages": [{"id": 1, "role": "user", "content": "Deneme", "meta": {}},
                             {"id": 2, "role": "assistant", "content": "## Örnek\n\nMatematik: $x^2$\n\n**Güvenli metin**", "meta": {}}],
                "documents": []},
            "/api/notebooks": {"notebooks": []},
        }.get(path, {})
        if path in ("/sw.js", "/manifest.json"):
            route.fulfill(status=404, body="")
        else:
            route.fulfill(status=200, content_type="application/json", body=json.dumps(data))
        return
    route.fulfill(status=200, content_type=mimetypes.guess_type(str(file))[0] or "application/octet-stream",
                  body=file.read_bytes()) if file.is_file() else route.fulfill(status=404, body="")



def verify_feedback_controls(page, width, height, theme, prefix):
    from playwright.sync_api import expect

    modal = page.locator("#feedbackModal")
    message = page.locator("#feedbackMessage")
    button = page.locator("#feedbackSubmitBtn")
    status = page.locator("#feedbackStatus")
    hammer = page.locator("#gbHamburgerBtn")
    header = page.locator('header button[onclick*="openFeedbackModal"]')
    opener = hammer if width <= 360 else header

    def open_dialog():
        if width <= 360:
            if hammer.get_attribute("aria-expanded") != "true":
                hammer.click()
            page.locator("#d01NavFeedback").click()
        else:
            header.click()
        expect(modal).to_be_visible()
        expect(message).to_be_focused()

    open_dialog()
    assert modal.evaluate("e=>e.matches(':modal')")
    if theme == "light":
        assert modal.evaluate("e=>getComputedStyle(e).backdropFilter") == "none"
        assert modal.locator(":scope > div").evaluate("e=>getComputedStyle(e).boxShadow") == "none"
    panel = modal.locator(":scope > div").bounding_box()
    assert panel["x"] >= 0 and panel["x"] + panel["width"] <= width, panel
    assert panel["y"] >= 0 and panel["y"] + panel["height"] <= height, panel
    page.locator("#messageInput").focus()
    expect(message).to_be_focused()
    page.keyboard.press("Escape")
    expect(modal).to_be_hidden()
    expect(opener).to_be_focused()
    open_dialog()
    page.locator("#feedbackCloseBtn").click()
    expect(modal).to_be_hidden()
    expect(opener).to_be_focused()
    open_dialog()
    pending = []
    payloads = []

    def hold_feedback(route):
        payloads.append(route.request.post_data_json)
        pending.append(route)

    page.route("**/api/beta/feedback", hold_feedback)
    try:
        message.fill("  ")
        button.click()
        expect(status).to_contain_text("en az")
        expect(message).to_be_focused()
        message.fill("x" * 2001)
        button.click()
        expect(status).to_contain_text("2000")
        assert not pending
        message.fill("Deneme bildirim metni")
        page.locator("#feedbackCategory").select_option("ux")
        with page.expect_request("**/api/beta/feedback"):
            button.click()
        expect(button).to_be_disabled()
        expect(status).to_contain_text("gönderiliyor")
        page.evaluate("submitBetaFeedback()")
        page.wait_for_timeout(150)
        assert len(pending) == 1, payloads
        assert set(payloads[0]) == {"profile_id", "category", "message", "context"}
        assert payloads[0]["category"] == "ux" and payloads[0]["message"] == "Deneme bildirim metni"
        assert set(payloads[0]["context"]) == {"tier", "mode", "viewport"}
        pending.pop(0).fulfill(status=503, content_type="application/json",
                              body=json.dumps({"detail": "Deneme bağlantı hatası"}))
        expect(status).to_have_text("Deneme bağlantı hatası")
        expect(button).to_be_enabled()
        expect(message).to_have_value("Deneme bildirim metni")
        expect(modal).to_be_visible()
        with page.expect_request("**/api/beta/feedback"):
            button.click()
        page.wait_for_timeout(100)
        assert len(pending) == 1 and len(payloads) == 2
        pending.pop(0).fulfill(status=200, content_type="application/json",
                              body=json.dumps({"id": 1, "status": "open"}))
        expect(modal).to_be_hidden()
        expect(opener).to_be_focused()
        expect(page.locator("#toastContainer")).to_contain_text("Bildirimin geliştirici raporuna iletildi")
        assert len(payloads) == 2
    finally:
        for route in pending:
            route.abort()
        page.unroute("**/api/beta/feedback", hold_feedback)
    print(f"{prefix}: feedback dialog, validation, single-submit, error/retry and focus OK", flush=True)


def verify_confirm_controls(page, width, height, theme, prefix):
    from playwright.sync_api import expect
    import re

    modal = page.locator("#confirmModal")
    cancel = page.locator("#confirmCancelBtn")
    action = page.locator("#confirmActionBtn")
    status = page.locator("#confirmStatus")
    hammer = page.locator("#gbHamburgerBtn")
    row = page.locator('[data-chat-row="3"]')
    opener = row.get_by_role("button", name="Sohbeti sil")
    desktop = width >= 1024
    pending = []
    sent = []
    deleted = False

    def on_delete(route):
        sent.append((route.request.method, route.request.url))
        pending.append(route)

    def on_list(route):
        route.fulfill(status=200, content_type="application/json",
                      body=json.dumps({"chats": [c for c in CHATS if not deleted or c["id"] != 3]}))

    def open_dialog():
        if not desktop and hammer.get_attribute("aria-expanded") != "true":
            hammer.click()
            expect(hammer).to_have_attribute("aria-expanded", "true")
        if desktop:
            row.hover()
        opener.click()
        expect(modal).to_be_visible()
        expect(cancel).to_be_focused()
        assert modal.evaluate("e=>e.matches(':modal')")

    delete_pattern = re.compile(r"/api/chats/3\?profile_id=")
    list_pattern = re.compile(r"/api/chats\?profile_id=")
    page.route(delete_pattern, on_delete)
    page.route(list_pattern, on_list)
    try:
        open_dialog()
        if theme == "light":
            assert modal.evaluate("e=>getComputedStyle(e).backdropFilter") == "none"
            assert modal.locator(":scope > div").evaluate("e=>getComputedStyle(e).boxShadow") == "none"
        panel = modal.locator(":scope > div").bounding_box()
        assert panel["x"] >= 0 and panel["x"] + panel["width"] <= width, panel
        assert panel["y"] >= 0 and panel["y"] + panel["height"] <= height, panel
        page.locator("#messageInput").focus()
        expect(cancel).to_be_focused()
        page.keyboard.press("Escape")
        expect(modal).to_be_hidden()
        expect(opener).to_be_focused()
        assert not sent
        open_dialog()
        cancel.click()
        expect(modal).to_be_hidden()
        expect(opener).to_be_focused()
        assert not sent
        open_dialog()
        # A second open cannot replace the pending operation.
        page.evaluate("confirmDeleteChat(2)")
        with page.expect_request(delete_pattern):
            action.click()
        expect(action).to_be_disabled()
        expect(status).to_contain_text("iptal etmez")
        page.evaluate("document.getElementById('confirmActionBtn').dispatchEvent(new MouseEvent('click'))")
        page.wait_for_timeout(100)
        assert len(pending) == 1 and len(sent) == 1 and sent[0][0] == "DELETE"
        pending.pop(0).fulfill(status=503, content_type="application/json",
                              body=json.dumps({"detail": "Deneme hatası"}))
        expect(status).to_contain_text("İşlem doğrulanamadı")
        expect(action).to_be_disabled()
        expect(row).to_be_visible()
        cancel.click()
        expect(modal).to_be_hidden()
        open_dialog()
        with page.expect_request(delete_pattern):
            action.click()
        page.wait_for_timeout(100)
        assert len(pending) == 1 and len(sent) == 2
        deleted = True
        pending.pop(0).fulfill(status=200, content_type="application/json", body="{}")
        expect(modal).to_be_hidden()
        expect(row).to_have_count(0)
        expect(hammer).to_be_focused()
        expect(page.locator("#toastContainer")).to_contain_text("İşlem tamamlandı")
        assert len(sent) == 2
    finally:
        for route in pending:
            route.abort()
        page.unroute(delete_pattern, on_delete)
        page.unroute(list_pattern, on_list)
        # Restore the fixture, never a live database.
        page.evaluate("loadChats()")
        if not desktop and hammer.get_attribute("aria-expanded") == "true":
            hammer.click()
    print(f"{prefix}: confirm cancel, focus, one DELETE, error and success OK", flush=True)


def verify_pin_controls(page, width, prefix):
    from playwright.sync_api import expect
    import re

    desktop = width >= 1024
    hammer = page.locator("#gbHamburgerBtn")
    row = page.locator('[data-chat-row="2"]')
    star = row.locator("[data-chat-pin]")
    pending, sent = [], []
    title = CHATS[1]["title"]
    pinned = False
    fail_list = False

    def on_patch(route):
        sent.append(route.request.post_data_json)
        pending.append(route)

    def on_list(route):
        if fail_list:
            route.fulfill(status=503, content_type="application/json",
                          body=json.dumps({"detail": "Deneme liste hatası"}))
        else:
            chats = [dict(c, title=title if c["id"] == 2 else c["title"], is_pinned=pinned if c["id"] == 2 else False) for c in CHATS]
            chats.sort(key=lambda c: not c["is_pinned"])
            route.fulfill(status=200, content_type="application/json",
                          body=json.dumps({"chats": chats}))

    patch_pattern = re.compile(r"/api/chats/2$")
    list_pattern = re.compile(r"/api/chats\?profile_id=")
    page.route(patch_pattern, on_patch)
    page.route(list_pattern, on_list)
    try:
        if not desktop and hammer.get_attribute("aria-expanded") != "true":
            hammer.click()
            expect(hammer).to_have_attribute("aria-expanded", "true")
        if desktop:
            row.hover()
        star.focus()
        expect(star).to_have_attribute("aria-pressed", "false")
        previous_chat = page.evaluate("state.activeChatId")
        with page.expect_request(patch_pattern):
            star.press("Enter")
        expect(star).to_be_disabled()
        expect(star).to_have_attribute("aria-busy", "true")
        # Retry from another caller and rerender while a request is pending.
        page.evaluate("void togglePinChat(2,true); renderChats()")
        expect(star).to_be_disabled()
        page.wait_for_timeout(100)
        assert len(pending) == 1 and len(sent) == 1
        assert sent[0] == {"is_pinned": True, "profile_id": "probe"}
        pending.pop(0).fulfill(status=503, content_type="application/json",
                              body=json.dumps({"detail": "Deneme hatası"}))
        expect(star).to_be_enabled()
        expect(star).to_have_attribute("aria-pressed", "false")
        expect(star).to_have_attribute("aria-busy", "false")
        expect(page.locator("#toastContainer")).to_contain_text("Sabitleme doğrulanamadı")
        assert page.evaluate("state.activeChatId") == previous_chat
        if desktop:
            row.hover()
        star.focus()
        with page.expect_request(patch_pattern):
            star.press("Space")
        page.wait_for_timeout(100)
        assert len(pending) == 1
        pinned = True
        pending.pop(0).fulfill(status=200, content_type="application/json",
                              body=json.dumps({"updated": True, "id": 2}))
        expect(star).to_have_attribute("aria-pressed", "true")
        expect(star).to_be_enabled()
        expect(star).to_have_attribute("aria-label", "Sabitlemeyi kaldır")
        expect(star).to_be_focused()
        expect(page.locator("#chatList [data-chat-row]").first).to_have_attribute("data-chat-row", "2")
        expect(page.locator("#toastContainer")).to_contain_text("Sohbet sabitlendi")
        # Acknowledged mutation but failed refresh: don't claim the list refreshed.
        fail_list = True
        with page.expect_request(patch_pattern):
            star.click()
        page.wait_for_timeout(100)
        assert len(pending) == 1 and sent[-1]["is_pinned"] is False
        pinned = False
        pending.pop(0).fulfill(status=200, content_type="application/json",
                              body=json.dumps({"updated": True, "id": 2}))
        expect(star).to_have_attribute("aria-pressed", "false")
        expect(star).to_be_enabled()
        expect(page.locator("#toastContainer")).to_contain_text("sohbet listesi yenilenemedi")
        assert len(sent) == 3 and page.evaluate("state.activeChatId") == previous_chat
        # Both row buttons can open the shared menu. Its Sabitle action needs a chat ID.
        fail_list = False
        menu_pin = page.locator('#gbChatActionSheet [data-act="pin"]')
        for trigger in (star, row.locator('[aria-label="Sohbeti sil"]')):
            if desktop:
                row.hover()
                trigger.click(button="right")
            else:
                trigger.dispatch_event("touchstart")
                expect(menu_pin).to_be_visible()
                trigger.dispatch_event("touchend")
            expect(menu_pin).to_be_visible()
            if not pinned:
                with page.expect_request(patch_pattern):
                    menu_pin.click()
                expect(star).to_be_disabled()
                assert len(pending) == 1 and sent[-1] == {"is_pinned": True, "profile_id": "probe"}
                pinned = True
                pending.pop().fulfill(status=200, content_type="application/json",
                                      body=json.dumps({"updated": True, "id": 2}))
                expect(star).to_have_attribute("aria-pressed", "true")
                expect(star).to_be_enabled()
            else:
                menu_pin.click()
                expect(menu_pin).to_be_hidden()
                assert not pending and len(sent) == 4
                expect(star).to_have_attribute("aria-pressed", "true")
        print(f"{prefix}: context menu pin and repeated pin OK", flush=True)
        sheet = page.locator("#gbChatActionSheet")
        field = sheet.locator("#chatNewTitle")

        def menu(action):
            row.dispatch_event("contextmenu")
            expect(sheet).to_be_visible()
            assert sheet.evaluate("el => el.matches(':modal')")
            sheet.locator(f'[data-act="{action}"]').click()

        menu("delete")
        expect(page.locator("#confirmModal")).to_be_visible()
        page.locator("#confirmCancelBtn").click()
        expect(row).to_be_visible()
        row.dispatch_event("contextmenu")
        for act in ("share", "notebook"):
            expect(sheet.locator(f'[data-act="{act}"]')).to_be_disabled()
        page.keyboard.press("Escape")
        expect(sheet).to_be_hidden()
        menu("rename")
        expect(field).to_have_value(title)
        field.fill("   ")
        field.press("Enter")
        expect(field).to_be_focused()
        page.keyboard.press("Escape")
        assert len(sent) == 4
        for status in (503, 200):
            menu("rename")
            field.fill("  Yeni başlık  ")
            with page.expect_request(patch_pattern):
                field.press("Enter")
            # The request event may arrive before the interception callback.
            for _ in range(100):
                if pending:
                    break
                page.wait_for_timeout(10)
            assert len(pending) == 1 and sent[-1] == {"title": "Yeni başlık", "profile_id": "probe"}
            if status == 200:
                title = "Yeni başlık"
            pending.pop().fulfill(status=status, content_type="application/json",
                                  body=json.dumps({"updated": True, "id": 2}))
            expect(page.locator("#toastContainer")).to_contain_text(
                "Ad değişikliği doğrulanamadı" if status == 503 else "Sohbet adı güncellendi")
            expect(row).to_contain_text(title)
        assert len(sent) == 6 and page.evaluate("state.activeChatId") == previous_chat
        print(f"{prefix}: menu delete cancel, unavailable actions and rename OK", flush=True)
    finally:
        for route in pending:
            route.abort()
        page.unroute(patch_pattern, on_patch)
        page.unroute(list_pattern, on_list)
        page.evaluate("loadChats()")
        if not desktop and hammer.get_attribute("aria-expanded") == "true":
            hammer.click()
    print(f"{prefix}: pin pending, single PATCH, error, acknowledgement and refresh OK", flush=True)


def verify_message_actions(page, prefix):
    from playwright.sync_api import expect

    endpoint = "http://gokboru.test/api/chats/1/stream"
    sent, pending, deletes = [], [], []

    def hold(route):
        sent.append(route.request.post_data_json["message"])
        pending.append(route)

    def observe(request):
        if request.method == "DELETE":
            deletes.append(request.url)

    def finish(kind, payload):
        event = json.dumps({"type": kind, "payload": payload})
        pending.pop().fulfill(status=200, content_type="text/event-stream",
                              body="data: " + event + "\r\n\r\n")
        page.wait_for_function("!state.activeStreams.size")

    field = page.locator("#messageInput")
    send = page.locator("#sendBtn")
    toast = page.locator("#toastContainer")
    page.route(endpoint, hold)
    page.on("request", observe)
    try:
        original = page.evaluate("state.messages.map(m => m.content)")
        question = "Türkiye'nin ekonomisi"
        field.fill(question)
        with page.expect_request(endpoint):
            send.click()
        finish("token", "İlk parça")
        assert "Yanıt kesildi" in page.evaluate("state.messages.at(-1).content")
        page.route("**/api/chats?*", lambda r: r.fulfill(status=503, json={"detail": "Liste"}), times=1)
        retry = page.locator('button[onclick^="retryAssistantMessage"]').last
        with page.expect_request(endpoint):
            retry.click()
        page.evaluate("retryAssistantMessage(3)")
        assert sent == [question, question]
        finish("done", {"message_id": 6, "final_content": "İzmir'de büyüme"})
        expect(toast).to_contain_text("sohbet listesi yenilenemedi")
        history = page.evaluate("state.messages.map(m => m.content)")
        assert history[:2] == original and len(history) == 6
        assert history[-1] == "İzmir'de büyüme" and "İlk parça" in history[3]
        page.evaluate("""() => {
          Object.defineProperty(navigator, 'clipboard', {configurable:true, value:{
            writeText: async value => {window.copiedText = value;}
          }});
        }""")
        copy = page.locator('button[onclick^="copyTextFallback"]').last
        copy.click()
        expect(toast).to_contain_text("Panoya kopyalandı.")
        assert page.evaluate("window.copiedText") == history[-1]
        page.evaluate("""() => {
          navigator.clipboard.writeText = async () => {throw new Error('Denied')};
          document.execCommand = () => false;
        }""")
        copy.click()
        expect(toast).to_contain_text("Kopyalanamadı.")
        # V4 keeps two footer buttons. Quote is the right-swipe gesture.
        card = page.locator('[data-swipe-quote]').nth(4)
        card.dispatch_event("touchstart", {"touches": [{"identifier": 1, "clientX": 100, "clientY": 100}]})
        card.dispatch_event("touchend", {"changedTouches": [{"identifier": 1, "clientX": 190, "clientY": 100}]})
        assert page.evaluate("state.quotedText") == question
        page.evaluate("clearQuoteText()")
        field.fill("Gönderilmemiş taslak")
        page.locator('button[onclick^="startEditMessage"]').first.click()
        editor = page.locator("#editMsgTextarea_0")
        editor.fill("Düzeltilmiş soru")
        with page.expect_request(endpoint):
            page.locator('button[onclick^="saveEditedMessage"]').click()
        finish("done", {"final_content": "Son yanıt"})
        assert page.evaluate("state.messages.slice(0,6).map(m=>m.content)") == history
        assert sent[-1] == "Düzeltilmiş soru" and not deletes
        expect(field).to_have_value("Gönderilmemiş taslak")
        # Two long prompts with the same introduction are distinct submissions.
        for suffix in ("A", "B"):
            prompt = "x" * 301 + suffix
            field.fill(prompt)
            with page.expect_request(endpoint):
                send.click()
            finish("done", {"final_content": suffix})
            assert sent[-1] == prompt
        field.fill(prompt)
        send.click()
        expect(toast).to_contain_text("Bu mesaj az önce gönderildi.")
        assert len(sent) == 5 and not pending and not deletes
        field.fill("")
        print(f"{prefix}: partial stream, retry, history, edit, copy and quote OK", flush=True)
    finally:
        for route in pending:
            route.abort()
        page.unroute(endpoint, hold)
        page.remove_listener("request", observe)



def verify_new_chat_draft(page, prefix):
    from playwright.sync_api import expect

    endpoint = "http://gokboru.test/api/chats"
    pending = []
    def hold(route):
        pending.append(route)

    page.route(endpoint, hold)
    field = page.locator("#messageInput")
    send = page.locator("#sendBtn")
    try:
        assert page.evaluate("state.activeChatId === null")
        field.fill("Taslak denemesi")
        page.evaluate("setQuoteText('Alıntı')")
        with page.expect_request(endpoint):
            send.click()
        expect(send).to_be_disabled()
        pending.pop().fulfill(status=503, json={"detail": "Deneme"})
        expect(send).to_be_enabled()
        expect(field).to_have_value("Taslak denemesi")
        assert page.evaluate("getDraftsMap().__new__ === messageInput.value && state.quotedText === 'Alıntı'")
        # An explicit immediate retry must work. A newer edit must survive a list failure.
        page.route("**/api/chats?*", lambda r: r.fulfill(status=503, json={"detail": "Liste"}), times=1)
        with page.expect_request(endpoint):
            send.click()
        field.fill("Düzenlenen metin")
        pending.pop().fulfill(status=200, json={"id": 91})
        expect(send).to_be_enabled()
        expect(field).to_have_value("Düzenlenen metin")
        assert page.evaluate("state.activeChatId === 91 && getDraftsMap()['91'] === messageInput.value && !hasChatDraft(null)")
        assert not pending
        page.evaluate("clearChatDraft(91); clearQuoteText(); messageInput.value=''; startNewChat()")
        print(f"{prefix}: new chat failure, draft, quote, retry and edited text OK", flush=True)
    finally:
        for route in pending:
            route.abort()
        page.unroute(endpoint, hold)


def verify_composer_notices(page, prefix):
    from playwright.sync_api import expect

    # Isolated permission refusal, no audio device or external service.
    page.evaluate("""() => {
      Object.defineProperty(navigator, 'mediaDevices', {configurable: true, value: {
        getUserMedia: async () => { throw new Error('Deneme'); }
      }});
    }""")
    page.locator("#micBtn").click()
    notices = page.locator("#toastContainer")
    expect(notices).to_contain_text("Mikrofon izni alınamadı")
    page.evaluate("showToast('İkinci bildirim', 'info')")
    expect(notices).to_contain_text("İkinci bildirim")
    send = page.locator("#sendBtn")
    assert page.evaluate("""() => {
      const btn = document.getElementById('sendBtn');
      const b = btn.getBoundingClientRect();
      return btn.contains(document.elementFromPoint(b.x + b.width/2, b.y + b.height/2))
        && [...document.querySelectorAll('#toastContainer > div')].every(el =>
          getComputedStyle(el).pointerEvents === 'none');
    }""")
    page.evaluate("""() => {
      state.activeChatId = 1;
      state.activeStreams.set(1, {abortController: new AbortController()});
      updateSendButtonUI();
    }""")
    send.click(timeout=1500)
    assert page.evaluate("state.activeStreams.get(1).abortController.signal.aborted")
    expect(notices).to_contain_text("İkinci bildirim")
    print(f"{prefix}: microphone denied, stacked notices and stream stop OK", flush=True)


def verify_quota_feedback(page):
    from playwright.sync_api import expect

    endpoint = "**/api/quota/status*"
    def open_settings():
        page.evaluate("openSettingsModal()")

    def offline(route):
        route.fulfill(status=503, body="")

    page.route(endpoint, offline)
    open_settings()
    subtitle = page.locator("#gbSetQuotaSub")
    quota = page.locator('[data-sv="quota"]')
    body = page.locator("#gbQuotaBodyV4")
    back = page.locator("#gbSetBackRoot")
    expect(subtitle).to_contain_text("Alınamadı")
    quota.click()
    expect(body).to_contain_text("Kota bilgisi alınamadı")
    expect(body).not_to_contain_text("%")
    page.unroute(endpoint, offline)
    back.click()
    expect(subtitle).to_contain_text("Alınamadı")  # incomplete fixture
    pending = []
    page.route(endpoint, lambda route: pending.append(route), times=1)
    with page.expect_request(endpoint):
        quota.click()
    expect(back).to_be_visible()
    back.click()
    expect(subtitle).to_contain_text("Alınamadı")
    pending.pop().fulfill(status=503, body="")
    sample = {"is_admin": False, "tiers": {
        key: {"remaining": left, "limit": cap, "locked": not left}
        for key, left, cap in [("yalin", 7, 10), ("alaz", 1, 2), ("kun", 0, 0)]}}
    page.route(endpoint, lambda route: route.fulfill(json=sample), times=1)
    quota.click()
    expect(body).to_contain_text("%70 kalan")
    expect(body).to_contain_text("%50 kalan")
    expect(body).to_contain_text("Kilitli")
    expect(body).not_to_contain_text("kesintisiz")
    back.click()
    page.locator("#gbSetCloseBtn").click()


def verify_settings_and_canvas(page, prefix):
    from io import BytesIO
    from playwright.sync_api import expect
    from reportlab.pdfgen.canvas import Canvas

    status = page.locator("#gbCustStatus")
    save = page.locator("#gbCustSaveBtn")
    field = page.locator("#gbCustPrompt")
    endpoint = "http://gokboru.test/api/profile"
    writes = []

    def hold(route):
        writes.append(route)

    def customize():
        page.evaluate("openSettingsModal()")
        page.locator('[data-sv="customize"]').click()

    page.route(endpoint, hold)
    customize()
    field.fill("Yerel tercih")
    page.locator("#gbModeSegTeknik").click()
    expect(field).to_have_value("Yerel tercih")
    save.click()
    expect(status).to_contain_text("yalnızca bu cihaza")
    assert not writes
    page.evaluate("window.__gbAuthMe={authenticated:true,profile_id:'probe'}")
    customize()
    expect(field).to_have_value("")
    field.fill("İktisat ve büyüme")
    page.select_option("#gbCustVoice", "tr-TR-Ahmet")
    for result in ("offline", "wrong-profile", "ok"):
        with page.expect_request(endpoint):
            save.click()
        expect(save).to_be_disabled()
        save.evaluate("el=>el.click()")
        assert len(writes) == 1
        route = writes.pop()
        data = route.request.post_data_json
        assert route.request.method == "PUT" and data["profile_id"] == "probe"
        if result == "offline":
            route.fulfill(status=503, json={})
        else:
            route.fulfill(json={"saved": 1, "profile_id": "probe" if result == "ok" else "other",
                                "profile": data["entries"]})
        expect(save).to_be_enabled()
        expect(status).to_contain_text("profilinize kaydedildi" if result == "ok" else "doğrulanamadı")
        if result == "offline":
            customize()
            expect(status).to_contain_text("bekleyen")
            expect(field).to_have_value("İktisat ve büyüme")
    page.evaluate("localStorage.removeItem('gb_style_v4:probe')")
    customize()
    expect(field).to_have_value("İktisat ve büyüme")
    expect(page.locator("#gbCustVoice")).to_have_value("tr-TR-Ahmet")
    page.click("#gbSetBackRoot")
    page.click("#gbSetCloseBtn")
    page.unroute(endpoint, hold)
    page.evaluate("window.__gbAuthMe={authenticated:false}")
    code = "print('İstanbul')\n" * 8
    page.evaluate(r"""code => {
      state.activeChatId=1;
      state.messages=[{role:"assistant", content:'```python\n'+code+'```',
        meta:{pdf_report:{title:"Üç sayfa", filename:"test.pdf", page_count:3}}}];
      renderWelcomeOrMessages();
    }""", code)
    page.locator("[data-gb-code-open]").first.click()
    modal = page.locator("#gokboruCodeCanvasModal")
    assert modal.evaluate("el=>el.matches(':modal')")
    expect(page.locator("#gbCodeCanvasCode")).to_have_text(code)
    page.evaluate("""() => {
      Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async()=>{throw Error()}}});
      document.execCommand=()=>false;
    }""")
    page.click("#gbCodeCanvasCopyBtn")
    expect(page.locator("#gbCodeCanvasFeedback")).to_contain_text("Kopyalanamadı")
    page.evaluate("navigator.clipboard.writeText=async text=>{window.gotCode=text}")
    page.click("#gbCodeCanvasCopyBtn")
    expect(page.locator("#gbCodeCanvasFeedback")).to_contain_text("Kod kopyalandı")
    assert page.evaluate("window.gotCode") == code
    with page.expect_download() as dl:
        page.click("#gbCodeCanvasDownloadBtn")
    assert dl.value.suggested_filename.endswith(".py")
    assert dl.value.path().read_bytes() == code.encode()
    page.keyboard.press("Escape")
    expect(modal).to_be_hidden()
    page.locator("[data-gb-code-open]").first.click()
    page.click("#gbCodeCanvasCloseBtn")
    output = BytesIO()
    doc = Canvas(output)
    for i in range(3):
        doc.drawString(30, 700, "Sayfa " + str(i+1))
        doc.showPage()
    doc.save()
    pdf = output.getvalue()
    url = "**/api/reports/download/test.pdf"
    page.route(url, lambda r: r.fulfill(body=pdf, content_type="application/pdf"))
    page.route(url, lambda r: r.fulfill(body=b"not a PDF", content_type="application/pdf"), times=1)
    page.click(".gb-canvas-open-btn")
    expect(page.locator("#gbCanvasSub")).to_contain_text("alınamadı")
    menu = page.locator("#gbCanvasMenuBtn")
    expect(menu).to_be_disabled()
    page.locator("#gbCanvasBody > button").click()
    expect(menu).to_be_enabled()
    expect(page.locator("#gbCanvasSub")).to_contain_text("PDF hazır")
    menu.click()
    with page.expect_download() as dl:
        page.click('[data-canvas-act="download"]')
    assert dl.value.path().read_bytes() == pdf
    menu.click()
    page.keyboard.press("Escape")
    expect(page.locator("#gbCanvasMenuDrop")).to_be_hidden()
    page.keyboard.press("Escape")
    expect(page.locator("#gbCanvasViewerV4")).to_be_hidden()
    page.click(".gb-canvas-open-btn")
    expect(menu).to_be_enabled()
    page.click("#gbCanvasCloseBtn")
    page.evaluate("startNewChat()")
    print(f"{prefix}: profile acknowledgement, code and PDF downloads OK", flush=True)



def verify_real_page(browser, engine, width, height, theme, outdir):
    from playwright.sync_api import expect

    context = browser.new_context(viewport={"width": width, "height": height},
                                  has_touch=width < 1024, service_workers="block")
    page = context.new_page()
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    context.route("**/*", fixture_route)
    page.add_init_script(f"""if (window === top) {{
        localStorage.setItem('gb_theme_v4','{theme}');
        localStorage.setItem('gokboru_profile_id','probe');
        localStorage.setItem('gb_workspace_mode_v3','gelistirme');
    }}""")
    try:
        page.goto("http://gokboru.test/", wait_until="load")
        page.wait_for_function("window.GokboruDesign01Faz1 && window.GbGlassV4 && state.chats.length===3 && document.body.classList.contains('d01-active')")
        page.evaluate("dismissSplash()")
        page.wait_for_timeout(400)
        desktop = width >= 1024
        hammer = page.locator("#gbHamburgerBtn")
        sidebar = page.locator("#sidebar")
        composer = page.locator("#composerBox")
        logo = page.locator(".d01-welcome-g")
        expect(hammer).to_have_count(1)
        expect(page.locator("#d01DesktopMenuBtn")).to_have_count(0)
        expect(page.locator("#gbMainFooterV4")).to_have_count(1)
        expect(page.locator("#welcomeGreeting")).to_have_text("Bugün ne yapıyoruz?")
        expect(logo).to_have_attribute("src", "/static/splash_assets/gokboru_shape_transparent.webp")
        assert logo.evaluate("(e) => e.complete && e.naturalWidth > 0")
        expect(hammer).to_have_attribute("aria-expanded", str(desktop).lower())
        assert page.locator("header").bounding_box()["height"] == (74 if desktop else 62)
        box = composer.bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= width + 1
        assert box["y"] + box["height"] <= height
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if desktop:
            assert abs(sidebar.bounding_box()["width"] - 286) < 1
            if width == 1536:
                assert abs(box["width"] - 760) < 1 and abs(box["x"] - 531) < 2
                # Compare measured 1536px shell geometry to the D12 target.
                # Light keeps the previous exact geometry; dark artwork is larger.
                assert logo.bounding_box()["width"] == (264 if theme == "dark" else 260)
                assert page.locator(".d01-brand-logo").bounding_box()["height"] == (72 if theme == "dark" else 60)
                heading = page.locator("#welcomeGreeting")
                assert heading.evaluate("e=>getComputedStyle(e).fontSize") == ("42px" if theme == "dark" else "40px")
                if theme == "dark":
                    # Original 512-pixel artwork has 95px transparent margins.
                    art_top = logo.bounding_box()["y"] + 95 * 264 / 512
                    assert 291 <= art_top <= 301, art_top
                    assert 380 <= heading.bounding_box()["width"] <= 400
                    assert 340 <= page.locator(".d01-sb-nav").bounding_box()["y"] + page.locator(".d01-sb-nav").bounding_box()["height"] <= 348

        else:
            controls = page.evaluate("""()=>Array.from(document.querySelectorAll(
                'header button, #uploadBtn, #micBtn, #sendBtn'))
                .filter(e=>e.getClientRects().length).map(e=>{
                    const r=e.getBoundingClientRect();
                    return {id:e.id,x:r.x,width:r.width,height:r.height};
                })""")
            for b in controls:
                assert b["x"] >= -1 and b["x"] + b["width"] <= width + 1, b
                if width <= 600:
                    assert min(b["width"], b["height"]) >= 43.5, b
        assert page.locator("header").evaluate("(e)=>getComputedStyle(e).backgroundColor") == ("rgb(0, 0, 0)" if theme == "dark" else "rgb(244, 245, 247)")
        # Verify actual computed foreground/background contrast, not CSS strings.
        if desktop:
            surface_colors = page.evaluate("""() => {
              const color=(q,property)=>getComputedStyle(document.querySelector(q))[property];
              return {input: color('#chatSearchInput','backgroundColor'),
                inputText: color('#chatSearchInput','color'),
                sidebar: color('#sidebar','backgroundColor'),
                nav: color('#d01NavNotebook span span','color'),
                active: color('#d01ModeDev','backgroundColor'),
                activeText: color('#d01ModeDev span span','color')};
            }""")
            def luminance(rgb):
                vals = [int(v) / 255 for v in rgb.removeprefix("rgb(").removesuffix(")").split(", ")]
                return sum(w * (v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4)
                           for w,v in zip((.2126,.7152,.0722),vals))
            def contrast(a,b):
                x,y=sorted((luminance(a),luminance(b)))
                return (y+.05)/(x+.05)
            assert contrast(surface_colors["input"],surface_colors["inputText"]) >= 4.5, surface_colors
            assert contrast(surface_colors["sidebar"],surface_colors["nav"]) >= 4.5, surface_colors
            assert contrast(surface_colors["active"],surface_colors["activeText"]) >= 4.5, surface_colors
            if theme == "light":
                assert luminance(surface_colors["input"]) > .75, surface_colors
        if theme == "light":
            assert_flat_light_surfaces(page, ["#appRoot", "main", "#appRoot > header",
                "#sidebar", ".d01-composer-region", "#composerBox"])
            page.locator("#messageInput").focus()
            assert_flat_light_surfaces(page, ["#composerBox"])
        prefix = f"{engine}-{width}-{theme}"
        page.screenshot(path=outdir / f"{prefix}.png")
        # F09: keyboard opening, native Tab, Escape, focus restoration and outside dismissal.
        trigger = page.locator("#uploadBtn")
        menu = page.locator("#plusPopoverMenu")
        expect(trigger).to_have_attribute("aria-expanded", "false")
        expect(trigger).to_have_attribute("aria-controls", "plusPopoverMenu")
        trigger.focus()
        trigger.press("Enter")
        expect(menu).to_be_visible()
        expect(trigger).to_have_attribute("aria-expanded", "true")
        expect(menu.locator("button").first).to_be_focused()
        page.keyboard.press("Tab")
        expect(menu.locator("button").nth(1)).to_be_focused()
        page.keyboard.press("Escape")
        expect(menu).to_be_hidden()
        expect(trigger).to_have_attribute("aria-expanded", "false")
        expect(trigger).to_be_focused()
        trigger.press("Space")
        expect(menu.locator("button").first).to_be_focused()
        page.locator("#messageInput").focus()
        expect(menu).to_be_hidden()
        expect(trigger).to_have_attribute("aria-expanded", "false")
        expect(page.locator("#messageInput")).to_be_focused()
        trigger.click()
        expect(menu).to_be_visible()
        page.locator("#messageInput").click()
        expect(menu).to_be_hidden()
        expect(trigger).to_have_attribute("aria-expanded", "false")
        # Click the real plus button, verify exact labels and file chooser.
        page.locator("#uploadBtn").click()
        menu = page.locator("#plusPopoverMenu")
        expect(menu).to_be_visible()
        if theme == "light":
            assert_flat_light_surfaces(page, ["#plusPopoverMenu"])
        # V01 active appearance persists independently of hover in both themes.
        page.mouse.move(width - 1, 1)
        expected_bg = "rgb(237, 240, 243)" if theme == "light" else "rgb(48, 48, 52)"
        page.wait_for_function("bg=>getComputedStyle(document.getElementById('uploadBtn')).backgroundColor===bg", arg=expected_bg)
        active = page.locator("#uploadBtn").evaluate("""e=>{
            const c=getComputedStyle(e); return [c.borderRadius,c.backgroundColor,c.boxShadow];
        }""")
        assert active == ["10px", expected_bg, "none"], active
        for icon in menu.locator("button svg").all():
            assert icon.bounding_box()["width"] == 22
        # Check the inset outline on a keyboard-focused menu row.
        page.keyboard.press("Tab")
        menu.locator("button").first.focus()
        assert menu.locator("button").first.evaluate("e=>getComputedStyle(e).outlineOffset") == "-3px"
        assert menu.locator("button").all_inner_texts() == ["Fotoğraflar", "Kamera", "Dosyalar", "Drive", "Dokümanlar"]
        mb = menu.bounding_box()
        assert mb["x"] >= 0 and mb["y"] >= 0 and mb["x"] + mb["width"] <= width
        page.screenshot(path=outdir / f"{prefix}-plus.png")
        # Observe the real native input click without opening an OS modal.
        page.evaluate("""() => {
          document.getElementById('fileInput').addEventListener('click', e => {
              window.__rescueFilePickerClicked = true; e.preventDefault();
          }, {once:true});
        }""")
        page.locator("#d01PlusFiles").click()
        assert page.evaluate("window.__rescueFilePickerClicked === true")
        expect(menu).to_be_hidden()
        expect(trigger).to_have_attribute("aria-expanded", "false")
        expect(trigger).to_be_focused()
        page.mouse.move(width - 1, 1)
        assert page.locator("#uploadBtn").evaluate("e=>getComputedStyle(e).borderRadius") == "9999px"
        print(f"{prefix}: plus and file input OK", flush=True)
        # F09 package 2: real tier selector, allowed selection, locked option and menu isolation.
        tier_trigger = page.locator("#tierMenuTrigger")
        tier_menu = page.locator("#tierDropdownMenu")
        yalin = page.locator("#tierOption_yalin")
        alaz = page.locator("#tierOption_alaz")
        kun = page.locator("#tierOption_kun")
        expect(kun).to_have_attribute("aria-disabled", "true")
        expect(tier_trigger).to_have_attribute("aria-expanded", "false")
        tier_trigger.focus()
        tier_trigger.press("Enter")
        expect(tier_menu).to_be_visible()
        expect(tier_trigger).to_have_attribute("aria-expanded", "true")
        tier_box = tier_menu.bounding_box()
        assert tier_box["x"] >= 0 and tier_box["x"] + tier_box["width"] <= width, tier_box
        assert tier_box["y"] >= 0 and tier_box["y"] + tier_box["height"] <= height, tier_box
        expect(tier_menu.locator('button[aria-pressed="true"]')).to_be_focused()
        page.keyboard.press("Escape")
        expect(tier_menu).to_be_hidden()
        expect(tier_trigger).to_be_focused()
        expect(tier_trigger).to_have_attribute("aria-expanded", "false")
        tier_trigger.press("Space")
        alaz.focus()
        alaz.press("Enter")
        expect(tier_menu).to_be_hidden()
        expect(alaz).to_have_attribute("aria-pressed", "true")
        expect(page.locator("#tierFlame")).to_be_visible()
        expect(tier_trigger).to_be_focused()
        assert page.evaluate("state.tier === 'alaz' && localStorage.getItem('gokboru_tier_v4') === 'alaz'")
        if (width, height) == (1536, 864):
            # Record both founder reference states with the selected tier persisted.
            page.mouse.click(width - 20, height // 2)
            page.screenshot(path=outdir / f"{prefix}-V02-alaz.png")
            trigger.click()
            expect(menu).to_be_visible()
            expect(tier_menu).to_be_hidden()
            page.mouse.move(width - 1, 1)
            page.screenshot(path=outdir / f"{prefix}-V01-alaz-plus.png")
            page.keyboard.press("Escape")
            expect(menu).to_be_hidden()
        tier_trigger.press("Enter")
        expect(alaz).to_be_focused()
        yalin.focus()
        yalin.press("Enter")
        expect(yalin).to_have_attribute("aria-pressed", "true")
        expect(page.locator("#tierFlame")).to_be_hidden()
        expect(tier_menu).to_be_hidden()
        tier_trigger.press("Enter")
        expect(yalin).to_be_focused()
        page.keyboard.press("Tab")
        expect(alaz).to_be_focused()
        page.keyboard.press("Tab")
        expect(kun).to_be_focused()
        kun.press("Enter")
        assert page.evaluate("state.tier === 'yalin'")
        expect(yalin).to_have_attribute("aria-pressed", "true")
        expect(page.locator("#tierFlame")).to_be_hidden()
        expect(kun).to_have_attribute("aria-pressed", "false")
        expect(tier_menu).to_be_visible()
        page.locator("#messageInput").focus()
        expect(tier_menu).to_be_hidden()
        expect(tier_trigger).to_have_attribute("aria-expanded", "false")
        expect(page.locator("#messageInput")).to_be_focused()
        tier_trigger.click()
        expect(tier_menu).to_be_visible()
        trigger.click()
        expect(tier_menu).to_be_hidden()
        expect(tier_trigger).to_have_attribute("aria-expanded", "false")
        expect(menu).to_be_visible()
        tier_trigger.click()
        expect(menu).to_be_hidden()
        expect(trigger).to_have_attribute("aria-expanded", "false")
        expect(tier_menu).to_be_visible()
        # Click outside the popup; on small screens the popup overlaps the textarea.
        page.mouse.click(2, 100)
        expect(tier_menu).to_be_hidden()
        expect(tier_trigger).to_have_attribute("aria-expanded", "false")
        print(f"{prefix}: tier keyboard, selection, fixture lock and menu isolation OK", flush=True)
        verify_feedback_controls(page, width, height, theme, prefix)
        verify_confirm_controls(page, width, height, theme, prefix)
        verify_pin_controls(page, width, prefix)
        # Drawer uses a single V4 state machine. Open/close and search actual chat rows.
        hammer.click()
        expect(hammer).to_have_attribute("aria-expanded", str(not desktop).lower())
        if desktop:
            expect(sidebar).to_be_hidden()
            hammer.click()
        expect(hammer).to_have_attribute("aria-expanded", "true")
        page.wait_for_timeout(300)
        assert sidebar.bounding_box()["x"] >= -1
        search = page.locator("#chatSearchInput")
        search.fill("Makro")
        expect(page.locator("#chatList [data-chat-row]")).to_have_count(1)
        search.fill("")
        expect(page.locator("#chatList [data-chat-row]")).to_have_count(3)
        page.locator("#chatList [data-chat-row='1']").click()
        expect(page.locator("#messagesInner")).to_contain_text("Güvenli metin")
        verify_message_actions(page, prefix)
        expect(page.locator("#welcomeGreeting")).to_have_count(0)
        expect(hammer).to_have_attribute("aria-expanded", str(desktop).lower())
        expect(page.locator("#gbMainFooterV4")).to_have_count(1)
        page.locator('header button[onclick*="startNewChat"]').click()
        expect(page.locator("#welcomeGreeting")).to_have_count(1)
        expect(page.locator("#gbMainFooterV4")).to_have_count(1)
        if not desktop:
            hammer.click()
            page.wait_for_timeout(300)
            page.keyboard.press("Escape")
            expect(hammer).to_have_attribute("aria-expanded", "false")
        print(f"{prefix}: drawer and chat OK", flush=True)
        # Responsive overlay panels never own simultaneous compact screen state.
        if not desktop:
            hammer.click()
            page.wait_for_timeout(300)
        page.locator("#d01ModeDev").click()
        expect(page.locator("#gbDevPanelToggleBtn")).to_have_attribute("aria-expanded", "true")
        if not desktop:
            expect(hammer).to_have_attribute("aria-expanded", "false")
        page.locator("#gbDevPanelToggleBtn").click()
        if not desktop:
            hammer.click()
            page.wait_for_timeout(300)
        page.locator("#d01ModeGenel").click()
        expect(page.locator("#gbDevPanelToggleBtn")).to_be_hidden()
        expect(page.locator("#d01ModeGenel")).to_have_attribute("aria-pressed", "true")
        # No fabricated admin or shared report exposure to this guest fixture.
        assert page.evaluate("!GbGlassV4.isVerifiedAdmin()")
        assert page.evaluate("GbGlassV4.openAcademicWorkspace('selfcode') === false")
        if not desktop and hammer.get_attribute("aria-expanded") == "true":
            hammer.click()
            page.wait_for_timeout(300)
        verify_quota_feedback(page)
        verify_settings_and_canvas(page, prefix)
        verify_new_chat_draft(page, prefix)
        verify_composer_notices(page, prefix)
        assert not errors, errors
        return {"engine": engine, "viewport": [width, height], "theme": theme,
                "header": [0, 0, width, 74 if desktop else 62], "composer": box,
                "menu": mb, "errors": errors, "status": "pass"}
    finally:
        context.close()


if __name__ == "__main__":
    import sys
    from playwright.sync_api import sync_playwright

    dest = Path(sys.argv[1]).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    results = []
    with sync_playwright() as pw:
        for engine in ("chromium", "firefox"):
            options = {"headless": True}
            if engine == "chromium":
                options["args"] = ["--no-sandbox", "--disable-dev-shm-usage"]
                if os.environ.get("CHROMIUM_EXECUTABLE"):
                    options["executable_path"] = os.environ["CHROMIUM_EXECUTABLE"]
            browser = getattr(pw, engine).launch(**options)
            try:
                for w, h in ((1536, 864), (768, 1024), (390, 844), (320, 640)):
                    for theme in ("dark", "light"):
                        result = verify_real_page(browser, engine, w, h, theme, dest)
                        results.append(result)
                        print(json.dumps(result, ensure_ascii=False), flush=True)
            finally:
                browser.close()
    (dest / "results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False))
    print(f"REAL_PAGE_PASS {len(results)} contexts", flush=True)
