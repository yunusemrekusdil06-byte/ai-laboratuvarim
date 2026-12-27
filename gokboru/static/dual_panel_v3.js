/* Gökbörü AI — Çift Modlu Sağ Panel v3 (Faz 108)
 * "Çalışma Masası / Masa Modu" kavramını kaldırır:
 *   - Genel Modu      -> Akademik Stüdyo (Notlar & Podcast, Raporlar, Sınav, Kavram Ağı, Kartlar)
 *   - Geliştirme Modu -> Geliştirici Kokpiti (Antigravity / AI Studio tarzı canlı sandboxed
 *                        HTML önizleme + kod editörü + durum çubuğu)
 * Güvenlik: iframe kesinlikle yalnızca sandbox="allow-scripts" kullanır (allow-same-origin YOK).
 */
(function (global) {
  "use strict";

  var DEFAULT_PREVIEW_HTML =
    "<!DOCTYPE html><html lang='tr'><head><meta charset='utf-8'/>" +
    "<style>body{margin:0;min-height:100vh;background:#0a0a0b;color:#f4f4f5;font-family:system-ui,-apple-system,sans-serif;display:flex;align-items:center;justify-content:center;padding:24px;box-sizing:border-box}" +
    ".card{max-width:340px;width:100%;background:#161618;border:1px solid rgba(255,255,255,.08);border-radius:16px;padding:20px}" +
    "h1{margin:0 0 8px;font-size:16px;font-weight:600}p{margin:0;font-size:13px;color:#a1a1aa;line-height:1.55}" +
    ".pill{display:inline-block;margin-top:14px;padding:6px 12px;border-radius:999px;background:#f4f4f5;color:#09090b;font-size:12px;font-weight:600}</style>" +
    "</head><body><div class='card'><h1>Geliştirici Kokpiti Hazır</h1>" +
    "<p>Sohbette üretilen HTML/CSS/JS arayüzleri burada izole sandbox içinde canlı önizlenir.</p>" +
    "<span class='pill'>Sandbox: allow-scripts</span></div></body></html>";

  var activeDevTab = "preview";
  var activeViewport = "desktop";
  var currentCode = DEFAULT_PREVIEW_HTML;
  var currentTitle = "Canlı Önizleme";

  function iconSvg(name, size) {
    if (global.GokboruIconsV3 && typeof global.GokboruIconsV3.svg === "function") {
      return global.GokboruIconsV3.svg(name, { size: size || 15 });
    }
    return "";
  }

  function currentMode() {
    if (global.GokboruModeV3 && typeof global.GokboruModeV3.getMode === "function") {
      return global.GokboruModeV3.getMode();
    }
    return "genel";
  }

  // The page explicitly chooses its drawer owner. V3 remains available for
  // legacy pages, but may never mount into a V4-owned developer panel.
  function legacyDrawer() {
    var drawer = document.getElementById("workspaceDrawer");
    if (!drawer || drawer.getAttribute("data-panel-controller") === "glass-v4" ||
        drawer.getAttribute("data-gb-v4") === "1") return null;
    return drawer;
  }

  function ensureDevContainer() {
    var drawer = legacyDrawer();
    if (!drawer) return null;
    var host = document.getElementById("gbDevCockpitHostV3");
    if (host) return host;

    host = document.createElement("div");
    host.id = "gbDevCockpitHostV3";
    host.className = "hidden gb-dev-cockpit-v3";
    host.innerHTML =
      '<div class="gb-dev-toolbar-v3">' +
        '<div class="gb-dev-seg-v3" role="tablist">' +
          '<button type="button" class="gb-dev-tab-v3 is-active" data-devtab="preview" role="tab">' + iconSvg("play", 13) + "<span>Önizleme</span></button>" +
          '<button type="button" class="gb-dev-tab-v3" data-devtab="code" role="tab">' + iconSvg("code", 13) + "<span>Kod</span></button>" +
          '<button type="button" class="gb-dev-tab-v3" data-devtab="status" role="tab">' + iconSvg("terminal", 13) + "<span>Durum</span></button>" +
        "</div>" +
        '<div class="gb-dev-actions-v3">' +
          '<button type="button" id="gbDevVpToggleV3" class="gb-dev-act-btn-v3" title="Görünüm Değiştir">Masaüstü</button>' +
          '<button type="button" id="gbDevRefreshBtnV3" class="gb-dev-act-btn-v3" title="Yenile">' + iconSvg("refresh", 14) + "</button>" +
        "</div>" +
      "</div>" +

      '<div id="gbDevPanePreview" class="gb-dev-pane-v3">' +
        '<div id="gbDevFrameWrap" class="gb-dev-frame-wrap-v3">' +
          '<iframe id="gbDevPreviewFrame" class="gb-dev-iframe-v3" sandbox="allow-scripts" referrerpolicy="no-referrer" title="Geliştirici Kokpiti Canlı Önizleme"></iframe>' +
        "</div>" +
      "</div>" +

      '<div id="gbDevPaneCode" class="hidden gb-dev-pane-v3 gb-dev-code-pane-v3">' +
        '<textarea id="gbDevCodeEditor" class="gb-dev-editor-v3" spellcheck="false" aria-label="HTML Kodu"></textarea>' +
        '<div class="gb-dev-code-bar-v3">' +
          '<button type="button" id="gbDevApplyCodeBtn" class="gb-dev-primary-btn-v3">Önizlemeye Uygula</button>' +
          '<button type="button" id="gbDevCopyCodeBtn" class="gb-dev-act-btn-v3">' + iconSvg("copy", 14) + "<span>Kopyala</span></button>" +
        "</div>" +
      "</div>" +

      '<div id="gbDevPaneStatus" class="hidden gb-dev-pane-v3 gb-dev-status-pane-v3">' +
        '<div class="gb-dev-stat-card-v3"><span>Aktif Çalışma Modu</span><strong>Geliştirme (Kokpit)</strong></div>' +
        '<div class="gb-dev-stat-card-v3"><span>Önizleme Sandbox Kuralı</span><strong>allow-scripts (İzole)</strong></div>' +
        '<div class="gb-dev-stat-card-v3"><span>Aktif Belge</span><strong id="gbDevDocTitleV3">Canlı Önizleme</strong></div>' +
      "</div>";

    drawer.appendChild(host);

    var tabs = host.querySelectorAll(".gb-dev-tab-v3");
    for (var i = 0; i < tabs.length; i++) {
      tabs[i].addEventListener("click", function (ev) {
        switchDevTab(ev.currentTarget.getAttribute("data-devtab"));
      });
    }

    var vpBtn = document.getElementById("gbDevVpToggleV3");
    if (vpBtn) vpBtn.addEventListener("click", function () {
      activeViewport = activeViewport === "desktop" ? "mobile" : "desktop";
      vpBtn.textContent = activeViewport === "desktop" ? "Masaüstü" : "Mobil 390px";
      var wrap = document.getElementById("gbDevFrameWrap");
      if (wrap) wrap.classList.toggle("is-mobile", activeViewport === "mobile");
    });

    var refBtn = document.getElementById("gbDevRefreshBtnV3");
    if (refBtn) refBtn.addEventListener("click", function () { renderPreview(currentCode); });

    var applyBtn = document.getElementById("gbDevApplyCodeBtn");
    if (applyBtn) applyBtn.addEventListener("click", function () {
      var ed = document.getElementById("gbDevCodeEditor");
      if (ed) currentCode = ed.value;
      renderPreview(currentCode);
      switchDevTab("preview");
    });

    var copyBtn = document.getElementById("gbDevCopyCodeBtn");
    if (copyBtn) copyBtn.addEventListener("click", function () {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(currentCode).catch(function () {});
      }
    });

    var edInit = document.getElementById("gbDevCodeEditor");
    if (edInit) edInit.value = currentCode;
    renderPreview(currentCode);
    return host;
  }

  function renderPreview(htmlStr) {
    var frame = document.getElementById("gbDevPreviewFrame");
    if (!frame) return;
    frame.setAttribute("sandbox", "allow-scripts");
    frame.srcdoc = String(htmlStr || DEFAULT_PREVIEW_HTML);
  }

  function switchDevTab(tab) {
    activeDevTab = tab || "preview";
    var host = document.getElementById("gbDevCockpitHostV3");
    if (!host) return;
    var tabs = host.querySelectorAll(".gb-dev-tab-v3");
    for (var i = 0; i < tabs.length; i++) {
      tabs[i].classList.toggle("is-active", tabs[i].getAttribute("data-devtab") === activeDevTab);
    }
    var pPrev = document.getElementById("gbDevPanePreview");
    var pCode = document.getElementById("gbDevPaneCode");
    var pStat = document.getElementById("gbDevPaneStatus");
    if (pPrev) pPrev.classList.toggle("hidden", activeDevTab !== "preview");
    if (pCode) pCode.classList.toggle("hidden", activeDevTab !== "code");
    if (pStat) pStat.classList.toggle("hidden", activeDevTab !== "status");
  }

  function syncPanelMode(mode) {
    var m = mode || currentMode();
    var drawer = legacyDrawer();
    if (!drawer) return;
    drawer.classList.add("gb-dual-drawer-v3");

    var isDev = m === "gelistirme";
    var titleEl = drawer.querySelector(".gb-drawer-title-v3, .font-display");
    if (titleEl) {
      titleEl.className = "gb-drawer-title-v3";
      titleEl.innerHTML =
        iconSvg(isDev ? "code" : "layers", 16) +
        "<span>" + (isDev ? "Geliştirici Kokpiti" : "Akademik Stüdyo") + "</span>";
    }

    var wsTabsBar = document.getElementById("wsTab_notes") && document.getElementById("wsTab_notes").parentNode;
    var wsContent = document.getElementById("workspaceContent");
    var devHost = ensureDevContainer();

    if (wsTabsBar) wsTabsBar.classList.toggle("hidden", isDev);
    if (wsContent) wsContent.classList.toggle("hidden", isDev);
    if (devHost) devHost.classList.toggle("hidden", !isDev);
  }

  function loadCode(htmlStr, title) {
    if (!legacyDrawer()) return false;
    currentCode = String(htmlStr || DEFAULT_PREVIEW_HTML);
    currentTitle = String(title || "Canlı Önizleme");
    ensureDevContainer();
    var ed = document.getElementById("gbDevCodeEditor");
    if (ed) ed.value = currentCode;
    var ttl = document.getElementById("gbDevDocTitleV3");
    if (ttl) ttl.textContent = currentTitle;
    renderPreview(currentCode);
    if (global.GokboruModeV3 && typeof global.GokboruModeV3.setMode === "function") {
      global.GokboruModeV3.setMode("gelistirme");
    }
    if (typeof global.toggleWorkspace === "function") {
      global.toggleWorkspace(true);
    }
    switchDevTab("preview");
    return true;
  }

  global.GokboruDualPanelV3 = {
    syncMode: syncPanelMode,
    switchDevTab: switchDevTab,
    loadCode: loadCode
  };

  if (typeof document !== "undefined") {
    var boot = function () {
      syncPanelMode(currentMode());
      global.addEventListener("gokboru:mode-change", function (ev) {
        syncPanelMode(ev && ev.detail && ev.detail.mode);
      });
    };
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", boot);
    } else {
      boot();
    }
  }
})(typeof window !== "undefined" ? window : globalThis);
