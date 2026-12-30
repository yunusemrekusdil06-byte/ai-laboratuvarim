"""Standalone Chromium contract for the single live row. Run from project root."""
from pathlib import Path
import os
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "gokboru"))
from app.engine_progress import progress_topic


def test_personal_context_is_a_label_not_a_transcript():
    assert progress_topic("Bursum ve bütçem neden yetmiyor?") == "burs ve bütçe"
    assert progress_topic("Enflasyon ile faiz ilişkisi") == "enflasyon ve faiz"
    assert progress_topic("Mikroiktisat sınavında kaç almam lazım?") == "sınav ve geçme notu"
    assert progress_topic("Makroiktisat ve faiz") == "makroiktisat ve faiz"
    assert progress_topic("ÖzelAd 5551212 <script>") == "sorunuz"


def run():
    from playwright.sync_api import sync_playwright, expect
    from test_design_rescue_ui import fixture_route

    opts = {}
    if os.environ.get("GOKBORU_TEST_CHROMIUM_BINARY"):
        opts.update(executable_path=os.environ["GOKBORU_TEST_CHROMIUM_BINARY"],
                    args=["--no-sandbox", "--disable-dev-shm-usage", "--no-zygote", "--single-process"])
    with sync_playwright() as pw:
        for width, height in [(1536, 864), (768, 1024), (390, 844), (320, 640)]:
            for theme in ("dark", "light"):
                with pw.chromium.launch(**opts) as browser:
                    context = browser.new_context(viewport={"width": width, "height": height},
                                                  has_touch=width < 1024, service_workers="block")
                    context.route("**/*", fixture_route)
                    page = context.new_page()
                    errors = []
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    page.set_default_timeout(5000)
                    page.add_init_script("if (window === top) localStorage.setItem('gb_theme_v4','" + theme + "');")
                    page.goto("http://gokboru.test/")
                    page.wait_for_function("state.chats.length === 3 && document.body.classList.contains('d01-active')")
                    assert page.evaluate("document.documentElement.getAttribute('data-theme')") == theme
                    page.evaluate("async () => {dismissSplash(); await openChat(1)}")
                    page.evaluate("""() => {
                      const fetchPage = window.fetch;
                      window.fetch = (url, opts) => {
                        if (!String(url).endsWith('/chats/1/stream')) return fetchPage(url, opts);
                        return Promise.resolve(new Response(new ReadableStream({
                          start(c) {
                            window.pushFrame = (type,payload) => c.enqueue(new TextEncoder().encode(
                              'data: ' + JSON.stringify({type,payload}) + '\\n\\n'));
                            window.endFrames = () => c.close();
                          }
                        }), {headers:{'content-type':'text/event-stream'}}));
                      };
                    }""")
                    page.evaluate("""() => {
                      setTier('alaz', true);
                      GokboruModeV3.applyQuotaStatus({locked_tiers:['kun', 'alaz']});
                    }""")
                    assert page.evaluate("state.tier") == "alaz"
                    page.locator("#messageInput").fill("Kilitli katman")
                    page.locator("#sendBtn").click()
                    assert page.evaluate("typeof pushFrame === 'undefined'")
                    page.evaluate("GokboruModeV3.applyQuotaStatus({locked_tiers:['kun']})")
                    assert page.evaluate("window.__gbAuthMe.authenticated === false && state.tier === 'alaz'")
                    page.locator("#messageInput").fill("Burs ve bütçemi değerlendir")
                    page.locator("#sendBtn").click()
                    page.wait_for_function("typeof pushFrame === 'function'")
                    row = page.locator("#liveGeminiStageText_1")
                    expect(row).to_be_visible()
                    for label in ["Burs ve bütçe için araç seçimi", "Hafıza kontrol edildi",
                                  "Alaz · burs ve bütçe analizi sürüyor", "Burs ve bütçe yanıtı yazılıyor"]:
                        page.evaluate("label => pushFrame('step',{label})", label)
                        expect(row).to_have_text(label)
                        assert row.evaluate("""e => {
                          const s = getComputedStyle(e);
                          return s.whiteSpace === 'nowrap' && e.getBoundingClientRect().right <= innerWidth + 1
                            && document.querySelectorAll('.gb-live-single-row').length === 1;
                        }""")
                    page.evaluate("""() => {
                      pushFrame('thought','PRIVATE');
                      pushFrame('token','Sonuç');
                      pushFrame('done',{message_id:5,final_content:'Sonuç',thought:'PRIVATE'});
                      endFrames();
                    }""")
                    page.wait_for_function("!state.activeStreams.size")
                    expect(row).to_have_count(0)
                    assert "PRIVATE" not in page.locator("body").inner_text()
                    assert page.evaluate("state.messages.at(-1).content") == "Sonuç"
                    assert not errors, errors
                    print("ROW_OK", width, theme, flush=True)


if __name__ == "__main__":
    run()
