# RC4-UI continuation · V4 panel ownership (2026-12-28)

Task RC4-PANEL, generation 1, based on the confirmed RC4 checkpoint `df3d9e10380560f010f7ca379bd388a01387a471`. Founder authorized the required scope. RC4-UI's prior event chain and branch were preserved; the linked candidate inherits the entire previous checkpoint, not a new product phase. No live services, real accounts, secrets, production database or deployment. Independent review is still required.

## Root cause and repair

- The V3 module subscribed to the mode-change event even after V4 replaced its DOM. On every mode selection, it appended a second cockpit inside the V4 drawer (three V4 tabs plus three V3 tabs). Baseline: 16/16 real Chromium/Firefox scenarios reproduced six tabs and a V3 host; markdown held in all 16.
- `index.html` chooses the drawer owner with `data-panel-controller="glass-v4"`. The V3 controller refuses to mount, change mode or load code into that selected surface, while legacy pages remain eligible. V4 owns the three new tabs. The previous legacy `workspaceOpen` is NOT a development panel flag; setting it true would call renderWorkspaceTab against a removed workspaceContent element.
- `studio.js` owns transitions, commits `state.devPanelOpen`, and renders via thin V4 adapters. General mode denies right-open, reopening/toggling is explicit, both drawers may coexist at desktop widths, and on phone widths the open drawer closes its counterpart. Resizing from desktop to phone retains the developer panel if both were open. On reload, persisted mode is honored but drawer starts closed. ARIA expanded/hidden and DOM visibility follow the same transition.
- The legacy academic render function checks whether its body exists. Notes requests in V4 go to the existing notebook overlay; other disconnected old academic commands explicitly notify and do not erroneously open development. Those academic features were already disconnected by the V4 layout; this is not their restoration. They remain a first-seven UI follow-up. The Canvas sanitizer's separate boundary also remains open.
- Asset versions incremented for actual changed modules (V3 v2, glass V4 v48); existing static contract version assertions updated, their load-order and syntax invariants retained.

## Blue Team evidence

| Gate | Result |
| --- | --- |
| Red baseline, previous RC4 | 2 new contracts failed; 16/16 browser scenarios reproduced duplicate panels |
| Candidate mechanical | AST_GUARD_OK 120 Python; 32 first-party JS + changed Marked vendor syntax check |
| Candidate contracts | 211 passed, 29 subtests passed, 0 failed/skipped, 5 dependency warnings (22.54 s) |
| Chromium 158.0.8127.0 | 8/8 (4 sizes × 2 themes) |
| Firefox 153.0 (Gecko) | 8/8 (4 sizes × 2 themes) |
| Additional resize / saved mode | both engines passed (1280×800 to 390×844, close, reload) |

Each browser uses an isolated context with fixture data, routes only localhost-analogue fake host gokboru.test, aborts all other network, and loads candidate static files. Physical mode, panel close, reopen and all three tab actions were clicked. On 390×844, the panel covers the header by design, so reciprocal drawer transitions exercised the public controller after opening sidebar; at other sizes physical clicks exercise both. All 16 render and reopen the saved list/table/code chat, verify streaming and escaped unsafe HTML fallback, zero unsafe nodes or page errors, viewport-bounded app/composer, local table horizontal scrolling on phone, one preview iframe with sandbox=allow-scripts, exactly three V4 tabs and no V3 host. All panel states, visual visibility, aria-expanded/hidden and mobile mutual exclusion agree. Additional test: old FSRS command reports unavailable and does not open developer surface; notes opens existing notebook overlay; legacy renderer safely returns when body removed.

**Not full release acceptance:** no real backend/model/Turso, actual touch hardware, accessibility audit, or independent reviewer. Qt QJSEngine previously provided parser parity; this time Firefox is a genuine second DOM engine. The UI candidate does not certify APP-02/03/04/06. Separate academic and Canvas boundary follow-ups pending.

## Reproduce locally

Install Playwright in an isolated test environment and its Firefox browser. Chromium executable here was provided by the isolated @sparticuz/chromium package at /tmp/chromium. Run against an immutable source snapshot. The following probe captures the UI evidence.

