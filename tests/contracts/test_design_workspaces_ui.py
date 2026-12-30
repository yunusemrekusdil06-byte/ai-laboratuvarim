"""Real three-page browser acceptance against isolated FastAPI endpoints.

Run: python tests/contracts/test_design_workspaces_ui.py /tmp/workspaces
Set CHROMIUM_EXECUTABLE for a non-default Chromium installation.
"""
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[2]
STATIC=ROOT/"gokboru"/"static"

def test_workspace_shared_responsive_contract():
    css=(STATIC/"design01_workspaces.css").read_text()
    assert "18.75fr" in css and "52.5fr" in css and "25.9fr" in css
    assert "data-pane=center" in css and "data-theme=light" in css
    for name in ("not_defteri","eklentiler","veri_ekonomi"):
        assert "design01_workspaces.js?v=2" in (STATIC/(name+".html")).read_text()
    plugin=(STATIC/"eklentiler.html").read_text()
    assert "eklentiler.css?v=1" in plugin and "eklentiler.js?v=3" in plugin
    assert 'id="plugActionStatus"' in plugin and 'role="log"' in plugin
    assert 'verification==="fixture"' in (STATIC/"eklentiler.js").read_text()
    assert "AbortController" in (STATIC/"veri_ekonomi.js").read_text()
    economy=(STATIC/"veri_ekonomi.html").read_text()
    assert "veri_ekonomi.css?v=1" in economy and "veri_ekonomi.js?v=3" in economy
    assert 'id="econChartValue"' in economy and 'aria-describedby="econChartValue"' in economy
    note=(STATIC/"not_defteri.html").read_text()
    assert "not_defteri.css?v=1" in note and "not_defteri.js?v=3" in note
    assert 'id="notePinBtn"' in note and 'id="noteEditorShell"' in note

def test_workspace_light_theme_flat_surface_contract():
    css=(STATIC/"design01_workspaces.css").read_text()
    light=css.split(":root[data-theme=light] {",1)[1].split("}",1)[0]
    for token,value in {"--ws-page-surface":"var(--ws-bg)","--ws-card-surface":"var(--ws-card)","--ws-panel-shadow":"none","--ws-selected-shadow":"none","--ws-topbar-filter":"none"}.items():
        assert f"{token}: {value};" in light
    assert "gradient(" not in light
    for name in ("not_defteri","eklentiler","veri_ekonomi"):
        assert "design01_workspaces.css?v=4" in (STATIC/(name+".html")).read_text()

