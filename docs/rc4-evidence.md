# RC4 UI · checkpoint 1 (2026-12-28)

**Candidate, not accepted.** Base: RC3 `0df3306548794d33252c79ded10511e785a3d43f`. Assigned branch: `review/work/RC4-UI/dexter-1`. No production access, deployment, or merge. Only local synthetic HTTP responses; non-fixture network aborted.

## Findings and repair

- RC3 vendored Marked 12.0.2 failed to parse in the actual Qt 5.15.19 QJSEngine. Transpiling syntax alone was insufficient: dynamic Unicode-property regex, old Qt regex source escaping, trimStart/trimEnd and flat were incompatibilities. Preserve Marked 12.0.2 (MIT), fold 28 static grammar expressions against Node, transpile regex and modern syntax, replace four local trim calls and one token-list flatten call. No global prototype patches; do not replace parsing with ad hoc Markdown. Vendor size grows from ~35 KiB to ~176 KiB. IE11 is a Babel *output target*, not a browser support claim.
- Both streaming and reloaded chat use one HTML sanitization boundary. Marked is not a sanitizer. Missing, unsupported, throwing or invalid-return parser/sanitizer yields escaped plaintext; no raw HTML insertion. Existing Canvas renderer has a separate boundary outside the task's approved paths; it must be audited separately.
- Two new regression contracts: both fail on RC3, both pass on RC4. Golden outputs captured from unchanged RC3 Node parser, including Turkish, CJK, Arabic, emoji, links, fenced code, nested lists, GFM tables, math placeholders and raw HTML. Raw Marked outputs intentionally are not sanitized; that is tested separately.
- Actual Qt QJSEngine 5.15.19 and Node candidate output matched all 24 RC3 Node golden samples byte for byte, no leaked compatibility helper. Qt WebEngine DOM renderer could not run in this sandbox (segfault). QJSEngine is **not** second-browser UI evidence.

## Mechanical gates (local)

- AST_GUARD_OK: 119 Python files. All 31 first-party static JS files and changed vendor pass node --check.
- GOKBORU_TEST_MODE=1 GOKBORU_DB_GUARD=1 python -m pytest tests/contracts -q --tb=short: 209 passed, 29 subtests passed, 0 skipped, 0 failed, 5 dependency warnings; 23.86 s.
- Chromium 158.0.8127.0 (actual headless Chromium, eight isolated contexts): 390×844, 768×1024, 1280×800, 1920×1080, dark/light. On every size/theme, persisted synthetic chat has one heading, two list items, one table, code, and zero script/event-handler/javascript-link nodes; streaming also has table/code, zero unsafe nodes. App and composer in viewport, no horizontal page overflow; narrow table scrolls locally. Left sidebar visible upon open. No page errors.
- Right panel visible in development mode, but `state.workspaceOpen` remains false in all eight contexts. The glass controller changes display but does not synchronize the legacy state/render function. Do not report full UI acceptance; next task step is single-owner panel state/render synchronization with scope approval if needed, and second actual browser UI test. Independent review remains required. No eighth task.

## Rebuild Marked

Use an isolated temporary build directory, Node 24, install exact direct tool versions (`npm install --save-exact marked@12.0.2 @babel/core@7.29.21 @babel/preset-env@7.29.20`). The build checks the original npm minified artifact matches the RC3 Git blob a91afe795f791efdc9d2d925656944f51f0b3b79. Pin and retain generated package-lock.json for subsequent repeat builds; transitive dependency drift may affect exact bytes. Test semantic parity again. Save the following as build.cjs in that directory, execute `node build.cjs /path/to/repo/gokboru/static/vendor/marked.min.js`.

