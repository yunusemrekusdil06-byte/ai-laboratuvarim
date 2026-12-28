(function () {
  "use strict";

  var state = {
    range: "1Y",
    source: "tr_macro",
    label: "Türkiye Makro",
    data: null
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
      var cls = k.tone === "up" ? "ws-kpi-delta is-up" : "ws-kpi-delta";
      return (
        '<div class="ws-kpi">' +
          '<div class="ws-kpi-label">' + esc(k.label) + '</div>' +
          '<div class="ws-kpi-val">' + esc(k.value) + '</div>' +
          '<div class="' + cls + '">' + esc(k.delta) + '</div>' +
        '</div>'
      );
    }).join("");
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

  function renderChart(payload) {
    var svg = document.getElementById("econChartSvg");
    var titleEl = document.getElementById("econChartTitle");
    var legendEl = document.getElementById("econChartLegend");
    if (!svg || !payload) return;

    if (titleEl) titleEl.textContent = payload.chart_title || "EVDS 3 Eğilimi";
    var valsA = (payload.series_a && payload.series_a.values) || [];
    var valsB = (payload.series_b && payload.series_b.values) || [];
    var labels = payload.labels || [];

    if (legendEl) {
      var lastA = valsA.length ? valsA[valsA.length - 1] : "-";
      var lastB = valsB.length ? valsB[valsB.length - 1] : "-";
      legendEl.innerHTML =
        '<span class="ws-handle-pill">' + esc(payload.series_a.name) + " (%" + esc(lastA) + ")</span>" +
        '<span class="ws-handle-pill" style="color:#93c5fd;">' + esc(payload.series_b.name) + " (%" + esc(lastB) + ")</span>";
    }

    var all = valsA.concat(valsB);
    var minV = Math.min.apply(null, all) - 2;
    var maxV = Math.max.apply(null, all) + 2;
    if (maxV <= minV) maxV = minV + 10;

    var W = 640, H = 210, padL = 24, padR = 24, padT = 20, padB = 34;
    var innerW = W - padL - padR;
    var innerH = H - padT - padB;

    function mapPts(arr) {
      var n = Math.max(arr.length - 1, 1);
      return arr.map(function (v, idx) {
        var x = padL + (innerW * idx) / n;
        var y = padT + innerH - ((v - minV) / (maxV - minV)) * innerH;
        return [x, y];
      });
    }

    var ptsA = mapPts(valsA);
    var ptsB = mapPts(valsB);
    var gridLines = "";
    for (var g = 0; g < 4; g++) {
      var gy = padT + (innerH * g) / 3;
      gridLines += '<line x1="' + padL + '" y1="' + gy.toFixed(1) + '" x2="' + (W - padR) + '" y2="' + gy.toFixed(1) + '" stroke="rgba(255,255,255,0.07)" stroke-width="1"/>';
    }

    var labelHtml = labels.map(function (lbl, idx) {
      var x = padL + (innerW * idx) / Math.max(labels.length - 1, 1);
      return '<text x="' + x.toFixed(1) + '" y="' + (H - 8) + '" text-anchor="middle" fill="#71717a" font-size="11">' + esc(lbl) + "</text>";
    }).join("");

    var lastPtA = ptsA[ptsA.length - 1] || [W - padR, padT];
    var lastPtB = ptsB[ptsB.length - 1] || [W - padR, padT];

    svg.innerHTML =
      gridLines +
      '<path d="' + buildSmoothPath(ptsA) + '" fill="none" stroke="#d4d4d8" stroke-width="2.5"/>' +
      '<path d="' + buildSmoothPath(ptsB) + '" fill="none" stroke="#60a5fa" stroke-width="2.5"/>' +
      '<circle cx="' + lastPtA[0].toFixed(1) + '" cy="' + lastPtA[1].toFixed(1) + '" r="4.5" fill="#e4e4e7"/>' +
      '<circle cx="' + lastPtB[0].toFixed(1) + '" cy="' + lastPtB[1].toFixed(1) + '" r="4.5" fill="#60a5fa"/>' +
      labelHtml;
  }

  async function loadOverview() {
    try {
      var url = "/api/economy/overview?range=" + encodeURIComponent(state.range) + "&source=" + encodeURIComponent(state.source);
      var res = await fetch(url);
      if (!res.ok) return;
      var data = await res.json();
      state.data = data;
      renderKpis(data.kpis);
      renderChart(data);
      var sum = document.getElementById("econMacroSummary");
      if (sum && data.summary) sum.textContent = data.summary;
      var liveTxt = document.getElementById("econLiveText");
      if (liveTxt) liveTxt.textContent = (data.source_label || "TCMB · FRED") + " · " + (data.source_status || "Hazır");
    } catch (_e) { /* noop */ }
  }

  async function loadNews() {
    var list = document.getElementById("econNewsList");
    if (!list) return;
    try {
      var res = await fetch("/api/economy/news");
      if (!res.ok) return;
      var data = await res.json();
      var items = data.items || [];
      list.innerHTML = items.map(function (it) {
        return (
          '<a class="ws-news-row" href="' + esc(it.url || "#") + '" target="_blank" rel="noopener">' +
            '<div>' +
              '<div class="ws-news-title">' + esc(it.title) + '</div>' +
              '<div class="ws-news-meta">' + esc(it.source) + " · " + esc(it.age) + '</div>' +
            '</div>' +
            '<span class="ws-handle-pill">' + esc(it.tag || "Makro") + '</span>' +
          '</a>'
        );
      }).join("");
    } catch (_e) { /* noop */ }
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
      appendAiBubble(data.answer || "Analiz tamamlandı.", false);
    } catch (_e) {
      appendAiBubble("Analiz servisine ulaşılamadı.", false);
    }
  }

  async function exportToNotebook() {
    var summary = (document.getElementById("econMacroSummary") || {}).textContent || "";
    var title = "Makro Not: " + state.label + " (" + state.range + ")";
    try {
      var notes = JSON.parse(localStorage.getItem("gb_d01_notes_v1") || "[]");
      notes.unshift({
        id: "note-" + Date.now(),
        title: title,
        tag: "#analiz",
        pinned: true,
        updated: "Az önce",
        tasks: [{ text: "EVDS 3 ve FRED verilerini raporla", done: false }],
        body: summary + "\n\nKaynak: " + ((state.data && state.data.source_label) || "TCMB / FRED")
      });
      localStorage.setItem("gb_d01_notes_v1", JSON.stringify(notes));
      appendAiBubble("Not Defterine aktarıldı. /not-defteri üzerinden açabilirsiniz.", false);
    } catch (_e) {
      appendAiBubble("Not aktarımı kaydedilemedi.", false);
    }
  }

  async function exportPdf() {
    var summary = (document.getElementById("econMacroSummary") || {}).textContent || "";
    try {
      var res = await fetch("/reports/pdf", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: "Gökbörü AI · " + state.label + " Raporu",
          content: summary
        })
      });
      if (res.ok) {
        var out = await res.json();
        if (out && out.download_url) {
          window.open(out.download_url, "_blank");
          appendAiBubble("PDF rapor oluşturuldu.", false);
          return;
        }
      }
      appendAiBubble("PDF raporu oluşturmak için ana sohbette @pdf komutunu da kullanabilirsiniz.", false);
    } catch (_e) {
      appendAiBubble("PDF isteği tamamlanamadı.", false);
    }
  }

  function wireEvents() {
    var srcList = document.getElementById("econSourceList");
    if (srcList) {
      srcList.addEventListener("click", function (e) {
        var btn = e.target.closest("[data-source]");
        if (!btn) return;
        srcList.querySelectorAll(".ws-nav-item").forEach(function (el) { el.classList.remove("is-active"); });
        btn.classList.add("is-active");
        state.source = btn.getAttribute("data-source");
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
        seg.querySelectorAll("button").forEach(function (b) { b.classList.remove("is-active"); });
        btn.classList.add("is-active");
        state.range = btn.getAttribute("data-range");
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

    var cmpBtn = document.getElementById("econCompareBtn");
    if (cmpBtn) {
      cmpBtn.addEventListener("click", function () {
        askEconomyAi("Türkiye TÜFE ve FRED ABD çekirdek enflasyon serilerini karşılaştır");
      });
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    wireEvents();
    loadOverview();
    loadNews();
  });
})();