def verify_note_selection(page,w,theme,out,engine):
    if w == 1536:
        page.locator("#noteChatInput").fill("Bu nottaki bütçe risklerini analiz eder misin?")
        page.locator("#noteChatForm button").click()
        page.wait_for_function("document.querySelector('#noteChatFeed').innerText.includes('Kural tabanlı yanıt') && !document.querySelector('#noteChatFeed').innerText.includes('Yanıt hazırlanıyor')")
    editor=page.locator("#noteBodyInput")
    body=editor.input_value()
    selected=body.split("\n\n")[-1]
    start=body.index(selected)
    editor.focus()
    editor.evaluate("(e,start)=>e.setSelectionRange(start,e.value.length)",start)
    editor.dispatch_event("select")
    page.wait_for_function("document.querySelector('#noteActionBar').dataset.selection==='selected'")
    bar=page.locator("#noteActionBar")
    if w==1536:
        page.wait_for_function("document.querySelector('#noteActionBar').classList.contains('is-floating')")
        assert bar.evaluate("b=>{const r=b.getBoundingClientRect(),e=document.querySelector('#noteBodyInput').getBoundingClientRect();return r.left>=e.left-1&&r.right<=e.right+1&&r.top>=e.top-1&&r.bottom<=e.bottom+1}")
        if engine=="chromium":
            page.screenshot(path=str(out/f"not-defteri-selected-{theme}.png"),full_page=True)
    if theme=="light":
        assert bar.evaluate("b=>{const s=getComputedStyle(b);return s.boxShadow==='none'&&s.backgroundImage==='none'}")
    for action,expected in (("Özetle","Metin alıntısı"),("Maddelere Böl","- Mevcut"),("E-postaya Çevir","Konu: Not paylaşımı"),("Karşıt Görüş","henüz model tabanlı")):
        with page.expect_request(lambda r:r.url.endswith("/api/economy/analyze") and r.method=="POST") as req:
            bar.locator(f'[data-action="{action}"]').click()
        assert req.value.post_data_json=={"prompt":action,"context":selected}
        page.wait_for_function("!document.querySelector('#noteChatFeed').innerText.includes('Yanıt hazırlanıyor')")
        assert expected in page.locator("#noteChatFeed .ws-bubble").last.inner_text()
        if w<=1000:page.locator('[data-pane-target="center"]').click()
        editor.focus()
        editor.evaluate("(e,start)=>e.setSelectionRange(start,e.value.length)",start)
        editor.dispatch_event("select")
        page.wait_for_function("document.querySelector('#noteActionBar').dataset.selection==='selected'")
    editor.focus()
    editor.evaluate("e=>e.setSelectionRange(0,0)")
    editor.dispatch_event("select")
    page.wait_for_function("document.querySelector('#noteActionBar').dataset.selection==='whole'")
    assert not bar.evaluate("b=>b.classList.contains('is-floating')")
    with page.expect_request(lambda r:r.url.endswith("/api/economy/analyze") and r.method=="POST") as req:
        bar.locator('[data-action="Maddelere Böl"]').click()
    assert req.value.post_data_json=={"prompt":"Maddelere Böl","context":"Q1 Strateji ve Analiz Notları\n"+body}
    page.wait_for_function("!document.querySelector('#noteChatFeed').innerText.includes('Yanıt hazırlanıyor')")
    if w<=1000:page.locator('[data-pane-target="center"]').click()
    pin=page.locator("#notePinBtn")
    assert pin.get_attribute("aria-pressed")=="true"
    pin.click()
    assert pin.get_attribute("aria-pressed")=="false"
    page.reload()
    assert pin.get_attribute("aria-pressed")=="false"
    pin.click()
    if w<=1000:page.locator('[data-pane-target="left"]').click()
    assert page.locator('[data-note-group="pinned"] + [data-note-id="fixture1"]').count()==1
    page.locator('[data-note-id="fixture2"]').click()
    assert editor.input_value()==""
    assert bar.get_attribute("data-selection")=="whole"
    if w<=1000:page.locator('[data-pane-target="left"]').click()
    page.locator('[data-note-id="fixture1"]').click()
    assert editor.input_value()==body
    if w<=1000:page.locator('[data-pane-target="left"]').click()
    page.locator("#noteSearchInput").fill("Araştırma")
    assert page.locator("[data-note-id]").count()==1
    page.locator("#noteSearchInput").fill("")
    page.locator('[data-tag="#analiz"]').click()
    assert page.locator("[data-note-id]").count()==1
    page.locator('[data-tag="all"]').click()
    if w<=1000:page.locator('[data-pane-target="right"]').click()
    page.locator('[data-rtab="sources"]').click()
    assert "Örnek rapor" in page.locator("#noteSourcesPane").inner_text()
    page.locator('[data-rtab="chat"]').click()
    if w<=1000:page.locator('[data-pane-target="center"]').click()

