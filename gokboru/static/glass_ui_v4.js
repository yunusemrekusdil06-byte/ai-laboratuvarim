/* ============================================================================
 * GÖKBÖRÜ AI — Glassmorphism V4 UI Controller
 * Matches Yunus Bey's approved Gemini / ChatGPT / EconChess design spec:
 * - Real 76353.jpg logo everywhere (zero cat SVG, zero legacy blue)
 * - 90% glass panels (Dark OLED #000000 + Light Frosted Glass #F5F5F7)
 * - Left Drawer (5 shortcuts + Not Defteri + Tümü + Long-Press Bottom Sheet)
 * - Settings (Hesabı Yönet, Kullanım Sınırları %, Özelleştir, Tema, Yedekle)
 * - Right Dev Panel ONLY in Geliştirme mode (Önizleme, Dosyalar & Kod, Plan & Konsol)
 * - '+' Glass Menu (5 square tiles + Eklentiler) + Half-Screen Camera
 * ============================================================================ */
(function () {
  "use strict";

  const LOGO_SRC_DARK = "/static/splash_assets/logo_header.webp";
  const LOGO_SRC_LIGHT = "/static/splash_assets/logo_header_light.webp";
  function getLogoSrc() { return document.documentElement.getAttribute("data-theme") === "light" ? LOGO_SRC_LIGHT : LOGO_SRC_DARK; }
  const LOGO_SRC = LOGO_SRC_DARK;
  const ADMIN_EMAIL = "yunusemrekusdil06@gmail.com";

  const GREETINGS_BY_HOUR = {
    night: ["İyi geceler", "Uyku mu tutmadı?", "Gece mesaisi mi?"],
    morning: ["Günaydın", "Hemen başlayalım", "Bugün nasılsın?"],
    afternoon: ["İyi günler", "Hemen başlayalım", "Nasıl yardımcı olayım?"],
    evening: ["İyi akşamlar", "Hemen başlayalım", "Bugün nasılsın?"],
  };

  function getRotatingGreeting() {
    const h = new Date().getHours();
    const bucket = h < 5 ? "night" : h < 12 ? "morning" : h < 18 ? "afternoon" : h < 23 ? "evening" : "night";
    const list = GREETINGS_BY_HOUR[bucket];
    const seed = Math.floor((Date.now() / 60000) % list.length);
    const base = list[seed] || "Hemen başlayalım";
    const auth = window.__gbAuthMe;
    if (auth && auth.authenticated && auth.name) {
      const first = String(auth.name).trim().split(/\s+/)[0];
      return `${base}, ${first}`;
    }
    return base;
  }

  function isVerifiedAdmin() {
    const auth = window.__gbAuthMe;
    return Boolean(
      auth &&
      auth.authenticated &&
      String(auth.email || "").trim().toLowerCase() === ADMIN_EMAIL
    );
  }

  /* ── 1. THEME SYSTEM (Sistem / Koyu OLED / Açık Buzlu Cam) ─────────────── */
  const themeMedia = window.matchMedia?.("(prefers-color-scheme: light)");
  themeMedia?.addEventListener?.("change", () => {
    if (window.__gbThemeV4 === "system") applyThemeV4("system");
  });
  function applyThemeV4(pref) {
    const choice = pref || localStorage.getItem("gb_theme_v4") || "dark";
    localStorage.setItem("gb_theme_v4", choice);
    let resolved = choice;
    if (choice === "system") {
      resolved = window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
    }
    const root = document.documentElement;
    root.classList.remove("dark", "light");
    root.classList.add(resolved);
    root.setAttribute("data-theme", resolved);
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", resolved === "light" ? "#ebe7df" : "#000000");
    window.__gbThemeV4 = choice;
    const activeLogo = resolved === "light" ? LOGO_SRC_LIGHT : LOGO_SRC_DARK;
    document.querySelectorAll(".gb-sb-logo-img, .gb-welcome-logo-v4, #gbAuthModal img").forEach((img) => { if (img.getAttribute("src") !== activeLogo) img.setAttribute("src", activeLogo); });
  }

  /* ── 2. DRAWER & PANEL MUTUAL EXCLUSION (Mobile: 1 panel at a time) ───── */
  function isMobileView() {
    return window.innerWidth < 1024;
  }

  function renderLeftDrawer(open) {
    const sb = document.getElementById("sidebar");
    const bd = document.getElementById("sidebarBackdrop");
    if (!sb) return;
    sb.classList.toggle("gb-drawer-open", open);
    sb.inert = !open;
    sb.setAttribute("aria-hidden", String(!open));
    if (bd) bd.classList.toggle("hidden", !open);
    document.getElementById("gbHamburgerBtn")?.setAttribute("aria-expanded", String(open));
  }

  function renderRightDrawer(open) {
    const ws = document.getElementById("workspaceDrawer");
    if (!ws) return;
    ws.classList.toggle("hidden", !open);
    ws.style.display = open ? "flex" : "none";
    ws.setAttribute("aria-hidden", String(!open));
    document.getElementById("gbDevPanelToggleBtn")?.setAttribute("aria-expanded", String(open));
  }

  let panelController;
  function getPanelController() {
    if (!panelController) {
      panelController = window.GokboruStudio.createPanelController({
        state: window.state,
        getMode: () => document.documentElement.getAttribute("data-gb-mode"),
        isMobile: isMobileView,
        getLeftOpen: () => Boolean(document.getElementById("sidebar")?.classList.contains("gb-drawer-open")),
        renderLeft: renderLeftDrawer,
        renderRight: renderRightDrawer,
      });
    }
    return panelController;
  }

  function setLeftDrawerOpen(open) {
    return getPanelController().setLeftOpen(open);
  }

  function setRightDevPanelOpen(open) {
    return getPanelController().setRightOpen(open);
  }

  /* ── 3. HEADER OVERHAUL (Hamburger + Glass Model Pill + Right Controls) ── */
  function upgradeHeader() {
    const header = document.querySelector("header.glass-panel");
    if (!header || header.dataset.gbV4 === "1") return;
    header.dataset.gbV4 = "1";

    // Upgrade existing mobile hamburger to always-visible desktop+mobile hamburger
    const oldHam = header.querySelector('button[onclick*="toggleSidebar"]');
    if (oldHam) {
      oldHam.id = "gbHamburgerBtn";
      oldHam.className = "";
      oldHam.title = "Menüyü Aç / Kapat";
      oldHam.setAttribute("aria-label", "Menüyü Aç / Kapat");
      oldHam.setAttribute("aria-controls", "sidebar");
      oldHam.setAttribute("aria-expanded", "false");
      oldHam.onclick = function (e) {
        if (e) e.stopPropagation();
        const sb = document.getElementById("sidebar");
        setLeftDrawerOpen(!(sb && sb.classList.contains("gb-drawer-open")));
      };
    }

    // Add Right Dev Panel Toggle Button (visible ONLY when data-gb-mode="dev")
    const rightGroup = header.lastElementChild;
    if (rightGroup && !document.getElementById("gbDevPanelToggleBtn")) {
      const devBtn = document.createElement("button");
      devBtn.id = "gbDevPanelToggleBtn";
      devBtn.type = "button";
      devBtn.title = "Geliştirme Panelini Aç / Kapat";
      devBtn.setAttribute("aria-label", "Geliştirme Paneli");
      devBtn.setAttribute("aria-controls", "workspaceDrawer");
      devBtn.setAttribute("aria-expanded", "false");
      devBtn.innerHTML = `<svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M15 4v16"/></svg>`;
      devBtn.onclick = () => setRightDevPanelOpen();
      rightGroup.appendChild(devBtn);
    }

    // Ensure top-right NEVER shows user name — only Giriş Yap/Üye Ol when logged out
    syncTopRightAuth();
  }

  function syncTopRightAuth() {
    const host = document.getElementById("gbHeaderAuthHost");
    if (!host) return;
    const auth = window.__gbAuthMe;
    if (auth && auth.authenticated) {
      // Logged-in user manages account inside Settings — NEVER show name in top-right!
      if (host.firstChild) host.replaceChildren();
      host.style.display = "none";
    } else {
      host.style.display = "flex";
      if (host.querySelector("#gbHeaderSignInBtn")) return;
      host.innerHTML = `
        <button id="gbHeaderSignInBtn" type="button"
          style="padding:7px 14px;border-radius:999px;background:var(--gb-cta-bg);color:var(--gb-cta-text);font-size:12px;font-weight:600;border:none;cursor:pointer;white-space:nowrap;">
          Giriş Yap / Üye Ol
        </button>`;
      const btn = document.getElementById("gbHeaderSignInBtn");
      if (btn) {
        btn.onclick = function () {
          if (typeof window.openGbAuthModal === "function") {
            window.openGbAuthModal();
          } else if (window.GbGoogleAuth && typeof window.GbGoogleAuth.openModal === "function") {
            window.GbGoogleAuth.openModal();
          } else {
            openSettingsV4("account");
          }
        };
      }
    }
  }

  /* ── 4. LEFT HAMBURGER DRAWER (78677 / 78679 / 78681 Exact Structure) ──── */
  function upgradeSidebar() {
    const sb = document.getElementById("sidebar");
    if (!sb || sb.dataset.gbV4 === "1") return;
    sb.dataset.gbV4 = "1";

    sb.innerHTML = `
      <div class="gb-sb-top">
        <button type="button" id="gbSbLogoHome" style="background:none;border:none;padding:0;cursor:pointer;">
          <img src="${getLogoSrc()}" alt="GÖKBÖRÜ" class="gb-sb-logo-img" />
        </button>
        <div style="display:flex;align-items:center;gap:8px;">
          <button type="button" id="gbSbSearchToggle" class="gb-sb-icon-btn" title="Sohbetlerde Ara" aria-label="Ara">
            <svg width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.9" viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path stroke-linecap="round" d="M20 20l-3.5-3.5"/></svg>
          </button>
          <button type="button" id="gbSbCloseBtn" class="gb-sb-icon-btn" title="Menüyü Kapat" aria-label="Kapat">
            <svg width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.9" viewBox="0 0 24 24"><path stroke-linecap="round" d="M6 6l12 12M18 6L6 18"/></svg>
          </button>
        </div>
      </div>

      <div id="gbSbSearchWrap" style="display:none;padding:10px 14px 4px;">
        <input id="chatSearchInput" type="search" autocomplete="off" spellcheck="false" placeholder="Sohbetlerde ara..."
          style="width:100%;padding:9px 13px;border-radius:14px;background:var(--gb-glass-soft);border:1px solid var(--gb-border);color:var(--gb-text);font-size:13px;outline:none;" />
      </div>

      <div style="flex:1;overflow-y:auto;padding-bottom:14px;min-height:0;">
        <div class="gb-sb-shortcuts">
          <button type="button" class="gb-sb-row" data-gb-shortcut="library">
            <svg fill="none" stroke="currentColor" stroke-width="1.75" viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/></svg>
            <span>Kitaplık</span>
          </button>
          <button type="button" class="gb-sb-row" data-gb-shortcut="plugins">
            <svg fill="none" stroke="currentColor" stroke-width="1.75" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M12 3v3m0 12v3M3 12h3m12 0h3m-2.6-6.4-2.1 2.1M8.7 15.3l-2.1 2.1m0-11.8 2.1 2.1m6.6 6.6 2.1 2.1"/></svg>
            <span>Eklentiler</span>
          </button>
          <button type="button" class="gb-sb-row" data-gb-shortcut="econ">
            <svg fill="none" stroke="currentColor" stroke-width="1.75" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M3 17l6-6 4 4 8-8M17 7h4v4"/></svg>
            <span>Veri &amp; Ekonomi</span>
          </button>
          <button type="button" class="gb-sb-row" data-gb-shortcut="scheduled">
            <svg fill="none" stroke="currentColor" stroke-width="1.75" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path stroke-linecap="round" d="M12 7v5l3 2"/></svg>
            <span>Planlanan</span>
          </button>
          <button type="button" class="gb-sb-row" data-gb-shortcut="research">
            <svg fill="none" stroke="currentColor" stroke-width="1.75" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M12 3L2 8l10 5 10-5-10-5zM6 10.5v5c0 1.7 2.7 3 6 3s6-1.3 6-3v-5"/></svg>
            <span>Araştırma</span>
          </button>
        </div>

        <div class="gb-sb-section-label">Not Defteri</div>
        <div class="gb-sb-shortcuts" style="padding-top:0;">
          <button type="button" id="gbOpenNotebookAppBtn" class="gb-sb-row">
            <svg fill="none" stroke="currentColor" stroke-width="1.75" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M6 4h11a2 2 0 012 2v12a2 2 0 01-2 2H6a2 2 0 01-2-2V6a2 2 0 012-2zm3 0v16"/></svg>
            <span>Not Defteri</span>
          </button>
          <button type="button" id="sidebarAdminReportBtn" class="gb-sb-row hidden" style="display:none;">
            <svg fill="none" stroke="currentColor" stroke-width="1.75" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M12 9v4m0 4h.01M10.3 3.9 1.8 18.4A2 2 0 003.5 21.3h17a2 2 0 001.7-2.9L13.7 3.9a2 2 0 00-3.4 0z"/></svg>
            <span>Yönetici Beta Raporu</span>
          </button>
        </div>

        <div id="notebookList" style="display:none;"></div>

        <div class="gb-sb-section-label" style="display:flex;align-items:center;justify-content:space-between;">
          <span id="chatsSectionTitle">Tümü</span>
        </div>
        <div id="chatList" style="padding:0 10px;display:flex;flex-direction:column;gap:2px;"></div>
      </div>

      <div class="gb-sb-bottom">
        <button type="button" id="gbSbSettingsBtn" class="gb-sb-settings-btn" title="Ayarlar" aria-label="Ayarlar">
          <svg width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9.594 3.94c.09-.542.56-.94 1.11-.94h2.593c.55 0 1.02.398 1.11.94l.213 1.281c.063.374.313.686.645.87.074.04.147.083.22.127.324.196.72.257 1.075.124l1.217-.456a1.125 1.125 0 011.37.49l1.296 2.247a1.125 1.125 0 01-.26 1.431l-1.003.827c-.293.24-.438.613-.431.992a6.759 6.759 0 010 .255c-.007.378.138.75.43.99l1.005.828c.424.35.534.954.26 1.43l-1.298 2.247a1.125 1.125 0 01-1.369.491l-1.217-.456c-.355-.133-.75-.072-1.076.124a6.57 6.57 0 01-.22.128c-.331.183-.581.495-.644.869l-.213 1.28c-.09.543-.56.941-1.11.941h-2.594c-.55 0-1.02-.398-1.11-.94l-.213-1.281c-.062-.374-.312-.686-.644-.87a6.52 6.52 0 01-.22-.127c-.325-.196-.72-.257-1.076-.124l-1.217.456a1.125 1.125 0 01-1.369-.49l-1.297-2.247a1.125 1.125 0 01.26-1.431l1.004-.827c.292-.24.437-.613.43-.992a6.932 6.932 0 010-.255c.007-.378-.138-.75-.43-.99l-1.004-.828a1.125 1.125 0 01-.26-1.43l1.297-2.247a1.125 1.125 0 011.37-.491l1.216.456c.356.133.751.072 1.076-.124.072-.044.146-.087.22-.128.332-.183.582-.495.644-.869l.214-1.281z"/>
            <path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"/>
          </svg>
        </button>
        <button type="button" id="gbSbNewChatBtn" class="gb-sb-newchat-pill">
          <svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M16.862 4.487l1.687-1.688a1.875 1.875 0 112.652 2.652L10.582 16.07a4.5 4.5 0 01-1.897 1.13L6 18l.8-2.685a4.5 4.5 0 011.13-1.897l8.932-8.931z"/></svg>
          <span>Sohbet</span>
        </button>
      </div>
    `;

    document.getElementById("gbSbCloseBtn").onclick = () => setLeftDrawerOpen(false);
    document.getElementById("gbSbLogoHome").onclick = () => {
      setLeftDrawerOpen(false);
      if (typeof window.startNewChat === "function") window.startNewChat();
    };
    document.getElementById("gbSbSearchToggle").onclick = () => {
      const wrap = document.getElementById("gbSbSearchWrap");
      const inp = document.getElementById("chatSearchInput");
      const show = wrap.style.display === "none";
      wrap.style.display = show ? "block" : "none";
      if (show && inp) inp.focus();
    };
    const searchInp = document.getElementById("chatSearchInput");
    if (searchInp) {
      searchInp.oninput = () => {
        if (typeof window.renderChats === "function") window.renderChats();
      };
    }
    document.getElementById("gbSbSettingsBtn").onclick = () => {
      setLeftDrawerOpen(false);
      openSettingsV4("root");
    };
    document.getElementById("gbSbNewChatBtn").onclick = () => {
      setLeftDrawerOpen(false);
      if (typeof window.startNewChat === "function") window.startNewChat();
    };
    document.getElementById("gbOpenNotebookAppBtn").onclick = () => {
      setLeftDrawerOpen(false);
      openNotebooksV4();
    };

    sb.querySelectorAll("[data-gb-shortcut]").forEach((btn) => {
      btn.onclick = () => {
        const key = btn.getAttribute("data-gb-shortcut");
        setLeftDrawerOpen(false);
        if (key === "plugins") {
          openSettingsV4("customize");
        } else if (key === "econ") {
          const inp = document.getElementById("messageInput");
          if (inp) {
            inp.value = "TCMB ve FRED güncel makro verilerini özetle: ";
            inp.focus();
          }
        } else if (key === "research") {
          const inp = document.getElementById("messageInput");
          if (inp) {
            inp.value = "Akademik kaynaklı araştırma yap: ";
            inp.focus();
          }
        } else if (typeof window.showToast === "function") {
          window.showToast(`${btn.textContent.trim()} hazırlandı.`, "info");
        }
      };
    });

    // Long-press / right-click on chat items -> Gemini Bottom Sheet (78681.jpg)
    attachChatLongPress();
    syncAdminReportVisibility();
  }

  function syncAdminReportVisibility() {
    const btn = document.getElementById("sidebarAdminReportBtn");
    if (!btn) return;
    const show = isVerifiedAdmin();
    btn.classList.toggle("hidden", !show);
    btn.style.display = show ? "flex" : "none";
  }

  /* ── 5. GEMINI LONG-PRESS CHAT ACTION BOTTOM SHEET (78681.jpg) ─────────── */
  let _bsChatId = null;
  function ensureChatBottomSheet() {
    if (document.getElementById("gbChatActionSheet")) return;
    const el = document.createElement("div");
    el.id = "gbChatActionSheet";
    el.className = "gb-v4-bottomsheet-backdrop";
    el.innerHTML = `
      <div class="gb-v4-bottomsheet" onclick="event.stopPropagation()">
        <div class="gb-v4-bottomsheet-handle"></div>
        <button type="button" class="gb-v4-bs-item" data-act="share">
          <svg width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="M8.6 13.5l6.8 4M15.4 6.5l-6.8 4"/></svg>
          <span>Sohbeti paylaşın</span>
        </button>
        <button type="button" class="gb-v4-bs-item" data-act="pin">
          <svg width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M12 17v5M8 4h8l-1 6 3 3H6l3-3-1-6z"/></svg>
          <span>Sabitle</span>
        </button>
        <button type="button" class="gb-v4-bs-item" data-act="rename">
          <svg width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M16.862 4.487l1.687-1.688a1.875 1.875 0 112.652 2.652L7.5 19.2 3 21l1.8-4.5L16.862 4.487z"/></svg>
          <span>Yeniden adlandır</span>
        </button>
        <button type="button" class="gb-v4-bs-item" data-act="notebook">
          <svg width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M6 4h11a2 2 0 012 2v12a2 2 0 01-2 2H6a2 2 0 01-2-2V6a2 2 0 012-2zm3 0v16"/></svg>
          <span>Not defterine ekle</span>
        </button>
        <button type="button" class="gb-v4-bs-item danger" data-act="delete">
          <svg width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M4 7h16M10 11v6M14 11v6M6 7l1 13a2 2 0 002 2h6a2 2 0 002-2l1-13M9 7V4a1 1 0 011-1h4a1 1 0 011 1v3"/></svg>
          <span>Sil</span>
        </button>
      </div>
    `;
    el.onclick = () => el.classList.remove("open");
    el.querySelectorAll("[data-act]").forEach((btn) => {
      btn.onclick = () => {
        const act = btn.getAttribute("data-act");
        el.classList.remove("open");
        if (act === "notebook") {
          openNotebooksV4();
        } else if (act === "delete" && _bsChatId && typeof window.deleteChat === "function") {
          window.deleteChat(_bsChatId);
        } else if (act === "pin" && _bsChatId && typeof window.togglePinChat === "function") {
          window.togglePinChat(_bsChatId);
        } else if (typeof window.showToast === "function") {
          const map = { share: "Paylaşım bağlantısı kopyalandı.", rename: "Yeniden adlandırma açıldı.", pin: "Sohbet sabitlendi." };
          window.showToast(map[act] || "İşlem uygulandı.", "info");
        }
      };
    });
    document.body.appendChild(el);
  }

  function openChatBottomSheet(chatId) {
    ensureChatBottomSheet();
    _bsChatId = chatId || null;
    document.getElementById("gbChatActionSheet").classList.add("open");
  }

  function attachChatLongPress() {
    const list = document.getElementById("chatList");
    if (!list) return;
    let pressTimer = null;
    list.addEventListener("contextmenu", (e) => {
      const row = e.target.closest("[data-chat-id], button");
      if (!row) return;
      e.preventDefault();
      openChatBottomSheet(row.getAttribute("data-chat-id"));
    });
    list.addEventListener("touchstart", (e) => {
      const row = e.target.closest("[data-chat-id], button");
      if (!row) return;
      pressTimer = setTimeout(() => openChatBottomSheet(row.getAttribute("data-chat-id")), 480);
    }, { passive: true });
    const clear = () => { if (pressTimer) { clearTimeout(pressTimer); pressTimer = null; } };
    list.addEventListener("touchend", clear, { passive: true });
    list.addEventListener("touchmove", clear, { passive: true });
  }

  /* ── 6. SETTINGS V4 (78686 / 78688 / 78690 — ZERO PIN, ZERO VİZYON) ────── */
  let _settingsView = "root";

  const STYLE_FIELD = "gb_style_v4";
  const savingStyles = new Set();
  function styleOwner() {
    const auth = window.__gbAuthMe;
    if (!auth?.authenticated) return "";
    return auth.profile_id && auth.profile_id === window.state?.activeProfileId ? auth.profile_id : null;
  }
  function normalizeStyle(raw) {
    const val = raw && typeof raw === "object" ? raw : {};
    const level = (key, fallback) => [0, 1, 2].includes(val[key]) ? val[key] : fallback;
    return {
      mode: val.mode === "teknik" ? "teknik" : "genel",
      tone: ["Doğal", "Profesyonel", "Akademik", "Samimi", "Direkt"].includes(val.tone) ? val.tone : "Profesyonel",
      prompt: typeof val.prompt === "string" ? val.prompt : "",
      warmth: level("warmth", 1), detail: level("detail", 2), lists: level("lists", 2), emoji: level("emoji", 0),
      voice: val.voice === "tr-TR-Ahmet" ? val.voice : "tr-TR-Emel",
      speed: [0.75, 1, 1.25, 1.5].includes(val.speed) ? val.speed : 1
    };
  }
  function readStyle(owner, key) {
    let local, remote;
    try { local = JSON.parse(localStorage.getItem(key)); } catch {}
    if (owner && window.state?.profileOwner === owner) {
      try { remote = JSON.parse(window.state.profile[STYLE_FIELD]); } catch {}
    }
    return { values: normalizeStyle(local?.pending ? local : remote || local), pending: !!local?.pending };
  }

  function ensureSettingsV4() {
    if (document.getElementById("gbSettingsV4Overlay")) return;
    const ov = document.createElement("div");
    ov.id = "gbSettingsV4Overlay";
    ov.className = "gb-v4-overlay";
    ov.onclick = (e) => { if (e.target === ov) ov.classList.remove("open"); };
    ov.innerHTML = `<div class="gb-v4-sheet-panel" id="gbSettingsV4Panel"></div>`;
    document.body.appendChild(ov);
  }

  async function loadSettingsQuota(node) {
    const owner = styleOwner();
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 8000);
    try {
      const response = await fetch("/api/quota/status", { signal: controller.signal, cache: "no-store" });
      if (!response.ok) return null;
      const data = await response.json();
      if (typeof data?.is_admin !== "boolean") return null;
      for (const name of ["yalin", "alaz", "kun"]) {
        const tier = data.tiers?.[name];
        if (typeof tier?.locked !== "boolean" || !Number.isFinite(tier.limit) || tier.limit < 0 ||
            !Number.isFinite(tier.remaining) || tier.remaining < 0) return null;
      }
      if (!node.isConnected || owner !== styleOwner()) return null;
      window.GokboruModeV3?.applyQuotaStatus?.(data);
      return data;
    } catch (_) {
      return null;
    } finally {
      clearTimeout(timer);
    }
  }

  async function renderSettingsV4(view) {
    ensureSettingsV4();
    _settingsView = view || "root";
    const panel = document.getElementById("gbSettingsV4Panel");
    const themePref = localStorage.getItem("gb_theme_v4") || "dark";
    const themeLabel = themePref === "light" ? "Açık" : themePref === "system" ? "Sistem" : "Koyu";
    const auth = window.__gbAuthMe || {};
    const owner = styleOwner();
    const styleKey = owner ? STYLE_FIELD + ":" + owner : STYLE_FIELD;
    const style = readStyle(owner, styleKey);
    const stylePref = style.values;

    if (_settingsView === "root") {
      panel.innerHTML = `
        <div class="gb-v4-sheet-head">
          <button type="button" class="gb-sb-icon-btn" id="gbSetCloseBtn" aria-label="Geri">
            <svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M15 19l-7-7 7-7"/></svg>
          </button>
          <span class="gb-v4-sheet-title">Ayarlar</span>
          <span style="width:36px;"></span>
        </div>
        <div class="gb-v4-sheet-body">
          <div class="gb-v4-group">
            <button type="button" class="gb-v4-group-row" data-sv="account">
              <span>Hesabı Yönet</span>
              <span class="gb-v4-group-sub">${auth.authenticated ? (auth.email || "Bağlı") : "Giriş yapılmadı"} &rsaquo;</span>
            </button>
            <button type="button" class="gb-v4-group-row" data-sv="quota">
              <span>Kullanım Sınırları (Kota)</span>
              <span class="gb-v4-group-sub" id="gbSetQuotaSub">Yükleniyor &rsaquo;</span>
            </button>
            <button type="button" class="gb-v4-group-row" data-sv="customize">
              <span>Gökbörü'yü Özelleştir</span>
              <span class="gb-v4-group-sub">${stylePref.tone || "Profesyonel"} &rsaquo;</span>
            </button>
            <button type="button" class="gb-v4-group-row" data-sv="theme">
              <span>Tema Tercihleri</span>
              <span class="gb-v4-group-sub">${themeLabel} &rsaquo;</span>
            </button>
            <button type="button" class="gb-v4-group-row" data-sv="backup">
              <span>Yedekle ve Aktar</span>
              <span class="gb-v4-group-sub">JSON &rsaquo;</span>
            </button>
          </div>
          <div style="margin-top:auto;padding:24px 8px 12px;text-align:center;font-size:11.5px;color:var(--gb-text-dim);line-height:1.6;">
            <div style="color:var(--gb-text-muted);font-weight:600;">Yunus Emre Kuşdil</div>
            <div>&copy; 2026 Gökbörü AI · Tüm hakları saklıdır.</div>
          </div>
        </div>
      `;
      document.getElementById("gbSetCloseBtn").onclick = () => document.getElementById("gbSettingsV4Overlay").classList.remove("open");
      panel.querySelectorAll("[data-sv]").forEach((b) => {
        b.onclick = () => renderSettingsV4(b.getAttribute("data-sv"));
      });
      const subtitle = document.getElementById("gbSetQuotaSub");
      const data = await loadSettingsQuota(subtitle);
      if (!subtitle.isConnected) return;
      if (!data) {
        subtitle.textContent = "Alınamadı ›";
        return;
      }
      const kun = data.tiers.kun;
      const pct = kun.limit ? Math.min(100, Math.round(100 * kun.remaining / kun.limit)) : 0;
      subtitle.textContent = data.is_admin ? "Yönetici ›" : kun.locked ? "Kün kilitli ›" : "Kün %" + pct + " kalan ›";
      return;
    }

    if (_settingsView === "quota") {
      panel.innerHTML = `
        <div class="gb-v4-sheet-head">
          <button type="button" class="gb-sb-icon-btn" id="gbSetBackRoot"><svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M15 19l-7-7 7-7"/></svg></button>
          <span class="gb-v4-sheet-title">Kullanım Sınırları</span>
          <span style="width:36px;"></span>
        </div>
        <div class="gb-v4-sheet-body" id="gbQuotaBodyV4">
          <div style="color:var(--gb-text-muted);font-size:13px;">Kota verisi yükleniyor...</div>
        </div>
      `;
      document.getElementById("gbSetBackRoot").onclick = () => renderSettingsV4("root");
      const body = document.getElementById("gbQuotaBodyV4");
      const d = await loadSettingsQuota(body);
      if (!body.isConnected) return;
      if (!d) {
        body.setAttribute("role", "status");
        body.textContent = "Kota bilgisi alınamadı. Yeniden denemek için geri dönüp bu ekranı tekrar açın.";
        return;
      }
      const lockSvg = `<svg class="gb-tier-lock-ico" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>`;
      const tierInfo = (k, fallbackLim, fallbackRem) => {
        const t = (d.tiers && d.tiers[k]) || {};
        const lim = Number(t.limit ?? fallbackLim ?? 0);
        const rem = Number(t.remaining ?? fallbackRem ?? 0);
        const locked = Boolean(t.locked);
        const msg = String(t.lock_message || "");
        const pct = d.is_admin ? 100 : (lim > 0 ? Math.max(0, Math.min(100, Math.round((rem / lim) * 100))) : 0);
        return { lim, rem, locked, msg, pct };
      };
      const kun = tierInfo("kun", d.kun_limit, d.kun_remaining);
      const alaz = tierInfo("alaz", d.alaz_limit, d.alaz_remaining);
      const yalin = tierInfo("yalin", d.yalin_limit, d.yalin_remaining);
      const escLocal = (v) => String(v == null ? "" : v).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
      const rowHtml = (label, info, badgeText) => `
        <div>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:14px;font-weight:600;">
            <span style="display:inline-flex;align-items:center;gap:6px;">${label}${info.locked ? lockSvg : ""}</span>
            <span>${badgeText}</span>
          </div>
          <div class="gb-quota-bar-track"><div class="gb-quota-bar-fill" style="width:${info.pct}%;"></div></div>
          ${info.locked && info.msg ? `<div class="gb-tier-lock-msg" style="margin-top:4px;">${escLocal(info.msg)}</div>` : ""}
        </div>`;
      body.innerHTML = `
        <div class="gb-v4-group" style="padding:16px;display:flex;flex-direction:column;gap:18px;">
          ${rowHtml("Kün (Üst Düzey Muhakeme)", kun, kun.locked ? "Kilitli" : (d.is_admin ? "%100" : `%${kun.pct} kalan`))}
          ${rowHtml("Alaz (Dengeli Analiz)", alaz, alaz.locked ? "Kilitli" : (d.is_admin ? "%100" : `%${alaz.pct} kalan`))}
          ${rowHtml("Yalın (Hızlı Mod)", yalin, yalin.locked ? "Kilitli" : d.is_admin ? "%100 · Sınırsız" : `%${yalin.pct} kalan`)}
        </div>
        <div style="font-size:12px;color:var(--gb-text-muted);padding:0 6px;line-height:1.5;">
          Seçtiğiniz katman kilitliyse kullanılabilir bir katman seçip iletinizi yeniden gönderin.
        </div>
      `;
      return;
    }

    if (_settingsView === "customize") {
      panel.innerHTML = `
        <div class="gb-v4-sheet-head">
          <button type="button" class="gb-sb-icon-btn" id="gbSetBackRoot"><svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M15 19l-7-7 7-7"/></svg></button>
          <span class="gb-v4-sheet-title">Gökbörü'yü Özelleştir</span>
          <button type="button" class="gb-sb-icon-btn" id="gbCustSaveBtn" title="Kaydet">
            <svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/></svg>
          </button>
        </div>
        <div class="gb-v4-sheet-body">
          <p id="gbCustStatus" role="status">${owner ? "Tercihleri profilinize kaydedebilirsiniz." : "Misafir tercihleri bu cihazda kalır."}</p>
          <div class="gb-v4-group">
            <div class="gb-v4-group-row" style="cursor:default;"><span>Eklentiler</span><span class="gb-v4-group-sub">TCMB · FRED · Web · Grafik</span></div>
            <div class="gb-v4-group-row" style="cursor:default;"><span>Bellek (Öğrenilen Hafıza)</span><span class="gb-v4-group-sub">Aktif</span></div>
          </div>

          <div style="display:grid;grid-template-columns:1fr 1fr;gap:4px;padding:4px;border-radius:999px;background:var(--gb-glass-soft);border:1px solid var(--gb-border);">
            <button type="button" id="gbModeSegGenel" style="padding:8px;border-radius:999px;border:none;font-size:13px;font-weight:600;cursor:pointer;background:${stylePref.mode !== "teknik" ? "var(--gb-cta-bg)" : "transparent"};color:${stylePref.mode !== "teknik" ? "var(--gb-cta-text)" : "var(--gb-text-muted)"};">Genel</button>
            <button type="button" id="gbModeSegTeknik" style="padding:8px;border-radius:999px;border:none;font-size:13px;font-weight:600;cursor:pointer;background:${stylePref.mode === "teknik" ? "var(--gb-cta-bg)" : "transparent"};color:${stylePref.mode === "teknik" ? "var(--gb-cta-text)" : "var(--gb-text-muted)"};">Akademik / Teknik</button>
          </div>

          <div>
            <div style="font-size:13px;font-weight:600;margin-bottom:6px;padding-left:4px;">Gökbörü'nün yanıt verme şekli</div>
            <textarea aria-label="Yanıt tercihleri" id="gbCustPrompt" rows="3" placeholder='Örn. "Kısa ve net yaz", "akademik kaynak göster", "uzun tire kullanma"'
              style="width:100%;padding:12px 14px;border-radius:18px;background:var(--gb-glass-soft);border:1px solid var(--gb-border);color:var(--gb-text);font-size:13px;outline:none;resize:none;"></textarea>
          </div>

          <div class="gb-v4-group">
            <div class="gb-v4-group-row" style="cursor:default;">
              <span>Üslup ve ton</span>
              <select id="gbCustTone" style="background:transparent;color:var(--gb-text);border:none;font-size:13px;font-weight:600;outline:none;">
                ${["Doğal", "Profesyonel", "Akademik", "Samimi", "Direkt"].map((t) => `<option value="${t}" style="background:#111;color:#fff;" ${stylePref.tone === t ? "selected" : ""}>${t}</option>`).join("")}
              </select>
            </div>
            <div class="gb-v4-group-row" style="cursor:default;"><span>Samimiyet</span><input id="gbSlWarmth" class="gb-v4-slider" type="range" min="0" max="2" step="1" value="${stylePref.warmth ?? 1}" /></div>
            <div class="gb-v4-group-row" style="cursor:default;"><span>Detay Derinliği</span><input id="gbSlDetail" class="gb-v4-slider" type="range" min="0" max="2" step="1" value="${stylePref.detail ?? 2}" /></div>
            <div class="gb-v4-group-row" style="cursor:default;"><span>Başlıklar ve listeler</span><input id="gbSlLists" class="gb-v4-slider" type="range" min="0" max="2" step="1" value="${stylePref.lists ?? 2}" /></div>
            <div class="gb-v4-group-row" style="cursor:default;"><span>Emoji</span><input id="gbSlEmoji" class="gb-v4-slider" type="range" min="0" max="2" step="1" value="${stylePref.emoji ?? 0}" /></div>
          </div>

          <div class="gb-v4-group">
            <div class="gb-v4-group-row" style="cursor:default;">
              <span>Ses Seçimi</span>
              <select id="gbCustVoice" style="background:transparent;color:var(--gb-text);border:none;font-size:13px;font-weight:600;outline:none;">
                <option value="tr-TR-Emel" style="background:#111;color:#fff;">Doğal Türkçe (Kadın)</option>
                <option value="tr-TR-Ahmet" style="background:#111;color:#fff;">Doğal Türkçe (Erkek)</option>
              </select>
            </div>
            <div class="gb-v4-group-row" style="cursor:default;">
              <span>Ses Hızı (<span id="gbSpeedVal">${stylePref.speed || 1}x</span>)</span>
              <input id="gbSlSpeed" class="gb-v4-slider" type="range" min="0.75" max="1.5" step="0.25" value="${stylePref.speed || 1}" />
            </div>
          </div>
        </div>
      `;
      document.getElementById("gbSetBackRoot").onclick = () => renderSettingsV4("root");
      const spEl = document.getElementById("gbSlSpeed");
      spEl.oninput = () => { document.getElementById("gbSpeedVal").textContent = spEl.value + "x"; };
      const prompt = document.getElementById("gbCustPrompt");
      prompt.value = stylePref.prompt;
      document.getElementById("gbCustVoice").value = stylePref.voice;
      const status = document.getElementById("gbCustStatus");
      if (style.pending) status.textContent = "Bu cihazda bekleyen değişiklikler var. Eşitlemek için kaydedin.";
      let segMode = stylePref.mode;
      const modes = {genel: document.getElementById("gbModeSegGenel"), teknik: document.getElementById("gbModeSegTeknik")};
      function selectMode(value) {
        segMode = value;
        for (const [mode, button] of Object.entries(modes)) {
          const selected = mode === value;
          button.setAttribute("aria-pressed", String(selected));
          button.style.background = selected ? "var(--gb-cta-bg)" : "transparent";
          button.style.color = selected ? "var(--gb-cta-text)" : "var(--gb-text-muted)";
        }
      }
      for (const [mode, button] of Object.entries(modes)) button.onclick = () => selectMode(mode);
      selectMode(segMode);
      const save = document.getElementById("gbCustSaveBtn");
      save.onclick = async () => {
        if (owner === null || owner !== styleOwner()) {
          status.textContent = "Profil değişti. Ayarları yeniden açın.";
          return;
        }
        if (savingStyles.has(styleKey)) {
          status.textContent = "Önceki kayıt sürüyor. Biraz sonra tekrar deneyin.";
          return;
        }
        const next = {
          mode: segMode, tone: document.getElementById("gbCustTone").value,
          prompt: prompt.value.trim(), warmth: Number(document.getElementById("gbSlWarmth").value),
          detail: Number(document.getElementById("gbSlDetail").value),
          lists: Number(document.getElementById("gbSlLists").value),
          emoji: Number(document.getElementById("gbSlEmoji").value),
          voice: document.getElementById("gbCustVoice").value, speed: Number(spEl.value)
        };
        const value = JSON.stringify(next);
        let local = false;
        try {
          localStorage.setItem(styleKey, owner ? JSON.stringify({...next, pending: true}) : value);
          local = true;
        } catch {}
        if (!owner) {
          status.textContent = local ? "Misafir tercihleri yalnızca bu cihaza kaydedildi." : "Cihaza kaydedilemedi.";
          return;
        }
        savingStyles.add(styleKey);
        const controls = [...panel.querySelectorAll("button, input, select, textarea")].filter(el => !el.disabled);
        controls.forEach(el => el.disabled = true);
        status.textContent = "Profil kaydediliyor…";
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 15000);
        try {
          const response = await fetch("/api/profile", {
            method: "PUT", signal: controller.signal, headers: {"Content-Type":"application/json"},
            body: JSON.stringify({profile_id: owner, entries: {[STYLE_FIELD]: value}})
          });
          if (!response.ok) throw new Error();
          const data = await response.json();
          if (data.profile_id !== owner || data.saved !== 1 || data.profile?.[STYLE_FIELD] !== value) throw new Error();
          if (styleOwner() !== owner) return;
          window.state.profile = data.profile;
          window.state.profileOwner = owner;
          try { localStorage.setItem(styleKey, value); local = true; } catch { local = false; }
          status.textContent = local ? "Tercihler bu cihaza ve profilinize kaydedildi." : "Profil kaydedildi. Cihaz kaydı başarısız.";
        } catch {
          status.textContent = local ? "Cihaza kaydedildi. Profil kaydı doğrulanamadı. Tekrar deneyin." : "Kayıt doğrulanamadı. Tekrar deneyin.";
        } finally {
          clearTimeout(timeout);
          savingStyles.delete(styleKey);
          controls.forEach(el => el.disabled = false);
        }
      };

      return;
    }

    if (_settingsView === "theme") {
      panel.innerHTML = `
        <div class="gb-v4-sheet-head">
          <button type="button" class="gb-sb-icon-btn" id="gbSetBackRoot"><svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M15 19l-7-7 7-7"/></svg></button>
          <span class="gb-v4-sheet-title">Tema Tercihleri</span>
          <span style="width:36px;"></span>
        </div>
        <div class="gb-v4-sheet-body">
          <div class="gb-v4-group">
            ${[
              ["system", "Sistem", "Cihaz temasına otomatik uyar"],
              ["dark", "Koyu (OLED)", "Saf siyah zemin · %90 şeffaf cam"],
              ["light", "Açık (Buzlu Cam)", "Sıcak açık zemin ve okunaklı menüler"],
            ].map(([id, title, sub]) => `
              <button type="button" class="gb-v4-group-row" data-th="${id}">
                <div><div style="font-weight:600;">${title}</div><div style="font-size:12px;color:var(--gb-text-muted);margin-top:2px;">${sub}</div></div>
                <span style="font-size:15px;font-weight:700;">${themePref === id ? "✓" : ""}</span>
              </button>
            `).join("")}
          </div>
        </div>
      `;
      document.getElementById("gbSetBackRoot").onclick = () => renderSettingsV4("root");
      panel.querySelectorAll("[data-th]").forEach((b) => {
        b.onclick = () => {
          applyThemeV4(b.getAttribute("data-th"));
          renderSettingsV4("theme");
        };
      });
      return;
    }

    if (_settingsView === "account") {
      panel.innerHTML = `
        <div class="gb-v4-sheet-head">
          <button type="button" class="gb-sb-icon-btn" id="gbSetBackRoot"><svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M15 19l-7-7 7-7"/></svg></button>
          <span class="gb-v4-sheet-title">Hesabı Yönet</span>
          <span style="width:36px;"></span>
        </div>
        <div class="gb-v4-sheet-body">
          <div class="gb-v4-group" style="padding:16px;display:flex;flex-direction:column;gap:12px;">
            <div style="font-size:14px;font-weight:600;">${auth.authenticated ? (auth.name || "Google Hesabı") : "Misafir Oturumu"}</div>
            <div style="font-size:12.5px;color:var(--gb-text-muted);">${auth.authenticated ? (auth.email || "") : "Sohbetlerinizi ve kişisel belleğinizi senkronize etmek için Google ile giriş yapın."}</div>
            <button type="button" id="gbAccActionBtn" style="padding:11px 16px;border-radius:14px;background:var(--gb-cta-bg);color:var(--gb-cta-text);font-size:13.5px;font-weight:600;border:none;cursor:pointer;">
              ${auth.authenticated ? "Hesaptan Çıkış Yap" : "Google ile Giriş Yap"}
            </button>
          </div>
        </div>
      `;
      document.getElementById("gbSetBackRoot").onclick = () => renderSettingsV4("root");
      document.getElementById("gbAccActionBtn").onclick = () => {
        document.getElementById("gbSettingsV4Overlay").classList.remove("open");
        if (auth.authenticated && window.GbGoogleAuth && typeof window.GbGoogleAuth.logout === "function") {
          window.GbGoogleAuth.logout();
        } else if (window.GbGoogleAuth && typeof window.GbGoogleAuth.openModal === "function") {
          window.GbGoogleAuth.openModal();
        }
      };
      return;
    }

    if (_settingsView === "backup") {
      panel.innerHTML = `
        <div class="gb-v4-sheet-head">
          <button type="button" class="gb-sb-icon-btn" id="gbSetBackRoot"><svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M15 19l-7-7 7-7"/></svg></button>
          <span class="gb-v4-sheet-title">Yedekle ve Aktar</span>
          <span style="width:36px;"></span>
        </div>
        <div class="gb-v4-sheet-body">
          <div class="gb-v4-group">
            <button type="button" class="gb-v4-group-row" id="gbBkExport"><span>Hafıza &amp; Ayarları Dışa Aktar</span><span class="gb-v4-group-sub">.json &rsaquo;</span></button>
            <button type="button" class="gb-v4-group-row" id="gbBkImport"><span>Yedek Dosyasından İçe Aktar</span><span class="gb-v4-group-sub">Seç &rsaquo;</span></button>
          </div>
        </div>
      `;
      document.getElementById("gbSetBackRoot").onclick = () => renderSettingsV4("root");
      document.getElementById("gbBkExport").onclick = () => {
        let drafts = {};
        try { drafts = JSON.parse(localStorage.getItem("gb_drafts_by_chat") || "{}") || {}; } catch (_) {}
        const payload = {
          version: "4.4.0",
          theme: localStorage.getItem("gb_theme_v4") || themePref || "dark",
          style: stylePref,
          drafts,
          exported_at: new Date().toISOString(),
        };
        const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = "gokboru_yedek.json";
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 2500);
        if (typeof window.showToast === "function") window.showToast("Yedek dosyası indirildi.", "success");
      };
      document.getElementById("gbBkImport").onclick = () => {
        const inp = document.createElement("input");
        inp.type = "file";
        inp.accept = ".json,application/json";
        inp.onchange = async () => {
          const file = inp.files && inp.files[0];
          if (!file) return;
          try {
            const raw = await file.text();
            const parsed = JSON.parse(raw);
            if (!parsed || typeof parsed !== "object") throw new Error("Geçersiz JSON");
            if (typeof parsed.theme === "string" && ["dark", "light", "system"].includes(parsed.theme)) {
              applyThemeV4(parsed.theme);
            }
            if (parsed.style && typeof parsed.style === "object") {
              localStorage.setItem(styleKey, JSON.stringify({...normalizeStyle(parsed.style), pending: !!owner}));
            }
            if (parsed.drafts && typeof parsed.drafts === "object") {
              localStorage.setItem("gb_drafts_by_chat", JSON.stringify(parsed.drafts));
            }
            if (typeof window.showToast === "function") window.showToast("Yedek başarıyla içe aktarıldı.", "success");
            renderSettingsV4("root");
          } catch (_) {
            if (typeof window.showToast === "function") window.showToast("Geçersiz veya bozuk yedek JSON dosyası.", "error");
          }
        };
        inp.click();
      };
    }
  }

  function openSettingsV4(view) {
    ensureSettingsV4();
    document.getElementById("gbSettingsV4Overlay").classList.add("open");
    renderSettingsV4(view || "root");
  }

  /* ── 7. DEDICATED NOTEBOOKS VIEW (Replaces Hızlı Not Sayfası) ──────────── */
  async function openNotebooksV4() {
    let ov = document.getElementById("gbNotebooksV4Overlay");
    if (!ov) {
      ov = document.createElement("div");
      ov.id = "gbNotebooksV4Overlay";
      ov.className = "gb-v4-overlay";
      ov.onclick = (e) => { if (e.target === ov) ov.classList.remove("open"); };
      ov.innerHTML = `<div class="gb-v4-sheet-panel" id="gbNotebooksV4Panel"></div>`;
      document.body.appendChild(ov);
    }
    const panel = document.getElementById("gbNotebooksV4Panel");
    ov.classList.add("open");
    const pid = localStorage.getItem("gokboru_profile_id") || "yunus";
    let items = [];
    try {
      const r = await fetch("/api/notebooks?profile_id=" + encodeURIComponent(pid));
      if (r.ok) {
        const d = await r.json();
        items = Array.isArray(d.notebooks) ? d.notebooks : [];
      }
    } catch (_) {}
    panel.innerHTML = `
      <div class="gb-v4-sheet-head">
        <button type="button" class="gb-sb-icon-btn" id="gbNbClose"><svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M15 19l-7-7 7-7"/></svg></button>
        <span class="gb-v4-sheet-title">Not Defterleri</span>
        <span style="width:36px;"></span>
      </div>
      <div class="gb-v4-sheet-body">
        <div class="gb-v4-group" style="padding:10px;display:flex;gap:8px;align-items:center;">
          <input id="gbNbNewName" type="text" placeholder="Yeni not defteri adı..." style="flex:1;background:transparent;border:none;outline:none;color:var(--gb-text);font-size:13.5px;padding:4px 6px;" />
          <button type="button" id="gbNbCreateBtn" style="padding:7px 14px;border-radius:999px;background:var(--gb-cta-bg);color:var(--gb-cta-text);border:none;font-size:12px;font-weight:600;cursor:pointer;">Oluştur</button>
        </div>
        <div class="gb-v4-group">
          ${items.length ? items.map((nb) => `
            <button type="button" class="gb-v4-group-row" data-nb-id="${nb.id}">
              <div>
                <div style="font-weight:600;">${String(nb.name || "Not Defteri").replace(/</g, "&lt;")}</div>
                <div style="font-size:12px;color:var(--gb-text-muted);margin-top:2px;">${nb.doc_count || 0} kaynak · ${nb.chat_count || 0} sohbet</div>
              </div>
              <span class="gb-v4-group-sub">&rsaquo;</span>
            </button>
          `).join("") : `<div style="padding:18px;text-align:center;font-size:13px;color:var(--gb-text-muted);">Henüz not defteri yok.</div>`}
        </div>
      </div>
    `;
    document.getElementById("gbNbClose").onclick = () => ov.classList.remove("open");
    document.getElementById("gbNbCreateBtn").onclick = async () => {
      const inp = document.getElementById("gbNbNewName");
      const name = (inp && inp.value || "").trim();
      if (!name) return;
      try {
        const res = await fetch("/api/notebooks", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ name, description: "", profile_id: pid }),
        });
        if (res.ok) {
          if (typeof window.loadNotebooks === "function") await window.loadNotebooks();
          openNotebooksV4();
        }
      } catch (_) {}
    };
    panel.querySelectorAll("[data-nb-id]").forEach((btn) => {
      btn.onclick = () => {
        const id = Number(btn.getAttribute("data-nb-id"));
        ov.classList.remove("open");
        if (typeof window.selectNotebook === "function") window.selectNotebook(id);
      };
    });
  }

  /* ── 8. '+' GLASS MENU (5 Square Tiles + Framed Extensions -> Real Handlers) ─ */
  function upgradePlusMenu() {
    const menu = document.getElementById("plusPopoverMenu");
    if (!menu || menu.dataset.gbV4 === "1") return;
    menu.dataset.gbV4 = "1";

    const pillStyle = "padding:8px 10px;font-size:12px;font-weight:500;border:1px solid var(--gb-border);background:var(--gb-surface-2, rgba(128,128,128,.08));border-radius:12px;justify-content:flex-start;";
    menu.innerHTML = `
      <div class="gb-plus-tiles-v4">
        <button type="button" class="gb-plus-tile-v4" data-plus="photos">
          <svg fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="9" cy="10" r="1.5"/><path d="M21 16l-5-5-4 4-2-2-7 7"/></svg>
          <span>Fotoğraflar</span>
        </button>
        <button type="button" class="gb-plus-tile-v4" data-plus="camera">
          <svg fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><path d="M4 7h4l2-2h4l2 2h4a2 2 0 012 2v9a2 2 0 01-2 2H4a2 2 0 01-2-2V9a2 2 0 012-2z"/><circle cx="12" cy="13" r="3.5"/></svg>
          <span>Kamera</span>
        </button>
        <button type="button" class="gb-plus-tile-v4" data-plus="files">
          <svg fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><path d="M14 3H6a2 2 0 00-2 2v14a2 2 0 002 2h12a2 2 0 002-2V9l-6-6z"/><path d="M14 3v6h6"/></svg>
          <span>Dosyalar</span>
        </button>
        <button type="button" class="gb-plus-tile-v4" data-plus="drive">
          <svg fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><path d="M8.5 3.5h7l6 10.5-3.5 6h-12l-3.5-6 6-10.5z"/></svg>
          <span>Drive</span>
        </button>
        <button type="button" class="gb-plus-tile-v4" data-plus="docs">
          <svg fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/></svg>
          <span>Doküman</span>
        </button>
      </div>
      <div style="border-top:1px solid var(--gb-border);padding-top:10px;">
        <div style="font-size:10.5px;font-weight:600;letter-spacing:0.08em;text-transform:uppercase;color:var(--gb-text-dim);padding:0 6px 8px;">Uzantılar (@ ile de açılır)</div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:7px;">
          <button type="button" class="gb-sb-row" style="${pillStyle}" data-plug="@web"><span>@web · Arama</span></button>
          <button type="button" class="gb-sb-row" style="${pillStyle}" data-plug="@tcmb"><span>@tcmb · EVDS 3</span></button>
          <button type="button" class="gb-sb-row" style="${pillStyle}" data-plug="@fred"><span>@fred · ABD Veri</span></button>
          <button type="button" class="gb-sb-row" style="${pillStyle}" data-plug="@grafik"><span>@grafik · Çiz</span></button>
          <button type="button" class="gb-sb-row" style="${pillStyle}grid-column:1 / -1;" data-plug="@pdf"><span>@pdf · Modern PDF Rapor</span></button>
        </div>
      </div>
    `;

    menu.querySelectorAll("[data-plus]").forEach((btn) => {
      btn.onclick = () => {
        const k = btn.getAttribute("data-plus");
        menu.classList.add("hidden");
        if (k === "photos") {
          if (typeof window.triggerPhotoUploadFromPlus === "function") {
            window.triggerPhotoUploadFromPlus();
          } else {
            (document.getElementById("photoInput") || document.getElementById("fileInput"))?.click();
          }
        } else if (k === "camera") {
          if (typeof window.openCameraSheet === "function") {
            window.openCameraSheet();
          } else {
            document.getElementById("photoInput")?.click();
          }
        } else if (k === "drive") {
          if (typeof window.openGoogleDrivePicker === "function") {
            window.openGoogleDrivePicker();
          }
        } else if (k === "files" || k === "docs") {
          if (typeof window.triggerFileUploadFromPlus === "function") {
            window.triggerFileUploadFromPlus();
          } else {
            document.getElementById("fileInput")?.click();
          }
        }
      };
    });

    menu.querySelectorAll("[data-plug]").forEach((btn) => {
      btn.onclick = () => {
        const tag = btn.getAttribute("data-plug") || "";
        menu.classList.add("hidden");
        if (typeof window.insertMentionFromPlus === "function") {
          window.insertMentionFromPlus(tag);
          return;
        }
        const inp = document.getElementById("messageInput");
        if (inp) {
          inp.value = `${tag} ${inp.value}`.trimStart();
          inp.focus();
        }
      };
    });
  }

  /* ── 9. RIGHT DEV PANEL (ONLY IN GELİŞTİRME MODE — 3 CLEAN TABS) ───────── */
  function upgradeDevPanel() {
    const ws = document.getElementById("workspaceDrawer");
    if (!ws || ws.dataset.gbV4 === "1") return;
    ws.dataset.gbV4 = "1";
    // The legacy academic body is removed by this upgrade, not merely hidden.
    window.state.workspaceOpen = false;

    ws.innerHTML = `
      <div class="gb-v4-sheet-head">
        <span class="gb-v4-sheet-title">Geliştirme Paneli</span>
        <button type="button" class="gb-sb-icon-btn" id="gbDevPanelCloseBtn" aria-label="Kapat">×</button>
      </div>
      <div style="display:flex;gap:6px;padding:10px 14px;border-bottom:1px solid var(--gb-border);">
        <button type="button" class="gb-sb-icon-btn" data-devtab="preview" style="width:auto;padding:0 14px;font-size:12.5px;font-weight:600;">Önizleme</button>
        <button type="button" class="gb-sb-icon-btn" data-devtab="files" style="width:auto;padding:0 14px;font-size:12.5px;font-weight:600;">Dosyalar &amp; Kod</button>
        <button type="button" class="gb-sb-icon-btn" data-devtab="console" style="width:auto;padding:0 14px;font-size:12.5px;font-weight:600;">Plan &amp; Konsol</button>
      </div>
      <div id="gbDevTabBody" class="gb-v4-sheet-body" style="font-size:13px;color:var(--gb-text-muted);">
        Geliştirme modunda üretilen önizleme, kod dosyaları ve görev planı burada görünür.
      </div>
    `;
    document.getElementById("gbDevPanelCloseBtn").onclick = () => setRightDevPanelOpen(false);
    ws.querySelectorAll("[data-devtab]").forEach((b) => {
      b.onclick = () => {
        const tab = b.getAttribute("data-devtab") || "preview";
        if (window.GbCanvasV4 && typeof window.GbCanvasV4.renderDevTab === "function") {
          window.GbCanvasV4.renderDevTab(tab);
          return;
        }
        const body = document.getElementById("gbDevTabBody");
        if (body) {
          body.innerHTML = `<iframe sandbox="allow-scripts" referrerpolicy="no-referrer" title="Canlı Önizleme" style="width:100%;height:100%;min-height:360px;border:1px solid var(--gb-border);border-radius:16px;background:var(--gb-bg);"></iframe>`;
        }
      };
    });
  }

  /* ── 10. WELCOME SCREEN & CENTERED FOOTER ──────────────────────────────── */
  function patchWelcomeAndFooter() {
    const inner = document.getElementById("messagesInner");
    if (inner && (!window.state || !window.state.messages || !window.state.messages.length)) {
      if (!inner.querySelector(".gb-welcome-v4")) {
        // The actual chat renderer owns both empty and populated states.
        if (typeof window.renderWelcomeOrMessages === "function") window.renderWelcomeOrMessages();
      }
    }
    const composerWrap = document.getElementById("composerBox")?.parentElement;
    if (composerWrap && !document.getElementById("gbMainFooterV4")) {
      const ft = document.createElement("div");
      ft.id = "gbMainFooterV4";
      ft.className = "gb-main-footer-v4";
      ft.innerHTML = "Yunus Emre Kuşdil &middot; &copy; 2026 Gökbörü AI · Tüm hakları saklıdır.";
      composerWrap.appendChild(ft);
    }
  }

  /* ── 11. BOOTSTRAP & HOOK OVERRIDES ────────────────────────────────────── */

  function detectDeviceProfile() {
    const isStandalone = (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches) || window.navigator.standalone === true;
    const isCoarse = window.matchMedia && window.matchMedia("(pointer: coarse)").matches;
    const w = window.innerWidth;
    let profile = "desktop";
    if (isStandalone) profile = "pwa-app";
    else if (w < 768) profile = "mobile";
    else if (isCoarse) profile = "mobile-desktop-mode";
    document.documentElement.setAttribute("data-gb-device", profile);
    return profile;
  }

  function initGlassV4() {
    detectDeviceProfile();
    window.addEventListener('resize', () => {
      detectDeviceProfile();
      getPanelController().reconcileViewport();
    });
    applyThemeV4();
    if (!document.documentElement.getAttribute("data-gb-mode")) {
      document.documentElement.setAttribute("data-gb-mode", "genel");
    }
    upgradeHeader();
    upgradeSidebar();
    upgradePlusMenu();

    // Keep '+' menu strictly clean (5 square tiles + Eklentiler; zero voice/speed block)
    const pm = document.getElementById("plusPopoverMenu");
    if (pm && typeof MutationObserver !== "undefined") {
      const stripVoice = () => {
        Array.from(pm.children).forEach((ch) => {
          if (ch.id && /voice|tts|speak/i.test(ch.id)) ch.remove();
          else if ((ch.textContent || "").includes("Ses & Hız") || (ch.textContent || "").includes("Almıla")) ch.remove();
        });
      };
      stripVoice();
      new MutationObserver(stripVoice).observe(pm, { childList: true });
    }

    upgradeDevPanel();
    // Start closed even when the saved mode is development; explicit mode
    // selection or the toggle opens it. Never restore a stale legacy drawer.
    setRightDevPanelOpen(false);
    renderLeftDrawer(false);
    patchWelcomeAndFooter();

    // ── Separate Academic Workspace Dialog (independent of Dev Panel) ────────
    const academicTabs = [
      { id: "notes", label: "Notlar", adminOnly: false },
      { id: "reports", label: "Raporlar", adminOnly: false },
      { id: "brier", label: "Tahmin Günlüğü", adminOnly: false },
      { id: "fsrs", label: "Sınav Kartları", adminOnly: false },
      { id: "graph", label: "Kavram Ağı", adminOnly: false },
      { id: "jobs", label: "Araştırma", adminOnly: false },
      { id: "selfcode", label: "Öz-Geliştir", adminOnly: true },
      { id: "beta", label: "Beta Raporu", adminOnly: true },
    ];
    let academicReqSeq = 0;
    let activeAcademicTab = "notes";

    function isAcademicAdmin() {
      return isVerifiedAdmin();
    }

    function canViewAcademicTab(tab) {
      const studio = window.GokboruStudio;
      if (studio && typeof studio.canAccessAcademicTab === "function") {
        return studio.canAccessAcademicTab(tab, isAcademicAdmin());
      }
      if ((tab === "selfcode" || tab === "beta") && !isAcademicAdmin()) return false;
      return academicTabs.some((item) => item.id === tab);
    }

    function ensureAcademicDialog() {
      let ov = document.getElementById("gbAcademicDialog");
      if (ov) return ov;
      ov = document.createElement("div");
      ov.id = "gbAcademicDialog";
      ov.className = "gb-v4-overlay gb-academic-overlay";
      ov.setAttribute("role", "dialog");
      ov.setAttribute("aria-modal", "true");
      ov.setAttribute("aria-label", "Akademik Çalışma Alanı");
      ov.setAttribute("aria-hidden", "true");
      ov.innerHTML = `
        <div class="gb-v4-sheet-panel gb-academic-panel">
          <div class="gb-v4-sheet-head">
            <span class="gb-v4-sheet-title">Akademik Çalışma Alanı</span>
            <button type="button" class="gb-sb-icon-btn" id="gbAcademicCloseBtn" aria-label="Kapat">×</button>
          </div>
          <div class="gb-academic-tabs" id="gbAcademicTabs" role="tablist"></div>
          <div class="gb-v4-sheet-body" id="gbAcademicContent"></div>
        </div>
      `;
      ov.addEventListener("click", (e) => {
        if (e.target === ov) closeAcademicWorkspace();
      });
      document.body.appendChild(ov);
      const closeBtn = document.getElementById("gbAcademicCloseBtn");
      if (closeBtn) closeBtn.onclick = () => closeAcademicWorkspace();
      return ov;
    }

    function closeAcademicWorkspace() {
      academicReqSeq += 1;
      const ov = document.getElementById("gbAcademicDialog");
      if (ov) {
        ov.classList.remove("open");
        ov.setAttribute("aria-hidden", "true");
      }
      if (window.state) window.state.workspaceOpen = false;
      return false;
    }

    function renderAcademicTabs(tab) {
      const bar = document.getElementById("gbAcademicTabs");
      if (!bar) return;
      const isAdmin = isAcademicAdmin();
      bar.innerHTML = academicTabs
        .filter((item) => !item.adminOnly || isAdmin)
        .map((item) => `
          <button type="button" role="tab" data-acadtab="${item.id}" aria-selected="${item.id === tab ? "true" : "false"}"
            class="gb-academic-tab${item.id === tab ? " active" : ""}">${item.label}</button>
        `)
        .join("");
      bar.querySelectorAll("[data-acadtab]").forEach((btn) => {
        btn.onclick = () => openAcademicWorkspace(btn.getAttribute("data-acadtab") || "notes");
      });
    }

    async function loadAcademicTab(tab, reqId) {
      const box = document.getElementById("gbAcademicContent");
      if (!box) return;
      const isStale = () => reqId !== academicReqSeq;
      const escapeSafe = (v) => (window.GokboruStudio && typeof window.GokboruStudio.escapeHtml === "function")
        ? window.GokboruStudio.escapeHtml(v)
        : String(v == null ? "" : v).replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));

      box.innerHTML = `<div style="font-size:12px;color:var(--gb-text-dim);padding:24px 0;text-align:center;">Yükleniyor...</div>`;
      try {
        if (tab === "reports" && typeof window.renderReportsWorkspaceTab === "function") {
          await window.renderReportsWorkspaceTab(box, isStale);
          return;
        }
        if (tab === "notes") {
          // Strict no-write opening: read only, never POST /api/notebooks on open.
          const notebooks = (window.state && Array.isArray(window.state.notebooks)) ? window.state.notebooks : [];
          if (!notebooks.length) {
            if (isStale()) return;
            box.innerHTML = `<div style="font-size:13px;color:var(--gb-text-muted);padding:12px;">Henüz bir not defteri bulunmuyor. Açılışta otomatik kayıt oluşturulmaz.</div>`;
            return;
          }
          const nb = notebooks.find((n) => n.id === window.state.activeNotebookId) || notebooks[0];
          const resp = await fetch(`/api/notebooks/${encodeURIComponent(nb.id)}/pages`);
          const data = await resp.json();
          if (isStale()) return;
          const pages = (data && Array.isArray(data.pages)) ? data.pages : [];
          box.innerHTML = pages.length
            ? pages.map((p) => `<div class="gb-v4-group" style="padding:12px;"><strong>${escapeSafe(p.title || "Başlıksız")}</strong><div style="font-size:12px;color:var(--gb-text-muted);margin-top:4px;">${escapeSafe(String(p.content || "").slice(0, 180))}</div></div>`).join("")
            : `<div style="font-size:13px;color:var(--gb-text-muted);padding:12px;">${escapeSafe(nb.name || "Not Defteri")} henüz boş.</div>`;
          return;
        }
        const pid = encodeURIComponent((window.state && window.state.activeProfileId) || "default");
        const endpoints = {
          brier: `/api/predictions?profile_id=${pid}`,
          fsrs: `/api/study-cards?profile_id=${pid}`,
          graph: `/api/knowledge-graph?profile_id=${pid}`,
          jobs: `/api/jobs?profile_id=${pid}`,
          selfcode: `/api/self-code?requester_profile_id=${pid}`,
          beta: `/api/admin/telemetry/report?requester_profile_id=${pid}`,
        };
        const url = endpoints[tab];
        if (!url) return;
        const resp = await fetch(url);
        const data = await resp.json();
        if (isStale()) return;
        const count = Array.isArray(data.predictions) ? data.predictions.length
          : Array.isArray(data.cards) ? data.cards.length
          : Array.isArray(data.edges) ? data.edges.length
          : Array.isArray(data.jobs) ? data.jobs.length
          : Array.isArray(data.files) ? data.files.length
          : null;
        box.innerHTML = `<div class="gb-v4-group" style="padding:14px;font-size:13px;color:var(--gb-text-muted);">${escapeSafe(tab.toUpperCase())}${count !== null ? ` · ${count} kayıt` : " · Yüklendi"}</div>`;
      } catch (err) {
        if (isStale()) return;
        box.innerHTML = `<div class="gb-v4-group" style="padding:14px;font-size:12px;color:#fda4af;">Veri yüklenemedi: ${escapeSafe(err && err.message ? err.message : "hata")}</div>`;
      }
    }

    function openAcademicWorkspace(tab) {
      const requested = String(tab || "notes");
      if (!canViewAcademicTab(requested)) {
        if (typeof window.showToast === "function") {
          window.showToast("Bu alan yalnızca sistem yöneticisine açıktır.", "error");
        }
        return false;
      }
      // Explicitly never opens #workspaceDrawer or sets state.devPanelOpen.
      const ov = ensureAcademicDialog();
      activeAcademicTab = requested;
      if (window.state) {
        window.state.workspaceOpen = true;
        window.state.workspaceTab = requested;
      }
      renderAcademicTabs(requested);
      ov.classList.add("open");
      ov.setAttribute("aria-hidden", "false");
      const reqId = ++academicReqSeq;
      loadAcademicTab(requested, reqId);
      return true;
    }

    // Override legacy global openers cleanly
    window.toggleSidebar = setLeftDrawerOpen;
    window.toggleWorkspace = setRightDevPanelOpen;
    window.openSettingsModal = () => openSettingsV4("root");
    window.GbGlassV4 = {
      applyTheme: applyThemeV4,
      isVerifiedAdmin,
      openSettings: openSettingsV4,
      openNotebooks: openNotebooksV4,
      openAcademicWorkspace,
      closeAcademicWorkspace,
      openChatSheet: openChatBottomSheet,
      setLeftDrawerOpen,
      setRightDevPanelOpen,
      syncTopRightAuth,
      syncAdminReportVisibility,
      patchWelcomeAndFooter,
    };

    // Re-sync after auth fetch finishes
    setTimeout(() => {
      syncTopRightAuth();
      syncAdminReportVisibility();
      patchWelcomeAndFooter();
    }, 600);
    setTimeout(() => {
      syncTopRightAuth();
      syncAdminReportVisibility();
      patchWelcomeAndFooter();
    }, 1800);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initGlassV4);
  } else {
    initGlassV4();
  }
})();
