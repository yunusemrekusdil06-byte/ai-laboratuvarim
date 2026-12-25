/* Gökbörü AI — Kimi/Gemini Çerçevesiz Mat Siyah Sol Menü v3 (Faz 107)
 * - #sidebar'ı çerçevesiz saf OLED #000000 yüzeyine taşır.
 * - "Çalışma Masası" etiketini aktif moda göre "Akademik Stüdyo" / "Geliştirici Kokpiti" yapar.
 * - Arama kutusuna monokrom SVG büyüteç ikonu ekler, tüm ham sembolleri SVG'ye çevirir.
 * - Mevcut #notebookList, #chatList, #chatSearchInput ve tüm onclick işlevlerini korur.
 */
(function (global) {
  "use strict";

  function iconSvg(name, size) {
    if (global.GokboruIconsV3 && typeof global.GokboruIconsV3.svg === "function") {
      return global.GokboruIconsV3.svg(name, { size: size || 16 });
    }
    return "";
  }

  function currentMode() {
    if (global.GokboruModeV3 && typeof global.GokboruModeV3.getMode === "function") {
      return global.GokboruModeV3.getMode();
    }
    return "genel";
  }

  function syncSidebarWorkspaceLabel(mode) {
    var m = mode || currentMode();
    var btn = document.getElementById("gbSidebarStudioBtnV3");
    if (!btn) return;
    var isDev = m === "gelistirme";
    var titleEl = btn.querySelector(".gb-sb-studio-title");
    var icoEl = btn.querySelector(".gb-sb-studio-ico");
    if (titleEl) titleEl.textContent = isDev ? "Geliştirici Kokpiti" : "Akademik Stüdyo";
    if (icoEl) icoEl.innerHTML = iconSvg(isDev ? "code" : "layers", 16);
    btn.setAttribute("title", isDev ? "Geliştirici Kokpitini Aç" : "Akademik Stüdyoyu Aç");
  }

  function upgradeSearchInput() {
    var input = document.getElementById("chatSearchInput");
    if (!input || input.getAttribute("data-gb-search-v3") === "1") return;
    input.setAttribute("data-gb-search-v3", "1");
    var parent = input.parentNode;
    if (!parent) return;

    var wrap = document.createElement("div");
    wrap.className = "gb-sb-search-wrap-v3";
    parent.insertBefore(wrap, input);

    var ico = document.createElement("span");
    ico.className = "gb-sb-search-ico-v3";
    ico.innerHTML = iconSvg("search", 15);
    wrap.appendChild(ico);
    wrap.appendChild(input);
  }

  function upgradeSidebarButtons() {
    var sidebar = document.getElementById("sidebar");
    if (!sidebar || sidebar.getAttribute("data-gb-sidebar-v3") === "1") return;
    sidebar.setAttribute("data-gb-sidebar-v3", "1");
    sidebar.classList.add("gb-sidebar-v3");

    var buttons = sidebar.querySelectorAll("button");
    for (var i = 0; i < buttons.length; i++) {
      var btn = buttons[i];
      var oc = btn.getAttribute("onclick") || "";
      var txt = (btn.textContent || "").trim();

      /* 1. "Çalışma Masası" -> Dinamik "Akademik Stüdyo" / "Geliştirici Kokpiti" */
      if (oc.indexOf("toggleWorkspace(true)") !== -1 || txt.indexOf("Çalışma Masası") !== -1) {
        btn.id = "gbSidebarStudioBtnV3";
        btn.className = "gb-sb-primary-v3";
        var isDev = currentMode() === "gelistirme";
        btn.innerHTML =
          '<span class="gb-sb-row-left">' +
            '<span class="gb-sb-studio-ico">' + iconSvg(isDev ? "code" : "layers", 16) + "</span>" +
            '<span class="gb-sb-studio-title">' + (isDev ? "Geliştirici Kokpiti" : "Akademik Stüdyo") + "</span>" +
          "</span>" +
          '<span class="gb-sb-row-chev">' + iconSvg("externalLink", 14) + "</span>";
        continue;
      }

      /* 2. "Kişisel Hafıza" -> Monokrom brain SVG + mevcut #memoryCountBadge */
      if (oc.indexOf("openSettingsModal('memories')") !== -1) {
        var badge = document.getElementById("memoryCountBadge");
        var countText = badge ? badge.textContent : "0";
        btn.className = "gb-sb-item-v3";
        btn.innerHTML =
          '<span class="gb-sb-row-left">' +
            iconSvg("brain", 16) +
            "<span>Kişisel Hafıza</span>" +
          "</span>" +
          '<span id="memoryCountBadge" class="gb-sb-badge-v3">' + countText + "</span>";
        continue;
      }

      /* 3. "Not Defteri" -> Monokrom book SVG */
      if (oc.indexOf("openWorkspace('notes')") !== -1) {
        btn.className = "gb-sb-item-v3";
        btn.innerHTML =
          '<span class="gb-sb-row-left">' +
            iconSvg("book", 16) +
            "<span>Not Defteri</span>" +
          "</span>";
        continue;
      }

      /* 4. "Yönetici Beta Raporu" -> Monokrom bolt SVG */
      if (btn.id === "sidebarAdminReportBtn") {
        btn.classList.add("gb-sb-item-v3");
        var sp = btn.querySelector("span");
        if (sp) sp.innerHTML = iconSvg("bolt", 15) + "<span>Yönetici Beta Raporu</span>";
      }
    }

    upgradeSearchInput();
    syncSidebarWorkspaceLabel(currentMode());
  }

  global.GokboruSidebarV3 = {
    upgrade: upgradeSidebarButtons,
    syncMode: syncSidebarWorkspaceLabel
  };

  if (typeof document !== "undefined") {
    var boot = function () {
      upgradeSidebarButtons();
      global.addEventListener("gokboru:mode-change", function (ev) {
        syncSidebarWorkspaceLabel(ev && ev.detail && ev.detail.mode);
      });
    };
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", boot);
    } else {
      boot();
    }
  }
})(typeof window !== "undefined" ? window : globalThis);
