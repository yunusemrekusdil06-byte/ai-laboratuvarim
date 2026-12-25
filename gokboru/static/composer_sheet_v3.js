/* Gökbörü AI — Gemini Tarzı '+' Araç Menüsü & Kişisel Zeka Anahtarı v3 (Faz 105)
 * Mevcut #plusPopoverMenu'yu Gemini/ChatGPT kurumsal tasarımına yükseltir:
 *   - Üst 3 kavisli kart: Dosyalar, Görsel, Not Defteri (monokrom SVG ikonlu)
 *   - Orta gruplu satırlar: Konsey, Çürüt, Derin Araştırma, Grafik Çiz, Sesli Okuma
 *   - Alt anahtar: Kişisel Zeka (localStorage kalıcı)
 *   - Tüm mevcut onclick / toggleSpecialMode / triggerFileUploadFromPlus işlevlerini korur.
 */
(function (global) {
  "use strict";

  var INTEL_STORAGE_KEY = "gb_personal_intel_v3";

  function iconSvg(name, size) {
    if (global.GokboruIconsV3 && typeof global.GokboruIconsV3.svg === "function") {
      return global.GokboruIconsV3.svg(name, { size: size || 17 });
    }
    return "";
  }

  function isPersonalIntelEnabled() {
    try {
      var val = global.localStorage && global.localStorage.getItem(INTEL_STORAGE_KEY);
      if (val === "0" || val === "false") return false;
    } catch (_e) { /* noop */ }
    return true;
  }

  function setPersonalIntelEnabled(enabled) {
    var flag = Boolean(enabled);
    try {
      if (global.localStorage) global.localStorage.setItem(INTEL_STORAGE_KEY, flag ? "1" : "0");
    } catch (_e) { /* noop */ }
    var sw = document.getElementById("gbPersonalIntelSwitchV3");
    if (sw) {
      sw.setAttribute("aria-checked", flag ? "true" : "false");
      sw.classList.toggle("is-on", flag);
    }
    if (typeof global.dispatchEvent === "function") {
      try {
        global.dispatchEvent(new CustomEvent("gokboru:personal-intel-change", { detail: { enabled: flag } }));
      } catch (_e2) { /* noop */ }
    }
    return flag;
  }

  function insertPrefixInComposer(prefix) {
    if (typeof global.closePlusMenu === "function") global.closePlusMenu();
    var input = document.getElementById("messageInput");
    if (!input) return;
    var cur = String(input.value || "");
    if (cur.indexOf(prefix) !== 0) {
      input.value = prefix + (cur ? " " + cur.replace(/^\s+/, "") : " ");
    }
    input.focus();
    try {
      input.setSelectionRange(input.value.length, input.value.length);
      input.dispatchEvent(new Event("input", { bubbles: true }));
    } catch (_e) { /* noop */ }
  }

  function triggerImageUpload() {
    if (typeof global.closePlusMenu === "function") global.closePlusMenu();
    var fileInput = document.getElementById("fileInput");
    if (!fileInput) return;
    var prevAccept = fileInput.getAttribute("accept") || "";
    fileInput.setAttribute("accept", "image/png,image/jpeg,image/webp,image/gif");
    fileInput.click();
    setTimeout(function () {
      if (prevAccept) fileInput.setAttribute("accept", prevAccept);
    }, 800);
  }

  function upgradePlusSheet() {
    var menu = document.getElementById("plusPopoverMenu");
    if (!menu || menu.getAttribute("data-gb-sheet-v3") === "1") return;
    menu.setAttribute("data-gb-sheet-v3", "1");
    menu.classList.add("gb-plus-sheet-v3");

    var intelOn = isPersonalIntelEnabled();

    menu.innerHTML =
      /* Üst 3 Kavisli Hızlı Kart: Dosyalar, Görsel, Not Defteri */
      '<div class="gb-plus-cards-v3">' +
        '<button type="button" id="gbPlusCardFiles" class="gb-plus-card-v3">' +
          '<span class="gb-plus-card-ico">' + iconSvg("paperclip", 19) + "</span>" +
          '<span class="gb-plus-card-lbl">Dosyalar</span>' +
        "</button>" +
        '<button type="button" id="gbPlusCardImages" class="gb-plus-card-v3">' +
          '<span class="gb-plus-card-ico">' + iconSvg("image", 19) + "</span>" +
          '<span class="gb-plus-card-lbl">Görsel</span>' +
        "</button>" +
        '<button type="button" id="gbPlusCardNotebook" class="gb-plus-card-v3">' +
          '<span class="gb-plus-card-ico">' + iconSvg("book", 19) + "</span>" +
          '<span class="gb-plus-card-lbl">Not Defteri</span>' +
        "</button>" +
      "</div>" +

      /* Orta Gruplu Araç Satırları */
      '<div class="gb-plus-list-v3">' +
        '<button type="button" id="plusModeBtn_council" class="gb-plus-row-v3">' +
          '<span class="gb-plus-row-left">' + iconSvg("scale", 17) + '<span><strong>Konsey</strong><small>Çift model hakemlik</small></span></span>' +
          '<span id="plusModeCheck_council" class="hidden gb-plus-row-chk">' + iconSvg("check", 15) + "</span>" +
        "</button>" +
        '<button type="button" id="plusModeBtn_devil" class="gb-plus-row-v3">' +
          '<span class="gb-plus-row-left">' + iconSvg("shield", 17) + '<span><strong>Çürüt</strong><small>Varsayım stres testi</small></span></span>' +
          '<span id="plusModeCheck_devil" class="hidden gb-plus-row-chk">' + iconSvg("check", 15) + "</span>" +
        "</button>" +
        '<button type="button" id="gbPlusRowResearch" class="gb-plus-row-v3">' +
          '<span class="gb-plus-row-left">' + iconSvg("compass", 17) + '<span><strong>Derin Araştırma</strong><small>DOI ve canlı kaynak sentezi</small></span></span>' +
          '<span class="gb-plus-row-chev">' + iconSvg("chevronRight", 15) + "</span>" +
        "</button>" +
        '<button type="button" id="gbPlusRowChart" class="gb-plus-row-v3">' +
          '<span class="gb-plus-row-left">' + iconSvg("chart", 17) + '<span><strong>Grafik &amp; Diyagram Çiz</strong><small>Etkileşimli vektör çizim</small></span></span>' +
          '<span class="gb-plus-row-chev">' + iconSvg("chevronRight", 15) + "</span>" +
        "</button>" +
        '<button type="button" id="autoSpeakToggle" class="gb-plus-row-v3">' +
          '<span class="gb-plus-row-left">' + iconSvg("headphones", 17) + '<span><strong>Sesli Okuma</strong><small>Yanıtları otomatik oku</small></span></span>' +
          '<span id="autoSpeakLabel" class="gb-plus-row-meta">Kapalı</span>' +
        "</button>" +
        '<button type="button" id="sidebarSelfCodeBtn" class="hidden gb-plus-row-v3">' +
          '<span class="gb-plus-row-left">' + iconSvg("terminal", 17) + '<span><strong>Öz-Geliştir</strong><small>Yönetici araçları</small></span></span>' +
          '<span class="gb-plus-row-chev">' + iconSvg("chevronRight", 15) + "</span>" +
        "</button>" +
      "</div>" +

      /* Alt Anahtar: Kişisel Zeka */
      '<div class="gb-plus-footer-v3">' +
        '<button type="button" id="gbPersonalIntelSwitchV3" role="switch" aria-checked="' + (intelOn ? "true" : "false") + '" class="gb-plus-toggle-row-v3' + (intelOn ? " is-on" : "") + '">' +
          '<span class="gb-plus-row-left">' + iconSvg("brain", 17) + '<span><strong>Kişisel Zeka</strong><small>Kişisel hafıza ve tercihler</small></span></span>' +
          '<span class="gb-switch-track-v3"><span class="gb-switch-thumb-v3"></span></span>' +
        "</button>" +
      "</div>";

    /* Olay bağlayıcıları (mevcut global işlevlerle tam uyumlu) */
    var btnFiles = document.getElementById("gbPlusCardFiles");
    if (btnFiles) btnFiles.addEventListener("click", function () {
      if (typeof global.triggerFileUploadFromPlus === "function") global.triggerFileUploadFromPlus();
    });

    var btnImg = document.getElementById("gbPlusCardImages");
    if (btnImg) btnImg.addEventListener("click", triggerImageUpload);

    var btnNb = document.getElementById("gbPlusCardNotebook");
    if (btnNb) btnNb.addEventListener("click", function () {
      if (typeof global.closePlusMenu === "function") global.closePlusMenu();
      if (typeof global.openWorkspace === "function") global.openWorkspace("fsrs");
    });

    var btnCouncil = document.getElementById("plusModeBtn_council");
    if (btnCouncil) btnCouncil.addEventListener("click", function () {
      if (typeof global.toggleSpecialMode === "function") global.toggleSpecialMode("council");
    });

    var btnDevil = document.getElementById("plusModeBtn_devil");
    if (btnDevil) btnDevil.addEventListener("click", function () {
      if (typeof global.toggleSpecialMode === "function") global.toggleSpecialMode("devil");
    });

    var btnRes = document.getElementById("gbPlusRowResearch");
    if (btnRes) btnRes.addEventListener("click", function () { insertPrefixInComposer("@Derin Araştırma"); });

    var btnChart = document.getElementById("gbPlusRowChart");
    if (btnChart) btnChart.addEventListener("click", function () { insertPrefixInComposer("@Çiz"); });

    var btnSpeak = document.getElementById("autoSpeakToggle");
    if (btnSpeak) btnSpeak.addEventListener("click", function () {
      if (typeof global.toggleAutoSpeak === "function") global.toggleAutoSpeak();
    });

    var btnSelf = document.getElementById("sidebarSelfCodeBtn");
    if (btnSelf) btnSelf.addEventListener("click", function () {
      if (typeof global.closePlusMenu === "function") global.closePlusMenu();
      if (typeof global.openWorkspace === "function") global.openWorkspace("selfcode");
    });

    var btnIntel = document.getElementById("gbPersonalIntelSwitchV3");
    if (btnIntel) btnIntel.addEventListener("click", function () {
      setPersonalIntelEnabled(!isPersonalIntelEnabled());
    });
  }

  global.GokboruComposerV3 = {
    INTEL_STORAGE_KEY: INTEL_STORAGE_KEY,
    isPersonalIntelEnabled: isPersonalIntelEnabled,
    setPersonalIntelEnabled: setPersonalIntelEnabled,
    upgradePlusSheet: upgradePlusSheet
  };

  if (typeof document !== "undefined") {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", upgradePlusSheet);
    } else {
      upgradePlusSheet();
    }
  }
})(typeof window !== "undefined" ? window : globalThis);
