/* Gökbörü AI — Gruplu OLED Ayarlar, Özelleştir & Türkçe Katlamalı Hafıza v3 (Faz 109)
 * Gemini / ChatGPT / Kimi standardında #161618 yuvarlak kart grupları,
 * 1px saç teli ayırıcılar, sağ oklar (>) ve tr_fold() destekli anlık hafıza araması.
 */
(function (global) {
  "use strict";

  function trFold(str) {
    return String(str || "")
      .replace(/İ/g, "i").replace(/I/g, "i").replace(/ı/g, "i")
      .replace(/Ğ/g, "g").replace(/ğ/g, "g")
      .replace(/Ü/g, "u").replace(/ü/g, "u")
      .replace(/Ş/g, "s").replace(/ş/g, "s")
      .replace(/Ö/g, "o").replace(/ö/g, "o")
      .replace(/Ç/g, "c").replace(/ç/g, "c")
      .toLowerCase();
  }

  function iconSvg(name, size) {
    if (global.GokboruIconsV3 && typeof global.GokboruIconsV3.svg === "function") {
      return global.GokboruIconsV3.svg(name, { size: size || 17 });
    }
    return "";
  }

  function filterMemoryCardsClientSide() {
    var input = document.getElementById("memorySearchInput");
    var list = document.getElementById("memoryListContainer") || document.getElementById("memoriesList");
    if (!input || !list) return;
    var q = trFold(input.value).trim();
    var cards = list.children;
    for (var i = 0; i < cards.length; i++) {
      var card = cards[i];
      if (!q) {
        card.style.display = "";
      } else {
        var text = trFold(card.textContent || "");
        card.style.display = text.indexOf(q) !== -1 ? "" : "none";
      }
    }
  }

  function buildCustomizePanelHtml() {
    var curMode = (global.GokboruModeV3 && global.GokboruModeV3.getMode) ? global.GokboruModeV3.getMode() : "genel";
    var modeLabel = curMode === "gelistirme" ? "Geliştirme" : "Genel";
    var intelOn = (global.GokboruComposerV3 && global.GokboruComposerV3.isPersonalIntelEnabled)
      ? global.GokboruComposerV3.isPersonalIntelEnabled() : true;

    return (
      '<div class="gb-set-group-v3">' +
        '<div class="gb-set-group-title-v3">Özelleştir</div>' +
        '<div class="gb-set-card-v3">' +
          '<button type="button" class="gb-set-row-v3" data-gb-nav="memories">' +
            '<span class="gb-set-row-left-v3">' +
              '<span class="gb-set-ico-v3">' + iconSvg("brain", 17) + "</span>" +
              '<span class="gb-set-txt-v3"><strong>Bellek &amp; Kişisel Zeka</strong><small>Öğrenilen tercihler ve kurallar</small></span>' +
            "</span>" +
            '<span class="gb-set-row-right-v3"><span class="gb-set-val-v3">' + (intelOn ? "Açık" : "Kapalı") + "</span>" + iconSvg("chevronRight", 15) + "</span>" +
          "</button>" +
          '<button type="button" class="gb-set-row-v3" data-gb-nav="profile">' +
            '<span class="gb-set-row-left-v3">' +
              '<span class="gb-set-ico-v3">' + iconSvg("sliders", 17) + "</span>" +
              '<span class="gb-set-txt-v3"><strong>Çalışma Biçimi</strong><small>Çekirdek profil, ton ve anlatım kuralları</small></span>' +
            "</span>" +
            '<span class="gb-set-row-right-v3"><span class="gb-set-val-v3">' + modeLabel + "</span>" + iconSvg("chevronRight", 15) + "</span>" +
          "</button>" +
          '<button type="button" class="gb-set-row-v3" id="gbSetRowPluginsV3">' +
            '<span class="gb-set-row-left-v3">' +
              '<span class="gb-set-ico-v3">' + iconSvg("layers", 17) + "</span>" +
              '<span class="gb-set-txt-v3"><strong>Eklentiler ve Takımlar</strong><small>@Red Team, @Blue Team, @Hardwork Team, @Çiz</small></span>' +
            "</span>" +
            '<span class="gb-set-row-right-v3"><span class="gb-set-val-v3">9 Aktif</span>' + iconSvg("chevronRight", 15) + "</span>" +
          "</button>" +
        "</div>" +
      "</div>" +

      '<div class="gb-set-group-v3">' +
        '<div class="gb-set-group-title-v3">Bağlı Araçlar ve Kaynaklar</div>' +
        '<div class="gb-set-card-v3">' +
          '<div class="gb-set-row-v3 is-static">' +
            '<span class="gb-set-row-left-v3">' +
              '<span class="gb-set-ico-v3">' + iconSvg("chart", 17) + "</span>" +
              '<span class="gb-set-txt-v3"><strong>TCMB EVDS &amp; FRED</strong><small>Canlı makroekonomik seriler ve Fisher ayrımı</small></span>' +
            "</span>" +
            '<span class="gb-set-row-right-v3"><span class="gb-set-pill-v3">Hazır</span></span>' +
          "</div>" +
          '<div class="gb-set-row-v3 is-static">' +
            '<span class="gb-set-row-left-v3">' +
              '<span class="gb-set-ico-v3">' + iconSvg("graduation", 17) + "</span>" +
              '<span class="gb-set-txt-v3"><strong>OpenAlex Akademik Kapı</strong><small>Gerçek DOI ve hakemli literatür taraması</small></span>' +
            "</span>" +
            '<span class="gb-set-row-right-v3"><span class="gb-set-pill-v3">Hazır</span></span>' +
          "</div>" +
          '<button type="button" class="gb-set-row-v3" data-gb-nav="security">' +
            '<span class="gb-set-row-left-v3">' +
              '<span class="gb-set-ico-v3">' + iconSvg("lock", 17) + "</span>" +
              '<span class="gb-set-txt-v3"><strong>Hesap, PIN ve Gizlilik</strong><small>Profil kilidi ve oturum güvenliği</small></span>' +
            "</span>" +
            '<span class="gb-set-row-right-v3">' + iconSvg("chevronRight", 15) + "</span>" +
          "</button>" +
        "</div>" +
      "</div>" +

      '<div class="gb-set-group-v3">' +
        '<div class="gb-set-group-title-v3">Görünüm ve Açılış</div>' +
        '<div class="gb-set-card-v3">' +
          '<div class="gb-set-row-v3 is-static">' +
            '<span class="gb-set-row-left-v3">' +
              '<span class="gb-set-ico-v3">' + iconSvg("sparkles", 17) + "</span>" +
              '<span class="gb-set-txt-v3"><strong>Saf OLED Koyu Tema</strong><small>#000000 / #0a0a0b yüksek kontrastlı kurumsal arayüz</small></span>' +
            "</span>" +
            '<span class="gb-set-row-right-v3"><span class="gb-set-pill-v3">Aktif</span></span>' +
          "</div>" +
          '<button type="button" class="gb-set-row-v3" id="gbSetReplaySplashV3">' +
            '<span class="gb-set-row-left-v3">' +
              '<span class="gb-set-ico-v3">' + iconSvg("play", 17) + "</span>" +
              '<span class="gb-set-txt-v3"><strong>GÖKBÖRÜ Açılış Animasyonu</strong><small>Metalik logo ve kavis açılışını tekrar izle</small></span>' +
            "</span>" +
            '<span class="gb-set-row-right-v3">' + iconSvg("chevronRight", 15) + "</span>" +
          "</button>" +
        "</div>" +
      "</div>"
    );
  }

  function activateTabV3(tab) {
    var target = tab || "customize";
    var allTabs = ["customize", "profile", "memories", "lessons", "security", "backup"];
    for (var i = 0; i < allTabs.length; i++) {
      var t = allTabs[i];
      var cap = t.charAt(0).toUpperCase() + t.slice(1);
      var btn = document.getElementById("tabBtn" + cap);
      var pnl = document.getElementById("tabPanel" + cap);
      var isAct = t === target;
      if (btn) {
        btn.classList.toggle("gb-set-tab-active-v3", isAct);
        btn.classList.toggle("gb-set-tab-v3", true);
        btn.classList.remove("border-sky-400", "text-sky-300");
      }
      if (pnl) pnl.classList.toggle("hidden", !isAct);
    }
    if (target === "customize") {
      var cp = document.getElementById("tabPanelCustomize");
      if (cp) {
        cp.innerHTML = buildCustomizePanelHtml();
        bindCustomizePanelEvents(cp);
      }
    }
  }

  function bindCustomizePanelEvents(root) {
    var navBtns = root.querySelectorAll("[data-gb-nav]");
    for (var i = 0; i < navBtns.length; i++) {
      navBtns[i].addEventListener("click", function (ev) {
        activateTabV3(ev.currentTarget.getAttribute("data-gb-nav"));
      });
    }
    var plugBtn = document.getElementById("gbSetRowPluginsV3");
    if (plugBtn) {
      plugBtn.addEventListener("click", function () {
        if (typeof global.closeSettingsModal === "function") global.closeSettingsModal();
        if (global.GokboruMentionV3 && typeof global.GokboruMentionV3.openAll === "function") {
          global.GokboruMentionV3.openAll();
        }
      });
    }
    var splashBtn = document.getElementById("gbSetReplaySplashV3");
    if (splashBtn) {
      splashBtn.addEventListener("click", function () {
        if (typeof global.closeSettingsModal === "function") global.closeSettingsModal();
        if (global.GokboruSplashV3 && typeof global.GokboruSplashV3.replay === "function") {
          global.GokboruSplashV3.replay();
        }
      });
    }
  }

  function upgradeSettingsModal() {
    var modal = document.getElementById("settingsModal");
    if (!modal || modal.getAttribute("data-gb-settings-v3") === "1") return;
    modal.setAttribute("data-gb-settings-v3", "1");
    modal.classList.add("gb-settings-modal-v3");

    var tabBtnProfile = document.getElementById("tabBtnProfile");
    if (tabBtnProfile && tabBtnProfile.parentNode && !document.getElementById("tabBtnCustomize")) {
      var custBtn = document.createElement("button");
      custBtn.id = "tabBtnCustomize";
      custBtn.type = "button";
      custBtn.className = "gb-set-tab-v3 whitespace-nowrap";
      custBtn.textContent = "Özelleştir";
      custBtn.addEventListener("click", function () { activateTabV3("customize"); });
      tabBtnProfile.parentNode.insertBefore(custBtn, tabBtnProfile);
    }

    var tabPanelProfile = document.getElementById("tabPanelProfile");
    if (tabPanelProfile && tabPanelProfile.parentNode && !document.getElementById("tabPanelCustomize")) {
      var custPanel = document.createElement("div");
      custPanel.id = "tabPanelCustomize";
      custPanel.className = "space-y-5";
      custPanel.innerHTML = buildCustomizePanelHtml();
      bindCustomizePanelEvents(custPanel);
      tabPanelProfile.parentNode.insertBefore(custPanel, tabPanelProfile);
    }

    /* Mevcut switchSettingsTab işlevini v3 ile sar (eski çağrılar %100 çalışır) */
    var origSwitch = global.switchSettingsTab;
    global.switchSettingsTab = function (tab) {
      if (tab === "customize") {
        activateTabV3("customize");
        return;
      }
      if (typeof origSwitch === "function") {
        try { origSwitch(tab); } catch (_e) { /* noop */ }
      }
      activateTabV3(tab);
    };

    /* Hafıza arama kutusuna anlık tr_fold() filtresi ekle */
    var memSearch = document.getElementById("memorySearchInput");
    if (memSearch && memSearch.getAttribute("data-gb-trfold") !== "1") {
      memSearch.setAttribute("data-gb-trfold", "1");
      memSearch.addEventListener("input", filterMemoryCardsClientSide);
    }
  }

  global.GokboruSettingsV3 = {
    trFold: trFold,
    upgrade: upgradeSettingsModal,
    activateTab: activateTabV3,
    filterMemories: filterMemoryCardsClientSide
  };

  if (typeof document !== "undefined") {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", upgradeSettingsModal);
    } else {
      upgradeSettingsModal();
    }
  }
})(typeof window !== "undefined" ? window : globalThis);