```js
const fs = require("node:fs");
const crypto = require("node:crypto");
const babel = require("@babel/core");
const preset = require("@babel/preset-env");
const markedRoot = require("node:path").join(__dirname, "node_modules", "marked");
const expected = "a91afe795f791efdc9d2d925656944f51f0b3b79";
const original = fs.readFileSync(markedRoot + "/marked.min.js");
const blob = crypto.createHash("sha1").update("blob " + original.length + "\0").update(original).digest("hex");
if (blob !== expected) throw new Error("Marked upstream artifact differs from RC3");
const source = fs.readFileSync(markedRoot + "/lib/marked.umd.js", "utf8");
const t = babel.types;
let count = 0, trimCount = 0, flatCount = 0;
function literal(path) {
  if (path.isRegExpLiteral()) return new RegExp(path.node.pattern, path.node.flags);
  if (path.isIdentifier()) {
    const binding=path.scope.getBinding(path.node.name);
    if (binding && binding.constant && binding.path.isVariableDeclarator()) {
      return literal(binding.path.get("init"));
    }
  }
  if (path.isMemberExpression() && !path.node.computed && path.get("object").isIdentifier()) {
    const binding=path.scope.getBinding(path.node.object.name);
    if(binding && binding.constant && binding.path.isVariableDeclarator() && binding.path.get("init").isObjectExpression()) {
      const prop=binding.path.get("init.properties").findLast(p=>p.isObjectProperty()&&!p.node.computed&&p.get("key").isIdentifier({name:path.node.property.name}));
      if(prop) return literal(prop.get("value"));
    }
  }
  const value = path.evaluate();
  if (!value.confident || typeof value.value !== "string") throw new Error("nonstatic grammar expression: "+path.toString());
  return value.value;
}
function localStandardMethods() {
  return { visitor: { CallExpression(path) {
    const callee=path.get("callee");
    if (!callee.isMemberExpression() || callee.node.computed) return;
    const name=callee.node.property.name;
    if (["trimStart","trimEnd"].includes(name) && path.node.arguments.length===0) {
      const regex=t.regExpLiteral(name==="trimStart"?"^\\s+":"\\s+$","");
      path.replaceWith(t.callExpression(t.memberExpression(callee.node.object,t.identifier("replace")),[regex,t.stringLiteral("")]));
      trimCount++;
    }
    if (name==="flat" && path.node.arguments.length===1 && t.isIdentifier(path.node.arguments[0],{name:"Infinity"})) {
      // Only Marked's walkTokens child-token lists use this call.
      path.replaceWith(t.callExpression(t.identifier("gbMarkedFlatten"),[callee.node.object]));
      flatCount++;
    }
  }, Program: {exit(path){
    if(path.scope.hasBinding("gbMarkedFlatten")) throw new Error("duplicate helper");
    path.unshiftContainer("body",babel.template.statement.ast(
      "function gbMarkedFlatten(items) { var out=[]; function visit(list) { for(var i=0;i<list.length;i++){if(!(i in list))continue;var value=list[i];if(Array.isArray(value))visit(value);else out.push(value);} } visit(items);return out; }"
    ));
  }} } };
}
function staticUnicodeGrammar() {
  return { visitor: { CallExpression(path) {
    const callee = path.get("callee");
    if (!callee.isMemberExpression() || !callee.get("property").isIdentifier({name:"getRegex"})) return;
    let cursor = callee.get("object"), steps = [];
    while (cursor.isCallExpression() && cursor.get("callee").isMemberExpression()
           && cursor.get("callee.property").isIdentifier({name:"replace"})) {
      steps.unshift(cursor.get("arguments"));
      cursor = cursor.get("callee.object");
    }
    if (!cursor.isCallExpression() || !cursor.get("callee").isIdentifier({name:"edit"})) return;
    const args = cursor.get("arguments");
    if (args.length<1 || args.length>2 || (args.length===2 && !args[1].isStringLiteral())) throw new Error("nonstatic edit arguments");
    let pattern = literal(args[0]), flags = args.length===2?args[1].node.value:"";
    if (pattern instanceof RegExp) pattern = pattern.source;
    for (const [key, val] of steps) {
      const replacement = literal(val);
      const text = typeof replacement === "string" ? replacement : replacement.source;
      pattern = pattern.replace(literal(key), text.replace(/(^|[^\[])\^/g, "$1"));
    }
    const compiled = new RegExp(pattern, flags);
    path.replaceWith(t.regExpLiteral(compiled.source, compiled.flags));
    count++;
  } } };
}
// Run the static grammar pass first; preset-env may otherwise visit parents
// before the replacement regex is generated.
const folded = babel.transformSync(source, {babelrc:false,configFile:false,sourceType:"script",plugins:[staticUnicodeGrammar,localStandardMethods]});
if (count !== 28 || trimCount!==4 || flatCount!==1) throw new Error("unexpected upstream grammar or method count: "+[count,trimCount,flatCount]);
const result = babel.transformSync(folded.code, {babelrc:false,configFile:false,sourceType:"script",presets:[[preset,{targets:{ie:"11"},modules:false,bugfixes:true}]],comments:true,compact:true,minified:true});
const license=fs.readFileSync(markedRoot+"/LICENSE.md","utf8");
fs.writeFileSync(process.argv[2], "/* Marked 12.0.2 (MIT), generated compatibility build. Recipe: docs/rc4-evidence.md.\n"+license.replace(/\*\//g,"* /")+"\n*/\n;(function(){"+result.code+"\n}).call(this);\n");
console.log("BUILT", count, result.code.length, babel.version);

```

## Repeating Qt parser parity

Save the following as a probe and run beside separate rc3 and rc4 snapshots with Node and PyQt5 installed.