def verify_economy_chart(page,w,theme,out,engine):
    svg=page.locator("#econChartSvg")
    value=page.locator("#econChartValue")
    page.wait_for_function("document.querySelectorAll('#econChartSvg .econ-x-label').length===6")
    assert value.inner_text()=="Kas: TÜFE %38,4 · Politika Faizi %42,5"
    assert page.locator('[data-provenance="reference"]').count()==3
    assert page.locator("#econLiveText").inner_text()=="TCMB · EVDS 3 · Örnek veri"
    assert svg.locator(".econ-y-label").count()>=3
    assert float(svg.locator("#econMarkerA").get_attribute("cy"))>float(svg.locator("#econMarkerB").get_attribute("cy"))
    assert value.evaluate("e=>{const r=e.getBoundingClientRect(),p=e.parentElement.getBoundingClientRect();return r.left>=p.left-1&&r.right<=p.right+1&&r.top>=p.top-1&&r.bottom<=p.bottom+1}")
    if theme=="light":
        assert value.evaluate("e=>{const s=getComputedStyle(e);return s.boxShadow==='none'&&s.backgroundImage==='none'}")
        assert svg.locator(".econ-area").evaluate("e=>!getComputedStyle(e).fill.includes('url(')")
    if engine=="chromium" and w==1536:
        page.screenshot(path=str(out/f"economy-chart-{theme}.png"),full_page=True)
    svg.focus()
    svg.press("Home")
    assert value.inner_text()=="Oca: TÜFE %44,2 · Politika Faizi %45"
    svg.press("ArrowRight")
    assert value.inner_text()=="Mar: TÜFE %42,1 · Politika Faizi %45"
    # A genuine pointer selects the nearest observed date.
    box=svg.bounding_box()
    page.mouse.move(box["x"]+box["width"]*.97,box["y"]+box["height"]*.5)
    assert value.get_attribute("data-index")=="5"
    if w<=1000:
        # Touch pointer path without requiring a live mobile device.
        svg.dispatch_event("pointerdown",{"pointerType":"touch","clientX":box["x"]+box["width"]*.07,"clientY":box["y"]+box["height"]*.5})
        assert value.get_attribute("data-index")=="0"
    page.locator('[data-range="1A"]').click()
    page.wait_for_function("document.querySelectorAll('#econChartSvg .econ-x-label').length===1")
    assert value.inner_text()=="Kas: TÜFE %38,4 · Politika Faizi %42,5"
    assert page.locator('[data-range="1A"]').get_attribute("aria-pressed")=="true"
    assert svg.locator(".econ-area").count()==0
    x=float(svg.locator("#econMarkerA").get_attribute("cx"))
    width=float(svg.get_attribute("viewBox").split()[2])
    assert width*.4<x<width*.6
    page.locator('[data-range="5Y"]').click()
    page.wait_for_function("document.querySelectorAll('#econChartSvg .econ-x-label').length===5")
    assert value.inner_text().startswith("2026:")
    # Deliberate malformed-response fixture: no stale selected values or exceptions.
    matcher=lambda url:"/api/economy/overview?range=6A&source=tr_macro" in url
    page.route(matcher,lambda route:route.fulfill(json={"kpis":[],"labels":["A","B"],"series_a":{"name":"A","unit":"%","values":[1]},"series_b":{"name":"B","unit":"%","values":[2,3]},"source_status":"Test fixture","summary":"Eksik seri"}))
    page.locator('[data-range="6A"]').click()
    svg.get_by_text("Seri eksik veya uyumsuz").wait_for()
    assert value.is_hidden() and svg.locator(".econ-marker").count()==0
    page.unroute(matcher)
    page.locator('[data-range="1Y"]').click()
    page.wait_for_function("document.querySelectorAll('#econChartSvg .econ-x-label').length===6")
    assert value.inner_text().startswith("Kas:")

