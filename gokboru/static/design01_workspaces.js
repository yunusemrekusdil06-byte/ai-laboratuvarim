(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const paths = {
    panel:'<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/>',
    chat:'<path d="M20 11a8 8 0 0 1-8 8H5l1-4a8 8 0 1 1 14-4Z"/>',
    note:'<path d="M5 3h10l4 4v14H5zM15 3v5h4M8 12h8M8 16h8"/>',
    graph:'<path d="M3 3v18h18M6 16l5-6 4 4 5-7"/>',
    globe:'<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/>',
    calendar:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    grid:'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
    list:'<path d="M8 6h13M8 12h13M8 18h13M3 6h1M3 12h1M3 18h1"/>',
    focus:'<path d="M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6"/>',
    plus:'<path d="M12 5v14M5 12h14"/>',
    send:'<path d="m3 3 18 9-18 9 4-9zM7 12h14"/>',
    settings:'<circle cx="12" cy="12" r="4"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2m10 10 2 2M19 5l-2 2M7 17l-2 2"/>'
  };
  const icon = name => '<svg aria-hidden="true" class="ws-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'+(paths[name]||paths.note)+'</svg>';
  const media = matchMedia("(prefers-color-scheme: light)");
  function theme() {
    let pref="dark";
    try { pref=localStorage.getItem("gb_theme_v4")||pref; } catch (_) {}
    document.documentElement.dataset.theme=pref==="light"||(pref==="system"&&media.matches)?"light":"dark";
  }
  theme(); media.addEventListener("change",theme);
  window.addEventListener("storage", e=>{if(e.key==="gb_theme_v4")theme();});
  async function json(url, opts) {
    const response=await fetch(url,opts);
    if(!response.ok) throw new Error("HTTP "+response.status);
    return response.json();
  }
  function selectPane(pane) {
    const grid=document.querySelector(".ws-grid"); if(!grid)return;
    grid.dataset.pane=pane;
    document.querySelectorAll("[data-pane-target]").forEach(b=>{ const on=b.dataset.paneTarget===pane;b.classList.toggle("is-active",on);b.setAttribute("aria-pressed",String(on)); });
  }
  document.addEventListener("DOMContentLoaded",()=>{
    const grid=document.querySelector(".ws-grid");
    const bar=document.querySelector(".ws-top-left");
    if(!grid||!bar)return;
    const toggle=document.createElement("button");toggle.type="button";toggle.className="ws-icon-btn";toggle.setAttribute("aria-label","Sol paneli aç/kapat");toggle.setAttribute("aria-expanded","true");toggle.innerHTML=icon("panel");
    toggle.onclick=()=>{const hidden=grid.classList.toggle("is-left-hidden");toggle.setAttribute("aria-expanded",String(!hidden));};
    bar.prepend(toggle);
    const nav=document.createElement("nav");nav.className="ws-mobile-tabs";nav.setAttribute("aria-label","Çalışma alanı panelleri");
    [["left","Listeler","list"],["center","Çalışma alanı","grid"],["right","Detaylar","chat"]].forEach(([pane,label,i])=>{const b=document.createElement("button");b.type="button";b.className="ws-btn";b.dataset.paneTarget=pane;b.innerHTML=icon(i)+label;b.onclick=()=>{grid.classList.remove("is-focus");selectPane(pane);};nav.append(b);});
    grid.before(nav);selectPane("center");
    document.querySelectorAll("[data-icon]").forEach(e=>e.insertAdjacentHTML("afterbegin",icon(e.dataset.icon)));
    document.querySelectorAll(".ws-send-mini").forEach(e=>e.innerHTML=icon("send"));
    document.addEventListener("keydown",e=>{if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==="k"){e.preventDefault();selectPane("left");grid.classList.remove("is-left-hidden","is-focus");document.querySelector(".ws-search input")?.focus();}});
  });
  const newId=()=>Array.from(crypto.getRandomValues(new Uint32Array(4)),n=>n.toString(16).padStart(8,"0")).join("");
  window.GBWorkspace={$,esc,icon,json,selectPane,newId};
})();
