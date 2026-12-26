/* Gökbörü AI — Gerçek Piksel 8 Katmanlı GÖKBÖRÜ Açılış & Kurt Gözü Kırpma (Faz 8)
 * - Sahte SVG metin veya çizilmiş kavis kullanmaz; 8 gerçek piksel şeffaf WebP katmanı kullanır.
 * - Aşama 1: 7 harf (G, Ö, K, B, Ö, R, Ü) 0.12s kademeli uçuşla tam koordinatına oturur.
 * - Aşama 2: 8. katman gerçek metalik alt kavis soldan sağa clip-path ile çizilir (1.5s -> 2.6s).
 * - Aşama 3: 3 çift camgöbeği kurt gözü gerçekçi göz kapağı kırpması yapar (2.65s -> 3.25s).
 * - Toplam ~4.0 sn; dokunulduğunda veya ESC ile anında geçilir.
 */
(function (global) {
  "use strict";

  var SPLASH_DURATION_MS = 4000;
  var dismissTimer = null;
  var isDismissed = false;

  var MANIFEST = {"version": "v4.5-eyes-intact-8layer", "width": 1437, "height": 785, "y_split": 479, "header_src": "/static/splash_assets/logo_header.webp", "layers": [{"id": "G", "char": "G", "kind": "letter", "has_eyes": false, "x": 0, "y": 0, "w": 223, "h": 479, "x_pct": 0.0, "y_pct": 0.0, "w_pct": 15.5184, "h_pct": 61.0191, "src": "/static/splash_assets/layer_0_G.webp"}, {"id": "O1", "char": "Ö", "kind": "letter", "has_eyes": true, "x": 223, "y": 0, "w": 237, "h": 479, "x_pct": 15.5184, "y_pct": 0.0, "w_pct": 16.4927, "h_pct": 61.0191, "src": "/static/splash_assets/layer_1_O1.webp"}, {"id": "K", "char": "K", "kind": "letter", "has_eyes": false, "x": 460, "y": 0, "w": 188, "h": 479, "x_pct": 32.0111, "y_pct": 0.0, "w_pct": 13.0828, "h_pct": 61.0191, "src": "/static/splash_assets/layer_2_K.webp"}, {"id": "B", "char": "B", "kind": "letter", "has_eyes": false, "x": 648, "y": 0, "w": 99, "h": 479, "x_pct": 45.0939, "y_pct": 0.0, "w_pct": 6.8894, "h_pct": 61.0191, "src": "/static/splash_assets/layer_3_B.webp"}, {"id": "O2", "char": "Ö", "kind": "letter", "has_eyes": true, "x": 747, "y": 0, "w": 301, "h": 479, "x_pct": 51.9833, "y_pct": 0.0, "w_pct": 20.9464, "h_pct": 61.0191, "src": "/static/splash_assets/layer_4_O2.webp"}, {"id": "R", "char": "R", "kind": "letter", "has_eyes": false, "x": 1048, "y": 0, "w": 162, "h": 479, "x_pct": 72.9297, "y_pct": 0.0, "w_pct": 11.2735, "h_pct": 61.0191, "src": "/static/splash_assets/layer_5_R.webp"}, {"id": "U", "char": "Ü", "kind": "letter", "has_eyes": true, "x": 1210, "y": 0, "w": 227, "h": 479, "x_pct": 84.2032, "y_pct": 0.0, "w_pct": 15.7968, "h_pct": 61.0191, "src": "/static/splash_assets/layer_6_U.webp"}, {"id": "arc", "char": "ARC", "kind": "arc", "has_eyes": false, "x": 0, "y": 479, "w": 1437, "h": 306, "x_pct": 0.0, "y_pct": 61.0191, "w_pct": 100.0, "h_pct": 38.9809, "src": "/static/splash_assets/layer_7_arc.webp"}], "wolf_eyes": [{"layer_id": "O1", "x_pct": 16.0752, "y_pct": 25.9873, "w_pct": 11.3431, "h_pct": 11.5924}, {"layer_id": "O2", "x_pct": 60.334, "y_pct": 27.1338, "w_pct": 8.977, "h_pct": 10.1911}, {"layer_id": "U", "x_pct": 88.2394, "y_pct": 27.2611, "w_pct": 8.142, "h_pct": 10.3185}]};

  function buildRealPixelStage(animate) {
    var html = '<div class="gb-px-logo-stage' + (animate ? " is-animated" : " is-static") + '" role="img" aria-label="GÖKBÖRÜ" style="aspect-ratio:' + MANIFEST.width + "/" + MANIFEST.height + ';">';
    for (var i = 0; i < MANIFEST.layers.length; i++) {
      var lyr = MANIFEST.layers[i];
      var posStyle =
        "left:" + lyr.x_pct + "%;" +
        "top:" + lyr.y_pct + "%;" +
        "width:" + lyr.w_pct + "%;" +
        "height:" + lyr.h_pct + "%;";
      if (lyr.kind === "letter") {
        var delay = (0.12 * i).toFixed(2) + "s";
        posStyle += "--gb-from-x:" + lyr.fromX + ";--gb-from-y:" + lyr.fromY + ";--gb-delay:" + delay + ";";
        html +=
          '<img class="gb-px-layer gb-px-letter" data-layer-id="' + lyr.id + '" src="' + lyr.src + '" alt="' + lyr.char + '" decoding="sync" draggable="false" style="' + posStyle + '"/>';
      } else {
        html +=
          '<img class="gb-px-layer gb-px-arc" data-layer-id="arc" src="' + lyr.src + '" alt="" decoding="sync" draggable="false" style="' + posStyle + '"/>';
        if (animate) { html += '<div class="gb-splash-arc-neon-glow" aria-hidden="true"></div>'; }
      }
    }
    if (animate) {
      for (var e = 0; e < MANIFEST.wolf_eyes.length; e++) {
        var eye = MANIFEST.wolf_eyes[e];
        var eStyle =
          "left:" + (eye.x_pct - 0.6).toFixed(3) + "%;" +
          "top:" + (eye.y_pct - 0.8).toFixed(3) + "%;" +
          "width:" + (eye.w_pct + 1.2).toFixed(3) + "%;" +
          "height:" + (eye.h_pct + 1.6).toFixed(3) + "%;";
        html += '<div class="gb-wolf-eyelid" data-eye="' + eye.layer_id + '" style="' + eStyle + '"><span class="gb-eyelid-top"></span><span class="gb-eyelid-bot"></span></div>';
      }
    }
    html += "</div>";
    return html;
  }

  function renderWordmark(opts) {
    var compact = opts && opts.compact;
    if (compact) {
      return (
        '<span class="inline-flex items-center select-none" aria-label="GÖKBÖRÜ">' +
          '<img src="' + MANIFEST.header_src + '" alt="GÖKBÖRÜ" class="gb-header-pixel-logo" decoding="async" draggable="false"/>' +
        "</span>"
      );
    }
    return buildRealPixelStage(false);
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
    }, 420);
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
      '<div class="gb-splash-stage gb-splash-stack-v4">' +
        '<img src="/static/splash_assets/gokboru_shape_transparent.webp" alt="Gökbörü" class="gb-splash-emblem-v4" decoding="sync" draggable="false" />' +
        buildRealPixelStage(true) +
      "</div>" +
      '<div class="gb-splash-footer">GÖKBÖRÜ AI &middot; Designed by Yunus Emre Kuşdil</div>';

    global.dismissSplash = dismissSplashV3;

    var reduced = typeof global.matchMedia === "function" &&
      global.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var duration = reduced ? 700 : SPLASH_DURATION_MS;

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
    MANIFEST: MANIFEST,
    SPLASH_DURATION_MS: SPLASH_DURATION_MS
  };

  if (typeof document !== "undefined") {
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