```python
from pathlib import Path
import json, subprocess
from PyQt5.QtCore import QCoreApplication, QT_VERSION_STR
from PyQt5.QtQml import QJSEngine
app=QCoreApplication([])
old=Path("rc3/gokboru/static/vendor/marked.min.js").resolve()
new=Path("rc4/gokboru/static/vendor/marked.min.js").resolve()
samples=[
"## İktisat\n\n- İlk madde\n- İkinci madde\n\n| Mal | Fiyat |\n|---|---:|\n| Ekmek | 10 |\n\n```python\nprint(42)\n```",
"**Türkçe**, _vurgu_, ***kalın italik***, sözcük_içi_çizgi",
"😀 **emoji** 🎓 _İktisat_ ⚖️", "中文**粗体**，العربية _نص_", "ა_ბ_გ", "Sayı 10_000, ç_ğ_ı",
"> Alıntı\n> - alt madde\n> - ikinci",
"- [x] Bitmiş\n- [ ] Bekleyen\n  - iç içe\n\n1. sıra\n2. iki",
"---\n\n~alt~ ~~üstü çizili~~\n\nhttps://example.org/a_(b)\nwww.example.org",
"| A \\| B | C |\n|---|---|\n| x | `y|z` |",
"[kaynak][ref]\n\n[ref]: https://example.org \"başlık\"",
"`x < y` ve ```\n   kod\n```","$y=2x$\n\n$$x^2$$",
"<div>HTML</div>\n\n<img src=x onerror='probe()'>\n<script>probe()</script>",
"\n\t- satır\n\n  - iki  \n", "a\nline\n\nline with two spaces  \nnext",
"[tehlike](javascript:probe())", "~~~js\nlet x=1;\n~~~", "Başlık\n======",
"• _ç_ — **—** !*a*! ⟨b⟩", "𝒙_𝒚_𝒛; *𝟙*, **𐐀**",
"[[GRAFIK_1]]\n\nNormal metin", "", "### başlık & <etiket>",
]
js="const m=require(process.argv[1]); const xs=JSON.parse(process.argv[2]);m.setOptions({breaks:true,gfm:true});console.log(JSON.stringify(xs.map(x=>m.parse(x))))"
def parse_node(path):
 return json.loads(subprocess.check_output(["node","-e",js,str(path),json.dumps(samples)],text=True))
expected=parse_node(old)
actual=parse_node(new)
assert expected==actual, [(i,x,y) for i,(x,y) in enumerate(zip(expected,actual)) if x!=y]
print("NODE_PARITY",len(samples))
e=QJSEngine();r=e.evaluate(new.read_text(),new.name);assert not r.isError(),r.toString()
r=e.evaluate("marked.setOptions({breaks:true,gfm:true}); JSON.stringify("+json.dumps(samples)+".map(function(x){return marked.parse(x);}))")
assert not r.isError(),r.toString()
q=json.loads(r.toString())
for i,(a,b) in enumerate(zip(expected,q)):
 if a!=b: print("QT_DIFF",i,repr(a),repr(b))
assert q==expected
print("QT_QJS_PARITY",QT_VERSION_STR,len(samples))
# Verify browser global shape is only marked, not Babel/build helpers.
print("GLOBAL_HELPER",e.evaluate("typeof gbMarkedFlatten").toString())

```

## Repeating isolated browser checks

The probe below uses Playwright with the separately installed Chromium executable at /tmp/chromium. Run with the exact source snapshot directory as its positional argument. The test uses fixture API responses, not production.

