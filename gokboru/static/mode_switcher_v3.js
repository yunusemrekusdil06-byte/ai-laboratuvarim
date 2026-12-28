/* Gökbörü AI — Üst Çubuk Mod Değiştirici & Katman Seçici v3 (Faz 104)
 * 1) Alaz/Kün/Yalın yanındaki renkli noktayı (#healthDot) tamamen kaldırır.
 * 2) Sol üstte "(GÖKBÖRÜ) / Genel ▾" <-> "(GÖKBÖRÜ) / Geliştirme ▾" kurumsal seçici ekler.
 * 3) Kullanıcının manuel seçimi localStorage('gb_workspace_mode_v3') içinde kalıcı saklanır;
 *    ilk açılışta varsayılan "genel", sonraki açılışlarda daima son seçilen mod açılır.
 */
(function (global) {
  "use strict";

  var STORAGE_KEY = "gb_workspace_mode_v3";
  var VALID_MODES = {
    genel: {
      id: "genel",
      label: "Genel",
      subtitle: "Genel sohbet, araştırma ve analiz",
      icon: "compass"
    },
    gelistirme: {
      id: "gelistirme",
      label: "Geliştirme",
      subtitle: "Kod, canlı önizleme ve geliştirici kokpiti",
      icon: "code"
    }
  };

  function iconSvg(name, size) {
    var sz = size || 16;
    if (name === "compass") {
      return '<svg width="' + sz + '" height="' + sz + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><polygon points="15.5 8.5 13.4 13.4 8.5 15.5 10.6 10.6 15.5 8.5"/></svg>';
    }
    if (global.GokboruIconsV3 && typeof global.GokboruIconsV3.svg === "function") {
      return global.GokboruIconsV3.svg(name, { size: sz });
    }
    return "";
  }

  function getSavedMode() {
    try {
      var saved = global.localStorage && global.localStorage.getItem(STORAGE_KEY);
      if (saved && VALID_MODES[saved]) return saved;
    } catch (_e) { /* noop */ }
    return "genel";
  }

  function setMode(mode, silent) {
    var next = VALID_MODES[mode] ? mode : "genel";
    try {
      if (global.localStorage) global.localStorage.setItem(STORAGE_KEY, next);
    } catch (_e) { /* noop */ }

    if (typeof document !== "undefined" && document.documentElement) {
      document.documentElement.setAttribute("data-gb-mode", next);
      if (global.GbGlassV4 && !silent) { global.GbGlassV4.setRightDevPanelOpen(next === "gelistirme"); }
    }

    var labelEl = document.getElementById("gbModeActiveLabel");
    if (labelEl) labelEl.textContent = VALID_MODES[next].label;

    var opts = document.querySelectorAll(".gb-mode-opt-v3");
    for (var i = 0; i < opts.length; i++) {
      var opt = opts[i];
      var isAct = opt.getAttribute("data-mode") === next;
      opt.setAttribute("aria-selected", isAct ? "true" : "false");
      opt.classList.toggle("is-active", isAct);
      var chk = opt.querySelector(".gb-mode-check-v3");
      if (chk) chk.style.opacity = isAct ? "1" : "0";
    }

    if (!silent && typeof global.dispatchEvent === "function") {
      try {
        global.dispatchEvent(new CustomEvent("gokboru:mode-change", { detail: { mode: next } }));
      } catch (_e2) { /* noop */ }
    }
    return next;
  }

  function closeModeMenu() {
    var menu = document.getElementById("gbModeDropdownV3");
    var trigger = document.getElementById("gbModeTriggerV3");
    if (menu) menu.classList.add("hidden");
    if (trigger) trigger.setAttribute("aria-expanded", "false");
  }

  function toggleModeMenu(ev) {
    if (ev && ev.stopPropagation) ev.stopPropagation();
    var menu = document.getElementById("gbModeDropdownV3");
    var trigger = document.getElementById("gbModeTriggerV3");
    if (!menu) return;
    var willOpen = menu.classList.contains("hidden");
    /* Diğer açık üst menüyü kapat */
    var tierMenu = document.getElementById("tierDropdownMenu");
    if (tierMenu) tierMenu.classList.add("hidden");
    menu.classList.toggle("hidden", !willOpen);
    if (trigger) trigger.setAttribute("aria-expanded", willOpen ? "true" : "false");
  }

  function removeLegacyHealthDot() {
    var dot = document.getElementById("healthDot");
    if (dot) {
      dot.style.display = "none";
      dot.setAttribute("aria-hidden", "true");
    }
  }

  function upgradeTierCheckmarks() {
    var ids = ["tierCheck_yalin", "tierCheck_alaz", "tierCheck_kun"];
    for (var i = 0; i < ids.length; i++) {
      var el = document.getElementById(ids[i]);
      if (el && !el.querySelector("svg")) {
        el.className = el.className.replace(/text-sky-\d+/g, "text-zinc-100");
        el.innerHTML = iconSvg("check", 16);
      }
    }
  }

  function mountModeSwitcher() {
    removeLegacyHealthDot();
    upgradeTierCheckmarks();

    var tierWrap = document.getElementById("tierMenuWrapper");
    if (!tierWrap || !tierWrap.parentNode) return;
    if (document.getElementById("gbModeSwitcherV3")) {
      setMode(getSavedMode(), true);
      return;
    }

    var current = getSavedMode();
    var wrap = document.createElement("div");
    wrap.id = "gbModeSwitcherV3";
    wrap.className = "gb-mode-switcher-v3 relative inline-flex items-center";

    var itemsHtml = "";
    var keys = ["genel", "gelistirme"];
    for (var i = 0; i < keys.length; i++) {
      var m = VALID_MODES[keys[i]];
      var active = m.id === current;
      itemsHtml +=
        '<button type="button" class="gb-mode-opt-v3' + (active ? " is-active" : "") + '" data-mode="' + m.id + '" role="option" aria-selected="' + (active ? "true" : "false") + '">' +
          '<span class="gb-mode-opt-ico">' + iconSvg(m.icon, 16) + "</span>" +
          '<span class="gb-mode-opt-text">' +
            '<span class="gb-mode-opt-title">' + m.label + "</span>" +
            '<span class="gb-mode-opt-sub">' + m.subtitle + "</span>" +
          "</span>" +
          '<span class="gb-mode-check-v3" style="opacity:' + (active ? "1" : "0") + '">' + iconSvg("check", 15) + "</span>" +
        "</button>";
    }

    wrap.innerHTML =
      '<button id="gbModeTriggerV3" type="button" class="gb-mode-trigger-v3" aria-haspopup="listbox" aria-expanded="false" title="Çalışma Modu">' +
        '<span class="gb-mode-brand-v3">GÖKBÖRÜ</span>' +
        '<span class="gb-mode-sep-v3" aria-hidden="true">/</span>' +
        '<span id="gbModeActiveLabel" class="gb-mode-active-v3">' + VALID_MODES[current].label + "</span>" +
        '<span class="gb-mode-chev-v3">' + iconSvg("chevronDown", 14) + "</span>" +
      "</button>" +
      '<div id="gbModeDropdownV3" class="hidden gb-mode-dropdown-v3" role="listbox" aria-label="Çalışma Modu Seçici">' +
        itemsHtml +
      "</div>";

    tierWrap.parentNode.insertBefore(wrap, tierWrap);

    var trigger = document.getElementById("gbModeTriggerV3");
    if (trigger) trigger.addEventListener("click", toggleModeMenu);

    var optBtns = wrap.querySelectorAll(".gb-mode-opt-v3");
    for (var j = 0; j < optBtns.length; j++) {
      optBtns[j].addEventListener("click", function (ev) {
        var targetMode = ev.currentTarget.getAttribute("data-mode");
        setMode(targetMode, false);
        closeModeMenu();
      });
    }

    document.addEventListener("click", function (ev) {
      if (!wrap.contains(ev.target)) closeModeMenu();
    });
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape") closeModeMenu();
    });

    setMode(current, true);
  }

  var LOCK_SVG = '<svg class="gb-tier-lock-ico" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>';
  var DEFAULT_LOCK_MESSAGES = {
    guest_kun: "Kün modunu kullanmak için hesap oluşturun",
    busy_alaz: "Şu an Gökbörü'ye çok ilgi olduğundan geçici olarak Alaz modu kullanılamıyor",
    busy_kun: "Şu an Gökbörü'ye çok ilgi olduğundan geçici olarak Kün modu kullanılamıyor"
  };
  var lastQuotaStatus = null;

  function getTierMeta(tier) {
    if (!lastQuotaStatus || !lastQuotaStatus.tiers) return null;
    return lastQuotaStatus.tiers[tier] || null;
  }

  function isTierLocked(tier) {
    var meta = getTierMeta(tier);
    if (meta) return Boolean(meta.locked);
    if (lastQuotaStatus && Array.isArray(lastQuotaStatus.locked_tiers)) {
      return lastQuotaStatus.locked_tiers.indexOf(tier) !== -1;
    }
    return false;
  }

  function getLockMessage(tier) {
    var meta = getTierMeta(tier);
    if (meta && meta.lock_message) return String(meta.lock_message);
    if (lastQuotaStatus && lastQuotaStatus.lock_messages && lastQuotaStatus.lock_messages[tier]) {
      return String(lastQuotaStatus.lock_messages[tier]);
    }
    if (tier === "kun") return DEFAULT_LOCK_MESSAGES.guest_kun;
    if (tier === "alaz") return DEFAULT_LOCK_MESSAGES.busy_alaz;
    return "";
  }

  function applyQuotaStatus(payload) {
    if (!payload || typeof payload !== "object") return null;
    lastQuotaStatus = payload;
    global.__gbQuotaState = payload;

    var tiers = ["yalin", "alaz", "kun"];
    for (var i = 0; i < tiers.length; i++) {
      var t = tiers[i];
      var locked = isTierLocked(t);
      var msg = locked ? getLockMessage(t) : "";
      var opt = typeof document !== "undefined" ? document.getElementById("tierOption_" + t) : null;
      var lockEl = typeof document !== "undefined" ? document.getElementById("tierLock_" + t) : null;
      var msgEl = typeof document !== "undefined" ? document.getElementById("tierLockMsg_" + t) : null;
      if (opt) {
        opt.setAttribute("data-locked", locked ? "true" : "false");
        opt.setAttribute("aria-disabled", locked ? "true" : "false");
        if (opt.classList) opt.classList.toggle("is-locked", locked);
      }
      if (lockEl) {
        if (!lockEl.innerHTML || lockEl.innerHTML.indexOf("<svg") === -1) lockEl.innerHTML = LOCK_SVG;
        if (lockEl.classList) lockEl.classList.toggle("hidden", !locked);
        lockEl.setAttribute("aria-hidden", locked ? "false" : "true");
      }
      if (msgEl) {
        msgEl.textContent = msg;
        if (msgEl.classList) msgEl.classList.toggle("hidden", !locked || !msg);
      }
    }

    if (global.state && isTierLocked(global.state.tier) && typeof global.setTier === "function") {
      global.setTier("yalin");
    }
    return payload;
  }

  function syncQuotaStatus(profileId) {
    if (typeof global.fetch !== "function") return Promise.resolve(null);
    var pid = profileId;
    if (!pid && global.state && global.state.activeProfileId) pid = global.state.activeProfileId;
    var url = "/api/quota/status?profile_id=" + encodeURIComponent(pid || "guest");
    return global.fetch(url)
      .then(function (r) { return r && r.ok ? r.json() : null; })
      .then(function (d) { return d ? applyQuotaStatus(d) : null; })
      .catch(function () { return null; });
  }

  global.GokboruModeV3 = {
    STORAGE_KEY: STORAGE_KEY,
    MODES: VALID_MODES,
    LOCK_SVG: LOCK_SVG,
    getMode: getSavedMode,
    setMode: setMode,
    toggleMenu: toggleModeMenu,
    closeMenu: closeModeMenu,
    mount: mountModeSwitcher,
    applyQuotaStatus: applyQuotaStatus,
    syncQuotaStatus: syncQuotaStatus,
    isTierLocked: isTierLocked,
    getLockMessage: getLockMessage
  };

  if (typeof document !== "undefined") {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", function () {
        mountModeSwitcher();
        syncQuotaStatus();
      });
    } else {
      mountModeSwitcher();
      syncQuotaStatus();
    }
  }
})(typeof window !== "undefined" ? window : globalThis);
