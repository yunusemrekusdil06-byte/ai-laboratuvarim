(() => {
  "use strict";
  const {$,esc,icon,json,selectPane}=window.GBWorkspace;
  const KEY="gb_d01_notes_v1";
  let notes=[],active="",tag="all",query="",sourceTab=false;
  const histories=new Map();
  function newNote(){return {id:"note-"+window.GBWorkspace.newId(),title:"Yeni Not",category:"Notlar",tag:"#proje",pinned:true,updated:new Date().toISOString(),tasks:[],body:"",sources:[]};}
  function current(){return notes.find(n=>n.id===active);}
  function load(){
    try{const raw=JSON.parse(localStorage.getItem(KEY)||"[]");if(Array.isArray(raw))notes=raw.filter(n=>n&&typeof n.id==="string").map(n=>({...n,tasks:Array.isArray(n.tasks)?n.tasks:[],sources:Array.isArray(n.sources)?n.sources:[]}));}
    catch(_){$("noteSaveStatus").textContent="Yerel notlar okunamadı";return false;}
    if(!notes.length)notes=[newNote()];
    return true;
  }
  let writable=true;
  function save(){
    if(!writable){$("noteSaveStatus").textContent="Kayıt engellendi: eski veriyi koru";return;}
    current().updated=new Date().toISOString();
    try{localStorage.setItem(KEY,JSON.stringify(notes));$("noteSaveStatus").textContent="Bu cihazda kaydedildi";}
    catch(_){$("noteSaveStatus").textContent="Kaydedilemedi";}
    meta();
  }
  function renderList(){
    const filtered=notes.filter(n=>(tag==="all"||n.tag===tag)&&((n.title||"")+" "+(n.body||"")).toLocaleLowerCase("tr").includes(query));
    const rows=group=>group.map(n=>'<button type="button" class="ws-nav-item'+(n.id===active?' is-active':'')+'" aria-current="'+(n.id===active?'true':'false')+'" data-note-id="'+esc(n.id)+'">'+icon(n.category==="Plan"?"calendar":"note")+'<span>'+esc(n.title||"Başlıksız")+'</span></button>').join("");
    const pinned=filtered.filter(n=>n.pinned===true), others=filtered.filter(n=>n.pinned!==true);
    $("noteList").innerHTML=(pinned.length?'<div class="ws-sec-label" data-note-group="pinned">SABİTLENENLER</div>'+rows(pinned):"")+(others.length?'<div class="ws-sec-label" data-note-group="others">NOTLAR</div>'+rows(others):"")||'<p>Not bulunamadı.</p>';
  }
  function meta(){
    const n=current();if(!n)return;
    const words=String(n.body||"").trim().split(/\s+/).filter(Boolean).length;
    $("noteWordCount").textContent=words+" kelime · Yerel not";
    const d=new Date(n.updated);$("noteMetaLine").textContent="Son düzenleme: "+(Number.isNaN(d.getTime())?String(n.updated||"Belirtilmedi"):d.toLocaleString("tr-TR",{dateStyle:"short",timeStyle:"short"}))+" · "+Math.max(1,Math.ceil(words/180))+" dk okuma";
  }
  function tasks(){
    $("noteTasksList").innerHTML=current().tasks.map((t,i)=>'<div class="ws-task-row"><input type="checkbox" aria-label="Görevi tamamla" data-task-check="'+i+'"'+(t.done?' checked':'')+'><input type="text" aria-label="Görev metni" data-task-text="'+i+'" value="'+esc(t.text)+'"><button type="button" class="ws-icon-btn" aria-label="Görevi kaldır" data-task-remove="'+i+'">×</button></div>').join("");
  }
  function renderChat(){
    $("noteChatFeed").replaceChildren();
    for(const m of histories.get(active)||[]){const div=document.createElement("div");div.className="ws-bubble"+(m.user?" is-user":"");div.textContent=m.user?m.text:"Kural tabanlı yanıt\n"+m.text;$("noteChatFeed").append(div);}
    $("noteChatFeed").lastElementChild?.scrollIntoView({block:"nearest"});
  }
  function renderPin(){
    const pinned=current().pinned===true,b=$("notePinBtn");
    b.setAttribute("aria-pressed",String(pinned));b.textContent=pinned?"Sabitlemeyi kaldır":"Sabitle";
  }
  // Measure native textarea selection using a hidden, plain-text layout mirror.
  // The textarea remains the only editable source of truth.
  function positionActions(){
    const ed=$("noteBodyInput"),bar=$("noteActionBar"),start=ed.selectionStart,end=ed.selectionEnd;
    bar.classList.remove("is-floating");
    bar.dataset.selection=start!==end?"selected":"whole";
    bar.style.removeProperty("--note-toolbar-x");bar.style.removeProperty("--note-toolbar-y");
    if(start===end||!matchMedia("(min-width:1001px)").matches||!ed.clientWidth)return;
    const style=getComputedStyle(ed),box=ed.getBoundingClientRect(),dock=bar.getBoundingClientRect();
    const mirror=document.createElement("div");
    mirror.setAttribute("aria-hidden","true");
    Object.assign(mirror.style,{position:"fixed",visibility:"hidden",pointerEvents:"none",left:box.left+"px",top:box.top+"px",width:ed.clientWidth+"px",height:"auto",whiteSpace:"pre-wrap",overflowWrap:"break-word",boxSizing:"border-box",font:style.font,lineHeight:style.lineHeight,letterSpacing:style.letterSpacing,padding:style.padding,tabSize:style.tabSize});
    mirror.textContent=ed.value+"\n";document.body.append(mirror);
    const range=document.createRange();range.setStart(mirror.firstChild,start);range.setEnd(mirror.firstChild,end);
    const rects=Array.from(range.getClientRects()).map(r=>({left:r.left-ed.scrollLeft,right:r.right-ed.scrollLeft,top:r.top-ed.scrollTop,bottom:r.bottom-ed.scrollTop}));
    mirror.remove();
    const visible=rects.filter(r=>r.top>=box.top&&r.bottom<=box.bottom&&r.right>=box.left&&r.left<=box.right);
    if(!visible.length)return;
    const first=visible[0],last=visible[visible.length-1];
    let top=first.top-dock.height-6;
    if(top<box.top)top=last.bottom+6;
    if(top+dock.height>box.bottom||top<box.top)return;
    const left=Math.min(Math.max(box.left,first.left+(first.right-first.left-dock.width)/2),box.right-dock.width);
    bar.style.setProperty("--note-toolbar-x",(left-dock.left)+"px");
    bar.style.setProperty("--note-toolbar-y",(top-dock.top)+"px");
    bar.classList.add("is-floating");
  }
  let positionFrame=0;
  function scheduleActions(){
    cancelAnimationFrame(positionFrame);positionFrame=requestAnimationFrame(positionActions);
  }
  function render(){
    const n=current();if(!n)return;
    $("noteTitleInput").value=n.title||"";$("noteBodyInput").value=n.body||"";
    $("noteBodyInput").setSelectionRange(0,0);$("noteBodyInput").scrollTop=0;renderPin();scheduleActions();
    $("noteBreadcrumb").textContent=n.category||"Notlar";
    $("noteTagBadge").textContent=n.tag||"";
    $("noteOriginBadge").textContent=n.origin||"Yerel Not";
    $("noteSourceChips").innerHTML=n.sources.map(x=>'<span class="ws-handle-pill">'+icon("note")+esc(typeof x==="string"?x:x.label)+'</span>').join("")||'<span class="ws-handle-pill">Kaynak bağlı değil</span>';
    $("noteSourcesPane").querySelector(".ws-box").lastElementChild.textContent=n.sources.length?n.sources.map(x=>typeof x==="string"?x:x.label).join(" · "):"Bu nota henüz kaynak eklenmedi.";
    meta();tasks();renderList();renderChat();
  }
  function tab(src){
    sourceTab=src;
    document.querySelectorAll("[data-rtab]").forEach(b=>{const on=(b.dataset.rtab==="sources")===src;b.classList.toggle("is-active",on);b.setAttribute("aria-pressed",String(on));});
    $("noteSourcesPane").hidden=!src;$("noteChatFeed").hidden=src;$("noteChatForm").hidden=src;
  }
  async function ask(prompt,context){
    const n=current(),q=prompt.trim();if(!n||!q)return;
    const items=histories.get(n.id)||[];histories.set(n.id,items);
    items.push({user:true,text:q});const reply={user:false,text:"Yanıt hazırlanıyor…"};items.push(reply);
    tab(false);$("noteGrid").classList.remove("is-focus");$("noteFocusBtn").setAttribute("aria-pressed","false");selectPane("right");renderChat();
    try{const data=await json("/api/economy/analyze",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({prompt:q,context:context||n.title+"\n"+n.body})});reply.text=data.answer||"Yanıt alınamadı.";}
    catch(_){reply.text="Not analizi tamamlanamadı.";}
    if(active===n.id)renderChat();
  }
  document.addEventListener("DOMContentLoaded",()=>{
    writable=load();if(!notes.length)notes=[newNote()];active=notes[0].id;render();tab(false);
    $("noteList").onclick=e=>{const b=e.target.closest("[data-note-id]");if(b){active=b.dataset.noteId;render();selectPane("center");}};
    $("noteTitleInput").oninput=e=>{current().title=e.target.value;save();renderList();};
    $("noteBodyInput").oninput=e=>{current().body=e.target.value;save();scheduleActions();};
    $("noteTasksList").oninput=e=>{const t=e.target;if(t.dataset.taskText!==undefined){current().tasks[Number(t.dataset.taskText)].text=t.value;save();}};
    $("noteTasksList").onchange=e=>{const t=e.target;if(t.dataset.taskCheck!==undefined){current().tasks[Number(t.dataset.taskCheck)].done=t.checked;save();}};
    $("noteTasksList").onclick=e=>{const b=e.target.closest("[data-task-remove]");if(b){current().tasks.splice(Number(b.dataset.taskRemove),1);save();tasks();}};
    $("noteAddTaskBtn").onclick=()=>{current().tasks.push({text:"",done:false});save();tasks();$("noteTasksList").querySelector("div:last-child input[type=text]")?.focus();};
    $("noteNewBtn").onclick=()=>{const n=newNote();notes.unshift(n);active=n.id;tag="all";query="";$("noteSearchInput").value="";save();render();selectPane("center");$("noteTitleInput").focus();};
    $("noteFocusBtn").onclick=()=>{const on=$("noteGrid").classList.toggle("is-focus");$("noteFocusBtn").setAttribute("aria-pressed",String(on));selectPane("center");};
    $("noteSearchInput").oninput=e=>{query=e.target.value.toLocaleLowerCase("tr").trim();renderList();};
    $("noteTagList").onclick=e=>{const b=e.target.closest("[data-tag]");if(!b)return;tag=b.dataset.tag;document.querySelectorAll("[data-tag]").forEach(x=>x.classList.toggle("is-active",x===b));renderList();};
    $("noteRightTabs").onclick=e=>{const b=e.target.closest("[data-rtab]");if(b)tab(b.dataset.rtab==="sources");};
    $("notePinBtn").onclick=()=>{current().pinned=current().pinned!==true;save();renderPin();renderList();};
    const editor=$("noteBodyInput");
    ["select","keyup","pointerup","focus","scroll"].forEach(name=>editor.addEventListener(name,scheduleActions));
    window.addEventListener("resize",scheduleActions);
    new ResizeObserver(scheduleActions).observe(editor);
    // Preserve selection when clicking an action; keyboard focus remains available.
    $("noteActionBar").addEventListener("mousedown",e=>{if(e.target.closest("button"))e.preventDefault();});
    $("noteActionBar").onclick=e=>{const b=e.target.closest("[data-action]");if(!b)return;const ed=$("noteBodyInput");ask(b.dataset.action,ed.value.slice(ed.selectionStart,ed.selectionEnd));};
    $("noteChatForm").onsubmit=e=>{e.preventDefault();const inp=$("noteChatInput"),q=inp.value;inp.value="";ask(q);};
  });
})();
