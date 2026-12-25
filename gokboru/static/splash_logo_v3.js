/* Gökbörü AI — Metalik GÖKBÖRÜ 3 Aşamalı Açılış Animasyonu (Faz 103)
 * 76353.jpg referansına birebir sadık:
 *   1) Sol harfler (G, Ö, K) soldan ve sağ harfler (B, Ö, R, Ü) sağdan gelip merkezde buluşur.
 *   2) Ö, Ö, Ü üzerindeki buz-mavisi ikiz kurt gözü noktaları yumuşakça parlar.
 *   3) Alttaki metalik içbükey kavis elle çizilir gibi soldan sağa çizilir.
 *   4) Yumuşak geçişle saf OLED uygulamaya geçilir (prefers-reduced-motion uyumlu).
 */
(function (global) {
  "use strict";

  var SPLASH_DURATION_MS = 2550;
  var dismissTimer = null;
  var isDismissed = false;

  function buildLogoSvg(idPrefix, animate) {
    var p = idPrefix || "gbSplash";
    var clsLeft = animate ? "gb-word-left" : "";
    var clsRight = animate ? "gb-word-right" : "";
    var clsEyes = animate ? "gb-wolf-eyes" : "";
    var clsArc = animate ? "gb-arc-stroke" : "";
    var clsGlow = animate ? "gb-arc-glow" : "";

    /* 76353.jpg: Fırçalanmış gümüş metalik tipografi, ikiz kurt gözü noktaları ve içbükey metalik kavis */
    return (
      '<svg class="gb-splash-svg" viewBox="0 0 520 148" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="GÖKBÖRÜ">' +
        "<defs>" +
          '<linearGradient id="' + p + 'Metal" x1="0%" y1="0%" x2="0%" y2="100%">' +
            '<stop offset="0%" stop-color="#f8fafc"/>' +
            '<stop offset="28%" stop-color="#cbd5e1"/>' +
            '<stop offset="52%" stop-color="#64748b"/>' +
            '<stop offset="76%" stop-color="#e2e8f0"/>' +
            '<stop offset="100%" stop-color="#475569"/>' +
          "</linearGradient>" +
          '<linearGradient id="' + p + 'ArcGrad" x1="0%" y1="0%" x2="100%" y2="0%">' +
            '<stop offset="0%" stop-color="#52525b" stop-opacity="0.25"/>' +
            '<stop offset="22%" stop-color="#cbd5e1" stop-opacity="0.9"/>' +
            '<stop offset="50%" stop-color="#ffffff" stop-opacity="1"/>' +
            '<stop offset="78%" stop-color="#cbd5e1" stop-opacity="0.9"/>' +
            '<stop offset="100%" stop-color="#52525b" stop-opacity="0.25"/>' +
          "</linearGradient>" +
          '<radialGradient id="' + p + 'EyeGlow" cx="50%" cy="50%" r="50%">' +
            '<stop offset="0%" stop-color="#f0f9ff" stop-opacity="1"/>' +
            '<stop offset="45%" stop-color="#38bdf8" stop-opacity="0.88"/>' +
            '<stop offset="100%" stop-color="#0284c7" stop-opacity="0"/>' +
          "</radialGradient>" +
          '<radialGradient id="' + p + 'ArcMist" cx="50%" cy="20%" r="55%">' +
            '<stop offset="0%" stop-color="#38bdf8" stop-opacity="0.34"/>' +
            '<stop offset="65%" stop-color="#0ea5e9" stop-opacity="0.08"/>' +
            '<stop offset="100%" stop-color="#000000" stop-opacity="0"/>' +
          "</radialGradient>" +
          '<filter id="' + p + 'Bevel" x="-10%" y="-15%" width="120%" height="140%">' +
            '<feDropShadow dx="0" dy="3" stdDeviation="3" flood-color="#000000" flood-opacity="0.85"/>' +
          "</filter>" +
        "</defs>" +

        /* Aşama 1: Sol grup (G O K) — Noktalar Aşama 2'de kurt gözü olarak ayrıca parlar */
        '<g class="' + clsLeft + '" filter="url(#' + p + 'Bevel)">' +
          '<text x="58" y="88" text-anchor="middle" font-family="Inter, system-ui, -apple-system, sans-serif" font-weight="700" font-size="64" letter-spacing="2" fill="url(#' + p + 'Metal)" stroke="rgba(255,255,255,0.28)" stroke-width="0.7">G</text>' +
          '<text x="128" y="88" text-anchor="middle" font-family="Inter, system-ui, -apple-system, sans-serif" font-weight="700" font-size="64" letter-spacing="2" fill="url(#' + p + 'Metal)" stroke="rgba(255,255,255,0.28)" stroke-width="0.7">O</text>' +
          '<text x="195" y="88" text-anchor="middle" font-family="Inter, system-ui, -apple-system, sans-serif" font-weight="700" font-size="64" letter-spacing="2" fill="url(#' + p + 'Metal)" stroke="rgba(255,255,255,0.28)" stroke-width="0.7">K</text>' +
        "</g>" +

        /* Aşama 1: Sağ grup (B O R U) */
        '<g class="' + clsRight + '" filter="url(#' + p + 'Bevel)">' +
          '<text x="260" y="88" text-anchor="middle" font-family="Inter, system-ui, -apple-system, sans-serif" font-weight="700" font-size="64" letter-spacing="2" fill="url(#' + p + 'Metal)" stroke="rgba(255,255,255,0.28)" stroke-width="0.7">B</text>' +
          '<text x="328" y="88" text-anchor="middle" font-family="Inter, system-ui, -apple-system, sans-serif" font-weight="700" font-size="64" letter-spacing="2" fill="url(#' + p + 'Metal)" stroke="rgba(255,255,255,0.28)" stroke-width="0.7">O</text>' +
          '<text x="396" y="88" text-anchor="middle" font-family="Inter, system-ui, -apple-system, sans-serif" font-weight="700" font-size="64" letter-spacing="2" fill="url(#' + p + 'Metal)" stroke="rgba(255,255,255,0.28)" stroke-width="0.7">R</text>' +
          '<text x="462" y="88" text-anchor="middle" font-family="Inter, system-ui, -apple-system, sans-serif" font-weight="700" font-size="64" letter-spacing="2" fill="url(#' + p + 'Metal)" stroke="rgba(255,255,255,0.28)" stroke-width="0.7">U</text>' +
        "</g>" +

        /* Aşama 2: Ö (x=128), Ö (x=328) ve Ü (x=462) üzerinde ikiz buz-mavisi kurt gözü noktaları */
        '<g class="' + clsEyes + '">' +
          /* İlk Ö */
          '<ellipse cx="117" cy="27" rx="11" ry="7" fill="url(#' + p + 'EyeGlow)"/>' +
          '<ellipse cx="139" cy="27" rx="11" ry="7" fill="url(#' + p + 'EyeGlow)"/>' +
          '<path d="M111 25 Q117 29 122 28 Q116 23 111 25 Z" fill="#e0f2fe"/>' +
          '<path d="M145 25 Q139 29 134 28 Q140 23 145 25 Z" fill="#e0f2fe"/>' +
          /* İkinci Ö */
          '<ellipse cx="317" cy="27" rx="11" ry="7" fill="url(#' + p + 'EyeGlow)"/>' +
          '<ellipse cx="339" cy="27" rx="11" ry="7" fill="url(#' + p + 'EyeGlow)"/>' +
          '<path d="M311 25 Q317 29 322 28 Q316 23 311 25 Z" fill="#e0f2fe"/>' +
          '<path d="M345 25 Q339 29 334 28 Q340 23 345 25 Z" fill="#e0f2fe"/>' +
          /* Ü */
          '<ellipse cx="451" cy="27" rx="11" ry="7" fill="url(#' + p + 'EyeGlow)"/>' +
          '<ellipse cx="473" cy="27" rx="11" ry="7" fill="url(#' + p + 'EyeGlow)"/>' +
          '<path d="M445 25 Q451 29 456 28 Q450 23 445 25 Z" fill="#e0f2fe"/>' +
          '<path d="M479 25 Q473 29 468 28 Q474 23 479 25 Z" fill="#e0f2fe"/>' +
        "</g>" +

        /* Aşama 3: Alttaki ince içbükey kavis + yumuşak metalik yansıma (soldan sağa çizilir) */
        '<ellipse class="' + clsGlow + '" cx="260" cy="126" rx="150" ry="18" fill="url(#' + p + 'ArcMist)"/>' +
        '<path class="' + clsArc + '" d="M 32 128 Q 260 92 488 128" stroke="url(#' + p + 'ArcGrad)" stroke-width="4.2" stroke-linecap="round" fill="none"/>' +
        '<path class="' + clsArc + '" d="M 72 123 Q 260 95 448 123" stroke="rgba(255,255,255,0.65)" stroke-width="1.2" stroke-linecap="round" fill="none"/>' +
      "</svg>"
    );
  }

  function renderWordmark(opts) {
    var compact = opts && opts.compact;
    if (compact) {
      return (
        '<span class="inline-flex items-center gap-1.5 select-none" aria-label="GÖKBÖRÜ">' +
          '<svg width="92" height="24" viewBox="0 0 520 148" fill="none" xmlns="http://www.w3.org/2000/svg">' +
            buildLogoSvg("gbHdr", false).replace(/^<svg[^>]*>/, "").replace(/<\/svg>$/, "") +
          "</svg>" +
        "</span>"
      );
    }
    return buildLogoSvg("gbMark", false);
  }

  function dismissSplashV3() {
    if (isDismissed) return;
    isDismissed = true;
    if (dismissTimer) {
      clearTimeout(dismissTimer);
      dismissTimer = null;
    }
    var el = document.getElementById("splashScreen");
    if (!el) return;
    el.classList.add("gb-splash-exit");
    setTimeout(function () {
      if (el && el.parentNode) el.remove();
    }, 440);
  }

  function mountSplash(forceReplay) {
    isDismissed = false;
    var el = document.getElementById("splashScreen");
    if (!el && forceReplay && document.body) {
      el = document.createElement("div");
      el.id = "splashScreen";
      document.body.appendChild(el);
    }
    if (!el) return;

    el.className = "gb-splash-v3";
    el.removeAttribute("style");
    el.onclick = dismissSplashV3;
    el.innerHTML =
      '<div class="gb-splash-stage">' +
        buildLogoSvg("gbSplash" + (forceReplay ? "R" : ""), true) +
      "</div>" +
      '<div class="gb-splash-footer">GÖKBÖRÜ AI &middot; Designed by Yunus Emre Kuşdil &amp; Samet Temizer</div>';

    /* Mevcut legacy dismissSplash'i bu v3 kapanışına bağla */
    global.dismissSplash = dismissSplashV3;

    var reduced = typeof global.matchMedia === "function" &&
      global.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var duration = reduced ? 650 : SPLASH_DURATION_MS;

    if (dismissTimer) clearTimeout(dismissTimer);
    dismissTimer = setTimeout(dismissSplashV3, duration);
  }

  function replay() {
    mountSplash(true);
  }

  global.GokboruSplashV3 = {
    mountSplash: mountSplash,
    dismiss: dismissSplashV3,
    replay: replay,
    renderWordmark: renderWordmark,
    SPLASH_DURATION_MS: SPLASH_DURATION_MS
  };

  if (typeof document !== "undefined") {
    /* Legacy 1400ms/1800ms zamanlayıcıyı bastırmak için hemen kancala */
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", function () { mountSplash(false); });
    } else {
      mountSplash(false);
    }
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && !isDismissed) dismissSplashV3();
    });
  }
})(typeof window !== "undefined" ? window : globalThis);
