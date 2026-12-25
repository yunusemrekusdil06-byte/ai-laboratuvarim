/* Gökbörü AI — Kavisli '@' Kurumsal Eklenti Seçici v3 (Faz 106)
 * Mesaj kutusunda '@' yazıldığında doğrudan #composerBox üstünde açılır.
 * Sıfır emoji, 1.75px monokrom SVG ikonlar, Türkçe katlamalı arama ve klavye gezinimi.
 */
(function (global) {
  "use strict";

  var PICKER_ID = "gbMentionPickerV3";
  var INPUT_ID = "messageInput";

  var PLUGINS = [
    { tag: "@Red Team", icon: "shield", label: "Red Team", desc: "Varsayımları zorla, zayıf noktaları bul" },
    { tag: "@Blue Team", icon: "layers", label: "Blue Team", desc: "Çapraz dosya regresyon ve mimari denetim" },
    { tag: "@Hardwork Team", icon: "scale", label: "Hardwork Team", desc: "Fırsat maliyeti ve marjinal verimlilik analizi" },
    { tag: "@Çiz", icon: "chart", label: "Çiz", desc: "Etkileşimli vektör grafik, IS-LM veya diyagram" },
    { tag: "@Derin Araştırma", icon: "compass", label: "Derin Araştırma", desc: "Akademik literatür, DOI ve canlı kaynak sentezi" },
    { tag: "@Adım Adım Öğren", icon: "graduation", label: "Adım Adım Öğren", desc: "Kavramları sınayarak ve aşamalı öğret" },
    { tag: "@GitHub", icon: "github", label: "GitHub", desc: "Depo, commit ve kod mimarisi analizi" },
    { tag: "@EVDS", icon: "chart", label: "TCMB EVDS", desc: "Canlı Türkiye makroekonomik serileri" },
    { tag: "@FRED", icon: "globe", label: "FRED ABD", desc: "Canlı küresel makroekonomik veriler" }
  ];

  var activeIdx = 0;
  var visible = [];
  var activeRange = null;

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

  function iconSvg(name) {
    if (global.GokboruIconsV3 && typeof global.GokboruIconsV3.svg === "function") {
      return global.GokboruIconsV3.svg(name, { size: 16 });
    }
    return "";
  }

  function ensurePicker() {
    var el = document.getElementById(PICKER_ID);
    if (el) return el;
    var box = document.getElementById("composerBox");
    var host = (box && box.parentNode) ? box.parentNode : document.body;
    el = document.createElement("div");
    el.id = PICKER_ID;
    el.className = "hidden gb-mention-v3";
    el.setAttribute("role", "listbox");
    el.setAttribute("aria-label", "Gökbörü Eklenti Seçici");
    host.insertBefore(el, box || null);
    return el;
  }

  function hide() {
    var el = document.getElementById(PICKER_ID);
    if (el) el.classList.add("hidden");
    activeRange = null;
    visible = [];
  }

  function applySelection(plugin) {
    var input = document.getElementById(INPUT_ID);
    if (!input || !plugin) return;
    var val = String(input.value || "");
    if (activeRange) {
      var before = val.slice(0, activeRange.start);
      var after = val.slice(activeRange.end);
      var ins = plugin.tag + " ";
      input.value = before + ins + after.replace(/^\s+/, "");
      var pos = before.length + ins.length;
      try { input.setSelectionRange(pos, pos); } catch (_e) { /* noop */ }
    } else {
      input.value = plugin.tag + " " + val;
    }
    hide();
    input.focus();
    try { input.dispatchEvent(new Event("input", { bubbles: true })); } catch (_e2) { /* noop */ }
  }

  function render(items) {
    var el = ensurePicker();
    visible = items;
    if (!items.length) {
      hide();
      return;
    }
    if (activeIdx >= items.length) activeIdx = 0;

    var html = '<div class="gb-mention-head-v3">Eklentiler ve Takımlar</div><div class="gb-mention-list-v3">';
    for (var i = 0; i < items.length; i++) {
      var p = items[i];
      var isAct = i === activeIdx;
      html +=
        '<button type="button" class="gb-mention-item-v3' + (isAct ? " is-active" : "") + '" data-idx="' + i + '" role="option" aria-selected="' + (isAct ? "true" : "false") + '">' +
          '<span class="gb-mention-ico-v3">' + iconSvg(p.icon) + "</span>" +
          '<span class="gb-mention-body-v3">' +
            '<span class="gb-mention-title-v3">' + p.tag + "</span>" +
            '<span class="gb-mention-desc-v3">' + p.desc + "</span>" +
          "</span>" +
        "</button>";
    }
    html += "</div>";
    el.innerHTML = html;
    el.classList.remove("hidden");

    var btns = el.querySelectorAll(".gb-mention-item-v3");
    for (var j = 0; j < btns.length; j++) {
      btns[j].addEventListener("mousedown", function (ev) {
        ev.preventDefault();
        var idx = Number(ev.currentTarget.getAttribute("data-idx"));
        if (!isNaN(idx) && visible[idx]) applySelection(visible[idx]);
      });
    }
  }

  function evaluateInput() {
    var input = document.getElementById(INPUT_ID);
    if (!input) return;
    var val = String(input.value || "");
    var caret = typeof input.selectionStart === "number" ? input.selectionStart : val.length;
    var prefix = val.slice(0, caret);
    var match = /(^|\s)@([^\s@]{0,24})$/.exec(prefix);
    if (!match) {
      hide();
      return;
    }
    var q = trFold(match[2] || "");
    var start = caret - match[2].length - 1;
    activeRange = { start: start, end: caret };

    var filtered = [];
    for (var i = 0; i < PLUGINS.length; i++) {
      var p = PLUGINS[i];
      var hay = trFold(p.tag + " " + p.label + " " + p.desc);
      if (!q || hay.indexOf(q) !== -1) filtered.push(p);
    }
    activeIdx = 0;
    render(filtered);
  }

  function openAll() {
    var input = document.getElementById(INPUT_ID);
    if (!input) return;
    var val = String(input.value || "");
    if (!/(^|\s)@$/.test(val)) {
      input.value = (val && !/\s$/.test(val) ? val + " @" : val + "@");
      try { input.setSelectionRange(input.value.length, input.value.length); } catch (_e) { /* noop */ }
    }
    evaluateInput();
    input.focus();
  }

  function bind() {
    var input = document.getElementById(INPUT_ID);
    if (!input || input.getAttribute("data-gb-mention-v3") === "1") return;
    input.setAttribute("data-gb-mention-v3", "1");

    input.addEventListener("input", evaluateInput);
    input.addEventListener("click", evaluateInput);
    input.addEventListener("keydown", function (ev) {
      var el = document.getElementById(PICKER_ID);
      if (!el || el.classList.contains("hidden") || !visible.length) return;
      if (ev.key === "ArrowDown") {
        ev.preventDefault();
        activeIdx = (activeIdx + 1) % visible.length;
        render(visible);
      } else if (ev.key === "ArrowUp") {
        ev.preventDefault();
        activeIdx = (activeIdx - 1 + visible.length) % visible.length;
        render(visible);
      } else if (ev.key === "Enter" || ev.key === "Tab") {
        ev.preventDefault();
        ev.stopPropagation();
        applySelection(visible[activeIdx]);
      } else if (ev.key === "Escape") {
        ev.preventDefault();
        hide();
      }
    }, true);

    document.addEventListener("click", function (ev) {
      var el = document.getElementById(PICKER_ID);
      if (el && !el.contains(ev.target) && ev.target !== input) hide();
    });
  }

  global.GokboruMentionV3 = {
    PLUGINS: PLUGINS,
    openAll: openAll,
    hide: hide,
    evaluateInput: evaluateInput,
    bind: bind
  };

  if (typeof document !== "undefined") {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", bind);
    } else {
      bind();
    }
  }
})(typeof window !== "undefined" ? window : globalThis);
