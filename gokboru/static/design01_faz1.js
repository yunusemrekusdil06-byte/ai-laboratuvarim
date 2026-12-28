/* ==========================================================================
   Gökbörü AI — DESIGN-01 Faz 1 (v2): Saf OLED + Tam Açık Tema Kontrolcüsü
   - Tek telif satırı (#gbMainFooterV4 varsa ikinci kez eklemez)
   - data-theme="light" / "dark" logo ve tema senkronizasyonu
   - Sıkı kırpılmış büyük metalik G amblemi (design01_g_emblem.webp)
   - Tekil toast koruması (aynı uyarı üst üste 4 kez binmez)
   ========================================================================== */
(function (global) {
  "use strict";

  var COPYRIGHT_TEXT = "Yunus Emre Kuşdil \u00b7 \u00a9 2026 Gökbörü AI \u00b7 Tüm hakları saklıdır.";
  var WELCOME_TITLE = "Bugün ne yapıyoruz?";
  var EMBLEM_SRC = "/static/splash_assets/design01_g_emblem.webp";

  var SVG = {
    search: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>',
    notebook: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="M8 13h8"/><path d="M8 17h5"/></svg>',
    library: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5V5"/><path d="M9 19.5V5"/><path d="M14 5l4 14.5"/><path d="M3 19.5h18"/></svg>',
    plugins: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M19.4 14.9A2 2 0 0 0 18 11.5h-1V8a2 2 0 0 0-2-2h-3.5V5a2 2 0 1 0-4 0v1H4a2 2 0 0 0-2 2v3.5h1a2 2 0 1 1 0 4H2V19a2 2 0 0 0 2 2h3.5v-1a2 2 0 1 1 4 0v1H15a2 2 0 0 0 2-2v-3.5h1a2 2 0 0 0 1.4-.6z"/></svg>',
    economy: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v6c0 1.66 3.58 3 8 3s8-1.34 8-3V5"/><path d="M4 11v6c0 1.66 3.58 3 8 3s8-1.34 8-3v-6"/></svg>',
    globe: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M3.6 9h16.8"/><path d="M3.6 15h16.8"/><path d="M12 3a14 14 0 0 1 0 18"/><path d="M12 3a14 14 0 0 0 0 18"/></svg>',
    code: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><polyline points="8 6 2 12 8 18"/><polyline points="16 6 22 12 16 18"/><line x1="14" y1="4" x2="10" y2="20"/></svg>',
    settings: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h.08a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51h.08a1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v.08a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>',
    photo: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="8.5" cy="10" r="1.5"/><path d="m21 15-5-5L6 20"/></svg>',
    camera: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M4 8a2 2 0 0 1 2-2h2l1.5-2h5L16 6h2a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8z"/><circle cx="12" cy="12.5" r="3.2"/></svg>',
    folder: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"/></svg>',
    drive: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M8.5 3.5h7l6 10.5-3.5 6h-12l-3.5-6 6-10.5z"/><path d="M8.5 3.5 15 14"/><path d="M2.5 14h19"/></svg>',
    doc: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="M8 13h8"/><path d="M8 17h6"/></svg>',
    menu: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><line x1="4" y1="7" x2="20" y2="7"/><line x1="4" y1="12" x2="20" y2="12"/><line x1="4" y1="17" x2="20" y2="17"/></svg>'
  };

  function isLightTheme() {
    var attr = document.documentElement.getAttribute("data-theme");
    if (attr === "light") return true;
    return document.documentElement.classList.contains("light-theme") ||
      (document.body && document.body.classList.contains("light-theme"));
  }

  function getLogoSrc() {
    return isLightTheme() ? "/static/splash_assets/logo_header_light.webp" : "/static/splash_assets/logo_header.webp";
  }

  function getActiveMode() {
    if (global.GokboruModeV3 && typeof global.GokboruModeV3.getMode === "function") {
      return global.GokboruModeV3.getMode();
    }
    try {
      return global.localStorage.getItem("gb_workspace_mode_v3") || "genel";
    } catch (_e) {
      return "genel";
    }
  }

  function syncModeButtons(mode) {
    var active = mode || getActiveMode();
    var genelBtn = document.getElementById("d01ModeGenel");
    var devBtn = document.getElementById("d01ModeDev");
    if (genelBtn) genelBtn.classList.toggle("is-active", active !== "gelistirme");
    if (devBtn) devBtn.classList.toggle("is-active", active === "gelistirme");
  }

  function setupCleanHeader() {
    var header = document.querySelector("header");
    if (!header || header.getAttribute("data-d01-header") === "1") return;
    header.setAttribute("data-d01-header", "1");

    var leftGroup = header.firstElementChild;
    if (leftGroup && !header.querySelector(".d01-brand-link")) {
      var brand = document.createElement("a");
      brand.href = "/";
      brand.className = "d01-brand-link";
      brand.setAttribute("aria-label", "Gökbörü Ana Sayfa");
      brand.innerHTML = '<img src="' + getLogoSrc() + '" alt="GÖKBÖRÜ" class="d01-brand-logo" />';
      leftGroup.appendChild(brand);
    }

    var rightGroup = header.lastElementChild;
    if (rightGroup && !document.getElementById("d01DesktopMenuBtn")) {
      var menuBtn = document.createElement("button");
      menuBtn.id = "d01DesktopMenuBtn";
      menuBtn.type = "button";
      menuBtn.className = "d01-header-menu-btn";
      menuBtn.title = "Menüyü Aç / Kapat";
      menuBtn.setAttribute("aria-label", "Menüyü Aç / Kapat");
      menuBtn.innerHTML = SVG.menu;
      menuBtn.addEventListener("click", function () {
        var sb = document.getElementById("sidebar");
        if (sb) sb.classList.toggle("hidden");
      });
      rightGroup.appendChild(menuBtn);
    }
  }

  function setupCleanSidebar() {
    var sb = document.getElementById("sidebar");
    if (!sb || sb.getAttribute("data-d01-sidebar") === "1") return;
    sb.setAttribute("data-d01-sidebar", "1");

    var searchInput = document.getElementById("chatSearchInput");
    var chatList = document.getElementById("chatList");
    var notebookList = document.getElementById("notebookList");
    var adminBtn = document.getElementById("sidebarAdminReportBtn");

    if (searchInput) searchInput.setAttribute("placeholder", "Ara...");

    var shell = document.createElement("div");
    shell.className = "d01-sb-shell";

    var searchBox = document.createElement("div");
    searchBox.className = "d01-sb-search-box";
    searchBox.innerHTML = SVG.search;
    if (searchInput) searchBox.appendChild(searchInput);
    shell.appendChild(searchBox);

    var scrollArea = document.createElement("div");
    scrollArea.className = "d01-sb-scroll";

    var nav = document.createElement("nav");
    nav.className = "d01-sb-nav";
    nav.setAttribute("aria-label", "Çalışma Alanları");
    nav.innerHTML =
      '<a href="/not-defteri" class="d01-sb-item" id="d01NavNotebook">' +
        '<span class="d01-sb-item-left">' + SVG.notebook + '<span>Not Defteri</span></span>' +
      '</a>' +
      '<button type="button" class="d01-sb-item" id="d01NavLibrary">' +
        '<span class="d01-sb-item-left">' + SVG.library + '<span>Kitaplık</span></span>' +
      '</button>' +
      '<a href="/eklentiler" class="d01-sb-item" id="d01NavPlugins">' +
        '<span class="d01-sb-item-left">' + SVG.plugins + '<span>Eklentiler</span></span>' +
      '</a>' +
      '<a href="/veri-ekonomi" class="d01-sb-item" id="d01NavEconomy">' +
        '<span class="d01-sb-item-left">' + SVG.economy + '<span>Veri ve Ekonomi</span></span>' +
      '</a>';
    scrollArea.appendChild(nav);

    var modeBlock = document.createElement("div");
    modeBlock.className = "d01-sb-mode-block";
    modeBlock.innerHTML =
      '<div class="d01-sb-section-label">MOD</div>' +
      '<button type="button" class="d01-sb-item" id="d01ModeGenel">' +
        '<span class="d01-sb-item-left">' + SVG.globe + '<span>Genel Mod</span></span>' +
        '<span class="d01-sb-check">\u2713</span>' +
      '</button>' +
      '<button type="button" class="d01-sb-item" id="d01ModeDev">' +
        '<span class="d01-sb-item-left">' + SVG.code + '<span>Geliştirici Mod</span></span>' +
        '<span class="d01-sb-check">\u2713</span>' +
      '</button>';
    scrollArea.appendChild(modeBlock);

    var chatsBlock = document.createElement("div");
    chatsBlock.className = "d01-sb-chats-block";
    var chatsTitle = document.createElement("div");
    chatsTitle.className = "d01-sb-section-label";
    chatsTitle.id = "chatsSectionTitle";
    chatsTitle.textContent = "SON SOHBETLER";
    chatsBlock.appendChild(chatsTitle);
    if (chatList) chatsBlock.appendChild(chatList);
    if (notebookList) {
      notebookList.classList.add("hidden");
      chatsBlock.appendChild(notebookList);
    }
    if (adminBtn) chatsBlock.appendChild(adminBtn);
    scrollArea.appendChild(chatsBlock);
    shell.appendChild(scrollArea);

    var footer = document.createElement("div");
    footer.className = "d01-sb-footer";
    footer.innerHTML =
      '<button type="button" class="d01-sb-item" id="d01NavSettings">' +
        '<span class="d01-sb-item-left">' + SVG.settings + '<span>Ayarlar</span></span>' +
      '</button>';
    shell.appendChild(footer);

    sb.innerHTML = "";
    sb.appendChild(shell);

    var libBtn = document.getElementById("d01NavLibrary");
    if (libBtn) {
      libBtn.addEventListener("click", function () {
        if (typeof global.toggleSidebar === "function") global.toggleSidebar(false);
        if (typeof global.toggleWorkspace === "function") global.toggleWorkspace(true);
      });
    }

    var setBtn = document.getElementById("d01NavSettings");
    if (setBtn) {
      setBtn.addEventListener("click", function () {
        if (typeof global.openSettingsModal === "function") global.openSettingsModal("profile");
      });
    }

    var genelBtn = document.getElementById("d01ModeGenel");
    var devBtn = document.getElementById("d01ModeDev");
    if (genelBtn) {
      genelBtn.addEventListener("click", function () {
        if (global.GokboruModeV3 && typeof global.GokboruModeV3.setMode === "function") {
          global.GokboruModeV3.setMode("genel");
        }
        syncModeButtons("genel");
      });
    }
    if (devBtn) {
      devBtn.addEventListener("click", function () {
        if (global.GokboruModeV3 && typeof global.GokboruModeV3.setMode === "function") {
          global.GokboruModeV3.setMode("gelistirme");
        }
        syncModeButtons("gelistirme");
      });
    }

    global.addEventListener("gokboru:mode-change", function (e) {
      syncModeButtons(e && e.detail && e.detail.mode);
    });
    syncModeButtons();
  }

  function setupFiveRowPlusMenu() {
    var menu = document.getElementById("plusPopoverMenu");
    if (!menu) return;
    menu.classList.add("d01-plus-glass");
    menu.setAttribute("data-d01-plus", "1");

    var rows = [
      { id: "d01PlusPhoto", label: "Fotoğraflar", icon: SVG.photo, action: function () { if (typeof global.triggerPhotoUploadFromPlus === "function") global.triggerPhotoUploadFromPlus(); } },
      { id: "d01PlusCamera", label: "Kamera", icon: SVG.camera, action: function () { if (typeof global.openCameraSheet === "function") global.openCameraSheet(); } },
      { id: "d01PlusFiles", label: "Dosyalar", icon: SVG.folder, action: function () { if (typeof global.triggerFileUploadFromPlus === "function") global.triggerFileUploadFromPlus(); } },
      { id: "d01PlusDrive", label: "Drive", icon: SVG.drive, action: function () { if (typeof global.openGoogleDrivePicker === "function") global.openGoogleDrivePicker(); } },
      { id: "d01PlusDoc", label: "Doküman", icon: SVG.doc, action: function () { if (typeof global.triggerFileUploadFromPlus === "function") global.triggerFileUploadFromPlus(); } }
    ];

    menu.innerHTML = "";
    rows.forEach(function (item) {
      var btn = document.createElement("button");
      btn.type = "button";
      btn.id = item.id;
      btn.className = "d01-plus-row";
      btn.innerHTML = item.icon + "<span>" + item.label + "</span>";
      btn.addEventListener("click", function () {
        if (typeof global.closePlusMenu === "function") global.closePlusMenu();
        item.action();
      });
      menu.appendChild(btn);
    });
  }

  function setupComposerAndTier() {
    var row = document.getElementById("composerNormalRow");
    var box = document.getElementById("composerBox");
    var input = document.getElementById("messageInput");
    var uploadBtn = document.getElementById("uploadBtn");
    var micBtn = document.getElementById("micBtn");
    var sendBtn = document.getElementById("sendBtn");
    var tierWrap = document.getElementById("tierMenuWrapper");

    if (!row || !box || row.getAttribute("data-d01-composer") === "1") return;
    row.setAttribute("data-d01-composer", "1");
    row.classList.add("d01-composer-stack");

    if (input) {
      input.setAttribute("placeholder", "GÖKBÖRÜ'ye sor ya da detaylı analiz iste...");
    }

    var bar = document.createElement("div");
    bar.className = "d01-composer-bar";

    var left = document.createElement("div");
    left.className = "d01-composer-left";
    if (uploadBtn) left.appendChild(uploadBtn);
    if (tierWrap) left.appendChild(tierWrap);

    var right = document.createElement("div");
    right.className = "d01-composer-right";
    if (micBtn) right.appendChild(micBtn);
    if (sendBtn) right.appendChild(sendBtn);

    bar.appendChild(left);
    bar.appendChild(right);
    row.appendChild(bar);

    // Çift telif satırını önle: #gbMainFooterV4 zaten varsa ikinci kez ekleme
    var dup = document.getElementById("d01CopyrightLine");
    if (dup) dup.remove();
    if (box.parentNode && !document.getElementById("gbMainFooterV4")) {
      var copy = document.createElement("div");
      copy.id = "gbMainFooterV4";
      copy.className = "gb-main-footer-v4";
      copy.textContent = COPYRIGHT_TEXT;
      box.parentNode.appendChild(copy);
    }
  }

  function enforceWelcomeScreen() {
    var welcome = document.querySelector(".gb-welcome-v4");
    if (!welcome) return;
    var existingG = welcome.querySelector(".d01-welcome-g");
    var heading = welcome.querySelector("#welcomeGreeting");
    if (existingG && existingG.getAttribute("src") === EMBLEM_SRC && heading && heading.textContent === WELCOME_TITLE) return;

    welcome.innerHTML =
      '<img src="' + EMBLEM_SRC + '" alt="Gökbörü G" class="d01-welcome-g" decoding="async" draggable="false" />' +
      '<h1 id="welcomeGreeting" class="gb-welcome-heading-v4">' + WELCOME_TITLE + '</h1>';
  }

  function installToastDedupe() {
    if (typeof global.showToast !== "function" || global.showToast._d01Deduped) return;
    var orig = global.showToast;
    var lastMsg = "";
    var lastAt = 0;
    function wrapped(msg, type) {
      var now = Date.now();
      var key = String(msg || "");
      if (key && key === lastMsg && (now - lastAt) < 4000) return;
      lastMsg = key;
      lastAt = now;
      return orig.apply(this, arguments);
    }
    wrapped._d01Deduped = true;
    global.showToast = wrapped;
  }

  function observeWelcomeAndTheme() {
    var target = document.getElementById("messagesInner") || document.body;
    if (target && typeof MutationObserver !== "undefined") {
      var obs = new MutationObserver(function () {
        enforceWelcomeScreen();
      });
      obs.observe(target, { childList: true, subtree: true });
    }

    if (typeof MutationObserver !== "undefined") {
      var htmlObs = new MutationObserver(function () {
        var logo = document.querySelector(".d01-brand-logo");
        if (logo) logo.setAttribute("src", getLogoSrc());
      });
      htmlObs.observe(document.documentElement, { attributes: true, attributeFilter: ["class", "data-theme"] });
    }
  }

  function initDesign01Faz1() {
    if (!document.body) return;
    document.body.classList.add("d01-active");
    setupCleanHeader();
    setupCleanSidebar();
    setupComposerAndTier();
    setupFiveRowPlusMenu();
    enforceWelcomeScreen();
    installToastDedupe();
    observeWelcomeAndTheme();
  }

  function scheduleInit() {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", function () {
        setTimeout(initDesign01Faz1, 0);
      });
    } else {
      setTimeout(initDesign01Faz1, 0);
    }
  }

  global.GokboruDesign01Faz1 = {
    version: "2.0.0",
    init: initDesign01Faz1,
    enforceWelcomeScreen: enforceWelcomeScreen,
    setupFiveRowPlusMenu: setupFiveRowPlusMenu
  };

  scheduleInit();
})(window);