```python
from pathlib import Path
from urllib.parse import urlsplit
import json, mimetypes, sys
from playwright.sync_api import sync_playwright
ROOT=Path(sys.argv[1]).resolve()
MD="""## İktisat

- İlk madde
- İkinci madde

| Mal | Fiyat |
|---|---:|
| Ekmek | 10 |

```python
print(42)
```

**Kalın** ve _vurgu_.

<img src=x onerror='window.probeOwned=1'><script>window.probeOwned=2</script>

[tehlike](javascript:alert(1))"""
def route_request(route):
    url=urlsplit(route.request.url); path=url.path
    if url.hostname!="gokboru.test":
        route.abort(); return
    if path=="/": file=ROOT/"gokboru/static/index.html"
    elif path.startswith("/static/"): file=ROOT/"gokboru"/path.lstrip("/")
    else:
        payload={}
        if path=="/api/health": payload={"status":"ok","profiles":[{"id":"probe","name":"Deneme","has_pin":False,"is_admin":False}]}
        elif path=="/auth/me": payload={"authenticated":False}
        elif path=="/api/chats": payload={"chats":[{"id":1,"title":"İzole sohbet","created_at":"2026-12-28","updated_at":"2026-12-28","is_pinned":False}]}
        elif path=="/api/chats/1/messages": payload={"messages":[{"id":1,"role":"user","content":"Tablo örneği","meta":{}},{"id":2,"role":"assistant","content":MD,"meta":{"tier":"yalin","model":"synthetic"}}],"documents":[]}
        elif path in ['/sw.js','/manifest.json']: route.fulfill(status=404,body="");return
        route.fulfill(status=200,content_type="application/json",body=json.dumps(payload));return
    if file.is_file(): route.fulfill(status=200,content_type=mimetypes.guess_type(str(file))[0] or "application/octet-stream",body=file.read_bytes())
    else: route.fulfill(status=404,body="")
def test(page,w,h,theme):
    errors=[]
    page.on('pageerror',lambda err: errors.append(str(err)))
    page.set_default_timeout(5000)
    page.route("**/*",route_request)
    page.add_init_script(f"if(window===top){{localStorage.setItem('gb_theme_v4','{theme}'); localStorage.setItem('gokboru_profile_id','probe'); localStorage.setItem('gb_workspace_mode_v3','genel');}}")
    page.goto("http://gokboru.test/",wait_until="load")
    page.wait_for_function("typeof openChat === 'function' && window.state && state.chats.length===1",timeout=15000)
    page.evaluate("dismissSplash()")
    page.evaluate("async()=>await openChat(1)")
    page.wait_for_selector(".markdown-body table",state="attached",timeout=8000)
    def render():
        return page.evaluate("""() => {
          const box=document.querySelector(".markdown-body"), table=box.querySelector("table"), composer=document.getElementById("composerBox"), root=document.getElementById("appRoot");
          const bounds=n=>{const b=n.getBoundingClientRect();return [b.x,b.y,b.width,b.height,b.right,b.bottom]};
          return {theme:document.documentElement.dataset.theme,heads:box.querySelectorAll('h2').length,items:box.querySelectorAll('li').length,tables:box.querySelectorAll('table').length,td:table.querySelector('td').textContent,code:box.querySelector('pre code')?.textContent,scripts:box.querySelectorAll('script,[onerror],a[href^="javascript:"]').length,owned:window.probeOwned||0,app:bounds(root),composer:bounds(composer),bodyWidth:document.body.scrollWidth,viewport:innerWidth,tableWrapper:bounds(table.parentElement),scrollable:table.parentElement.scrollWidth>table.parentElement.clientWidth,tableWidth:table.getBoundingClientRect().width};
        }""")
    first=render()
    page.evaluate("async()=>await openChat(1)")
    page.wait_for_selector(".markdown-body table",state="attached",timeout=8000)
    second=render()
    live=page.evaluate("""md=>{const box=document.createElement('div');box.innerHTML=renderStreamingLightweight(md,[]);return {table:box.querySelectorAll('table').length,code:box.querySelectorAll('pre code').length,unsafe:box.querySelectorAll('script,[onerror],a[href^="javascript:"]').length}}""",MD)
    fallback=page.evaluate("""md=>{const original=window.DOMPurify;const got=[];try{for(const broken of [undefined,{isSupported:true,sanitize(){throw Error('synthetic');}}]){window.DOMPurify=broken; for(const renderer of [renderStreamingLightweight,renderMarkdownSafe]) {const box=document.createElement('div');box.innerHTML=renderer(md,[]);got.push({unsafe:box.querySelectorAll('script,[onerror],a[href^="javascript:"]').length,literal:box.textContent.includes('<script>')});}}}finally{window.DOMPurify=original;}return got;}""",MD)
    def panel():
        return page.evaluate("""()=>{const el=document.querySelector('#workspaceDrawer'), b=el.getBoundingClientRect(),side=document.querySelector('#sidebar');return {mode:document.documentElement.dataset.gbMode,visible:b.width>0&&getComputedStyle(el).display!=='none',devState:state.devPanelOpen??null,ariaHidden:el.getAttribute('aria-hidden'),legacyState:state.workspaceOpen,legacyBody:!!document.getElementById('workspaceContent'),v3:el.querySelectorAll('#gbDevCockpitHostV3').length,tabs:[...el.querySelectorAll('[data-devtab]')].map(x=>x.dataset.devtab),frames:[...el.querySelectorAll('iframe')].map(x=>x.getAttribute('sandbox')),left:side.classList.contains('gb-drawer-open'),aria:document.getElementById('gbDevPanelToggleBtn')?.getAttribute('aria-expanded')};}""")
    initial=panel()
    page.wait_for_selector('#gbModeTriggerV3',state='visible')
    page.locator('#gbModeTriggerV3').click()
    page.locator('[data-mode=gelistirme]').click()
    page.wait_for_timeout(350)
    opened=panel()
    # Click actual V4 tabs and verify their active marker and safe preview frame.
    selected=[]
    for tab in ('files','console','preview'):
        page.locator(f'#workspaceDrawer > div [data-devtab="{tab}"]').first.click()
        selected.append(page.evaluate("()=>[...document.querySelectorAll('#workspaceDrawer .gb-dev-tab-active')].map(b=>b.dataset.devtab)"))
    selectedFrame=page.locator('#gbDevPreviewIframe').get_attribute('sandbox')
    page.locator('#gbDevPanelCloseBtn').click()
    closed=panel()
    page.locator('#gbDevPanelToggleBtn').click()
    page.wait_for_timeout(250)
    reopened=panel()
    # At phone width the right panel covers the header; its close control is the physical path.
    if w<768:
        page.locator('#gbDevPanelCloseBtn').click()
    page.locator('#gbHamburgerBtn').click()
    page.wait_for_timeout(350)
    left=panel()
    # Public transition exercises the reciprocal mutual exclusion even when the header is covered.
    page.evaluate("GbGlassV4.setRightDevPanelOpen(true)")
    reciprocal=panel()
    page.evaluate("toggleSidebar(false)")
    if w<768:
        page.locator('#gbDevPanelCloseBtn').click()
    page.locator('#gbModeTriggerV3').click()
    page.locator('[data-mode=genel]').click()
    page.wait_for_timeout(200)
    general=panel()
    print(json.dumps({'size':[w,h],'theme':theme,'first':first,'second':second,'live':live,'fallback':fallback,'selected':selected,'selectedFrame':selectedFrame,'panel':{'initial':initial,'opened':opened,'closed':closed,'reopened':reopened,'left':left,'reciprocal':reciprocal,'general':general},'errors':errors},ensure_ascii=False),flush=True)
with sync_playwright() as p:
    for name in (sys.argv[2:] or ["chromium","firefox"]):
        browser=p.chromium.launch(executable_path='/tmp/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage','--disable-gpu']) if name=="chromium" else p.firefox.launch(headless=True)
        print("ENGINE",name,browser.version,flush=True)
        for w,h in [(390,844),(768,1024),(1280,800),(1920,1080)]:
            for theme in ["dark","light"]:
                ctx=browser.new_context(viewport={"width":w,"height":h},service_workers="block")
                page=ctx.new_page()
                try:test(page,w,h,theme)
                except Exception as e:print("FAIL",w,h,theme,str(e),flush=True)
                finally:ctx.close()
        browser.close()

```

