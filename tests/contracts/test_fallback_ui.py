"""Execute the actual inline UI script with synthetic SSE and a minimal fake DOM.

Node is required (no skipped tests); no server, browser, network or real DB.
"""
import subprocess
from pathlib import Path

import pytest

INDEX = Path(__file__).resolve().parents[2] / "gokboru/static/index.html"

HARNESS = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const [path, scenario] = process.argv.slice(1);
const html = fs.readFileSync(path, 'utf8');
const scripts = [...html.matchAll(/<script\s*>([\s\S]*?)<\/script>/gi)];
assert.equal(scripts.length, 1);
const nodes = new Map();
function element() {
  return {innerHTML:'', textContent:'', querySelectorAll(){return [];}, focus(){},
    appendChild(child) {
      if(child.id) nodes.set(child.id,child);
      for(const match of child.innerHTML.matchAll(/id="([^"]+)"/g)) nodes.set(match[1],element());
    },
    remove(){if(this.id) nodes.delete(this.id);}
  };
}
const document = {
  addEventListener() {},
  createElement:element,
  getElementById(id) {
    if (!nodes.has(id)) {
      if (id.startsWith('live')) return null;
      nodes.set(id,element());
    }
    return nodes.get(id);
  }
};
const storage = {getItem(){return null;}, setItem(){}};
const context = vm.createContext({
  document, window: {addEventListener(){}},
  localStorage:storage, sessionStorage:storage,
  setTimeout(){return 1;}, clearTimeout(){}, setInterval(){return 1;}, clearInterval(){},
  requestAnimationFrame(){return 1;}, cancelAnimationFrame(){},
  performance, TextDecoder, AbortController, console, toasts:[], spoken:[],
});
vm.runInContext(scripts[0][1], context);
vm.runInContext(`
  state.activeChatId=7; state.tier='kun'; state.activeProfileId='synthetic';
  updateSendButtonUI=()=>{}; renderChats=()=>{}; loadChats=async()=>{};
  scrollToBottom=()=>{}; showToast=(text,kind)=>toasts.push({text,kind}); sendTelemetrySignal=()=>{};
  state.autoSpeak=true; speakMessage=(text)=>spoken.push(text);
`, context);
const first = {tool:'fallback', tier:'kun', stage:'reply', status_code:429, category:'rate_limit',
               label:'Kün: HTTP 429; aynı katmanda yedek model deneniyor.',
               from_model:'nvidia/primary', to_model:'openrouter/backup'};
const second = {...first, status_code:503, category:'unavailable', stage:'council_synthesis',
                from_model:'openrouter/backup', to_model:'gemini/final'};
const secret = 'sk-' + 'x'.repeat(32);
const forged = {...first, label:'<img src=x onerror=evil()> '+secret,
                from_model:'<img src=x onerror=evil()>', to_model:'openrouter/'+secret};
const pack = (type,payload) => new TextEncoder().encode('data: '+JSON.stringify({type,payload})+'\n\n');
const banner = () => document.getElementById('liveFallbackArea_7')?.innerHTML || '';
const result = () => document.getElementById('messagesInner').innerHTML;
const done = {message_id:3, final_content:'Sentetik cevap', raw_model:'gemini/final',
              model:'Kün • Final', fallback_events:[first,second], tier:'kun'};
let chunks;
if (scenario==='success') chunks=[pack('status',first),pack('status',second),pack('status',{label:'Yanıt yazılıyor...'}),pack('done',done)];
else if (scenario==='error') chunks=[pack('status',first),pack('error','Sentetik hata')];
else if (scenario==='abort') chunks=[pack('status',first)];
else if (scenario==='label') chunks=[pack('status',{...first,label:forged.label}),pack('done',{...done,fallback_events:[{...first,label:forged.label}]})];
else if (scenario==='missing_final') chunks=[pack('status',first),pack('done',{...done,fallback_events:undefined})];
else if (scenario==='malformed') chunks=[pack('status',forged),pack('status',{...first,status_code:'429'}),pack('done',{...done,raw_model:'',model:'',fallback_events:[forged]})];
else if (scenario==='normal') chunks=[pack('status',{label:'Düşünüyor...'}),pack('done',{...done,fallback_events:[],raw_model:'nvidia/primary',model:'Kün • Primary'})];
else if (scenario==='eof_empty') chunks=[];
else if (scenario==='eof_partial'||scenario==='eof_background'||scenario==='read_error')
  chunks=[pack('status',first),pack('token','Sentetik yarım metin')];
else if (scenario==='truncated_done')
  chunks=[pack('token','Sentetik yarım metin'),pack('done',done).slice(0,-2)];
