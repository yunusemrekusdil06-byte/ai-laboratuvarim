(function () {
  "use strict";

  var STORAGE_KEY = "gb_d01_plugins_enabled_v1";
  var state = {
    plugins: [],
    enabledMap: {},
    selectedId: "tcmb",
    category: "Tümü",
    pill: "all",
    query: ""
  };

  var ICONS = {
    tcmb: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75"><path d="M3 10h18"/><path d="M5 10v8"/><path d="M9 10v8"/><path d="M15 10v8"/><path d="M19 10v8"/><path d="M2 18h20"/><path d="M12 3 2 10h20L12 3z"/></svg>',
    fred: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75"><path d="M3 17l6-6 4 4 7-8"/><path d="M14 7h6v6"/></svg>',
    web: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75"><circle cx="12" cy="12" r="9"/><path d="M3.6 9h16.8"/><path d="M3.6 15h16.8"/><path d="M12 3a14 14 0 0 1 0 18"/></svg>',
    grafik: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75"><path d="M4 19V5"/><path d="M4 19h16"/><path d="m7 14 4-4 3 3 5-6"/></svg>',
    pdf: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="M8 13h8"/><path d="M8 17h6"/></svg>',
    github: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75"><circle cx="6" cy="6" r="2"/><circle cx="18" cy="6" r="2"/><circle cx="6" cy="18" r="2"/><path d="M6 8v8"/><path d="M18 8c0 5-12 3-12 8"/></svg>'
  };

  function esc(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function loadEnabledMap() {
    try {
      return JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}") || {};
    } catch (_e) {
      return {};
    }
  }

  function saveEnabledMap() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state.enabledMap));
    } catch (_e) { /* noop */ }
  }

  function isPluginEnabled(p) {
    if (Object.prototype.hasOwnProperty.call(state.enabledMap, p.id)) {
      return Boolean(state.enabledMap[p.id]);
    }
    return Boolean(p.default_enabled);
  }

  function updateSummary() {
    var active = state.plugins.filter(isPluginEnabled).length;
    var el = document.getElementById("plugActiveSummary");
    if (el) el.textContent = active + " Aktif · Bağlı";
  }

  function getFilteredPlugins() {
    var q = state.query.trim().toLowerCase();
    return state.plugins.filter(function (p) {
      if (state.category !== "Tümü" && p.category !== state.category) return false;
      if (state.pill === "aktif" && !isPluginEnabled(p)) return false;
      if (state.pill === "pasif" && isPluginEnabled(p)) return false;
      if (state.pill !== "all" && state.pill !== "aktif" && state.pill !== "pasif" && p.filter_key !== state.pill) return false;
      if (q && (p.name + " " + p.handle + " " + p.description).toLowerCase().indexOf(q) === -1) return false;
      return true;
    });
  }

  function renderGrid() {
    var grid = document.getElementById("plugCardGrid");
    if (!grid) return;
    var items = getFilteredPlugins();
    grid.innerHTML = items.map(function (p) {
      var on = isPluginEnabled(p);
      var sel = p.id === state.selectedId ? " is-selected" : "";
      return (
        '<div class="ws-plugin-card' + sel + '" data-plugin-id="' + esc(p.id) + '">' +
          '<div class="ws-plugin-top">' +
            '<span class="ws-plugin-icon">' + (ICONS[p.id] || ICONS.web) + '</span>' +
            '<span class="ws-handle-pill">' + esc(p.handle) + '</span>' +
          '</div>' +
          '<div style="font-size:15px;font-weight:600;">' + esc(p.name) + '</div>' +
          '<div style="font-size:12.5px;line-height:1.45;color:#9ca3af;flex:1;">' + esc(p.description) + '</div>' +
          '<div style="display:flex;align-items:center;justify-content:space-between;padding-top:6px;">' +
            '<span style="font-size:11.5px;color:' + (p.configured ? "#34d399" : "#9ca3af") + ';">' + (p.configured ? "Bağlı" : "Hazır") + '</span>' +
            '<button type="button" class="ws-toggle' + (on ? " is-on" : "") + '" data-toggle-id="' + esc(p.id) + '" aria-pressed="' + (on ? "true" : "false") + '" title="Aç / Kapat"></button>' +
          '</div>' +
        '</div>'
      );
    }).join("");
    updateSummary();
  }

  function renderDetail() {
    var p = state.plugins.find(function (x) { return x.id === state.selectedId; }) || state.plugins[0];
    if (!p) return;
    var on = isPluginEnabled(p);
    var head = document.getElementById("plugDetailHead");
    if (head) {
      head.innerHTML =
        '<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:10px;">' +
          '<div style="display:flex;align-items:center;gap:10px;">' +
            '<span class="ws-plugin-icon">' + (ICONS[p.id] || ICONS.web) + '</span>' +
            '<div>' +
              '<div style="font-size:15px;font-weight:600;">' + esc(p.name) + '</div>' +
              '<div style="font-size:12px;color:' + (on ? "#34d399" : "#9ca3af") + ';">' + (on ? "Bağlı · Aktif" : "Pasif") + '</div>' +
            '</div>' +
          '</div>' +
          '<span class="ws-handle-pill">' + esc(p.handle) + '</span>' +
        '</div>' +
        '<div style="font-size:13px;line-height:1.5;color:#d4d4d8;">' + esc(p.detail) + '</div>';
    }
    var exEl = document.getElementById("plugExamples");
    if (exEl) {
      exEl.innerHTML = (p.examples || []).map(function (ex) {
        return '<button type="button" class="ws-prompt-chip" data-test-query="' + esc(ex) + '">' + esc(ex) + '</button>';
      }).join("");
    }
    var perm = document.getElementById("plugPermissionLine");
    if (perm) perm.textContent = p.permission || "";
    var inp = document.getElementById("plugQuickTestInput");
    if (inp) inp.placeholder = p.handle + " ile hızlı test et...";
    var tryBtn = document.getElementById("plugTryInChatBtn");
    if (tryBtn) tryBtn.setAttribute("href", "/?mention=" + encodeURIComponent(p.handle));
  }

  function appendTestMsg(text, isUser) {
    var feed = document.getElementById("plugTestFeed");
    if (!feed) return;
    var div = document.createElement("div");
    div.className = "ws-bubble" + (isUser ? " is-user" : "");
    div.textContent = text;
    feed.appendChild(div);
    feed.scrollTop = feed.scrollHeight;
  }

  async function runPluginTest(query) {
    var p = state.plugins.find(function (x) { return x.id === state.selectedId; });
    if (!p) return;
    appendTestMsg(query || (p.handle + " bağlantı testi"), true);
    try {
      var res = await fetch("/api/plugins/test", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ plugin_id: p.id, query: query || "" })
      });
      var data = await res.json();
      var prefix = data.ok ? "Başarılı" : "Uyarı";
      appendTestMsg(prefix + " (" + (data.latency_ms || 0) + " ms): " + (data.detail || ""), false);
    } catch (_e) {
      appendTestMsg("Test isteği gönderilemedi.", false);
    }
  }

  async function init() {
    state.enabledMap = loadEnabledMap();
    try {
      var res = await fetch("/api/plugins/status");
      if (res.ok) {
        var data = await res.json();
        state.plugins = data.plugins || [];
      }
    } catch (_e) { /* noop */ }
    renderGrid();
    renderDetail();

    var grid = document.getElementById("plugCardGrid");
    if (grid) {
      grid.addEventListener("click", function (e) {
        var tog = e.target.closest("[data-toggle-id]");
        if (tog) {
          e.stopPropagation();
          var tid = tog.getAttribute("data-toggle-id");
          var target = state.plugins.find(function (x) { return x.id === tid; });
          if (target) {
            state.enabledMap[tid] = !isPluginEnabled(target);
            saveEnabledMap();
            renderGrid();
            renderDetail();
          }
          return;
        }
        var card = e.target.closest("[data-plugin-id]");
        if (card) {
          state.selectedId = card.getAttribute("data-plugin-id");
          renderGrid();
          renderDetail();
        }
      });
    }

    var catList = document.getElementById("plugCatList");
    if (catList) {
      catList.addEventListener("click", function (e) {
        var btn = e.target.closest("[data-cat]");
        if (!btn) return;
        catList.querySelectorAll(".ws-nav-item").forEach(function (el) { el.classList.remove("is-active"); });
        btn.classList.add("is-active");
        state.category = btn.getAttribute("data-cat");
        var bc = document.getElementById("plugBreadcrumb");
        if (bc) bc.textContent = state.category;
        renderGrid();
      });
    }

    var pills = document.getElementById("plugFilterPills");
    if (pills) {
      pills.addEventListener("click", function (e) {
        var btn = e.target.closest("[data-pill]");
        if (!btn) return;
        pills.querySelectorAll(".ws-tag").forEach(function (el) { el.classList.remove("is-active"); });
        btn.classList.add("is-active");
        state.pill = btn.getAttribute("data-pill");
        renderGrid();
      });
    }

    var search = document.getElementById("plugSearchInput");
    if (search) {
      search.addEventListener("input", function () {
        state.query = search.value || "";
        renderGrid();
      });
    }

    var layoutSeg = document.getElementById("plugLayoutSeg");
    if (layoutSeg) {
      layoutSeg.addEventListener("click", function (e) {
        var btn = e.target.closest("[data-layout]");
        if (!btn) return;
        layoutSeg.querySelectorAll("button").forEach(function (b) { b.classList.remove("is-active"); });
        btn.classList.add("is-active");
        if (grid) grid.classList.toggle("is-list", btn.getAttribute("data-layout") === "list");
      });
    }

    var examples = document.getElementById("plugExamples");
    if (examples) {
      examples.addEventListener("click", function (e) {
        var chip = e.target.closest("[data-test-query]");
        if (!chip) return;
        runPluginTest(chip.getAttribute("data-test-query"));
      });
    }

    var testBtn = document.getElementById("plugTestConnBtn");
    if (testBtn) testBtn.addEventListener("click", function () { runPluginTest(""); });

    var form = document.getElementById("plugQuickTestForm");
    if (form) {
      form.addEventListener("submit", function (e) {
        e.preventDefault();
        var inp = document.getElementById("plugQuickTestInput");
        if (!inp || !inp.value.trim()) return;
        var q = inp.value.trim();
        inp.value = "";
        runPluginTest(q);
      });
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
