(function () {
  "use strict";

  var state = {
    range: "1Y",
    source: "tr_macro",
    label: "Türkiye Makro",
    data: null,
    seq: 0,
    controller: null,
    chart: null
  };

  function esc(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderKpis(kpis) {
    var grid = document.getElementById("econKpiGrid");
    if (!grid || !Array.isArray(kpis)) return;
    grid.innerHTML = kpis.map(function (k) {
      var provenance = k.provenance === "provider" ? "provider" : k.provenance === "reference" ? "reference" : "unknown";
      var badge = provenance === "provider" ? "Son gözlem" : provenance === "reference" ? "Örnek" : "Belirsiz";
      var delta = provenance === "reference" ? String(k.delta || "").replace(/^Örnek · /, "") : k.delta;
      var cls = k.tone === "up" ? "ws-kpi-delta is-up" : "ws-kpi-delta";
      return (
        '<div class="ws-kpi" data-provenance="' + provenance + '">' +
          '<div class="ws-kpi-label">' + esc(k.label) + '<span class="econ-provenance">' + badge + '</span></div>' +
          '<div class="ws-kpi-val">' + esc(k.value) + '</div>' +
          '<div class="' + cls + '">' + esc(delta) + '</div>' +
        '</div>'
      );
    }).join("") || "<p>Bu kategoriye bağlı gösterge yok.</p>";
  }

  function buildSmoothPath(points) {
    if (!points.length) return "";
    if (points.length === 1) return "M " + points[0][0] + " " + points[0][1];
    var d = "M " + points[0][0].toFixed(1) + " " + points[0][1].toFixed(1);
    for (var i = 0; i < points.length - 1; i++) {
      var p0 = points[i];
      var p1 = points[i + 1];
      var cx = (p0[0] + p1[0]) / 2;
      d += " C " + cx.toFixed(1) + " " + p0[1].toFixed(1) + ", " + cx.toFixed(1) + " " + p1[1].toFixed(1) + ", " + p1[0].toFixed(1) + " " + p1[1].toFixed(1);
    }
    return d;
  }

  function formatValue(value, unit) {
    var text = new Intl.NumberFormat("tr-TR", {maximumFractionDigits: 4}).format(value);
    return unit === "%" ? "%" + text : text + (unit ? " " + unit : "");
  }
  function provenanceLabel(series) {
    return series.provenance === "reference" ? "Örnek" : series.provenance === "provider" ? "Sağlayıcı" : "Belirsiz";
  }
  function resetChart(message) {
    var svg = document.getElementById("econChartSvg"), output = document.getElementById("econChartValue");
    state.chart = null;
    svg.replaceChildren();
    output.hidden = true; output.textContent = "";
    delete output.dataset.index;
    document.getElementById("econChartLegend").replaceChildren();
    svg.setAttribute("viewBox", "0 0 640 210");
    svg.setAttribute("aria-label", message);
    svg.setAttribute("tabindex", "-1");
    var text = document.createElementNS("http://www.w3.org/2000/svg", "text");
    text.setAttribute("x", "320"); text.setAttribute("y", "100"); text.setAttribute("text-anchor", "middle");
    text.setAttribute("fill", "currentColor"); text.textContent = message; svg.append(text);
  }
  function renderChart(payload) {
    var svg = document.getElementById("econChartSvg");
    var titleEl = document.getElementById("econChartTitle");
    var legendEl = document.getElementById("econChartLegend");
    titleEl.textContent = payload.chart_title || "Ekonomik gösterge eğilimi";
    var selected = state.chart ? state.chart.index : null;
    var labels = payload.labels, series = [payload.series_a, payload.series_b];
    if (!Array.isArray(labels) || !labels.length) { resetChart("Seri bulunamadı"); return; }
    if (!labels.every(x => typeof x === "string") || !series.every(s => s && typeof s.name === "string" && typeof s.unit === "string" && Array.isArray(s.values) && s.values.length === labels.length && s.values.every(Number.isFinite)) || series[0].unit !== series[1].unit) {
      resetChart("Seri eksik veya uyumsuz"); return;
    }
    var all = series.flatMap(s => s.values), lo = Math.min(...all), hi = Math.max(...all);
    var span = hi - lo;
    if (!Number.isFinite(span)) { resetChart("Seri ölçeği geçersiz"); return; }
    var rawStep = span > 0 ? span / 4 : Math.max(Math.abs(lo)*0.1, 0.1);
    var power = Math.pow(10, Math.floor(Math.log10(rawStep)));
    var ratio = rawStep / power;
    var step = ([1, 2, 5, 10].find(v => v >= ratio) || 10) * power;
    var minV = Math.floor(lo / step) * step, maxV = Math.ceil(hi / step) * step;
    if (maxV === minV) { minV -= step; maxV += step; }
    if (![step, minV, maxV].every(Number.isFinite) || !(maxV > minV)) { resetChart("Seri ölçeği geçersiz"); return; }
    var W = matchMedia("(max-width:600px)").matches ? 320 : 640, H = 210;
    var padL = 40, padR = 15, padT = 24, padB = 30, innerW = W-padL-padR, innerH = H-padT-padB;
    var xAt = i => labels.length === 1 ? padL+innerW/2 : padL+innerW*i/(labels.length-1);
    var yAt = v => padT+innerH-(v-minV)/(maxV-minV)*innerH;
    var pts = series.map(s => s.values.map((v,i) => [xAt(i),yAt(v)]));
    var tickCount = Math.round((maxV-minV)/step), grid = "";
    for (var g=0; g<=tickCount; g++) {
      var v = minV+step*g, y = yAt(v);
      grid += '<line class="econ-grid-line" x1="'+padL+'" x2="'+(W-padR)+'" y1="'+y+'" y2="'+y+'"/><text class="econ-y-label" x="'+(padL-5)+'" y="'+(y+4)+'" text-anchor="end">'+esc(formatValue(v,series[0].unit))+'</text>';
    }
    var labelHtml = labels.map((label,i) => '<line class="econ-grid-line" x1="'+xAt(i)+'" x2="'+xAt(i)+'" y1="'+padT+'" y2="'+(H-padB)+'"/><text class="econ-x-label" x="'+xAt(i)+'" y="'+(H-7)+'" text-anchor="middle">'+esc(label)+'</text>').join("");
    var area = labels.length > 1 ? '<path class="econ-area" d="'+buildSmoothPath(pts[0])+' L '+pts[0][pts[0].length-1][0]+' '+(H-padB)+' L '+pts[0][0][0]+' '+(H-padB)+' Z"/>' : "";
    svg.setAttribute("viewBox","0 0 "+W+" "+H);
    svg.setAttribute("tabindex","0");
    svg.setAttribute("aria-label",titleEl.textContent+" · Dönem seçmek için sağ ve sol ok tuşlarını kullanın");
    svg.innerHTML = '<defs><linearGradient id="econFill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stop-color="#93a1af" stop-opacity=".23"/><stop offset="100%" stop-color="#93a1af" stop-opacity="0"/></linearGradient></defs>'+grid+labelHtml+area+
      pts.map((p,i)=>'<path class="econ-series-'+(i?"b":"a")+'" d="'+buildSmoothPath(p)+'" fill="none" stroke-width="2.5"/>').join("")+
      '<line id="econCrosshair" class="econ-crosshair" y1="'+padT+'" y2="'+(H-padB)+'"/><circle id="econMarkerA" class="econ-marker econ-marker-a" r="4.5"/><circle id="econMarkerB" class="econ-marker econ-marker-b" r="4.5"/>';
    legendEl.innerHTML = series.map((s,i)=>'<span class="ws-handle-pill econ-legend econ-legend-'+(i?"b":"a")+'"><span class="econ-legend-dot" aria-hidden="true"></span>'+esc(s.name)+' · '+provenanceLabel(s)+' ('+esc(formatValue(s.values[s.values.length-1],s.unit))+')</span>').join("");
    state.chart = {labels, series, pts, width:W, height:H, index:-1};
    selectPeriod(selected === null ? labels.length-1 : Math.min(selected, labels.length-1));
  }
  function selectPeriod(index) {
    var chart = state.chart;
    if (!chart || !Number.isInteger(index) || index < 0 || index >= chart.labels.length || chart.index === index) return;
    chart.index = index;
    var output = document.getElementById("econChartValue");
    var x = chart.pts[0][index][0];
    var line = document.getElementById("econCrosshair");
    line.setAttribute("x1",x);line.setAttribute("x2",x);
    ["A","B"].forEach((suffix,i)=>{
      var marker = document.getElementById("econMarker"+suffix);
      marker.setAttribute("cx",chart.pts[i][index][0]);marker.setAttribute("cy",chart.pts[i][index][1]);
    });
    output.textContent = chart.labels[index]+": "+chart.series.map(s=>s.name+" "+formatValue(s.values[index],s.unit)).join(" · ");
    output.dataset.index=String(index); output.hidden=false;
    // Clamp the floating readout to the chart rather than covering neighbouring cards.
    var plot=document.getElementById("econChartPlot"), width=plot.clientWidth;
    var half=Math.min(output.offsetWidth/2,width/2);
    var left=Math.max(half,Math.min(width-half,width*x/chart.width));
    var y=Math.min(chart.pts[0][index][1],chart.pts[1][index][1]);
    output.style.left=left+"px";
    output.style.top=Math.max(0,plot.clientHeight*y/chart.height-output.offsetHeight-8)+"px";
  }
  function pickPeriod(event) {
    if(!state.chart)return;
    var chart=state.chart,rect=event.currentTarget.getBoundingClientRect();
    if(!rect.width)return;
    var x=(event.clientX-rect.left)*chart.width/rect.width;
    var nearest=chart.pts[0].reduce((best,p,i)=>Math.abs(p[0]-x)<Math.abs(chart.pts[0][best][0]-x)?i:best,0);
    selectPeriod(nearest);
  }
  async function loadOverview() {
    var seq=++state.seq;
    if(state.controller)state.controller.abort();
    state.controller=new AbortController();state.data=null;
    document.getElementById("econKpiGrid").textContent="Göstergeler yükleniyor…";
    resetChart("Seri yükleniyor");
    document.getElementById("econChartTitle").textContent="Seri yükleniyor";
    document.getElementById("econPrintMeta").textContent="";
    document.getElementById("econLiveText").textContent="Veri yükleniyor";
    document.getElementById("econMacroSummary").textContent="Veri durumu kontrol ediliyor.";
    try {
      var url="/api/economy/overview?range="+encodeURIComponent(state.range)+"&source="+encodeURIComponent(state.source);
      var data=await window.GBWorkspace.json(url,{signal:state.controller.signal});
      if(seq!==state.seq)return;
      renderKpis(data.kpis);renderChart(data);state.data=data;
      document.getElementById("econMacroSummary").textContent=data.summary||"Özet yok.";
      document.getElementById("econLiveText").textContent=[data.source_label,data.source_status].filter(Boolean).join(" · ")||"Kaynak durumu belirsiz";
      document.getElementById("econPrintMeta").textContent=state.label+" · "+state.range+" · "+data.source_status+" · "+data.summary;
    } catch (_) {
      if(seq!==state.seq)return;
      state.data=null;resetChart("Veri alınamadı");
      document.getElementById("econKpiGrid").textContent="Göstergeler alınamadı.";
      document.getElementById("econChartTitle").textContent="Veri alınamadı";
      document.getElementById("econLiveText").textContent="Bağlantı başarısız";
      document.getElementById("econMacroSummary").textContent="Veri yok; önceki değerler temizlendi.";
    }
  }
  async function loadNews() {
    var list = document.getElementById("econNewsList");
    if (!list) return;
    try {
      var res = await fetch("/api/economy/news");
      if (!res.ok) throw new Error("Haberler alınamadı");
      var data = await res.json();
      document.getElementById("econNewsBadge").lastElementChild.textContent=data.live?"Arama sonuçları":"Örnek başlıklar";
      var items = data.items || [];
      list.innerHTML = items.map(function (it) {
        var safe;try{safe=new URL(it.url);if(!["http:","https:"].includes(safe.protocol))return "";}catch(_){return "";}
        return (
          '<a class="ws-news-row" href="' + esc(safe.href) + '" target="_blank" rel="noopener">' +
            '<div>' +
              '<div class="ws-news-title">' + esc(it.title) + '</div>' +
              '<div class="ws-news-meta">' + esc(it.source) + " · " + esc(it.age) + '</div>' +
            '</div>' +
            '<span class="ws-handle-pill">' + esc(it.tag || "Makro") + '</span>' +
          '</a>'
        );
      }).join("") || "Haber sonucu yok.";
    } catch (_e) { list.textContent="Haberler alınamadı.";document.getElementById("econNewsBadge").lastElementChild.textContent="Akış yok"; }
  }

  function appendAiBubble(text, isUser) {
    var feed = document.getElementById("econAiFeed");
    if (!feed) return;
    var div = document.createElement("div");
    div.className = "ws-bubble" + (isUser ? " is-user" : "");
    div.textContent = text;
    feed.appendChild(div);
    feed.scrollTop = feed.scrollHeight;
  }

  async function askEconomyAi(prompt) {
    var q = String(prompt || "").trim();
    if (!q) return;
    appendAiBubble(q, true);
    var seq=state.seq;window.GBWorkspace.selectPane("right");
    try {
      var res = await fetch("/api/economy/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt: q,
          context: state.data ? JSON.stringify(state.data.kpis || []) : ""
        })
      });
      var data = await res.json();
      if(seq===state.seq)appendAiBubble("Kural tabanlı yanıt: "+(data.answer||"Yanıt alınamadı."),false);
    } catch (_e) {
      if(seq===state.seq)appendAiBubble("Analiz servisine ulaşılamadı.", false);
    }
  }

  async function exportToNotebook() {
    if(!state.data || !state.data.kpis.length){appendAiBubble("Aktarılacak gösterge yok.",false);return;}
    var summary = (document.getElementById("econMacroSummary") || {}).textContent || "";
    var title = "Makro Not: " + state.label + " (" + state.range + ")";
    try {
      var notes = JSON.parse(localStorage.getItem("gb_d01_notes_v1") || "[]");
      var chart = state.chart;
      var chartText = chart ? "\n\nGrafik serileri ("+chart.series.map(s=>s.name+" · "+provenanceLabel(s)).join("; ")+"):\n"+chart.labels.map((label,i)=>label+": "+chart.series.map(s=>s.name+" "+formatValue(s.values[i],s.unit)).join(" · ")).join("\n") : "";
      notes.unshift({
        id: "note-" + window.GBWorkspace.newId(),
        origin:"Veri ve Ekonomi",
        sources:[state.data.source_label+" · "+state.data.source_status],
        title: title,
        tag: "#analiz",
        category: "Ekonomi",
        pinned: true,
        updated: new Date().toISOString(),
        tasks: [],
        body: summary+"\n\n"+state.data.kpis.map(k=>k.label+": "+k.value+" ("+k.delta+")").join("\n")+"\nKaynak: "+state.data.source_label+" · "+state.data.source_status+chartText
      });
      localStorage.setItem("gb_d01_notes_v1", JSON.stringify(notes));
      appendAiBubble("Not Defterine aktarıldı. /not-defteri üzerinden açabilirsiniz.", false);
    } catch (_e) {
      appendAiBubble("Not aktarımı kaydedilemedi.", false);
    }
  }

  function exportPdf() {
    if(!state.data||!state.data.kpis.length){appendAiBubble("Raporlanacak veri yok.",false);window.GBWorkspace.selectPane("right");return;}
    window.print();
  }
  function wireEvents() {
    var svg=document.getElementById("econChartSvg");
    svg.addEventListener("pointermove",e=>{if(e.pointerType==="mouse")pickPeriod(e);});
    svg.addEventListener("pointerdown",pickPeriod);
    svg.addEventListener("keydown",e=>{
      if(!state.chart)return;
      var chart=state.chart, index=chart.index;
      if(e.key==="ArrowLeft")index--;else if(e.key==="ArrowRight")index++;else if(e.key==="Home")index=0;else if(e.key==="End")index=chart.labels.length-1;else return;
      e.preventDefault();selectPeriod(Math.max(0,Math.min(chart.labels.length-1,index)));
    });
    var srcList = document.getElementById("econSourceList");
    if (srcList) {
      srcList.addEventListener("click", function (e) {
        var btn = e.target.closest("[data-source]");
        if (!btn) return;
        srcList.querySelectorAll(".ws-nav-item").forEach(function (el) { el.classList.remove("is-active"); });
        btn.classList.add("is-active");
        state.source = btn.getAttribute("data-source");
        document.getElementById("econAiFeed").replaceChildren();
        window.GBWorkspace.selectPane("center");
        state.label = btn.getAttribute("data-label") || "Türkiye Makro";
        var bc = document.getElementById("econBreadcrumb");
        if (bc) bc.textContent = state.label;
        loadOverview();
      });
    }

    var seg = document.getElementById("econRangeSeg");
    if (seg) {
      seg.addEventListener("click", function (e) {
        var btn = e.target.closest("[data-range]");
        if (!btn) return;
        seg.querySelectorAll("button").forEach(function (b) { b.classList.remove("is-active"); b.setAttribute("aria-pressed",String(b===btn)); });
        btn.classList.add("is-active");
        state.range = btn.getAttribute("data-range");
        document.getElementById("econAiFeed").replaceChildren();
        loadOverview();
      });
    }

    document.querySelectorAll(".ws-prompt-chip[data-prompt]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        askEconomyAi(btn.getAttribute("data-prompt"));
      });
    });

    var form = document.getElementById("econAskForm");
    if (form) {
      form.addEventListener("submit", function (e) {
        e.preventDefault();
        var inp = document.getElementById("econAskInput");
        if (!inp || !inp.value.trim()) return;
        var val = inp.value.trim();
        inp.value = "";
        askEconomyAi(val);
      });
    }

    var noteBtn = document.getElementById("econExportNoteBtn");
    if (noteBtn) noteBtn.addEventListener("click", exportToNotebook);

    var pdfBtn = document.getElementById("econExportPdfBtn");
    if (pdfBtn) pdfBtn.addEventListener("click", exportPdf);

    var topPdf = document.getElementById("econTopPdfBtn");
    if (topPdf) topPdf.addEventListener("click", exportPdf);

    document.getElementById("econSearchInput").oninput=function(e){
      var q=e.target.value.toLocaleLowerCase("tr").trim();
      document.querySelectorAll("[data-source]").forEach(b=>{b.hidden=!b.dataset.label.toLocaleLowerCase("tr").includes(q);});
    };
    document.getElementById("econWatchTags").onclick=function(e){
      var b=e.target.closest("[data-q]");if(!b)return;
      document.querySelectorAll("[data-q]").forEach(x=>x.classList.toggle("is-active",x===b));
      var source=b.dataset.q==="FRED"?"us_global":b.dataset.q==="USD/TRY"?"fx_gold":"rates_cpi";
      document.querySelector('[data-source="'+source+'"]').click();
    };
    document.querySelectorAll(".ws-tabs [data-tab]").forEach(b=>b.onclick=function(){
      document.querySelectorAll(".ws-tabs [data-tab]").forEach(x=>x.classList.toggle("is-active",x===b));
      var query=b.dataset.tab==="query";document.getElementById("econQueryPane").hidden=!query;document.getElementById("econQuickPane").hidden=query;
      if(query)document.getElementById("econAskInput").focus();
    });
    var cmpBtn = document.getElementById("econCompareBtn");
    if (cmpBtn) {
      cmpBtn.addEventListener("click", function () {
        askEconomyAi("Türkiye TÜFE ve FRED ABD çekirdek enflasyon serilerini karşılaştır");
      });
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    wireEvents();
    var frame=0;
    new ResizeObserver(()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(()=>{if(state.data)renderChart(state.data);});}).observe(document.getElementById("econChartPlot"));
    loadOverview();
    loadNews();
  });
})();