else if (scenario==='invalid_done_id') chunks=[pack('done',{...done,message_id:0})];
else if (scenario==='invalid_done_content') chunks=[pack('done',{...done,final_content:' '})];
else if (scenario==='null_done') chunks=[pack('done',null)];
else if (scenario==='duplicate_done') chunks=[pack('done',done),pack('done',done)];
else if (scenario==='token_after_done') chunks=[pack('done',done),pack('token','Sentetik fazlalık')];
else if (scenario==='error_after_done') chunks=[pack('done',done),pack('error','Sentetik hata')];
else if (scenario==='trailing_fragment') chunks=[pack('done',done),new Uint8Array([0xc3])];
else if (scenario==='split_done') {
  const frame=pack('done',{...done,final_content:'Türkçe tamamlandı'});
  const cut=frame.indexOf(0xc3)+1;
  assert.ok(cut>0); chunks=[frame.slice(0,cut),frame.slice(cut)];
}
else if (scenario==='success_background'||scenario==='chat_refresh_error') chunks=[pack('done',done)];
else throw Error('unknown scenario');
let i=0;
const liveSnapshots=[];
context.fetch=async()=>({ok:true,body:{getReader:()=>({read:async()=>{
  if(i>0 && i<chunks.length) {
    vm.runInContext('paintLiveStreamForChat(7)',context);
    liveSnapshots.push(banner());
  }
  if(i<chunks.length) return {done:false,value:chunks[i++]};
  if(scenario==='eof_background'||scenario==='success_background')
    vm.runInContext('state.activeChatId=8; state.messages=[]',context);
  if(scenario==='read_error') throw Error('Sentetik ağ kesintisi');
  if(scenario==='abort') {const e=Error('cancelled');e.name='AbortError';throw e;}
  return {done:true};
}})}});
if(scenario==='chat_refresh_error') vm.runInContext("loadChats=async()=>{throw Error('Sentetik liste hatası');}",context);
const failures=['eof_empty','eof_partial','eof_background','read_error','truncated_done','invalid_done_id',
                'invalid_done_content','null_done','duplicate_done','token_after_done','error_after_done','trailing_fragment'];
(async()=>{
 await vm.runInContext("sendMessage('Sentetik soru')",context);
 assert.equal(vm.runInContext('state.activeStreams.size',context),0);
 assert.equal(vm.runInContext('state.isSubmittingMessage',context),false);
 if(failures.includes(scenario)) {
   assert.equal(context.spoken.length,0);
   assert.ok(context.toasts.some(t=>t.kind==='error'));
   assert.ok(!context.toasts.some(t=>t.kind==='success'));
   if(scenario==='eof_background') {
     assert.equal(vm.runInContext('state.messages.length',context),0);
   } else {
     assert.match(result(),/Bağlantı\/Motor Uyarısı/);
     assert.doesNotMatch(result(),/Yanıtı üreten gerçek model/);
     assert.equal(vm.runInContext('state.messages.filter(m=>m.role==="assistant").length',context),1);
     assert.equal(vm.runInContext('state.messages.at(-1).id',context),null);
     if(['eof_partial','read_error','truncated_done'].includes(scenario)) {
       assert.match(result(),/Sentetik yarım metin/);
       assert.match(result(),/tamamlanmadı/);
     }
     if(['eof_partial','read_error'].includes(scenario)) assert.match(result(),/HTTP 429/);
   }
   return;
 }
 if(['split_done','success_background','chat_refresh_error'].includes(scenario)) {
   if(scenario==='success_background') {
     assert.ok(context.toasts.some(t=>t.kind==='success' && t.text.includes('tamamlandı')));
     assert.equal(context.spoken.length,0);
   } else {
     assert.equal(context.spoken.length,1);
     assert.equal(vm.runInContext('state.messages.filter(m=>m.role==="assistant").length',context),1);
     assert.equal(vm.runInContext('state.messages.at(-1).id',context),3);
     assert.doesNotMatch(result(),/Bağlantı\/Motor Uyarısı/);
     if(scenario==='split_done') assert.match(result(),/Türkçe tamamlandı/);
   }
   return;
 }
 if(scenario==='success'||scenario==='error') {
   assert.match(liveSnapshots[0],/HTTP 429/);
   if(scenario==='success') assert.match(liveSnapshots[2],/HTTP 503/);
   assert.doesNotMatch(liveSnapshots.join(''),/Yanıtı üreten/);
 }
 if(scenario==='success') {
   assert.match(result(),/HTTP 429/); assert.match(result(),/HTTP 503/);
   assert.match(result(),/gemini\/final/); assert.match(result(),/Yanıtı üreten gerçek model/);
   assert.equal((result().match(/HTTP 429/g)||[]).length,1);
   // Reopen chat from persisted server metadata, not in-memory stream.
   context.saved=JSON.parse(JSON.stringify(done));
   vm.runInContext("state.messages=[{role:'assistant',content:'Geçmiş cevap',meta:saved}]; renderWelcomeOrMessages()",context);
   assert.match(result(),/HTTP 429/); assert.match(result(),/HTTP 503/);
   assert.match(result(),/gemini\/final/);
 } else if(scenario==='error'||scenario==='abort') {
   assert.match(result(),/HTTP 429/);
   assert.doesNotMatch(result(),/Yanıtı üreten gerçek model/);
 } else if(scenario==='label') {
   assert.match(result(),/HTTP 429/); assert.doesNotMatch(result(),/onerror|sk-xxx/);
 } else if(scenario==='missing_final') {
   assert.match(result(),/HTTP 429/); assert.match(result(),/gemini\/final/);
 } else if(scenario==='malformed') {
   assert.doesNotMatch(result(),/onerror|sk-xxx|HTTP 429/);
 } else {
   assert.doesNotMatch(result(),/Yedek motor|HTTP 429/);
   assert.match(result(),/Kün • Primary/);
 }
})().catch(e=>{console.error(e.stack);process.exitCode=1;});
"""


@pytest.mark.parametrize("scenario", ["success", "error", "abort", "malformed", "normal", "label", "missing_final",
    "eof_empty", "eof_partial", "eof_background", "read_error", "truncated_done",
    "invalid_done_id", "invalid_done_content", "null_done", "duplicate_done", "token_after_done",
    "error_after_done", "trailing_fragment", "split_done", "success_background", "chat_refresh_error"])
def test_fallback_ui_sse_and_history(scenario):
    result = subprocess.run(
        ["node", "-e", HARNESS, str(INDEX), scenario],
        capture_output=True, text=True, timeout=15, check=False,
    )
    assert result.returncode == 0, result.stderr