def verify_plugin_cards(page,w,theme,out,engine):
    grid=page.locator("#plugCardGrid")
    card=lambda id:page.locator(f'[data-plugin-id="{id}"]')
    toggle=lambda id:page.locator(f'[data-toggle-id="{id}"]')
    assert grid.locator(".ws-plugin-card").count()==6
    assert card("tcmb").get_attribute("aria-current")=="true"
    assert toggle("github").get_attribute("aria-pressed")=="false"
    toggle("github").focus()
    toggle("github").press("Space")
    assert toggle("github").get_attribute("aria-pressed")=="true"
    assert toggle("github").evaluate("e=>document.activeElement===e")
    assert "6 Aktif tercih" in page.locator("#plugActiveSummary").inner_text()
    page.reload()
    page.locator(".ws-plugin-card").first.wait_for()
    assert toggle("github").get_attribute("aria-pressed")=="true"
    toggle("github").click()
    assert toggle("github").get_attribute("aria-pressed")=="false"
    if w==1536:
        assert abs(card("tcmb").bounding_box()["height"]-255)<3
        if engine=="chromium":page.screenshot(path=str(out/f"plugins-{theme}.png"),full_page=True)
    if theme=="light":
        assert card("tcmb").evaluate("e=>getComputedStyle(e).boxShadow==='none'&&getComputedStyle(e).backgroundImage==='none'")
    page.locator('[data-layout="list"]').click()
    assert grid.evaluate("e=>e.classList.contains('is-list')")
    assert page.locator('[data-layout="list"]').get_attribute("aria-pressed")=="true"
    page.locator('[data-layout="grid"]').click()
    if w<=1000:page.locator('[data-pane-target="left"]').click()
    page.locator('[data-cat="Geliştirici"]').click()
    assert grid.locator(".ws-plugin-card").count()==1
    assert card("github").get_attribute("aria-current")=="true"
    assert "GitHub Analiz" in page.locator("#plugDetailHead").text_content()
    if w<=1000:page.locator('[data-pane-target="left"]').click()
    page.locator('[data-cat="Tümü"]').click()
    if w<=1000:page.locator('[data-pane-target="left"]').click()
    page.locator("#plugSearchInput").fill("eşleşme-yok-123")
    assert grid.locator(".ws-plugin-card").count()==0
    assert page.locator("#plugTestConnBtn").is_disabled()
    assert page.locator("#plugTryInChatBtn").get_attribute("href") is None
    page.locator("#plugSearchInput").fill("")
    if w<=1000:page.locator('[data-pane-target="center"]').click()
    page.locator('[data-pill="veri"]').click()
    assert grid.locator(".ws-plugin-card").count()==3
    page.locator('[data-pill="all"]').click()
    card("tcmb").click()
    assert page.locator("#plugTryInChatBtn").get_attribute("href")=="/?mention=%40tcmb"
    with page.expect_request(lambda r:r.url.endswith("/api/plugins/test") and r.method=="POST") as req:
        page.locator("#plugTestConnBtn").click()
    assert req.value.post_data_json=={"plugin_id":"tcmb","query":""}
    page.wait_for_function("document.querySelector('#plugTestFeed').innerText.includes('gerçek bağlantı değil')")
    assert "Test modu" in page.locator("#plugDetailHead").inner_text()
    assert "Bağlantı doğrulandı" not in page.locator("#plugDetailHead").inner_text()
    # Simulated transport responses exercise UI state transitions, not live provider acceptance.
    matcher="**/api/plugins/test"
    page.route(matcher,lambda r:r.fulfill(json={"ok":True,"plugin_id":"tcmb","configured":True,"verification":"provider","detail":"İzole test yanıtı"}))
    page.locator("#plugTestConnBtn").click()
    page.wait_for_function("document.querySelector('#plugDetailHead').innerText.includes('Bağlantı doğrulandı')")
    page.unroute(matcher)
    page.route(matcher,lambda r:r.abort())
    page.locator("#plugTestConnBtn").click()
    page.wait_for_function("document.querySelector('#plugDetailHead').innerText.includes('Test başarısız')")
    assert "Bağlantı doğrulandı" not in page.locator("#plugDetailHead").inner_text()
    page.unroute(matcher)
    page.locator('[data-tab="settings"]').click()
    assert "sunucu izinlerini" in page.locator("#plugSettingsPane").inner_text()
    page.locator('[data-tab="details"]').click()
    page.locator("#plugAddCustomBtn").click()
    assert "işlem yapılmadı" in page.locator("#plugActionStatus").inner_text()

