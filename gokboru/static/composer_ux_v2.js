/* Faz 86 — Mobil Klavye, Otomatik Büyüyen Mesaj Kutusu & Dürüst Mod Rozeti (gokboru/static/composer_ux_v2.js)
 * %100 Yerel Vanilla JS — Sıfır harici kütüphane, sıfır dinamik kod yürütme.
 */
(function (root) {
  "use strict";

  var MIN_HEIGHT_PX = 44;
  var MAX_HEIGHT_PX = 180;

  var TIER_LABELS = {
    yalin: "Yalın",
    alaz: "Alaz",
    kun: "Kün v2",
  };

  function computeTextareaHeight(scrollHeight, minPx, maxPx) {
    var lo = typeof minPx === "number" ? minPx : MIN_HEIGHT_PX;
    var hi = typeof maxPx === "number" ? maxPx : MAX_HEIGHT_PX;
    var raw = Number(scrollHeight) || lo;
    if (raw < lo) return lo;
    if (raw > hi) return hi;
    return Math.round(raw);
  }

  function buildComposerSubmitDecision(eventLike, isMobileViewport) {
    if (!eventLike || eventLike.key !== "Enter") {
      return { shouldSubmit: false, reason: "not_enter" };
    }
    if (eventLike.isComposing || eventLike.keyCode === 229) {
      return { shouldSubmit: false, reason: "ime_composing" };
    }
    if (eventLike.shiftKey) {
      return { shouldSubmit: false, reason: "newline_shift_enter" };
    }
    if (isMobileViewport) {
      return { shouldSubmit: false, reason: "mobile_enter_newline" };
    }
    return { shouldSubmit: true, reason: "desktop_enter_submit" };
  }

  function formatTierBadge(requestedTier, resolvedTier) {
    var req = String(requestedTier || "alaz").toLowerCase();
    var res = String(resolvedTier || req).toLowerCase();
    var reqLabel = TIER_LABELS[req] || "Alaz";
    var resLabel = TIER_LABELS[res] || reqLabel;
    var downgraded = req !== res;
    return {
      requestedTier: req,
      resolvedTier: res,
      label: resLabel,
      downgraded: downgraded,
      notice: downgraded
        ? reqLabel + " kotası dolu olduğu için yanıt " + resLabel + " katmanıyla üretildi."
        : "",
    };
  }

  function bindVisualViewportKeyboardOffset(doc, win) {
    if (!win || !win.visualViewport || !doc || !doc.documentElement) {
      return function () {};
    }
    var update = function () {
      var vv = win.visualViewport;
      var offset = Math.max(0, Math.round(win.innerHeight - vv.height - vv.offsetTop));
      doc.documentElement.style.setProperty("--gb-keyboard-offset", offset + "px");
    };
    win.visualViewport.addEventListener("resize", update);
    win.visualViewport.addEventListener("scroll", update);
    update();
    return function () {
      win.visualViewport.removeEventListener("resize", update);
      win.visualViewport.removeEventListener("scroll", update);
    };
  }

  var api = {
    MIN_HEIGHT_PX: MIN_HEIGHT_PX,
    MAX_HEIGHT_PX: MAX_HEIGHT_PX,
    computeTextareaHeight: computeTextareaHeight,
    buildComposerSubmitDecision: buildComposerSubmitDecision,
    formatTierBadge: formatTierBadge,
    bindVisualViewportKeyboardOffset: bindVisualViewportKeyboardOffset,
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    root.GokboruComposerV2 = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
