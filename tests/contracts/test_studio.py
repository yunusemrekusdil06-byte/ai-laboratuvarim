"""RC4 browser-bundle contracts; actual browser/QJSEngine probes are in evidence."""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "gokboru/static"

# Golden RC3 output recorded with the exact upstream Marked 12.0.2 bundle.
SAMPLES = ['## İktisat\n\n- İlk madde\n- İkinci madde\n\n| Mal | Fiyat |\n|---|---:|\n| Ekmek | 10 |\n\n```python\nprint(42)\n```', '**Türkçe**, _vurgu_, ***kalın italik***, sözcük_içi_çizgi', '😀 **emoji** 🎓 _İktisat_ ⚖️', '中文**粗体**，العربية _نص_', 'ა_ბ_გ', 'Sayı 10_000, ç_ğ_ı', '> Alıntı\n> - alt madde\n> - ikinci', '- [x] Bitmiş\n- [ ] Bekleyen\n  - iç içe\n\n1. sıra\n2. iki', '---\n\n~alt~ ~~üstü çizili~~\n\nhttps://example.org/a_(b)\nwww.example.org', '| A \\| B | C |\n|---|---|\n| x | `y|z` |', '[kaynak][ref]\n\n[ref]: https://example.org "başlık"', '`x < y` ve ```\n   kod\n```', '$y=2x$\n\n$$x^2$$', "<div>HTML</div>\n\n<img src=x onerror='probe()'>\n<script>probe()</script>", '\n\t- satır\n\n  - iki  \n', 'a\nline\n\nline with two spaces  \nnext', '[tehlike](javascript:probe())', '~~~js\nlet x=1;\n~~~', 'Başlık\n======', '• _ç_ — **—** !*a*! ⟨b⟩', '𝒙_𝒚_𝒛; *𝟙*, **𐐀**', '[[GRAFIK_1]]\n\nNormal metin', '', '### başlık & <etiket>']
EXPECTED = ['<h2>İktisat</h2>\n<ul>\n<li>İlk madde</li>\n<li>İkinci madde</li>\n</ul>\n<table>\n<thead>\n<tr>\n<th>Mal</th>\n<th align="right">Fiyat</th>\n</tr>\n</thead>\n<tbody><tr>\n<td>Ekmek</td>\n<td align="right">10</td>\n</tr>\n</tbody></table>\n<pre><code class="language-python">print(42)\n</code></pre>\n', '<p><strong>Türkçe</strong>, <em>vurgu</em>, <em><strong>kalın italik</strong></em>, sözcük_içi_çizgi</p>\n', '<p>😀 <strong>emoji</strong> 🎓 <em>İktisat</em> ⚖️</p>\n', '<p>中文<strong>粗体</strong>，العربية <em>نص</em></p>\n', '<p>ა_ბ_გ</p>\n', '<p>Sayı 10_000, ç_ğ_ı</p>\n', '<blockquote>\n<p>Alıntı</p>\n<ul>\n<li>alt madde</li>\n<li>ikinci</li>\n</ul>\n</blockquote>\n', '<ul>\n<li><input checked="" disabled="" type="checkbox"> Bitmiş</li>\n<li><input disabled="" type="checkbox"> Bekleyen<ul>\n<li>iç içe</li>\n</ul>\n</li>\n</ul>\n<ol>\n<li>sıra</li>\n<li>iki</li>\n</ol>\n', '<hr>\n<p><del>alt</del> <del>üstü çizili</del></p>\n<p><a href="https://example.org/a_(b)">https://example.org/a_(b)</a><br><a href="http://www.example.org">www.example.org</a></p>\n', '<table>\n<thead>\n<tr>\n<th>A | B</th>\n<th>C</th>\n</tr>\n</thead>\n<tbody><tr>\n<td>x</td>\n<td>`y</td>\n</tr>\n</tbody></table>\n', '<p><a href="https://example.org" title="başlık">kaynak</a></p>\n', '<p><code>x &lt; y</code> ve <code>   kod</code></p>\n', '<p>$y=2x$</p>\n<p>$$x^2$$</p>\n', "<div>HTML</div>\n\n<img src=x onerror='probe()'>\n<script>probe()</script>", '<pre><code>- satır\n</code></pre>\n<ul>\n<li>iki</li>\n</ul>\n', '<p>a<br>line</p>\n<p>line with two spaces<br>next</p>\n', '<p><a href="javascript:probe()">tehlike</a></p>\n', '<pre><code class="language-js">let x=1;\n</code></pre>\n', '<h1>Başlık</h1>\n', '<p>• <em>ç</em> — <strong>—</strong> !<em>a</em>! ⟨b⟩</p>\n', '<p>𝒙_𝒚_𝒛; <em>𝟙</em>, <strong>𐐀</strong></p>\n', '<p>[[GRAFIK_1]]</p>\n<p>Normal metin</p>\n', '', '<h3>başlık &amp; <etiket></h3>\n']