```python
from pathlib import Path
from urllib.parse import urlsplit
import json, mimetypes, sys
from playwright.sync_api import sync_playwright
ROOT=Path(sys.argv[1]).resolve()
MD="## İktisat\n\n- İlk madde\n- İkinci madde\n\n| Mal | Fiyat |\n|---|---:|\n| Ekmek | 10 |\n\n```python\nprint(42)\n```\n\n**Kalın** ve _vurgu_.\n\n<img src=x onerror='window.probeOwned=1'><script>window.probeOwned=2</script>\n\n[tehlike](javascript:alert(1))"
def route_request(route):
    url=urlsplit(route.request.url); path=url.path
    if url.hostname!="gokboru.test":
        route.abort(); return
    if path=="/":
        file=ROOT/"gokboru/static/index.html"
    elif path.startswith("/static/"):
        file=ROOT/"gokboru"/path.lstrip("/")
    else:
        payload={}
        if path=="/api/health":payload={"status":"ok","profiles":[{"id":"probe","name":"Deneme","has_pin":False,"is_admin":False}]}
        elif path=="/auth/me":payload={"authenticated":False}
        elif path=="/api/chats":payload={"chats":[{"id":1,"title":"İzole sohbet","created_at":"2026-12-28","updated_at":"2026-12-28","is_pinned":False}]}
        elif path=="/api/chats/1/messages":payload={"messages":[{"id":1,"role":"user","content":"Tablo örneği","meta":{}},{"id":2,"role":"assistant","content":MD,"meta":{"tier":"yalin","model":"synthetic"}}],"documents":[]}
        elif path in ['/sw.js','/manifest.json']:route.fulfill(status=404,body="");return
        route.fulfill(status=200,content_type="application/json",body=json.dumps(payload));return
    if file.is_file():
        route.fulfill(status=200,content_type=mimetypes.guess_type(str(file))[0] or "application/octet-stream",body=file.read_bytes())
    else:
        route.fulfill(status=404,body="")
def test(page,w,h,theme):
    errors=[]
    page.on('pageerror',lambda err: errors.append(str(err)))
    page.route("**/*",route_request)
    page.add_init_script(f"if(window===top){{localStorage.setItem('gb_theme_v4','{theme}'); localStorage.setItem('gokboru_profile_id','probe');}}")
    page.goto("http://gokboru.test/",wait_until="load")
    page.wait_for_function("typeof openChat === 'function' && window.state && state.chats.length===1",timeout=15000)
    page.evaluate("openChat(1)")
    page.wait_for_selector(".markdown-body table",state="attached",timeout=8000)
    page.evaluate("dismissSplash()")
    result=page.evaluate("""() => {
      const box=document.querySelector(".markdown-body"), table=box.querySelector("table"), composer=document.getElementById("composerBox"), root=document.getElementById("appRoot");
      const bounds=n=>{const b=n.getBoundingClientRect();return [b.x,b.y,b.width,b.height,b.right,b.bottom]};
      return {theme:document.documentElement.dataset.theme,heads:box.querySelectorAll('h2').length,items:box.querySelectorAll('li').length,tables:box.querySelectorAll('table').length,td:table.querySelector('td').textContent,code:box.querySelector('pre code')?.textContent,scripts:box.querySelectorAll('script,[onerror],a[href^="javascript:"]').length,owned:window.probeOwned||0,app:bounds(root),composer:bounds(composer),bodyWidth:document.body.scrollWidth,viewport:innerWidth,tableWrapper:bounds(table.parentElement),scrollable:table.parentElement.scrollWidth>table.parentElement.clientWidth,tableWidth:table.getBoundingClientRect().width,background:getComputedStyle(document.body).backgroundColor};
    }""")
    live=page.evaluate("""md=>{const box=document.createElement('div');box.innerHTML=renderStreamingLightweight(md,[]);return {table:box.querySelectorAll('table').length,code:box.querySelectorAll('pre code').length,unsafe:box.querySelectorAll('script,[onerror],a[href^="javascript:"]').length}}""",MD)
    page.evaluate("toggleSidebar(true)"); page.wait_for_timeout(350)
    sidebar=page.evaluate("""()=>{const r=document.getElementById('sidebar').getBoundingClientRect();return [r.x,r.right,document.getElementById('sidebarBackdrop').classList.contains('hidden')]}""")
    page.evaluate("toggleSidebar(false)"); page.wait_for_timeout(300)
    page.evaluate("GokboruModeV3.setMode('gelistirme'); openWorkspace('notes')"); page.wait_for_timeout(300)
    workspace=page.evaluate("""()=>({open:state.workspaceOpen,width:document.getElementById('workspaceDrawer').getBoundingClientRect().width, mode:GokboruModeV3.getMode(), rect:document.getElementById('workspaceDrawer').getBoundingClientRect().toJSON()})""")
    fallback=page.evaluate("""md=>{const original=window.DOMPurify;const got=[];try{for(const broken of [undefined,{isSupported:true,sanitize(){throw Error('synthetic');}}]){window.DOMPurify=broken; for(const renderer of [renderStreamingLightweight,renderMarkdownSafe]) {const box=document.createElement('div');box.innerHTML=renderer(md,[]);got.push({unsafe:box.querySelectorAll('script,[onerror],a[href^="javascript:"]').length,literal:box.textContent.includes('<script>')});}}}finally{window.DOMPurify=original;}return got;}""",MD)
    print(json.dumps({"fallback":fallback,"size":[w,h],"theme":theme,"render":result,"live":live,"sidebar":sidebar,"workspace":workspace,"errors":errors},ensure_ascii=False),flush=True)
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/tmp/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage','--disable-gpu'])
    print("ENGINE",browser.version,flush=True)
    for w,h in [(390,844),(768,1024),(1280,800),(1920,1080)]:
        for theme in ["dark","light"]:
            ctx=browser.new_context(viewport={"width":w,"height":h},service_workers="block")
            page=ctx.new_page()
            try:test(page,w,h,theme)
            except Exception as e:print("FAIL",w,h,theme,str(e),flush=True)
            finally:ctx.close()
    browser.close()

```