def run(out):
    from fastapi import FastAPI
    from fastapi.staticfiles import StaticFiles
    from fastapi.testclient import TestClient
    from playwright.sync_api import sync_playwright
    sys.path.insert(0,str(ROOT))
    from gokboru.app.design01_routes import design01_router
    os.environ["GOKBORU_TEST_MODE"]="1"
    os.environ["GOKBORU_DB_GUARD"]="1"
    app=FastAPI();app.include_router(design01_router);app.mount("/static",StaticFiles(directory=STATIC),name="static")
    client=TestClient(app)
    out.mkdir(parents=True,exist_ok=True)
    fixture=[{"id":"fixture1","title":"Q1 Strateji ve Analiz Notları","category":"Strateji","tag":"#analiz","pinned":True,"updated":"2026-12-28T06:24:00Z","origin":"Örnek not","tasks":[{"text":"Pazar analiz raporunu tamamla (15 Ocak)","done":True},{"text":"Yönetim kuruluna sunum hazırla","done":False}],"body":"2026 yılı ilk çeyrek stratejik hedefleri doğrultusunda, yerel ve küresel pazar dinamiklerindeki değişimleri analiz etmek önceliğimizdir. Bu doğrultuda [[Makro Model]] entegrasyonu ile operasyonel verimlilik ve tahminleme yeteneklerimizi artırmayı hedefliyoruz.\n\nÖncelikli yatırım alanlarımız, veri altyapısının ölçeklenebilirliği ve gerçek zamanlı analiz kapasitelerinin genişletilmesini kapsamaktadır.\n\nMevcut altyapının ölçeklenebilirliği, veri işleme kapasitesi ve güvenlik protokolleri öncelikli başlıklar arasında yer almaktadır.","sources":["Örnek rapor","Örnek veri tablosu"]}]+[{"id":"fixture"+str(i),"title":title,"body":"","tasks":[],"category":"Notlar","tag":"#proje"} for i,title in enumerate(["Toplantılar","Araştırma","Haftalık Plan"],2)]
    results=[]
    def route(r):
        req=r.request;u=urlsplit(req.url)
        if u.hostname!="gokboru.test":r.abort();return
        answer=client.request(req.method,u.path+("?" +u.query if u.query else ""),content=req.post_data_buffer,headers={"content-type":req.headers.get("content-type","application/json")})
        r.fulfill(status=answer.status_code,body=answer.content,content_type=answer.headers.get("content-type","text/plain"))
    with sync_playwright() as p:
        for engine in ("chromium","firefox"):
            opts={"headless":True}
            if engine=="chromium" and os.getenv("CHROMIUM_EXECUTABLE"):opts.update(executable_path=os.environ["CHROMIUM_EXECUTABLE"],args=["--no-sandbox","--disable-dev-shm-usage"])
            browser=getattr(p,engine).launch(**opts)
            for w,h in [(1536,864),(1280,800),(800,1000),(390,844)]:
                for theme in ("dark","light"):
                    cx=browser.new_context(viewport={"width":w,"height":h})
                    cx.route("**/*",route)
                    cx.add_init_script("localStorage.setItem('gb_theme_v4',"+json.dumps(theme)+");if(!localStorage.getItem('gb_d01_notes_v1'))localStorage.setItem('gb_d01_notes_v1',"+json.dumps(json.dumps(fixture,ensure_ascii=False))+");")
                    page=cx.new_page();errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
                    for path,ready in [("not-defteri","#noteTitleInput"),("eklentiler",".ws-plugin-card"),("veri-ekonomi",".ws-kpi")]:
                        page.goto("http://gokboru.test/"+path);page.locator(ready).first.wait_for(state="visible")
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),(engine,w,path)
                        assert page.evaluate("document.documentElement.dataset.theme")==theme
                        if theme=="light":
                            surfaces=page.locator("body,.ws-topbar,.ws-panel,.ws-box,.ws-chart-card,.ws-news-card,.ws-kpi,.ws-tasks-box,.ws-plugin-card")
                            assert surfaces.evaluate_all("xs=>xs.every(e=>{const s=getComputedStyle(e);return s.backgroundImage==='none'&&s.boxShadow==='none'&&s.backdropFilter==='none'})"),(engine,w,path)
                        if w==1536:
                            boxes=page.locator(".ws-panel").evaluate_all("xs=>xs.map(e=>{const b=e.getBoundingClientRect();return [b.x,b.y,b.width,b.height]})")
                            targets = [(48,126,271,690), (339,126,756,690), (1115,126,373,690)]
                            assert len(boxes) == len(targets)
                            for box, target in zip(boxes, targets):
                                assert all(abs(a-b) < 3 for a,b in zip(box, target)), boxes
                        if engine=="chromium" and w in (1536,390):
                            page.screenshot(path=str(out/f"{path}-{w}-{theme}.png"),full_page=True)
                        if path=="not-defteri":
                            verify_note_selection(page,w,theme,out,engine)
                            page.locator("#noteBodyInput").fill("Mekanik test metni")
                            assert "kaydedildi" in page.locator("#noteSaveStatus").inner_text()
                            page.locator("#noteAddTaskBtn").click()
                            page.locator("[data-task-text]").last.fill("Gerçek test görevi")
                            page.locator("[data-task-check]").last.check()
                            page.locator("#noteFocusBtn").click()
                            assert page.locator("#noteGrid").evaluate("e=>e.classList.contains('is-focus')")
                            page.locator("#noteFocusBtn").click()
                            if w<=1000: page.locator('[data-pane-target="right"]').click()
                            page.locator("#noteChatInput").fill("Özetle")
                            page.locator("#noteChatForm button").click()
                            page.wait_for_function("document.querySelector('#noteChatFeed').innerText.includes('Mekanik test metni')")
                            if engine=="chromium" and w==1536 and theme=="dark":page.screenshot(path=str(out/"not-defteri-etkilesim.png"),full_page=True)
                            page.reload()
                            assert page.locator("#noteBodyInput").input_value()=="Mekanik test metni"
                        elif path=="eklentiler":
                            verify_plugin_cards(page,w,theme,out,engine)
                        else:
                            assert "Örnek" in page.locator("#econLiveText").inner_text()
                            verify_economy_chart(page,w,theme,out,engine)
                            page.locator('[data-range="6A"]').click()
                            page.wait_for_function("document.querySelectorAll('#econChartSvg .econ-x-label').length===3")
                            if w<=1000:page.locator('[data-pane-target="left"]').click()
                            page.locator('[data-source="indices"]').click()
                            page.wait_for_function("document.querySelector('#econKpiGrid').innerText.includes('bağlı gösterge yok')")
                            if w<=1000:page.locator('[data-pane-target="left"]').click()
                            page.locator('[data-source="tr_macro"]').click()
                            page.locator(".ws-kpi").first.wait_for()
                            if w<=1000:page.locator('[data-pane-target="right"]').click()
                            page.locator("#econExportNoteBtn").click()
                            assert page.evaluate("JSON.parse(localStorage.getItem('gb_d01_notes_v1'))[0].body.includes('Örnek')")
                            assert page.evaluate("JSON.parse(localStorage.getItem('gb_d01_notes_v1'))[0].body.includes('Kas: TÜFE %38,4 · Politika Faizi %42,5')")
                            page.evaluate("window.print=()=>window.__printed=true")
                            page.locator("#econExportPdfBtn").click()
                            assert page.evaluate("window.__printed===true")
                            if engine=="chromium" and w==1536 and theme=="dark":
                                page.pdf(path=str(out/"economy-print.pdf"),format="A4",print_background=True)
                                assert (out/"economy-print.pdf").read_bytes().startswith(b"%PDF")
                        assert not errors,(engine,w,theme,path,errors)
                        results.append([engine,w,h,theme,path])
                        print(results[-1],flush=True)
                    cx.close()
            cold=browser.new_context(viewport={"width":1280,"height":800})
            cold.route("**/*",route)
            pg=cold.new_page();pg.goto("http://gokboru.test/not-defteri")
            assert pg.locator("#noteTitleInput").input_value()=="Yeni Not"
            assert not pg.locator("#noteBodyInput").input_value()
            assert "Kaynak bağlı değil" in pg.locator("#noteSourceChips").inner_text()
            cold.close()
            browser.close()
    (out/"results.json").write_text(json.dumps(results,ensure_ascii=False,indent=2))
    print(f"WORKSPACE_BROWSER_OK, {len(results)} cases",flush=True)

if __name__=="__main__":
    run(Path(sys.argv[1]))