def run_node(script, *args):
    return subprocess.run(["node", "-e", script, *map(str, args)],
                          text=True, capture_output=True, check=True, timeout=30).stdout


def test_rc4_marked_equivalent_in_modern_and_legacy_context():
    script = r"""
const fs=require('node:fs'), vm=require('node:vm'), assert=require('node:assert/strict');
const asset=fs.readFileSync(process.argv[1],'utf8');
const samples=JSON.parse(process.argv[2]), expected=JSON.parse(process.argv[3]);
const normal=vm.createContext({});
vm.runInContext(asset,normal);
normal.marked.setOptions({breaks:true,gfm:true});
assert.deepEqual(samples.map(x=>normal.marked.parse(x)), expected);
const legacy=vm.createContext({});
// Emulate unsupported methods and old Qt's dynamic regex limitations.
vm.runInContext(`
String.prototype.trimStart=undefined;
String.prototype.trimEnd=undefined;
Array.prototype.flat=undefined;
var NativeRegExp=RegExp;
RegExp=function(pattern,flags) {
  if (String(flags||'').includes('u') || String(pattern).includes('\\p{')) throw new SyntaxError('unsupported regex');
  return new NativeRegExp(pattern,flags);
};
RegExp.prototype=NativeRegExp.prototype;
`,legacy);
vm.runInContext(asset,legacy);
legacy.marked.setOptions({breaks:true,gfm:true});
assert.deepEqual(samples.map(x=>legacy.marked.parse(x)), expected);
// Changes stay local to the bundled parser, not the browser globals.
assert.equal(vm.runInContext("typeof gbMarkedFlatten",legacy),"undefined");
assert.equal(vm.runInContext("typeof String.prototype.trimEnd",legacy),"undefined");
console.log("MARKDOWN_EQUIVALENT");
"""
    result = run_node(script, STATIC / "vendor/marked.min.js",
                      json.dumps(SAMPLES), json.dumps(EXPECTED))
    assert result.strip() == "MARKDOWN_EQUIVALENT"


def test_rc4_chat_markdown_fails_closed_without_sanitizer():
    script = r"""
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(process.argv[1],'utf8');
const start=html.indexOf('    function renderSafeMarkdownHtml(');
const stop=html.indexOf('    function renderStreamingLightweight(',start);
assert.ok(start>=0 && stop>start);
const helper=html.slice(start,stop);
const a=html.indexOf('    function escapeHtml('), b=html.indexOf('    function copyTextFallback(',a);
assert.ok(a>=0 && b>a);
const context=vm.createContext({window:{}});
vm.runInContext(html.slice(a,b)+helper,context);
const source='<img src=x onerror="probe()">\n<em>text</em>';
const fallback=context.renderSafeMarkdownHtml(source);
assert.ok(fallback.includes('&lt;img') && !fallback.includes('<img') && fallback.includes('<br>'));
context.window.marked={parse:()=>'<img src=x onerror="probe()">'};
assert.equal(context.renderSafeMarkdownHtml(source),fallback);
for(const sanitizer of [{isSupported:false,sanitize:x=>x},{isSupported:true,sanitize:()=>{throw Error('broken')}},{isSupported:true,sanitize:()=>null}]) {
  context.window.DOMPurify=sanitizer;
  assert.equal(context.renderSafeMarkdownHtml(source),fallback);
}
context.window.DOMPurify={isSupported:true,sanitize:()=>'<em>safe</em>'};
assert.equal(context.renderSafeMarkdownHtml(source),'<em>safe</em>');
assert.ok(html.includes('renderSafeMarkdownHtml(extracted.processed)'));
assert.ok(html.includes('renderSafeMarkdownHtml(processed)'));
console.log("FAIL_CLOSED");
"""
    assert run_node(script, STATIC / "index.html").strip() == "FAIL_CLOSED"
