/* Gökbörü AI — Kurumsal Monokrom SVG İkon Sözlüğü v3 (Faz 102)
 * Sıfır ham Unicode emoji: tüm arayüz kontrolleri için 1.75px çizgi kalınlığında
 * tek tip monokrom inline SVG ikonları ve otomatik DOM temizleyici.
 */
(function (global) {
  "use strict";

  var SVG_NS = "http://www.w3.org/2000/svg";

  /* 1.75px stroke, round cap/join, 24x24 kurumsal ikon seti */
  var ICONS = {
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h.01a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51h.01a1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v.01a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>',
    plus: '<path d="M12 5v14"/><path d="M5 12h14"/>',
    send: '<path d="M12 19V5"/><path d="m6 11 6-6 6 6"/>',
    stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
    mic: '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10a7 7 0 0 0 14 0"/><path d="M12 17v5"/>',
    paperclip: '<path d="m21.44 11.05-8.49 8.49a5.5 5.5 0 0 1-7.78-7.78l8.49-8.49a3.5 3.5 0 0 1 4.95 4.95l-8.49 8.49a1.5 1.5 0 0 1-2.12-2.12l7.78-7.78"/>',
    image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="m21 15-5-5-8 8"/>',
    book: '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>',
    folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    code: '<polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/>',
    terminal: '<polyline points="4 17 10 11 4 5"/><line x1="12" y1="19" x2="20" y2="19"/>',
    sparkles: '<path d="M12 3l1.6 4.4L18 9l-4.4 1.6L12 15l-1.6-4.4L6 9l4.4-1.6L12 3z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8L19 15z"/>',
    brain: '<path d="M9.5 3a3.5 3.5 0 0 0-3.3 4.6A3.5 3.5 0 0 0 5 14.3 3.5 3.5 0 0 0 9.5 20H12V3H9.5z"/><path d="M14.5 3a3.5 3.5 0 0 1 3.3 4.6 3.5 3.5 0 0 1 1.2 6.7A3.5 3.5 0 0 1 14.5 20H12V3h2.5z"/>',
    shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
    scale: '<path d="M12 3v18"/><path d="M5 7h14"/><path d="m5 7-2.5 6a3 3 0 0 0 5 0L5 7z"/><path d="m19 7-2.5 6a3 3 0 0 0 5 0L19 7z"/>',
    compass: '<circle cx="12" cy="12" r="9"/><polygon points="15.5 8.5 13.5 13.5 8.5 15.5 10.5 10.5 15.5 8.5"/>',
    graduation: '<path d="m22 10-10-5-10 5 10 5 10-5z"/><path d="M6 12v5c0 1.7 2.7 3 6 3s6-1.3 6-3v-5"/>',
    github: '<path d="M9 19c-4.3 1.4-4.3-2.5-6-3m12 5v-3.5c0-1 .1-1.4-.5-2 2.8-.3 5.5-1.4 5.5-6a4.6 4.6 0 0 0-1.3-3.2 4.2 4.2 0 0 0-.1-3.2s-1.1-.3-3.5 1.3a12.3 12.3 0 0 0-6.2 0C6.5 2.8 5.4 3.1 5.4 3.1a4.2 4.2 0 0 0-.1 3.2A4.6 4.6 0 0 0 4 9.5c0 4.6 2.7 5.7 5.5 6-.6.6-.6 1.2-.5 2V21"/>',
    globe: '<circle cx="12" cy="12" r="9"/><path d="M3.6 9h16.8"/><path d="M3.6 15h16.8"/><path d="M12 3a14 14 0 0 1 0 18"/><path d="M12 3a14 14 0 0 0 0 18"/>',
    sliders: '<line x1="4" y1="6" x2="20" y2="6"/><circle cx="9" cy="6" r="2"/><line x1="4" y1="12" x2="20" y2="12"/><circle cx="15" cy="12" r="2"/><line x1="4" y1="18" x2="20" y2="18"/><circle cx="10" cy="18" r="2"/>',
    chevronDown: '<polyline points="6 9 12 15 18 9"/>',
    chevronRight: '<polyline points="9 6 15 12 9 18"/>',
    chevronLeft: '<polyline points="15 6 9 12 15 18"/>',
    close: '<line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>',
    check: '<polyline points="20 6 9 17 4 12"/>',
    copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    refresh: '<path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/>',
    trash: '<polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/>',
    edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
    menu: '<line x1="4" y1="7" x2="20" y2="7"/><line x1="4" y1="12" x2="20" y2="12"/><line x1="4" y1="17" x2="20" y2="17"/>',
    sidebar: '<rect x="3" y="4" width="18" height="16" rx="2"/><line x1="9" y1="4" x2="9" y2="20"/>',
    user: '<circle cx="12" cy="8" r="4"/><path d="M4 20a8 8 0 0 1 16 0"/>',
    lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    bolt: '<polygon points="13 2 4 14 12 14 11 22 20 10 12 10 13 2"/>',
    layers: '<polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 12 12 17 22 12"/><polyline points="2 17 12 22 22 17"/>',
    chart: '<line x1="4" y1="20" x2="20" y2="20"/><rect x="6" y="11" width="3" height="7" rx="1"/><rect x="11" y="7" width="3" height="11" rx="1"/><rect x="16" y="4" width="3" height="14" rx="1"/>',
    fileText: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="13" y2="17"/>',
    headphones: '<path d="M3 18v-6a9 9 0 0 1 18 0v6"/><path d="M21 19a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3z"/><path d="M3 19a2 2 0 0 0 2 2h1a2 2 0 0 0 2-2v-3a2 2 0 0 0-2-2H3z"/>',
    play: '<polygon points="6 4 20 12 6 20 6 4"/>',
    externalLink: '<path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/>',
    pin: '<path d="M12 17v5"/><path d="M9 3h6l-1 7 3 3H7l3-3-1-7z"/>',
    mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><polyline points="3 7 12 13 21 7"/>',
    target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.5"/>'
  };

  /* Eski ham emoji -> kurumsal SVG ikon adı eşleşmesi */
  var EMOJI_TO_ICON = {
    "\u26A1": "bolt",
    "\u2726": "sparkles",
    "\u2696": "scale",
    "\u2696\uFE0F": "scale",
    "\u2709": "mail",
    "\u2709\uFE0F": "mail",
    "\u260D": "layers",
    "\uD83D\uDD12": "lock",
    "\uD83D\uDD0D": "search",
    "\u2699": "settings",
    "\u2699\uFE0F": "settings",
    "\uD83C\uDF10": "globe",
    "\uD83C\uDF93": "graduation",
    "\uD83C\uDFAF": "target",
    "\uD83D\uDCD8": "book",
    "\uD83D\uDE80": "sparkles"
  };

  var EMOJI_REGEX = /(\u2696\uFE0F?|\u2709\uFE0F?|\u2699\uFE0F?|\u26A1|\u2726|\u260D|\uD83D\uDD12|\uD83D\uDD0D|\uD83C\uDF10|\uD83C\uDF93|\uD83C\uDFAF|\uD83D\uDCD8|\uD83D\uDE80)/g;

  function svg(name, opts) {
    var path = ICONS[name] || ICONS.sparkles;
    var size = (opts && opts.size) || 18;
    var cls = "gb-ico-v3" + (opts && opts.className ? " " + opts.className : "");
    var aria = (opts && opts.label) ? ' role="img" aria-label="' + String(opts.label).replace(/"/g, "&quot;") + '"' : ' aria-hidden="true"';
    return '<svg class="' + cls + '" width="' + size + '" height="' + size + '" viewBox="0 0 24 24"' + aria + '>' + path + "</svg>";
  }

  function createSvgElement(name, opts) {
    var wrapper = document.createElement("span");
    wrapper.className = "inline-flex items-center justify-center shrink-0";
    wrapper.innerHTML = svg(name, opts);
    return wrapper.firstChild;
  }

  function stripEmojis(text) {
    return String(text || "").replace(EMOJI_REGEX, "").replace(/\s{2,}/g, " ").trim();
  }

  function hydrateChromeIcons(root) {
    var scope = root || document;
    if (!scope || !scope.querySelectorAll) return 0;
    var replaced = 0;
    var targets = scope.querySelectorAll("button, a, span, div.gb-plugin-icon, [data-gb-icon]");
    for (var i = 0; i < targets.length; i++) {
      var el = targets[i];
      if (!el || el.closest && el.closest("#messagesInner")) continue;

      /* Açıkça data-gb-icon verilmişse doğrudan SVG yerleştir */
      var explicit = el.getAttribute && el.getAttribute("data-gb-icon");
      if (explicit && ICONS[explicit] && !el.querySelector("svg.gb-ico-v3")) {
        el.innerHTML = svg(explicit, { size: Number(el.getAttribute("data-gb-icon-size")) || 18 });
        replaced++;
        continue;
      }

      /* Yalnızca kendi doğrudan metin düğümlerinde ham emoji varsa değiştir */
      var nodes = el.childNodes;
      for (var j = 0; j < nodes.length; j++) {
        var node = nodes[j];
        if (node.nodeType !== 3) continue;
        var val = node.nodeValue;
        if (!val || !EMOJI_REGEX.test(val)) continue;
        EMOJI_REGEX.lastIndex = 0;
        var match = EMOJI_REGEX.exec(val);
        EMOJI_REGEX.lastIndex = 0;
        if (!match) continue;
        var iconName = EMOJI_TO_ICON[match[0]];
        if (!iconName) continue;
        var cleaned = val.replace(EMOJI_REGEX, "").replace(/^\s+/, " ");
        node.nodeValue = cleaned;
        var icoEl = createSvgElement(iconName, { size: 15, className: "mr-1.5 opacity-80" });
        if (icoEl) {
          el.insertBefore(icoEl, node);
          replaced++;
        }
      }
    }
    return replaced;
  }

  function attachChromeObserver() {
    if (typeof MutationObserver === "undefined" || !document.body) return;
    var chromeIds = ["sidebar", "plusPopoverMenu", "slashPalette", "tierDropdownMenu", "workspaceDrawer"];
    var obs = new MutationObserver(function (mutations) {
      for (var i = 0; i < mutations.length; i++) {
        if (mutations[i].target) hydrateChromeIcons(mutations[i].target);
      }
    });
    for (var k = 0; k < chromeIds.length; k++) {
      var el = document.getElementById(chromeIds[k]);
      if (el) obs.observe(el, { childList: true, subtree: true });
    }
  }

  var api = {
    ICONS: ICONS,
    EMOJI_TO_ICON: EMOJI_TO_ICON,
    svg: svg,
    createSvgElement: createSvgElement,
    stripEmojis: stripEmojis,
    hydrateChromeIcons: hydrateChromeIcons
  };

  global.GokboruIconsV3 = api;

  if (typeof document !== "undefined") {
    var boot = function () {
      hydrateChromeIcons(document);
      attachChromeObserver();
    };
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", boot);
    } else {
      boot();
    }
  }
})(typeof window !== "undefined" ? window : globalThis);