For the additional resize and persisted-mode check, use the same imports and fixture definitions from the first script, and substitute the following for the outer main loop.

```python
with sync_playwright() as p:
    for name in ("chromium","firefox"):
        browser=p.chromium.launch(executable_path='/tmp/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage','--disable-gpu']) if name=="chromium" else p.firefox.launch(headless=True)
        ctx=browser.new_context(viewport={"width":1280,"height":800},service_workers="block")
        page=ctx.new_page()
        errors=[];page.on("pageerror",lambda err: errors.append(str(err)))
        page.route("**/*",route_request)
        page.add_init_script("if(window===top){localStorage.setItem('gb_theme_v4','dark');localStorage.setItem('gokboru_profile_id','probe');localStorage.setItem('gb_workspace_mode_v3','gelistirme');}")
        page.goto("http://gokboru.test/",wait_until="load")
        page.wait_for_function("window.GbGlassV4 && state.chats.length===1")
        page.evaluate("dismissSplash()")
        page.wait_for_timeout(350)
        def snapshot():
            return page.evaluate("""()=>{const r=document.getElementById('workspaceDrawer'),b=r.getBoundingClientRect();return {mode:GokboruModeV3.getMode(),right:state.devPanelOpen,left:document.querySelector('#sidebar').classList.contains('gb-drawer-open'),visible:b.width>0&&getComputedStyle(r).display!=='none',tabs:r.querySelectorAll('[data-devtab]').length,v3:!!document.querySelector('#gbDevCockpitHostV3'),width:b.width,viewport:innerWidth}}""")
        initial=snapshot()
        page.evaluate("openWorkspace('fsrs')")
        assert page.locator('#toastContainer').inner_text().find('henüz bağlanmadı')>=0 and not snapshot()["right"]
        page.evaluate("async()=>await openWorkspace('notes')")
        page.wait_for_selector('#gbNotebooksV4Overlay.open',state='visible')
        page.locator('#gbNbClose').click()
        page.evaluate("async()=>await renderWorkspaceTab()")
        assert not snapshot()["right"]
        page.locator('#gbDevPanelToggleBtn').click()
        page.locator('#gbHamburgerBtn').click()
        both=snapshot()
        page.set_viewport_size({"width":390,"height":844})
        page.wait_for_timeout(350)
        resized=snapshot()
        page.locator('#gbDevPanelCloseBtn').click()
        closed=snapshot()
        page.reload(wait_until="load")
        page.wait_for_function("window.GbGlassV4 && state.chats.length===1")
        page.evaluate("dismissSplash()");page.wait_for_timeout(350)
        reloaded=snapshot()
        print(json.dumps({"engine":name,"version":browser.version,"initial":initial,"both":both,"resized":resized,"closed":closed,"reloaded":reloaded,"errors":errors}),flush=True)
        assert initial["mode"]==reloaded["mode"]=="gelistirme"
        assert not initial["right"] and not initial["visible"] and not reloaded["right"] and not reloaded["visible"]
        assert both["right"] and both["left"] and both["visible"]
        assert resized["right"] and resized["visible"] and not resized["left"] and resized["width"]<=resized["viewport"]+1
        assert not closed["right"] and not closed["visible"]
        assert all(v["tabs"]==3 and not v["v3"] for v in (initial,both,resized,closed,reloaded)) and not errors
        ctx.close();browser.close()

```

## Publication audit

The memory helper's whole-file secret-pattern scan flags the unchanged LIVE_SECRET_RE source line in index.html because the detector's own GitHub-token prefix patterns contain the prefix text. Verified the matching line is byte-identical to the RC4 baseline and is a regex definition, not a credential. All added/replaced lines across the nine approved files pass the secret-pattern scan; connector publication is restricted to those verified text blobs. No local generated PDFs or databases are included. The coordinator's whole-file false-positive is a separate follow-up, not a reason to disable scanning.
