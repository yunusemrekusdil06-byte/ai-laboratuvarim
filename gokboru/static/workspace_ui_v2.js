/* Faz 84, 85, 87, 88, 89, 90 — İleri Arayüz Bileşenleri (gokboru/static/workspace_ui_v2.js)
 * Kenar çubuğu/çekmece durum makinesi, klavye kısayolları, Türkçe komut paleti,
 * kaynak çekmecesi ve kod bloğu daraltma/dil rozeti — %100 Yerel Vanilla JS.
 */
(function (root) {
  "use strict";

  var TR_MAP = {
    "Ç": "c", "ç": "c", "Ğ": "g", "ğ": "g",
    "İ": "i", "I": "i", "ı": "i",
    "Ö": "o", "ö": "o", "Ş": "s", "ş": "s",
    "Ü": "u", "ü": "u",
  };

  function trFoldJS(str) {
    return String(str || "")
      .replace(/[ÇçĞğİIıÖöŞşÜü]/g, function (ch) { return TR_MAP[ch] || ch; })
      .toLowerCase()
      .trim();
  }

  /* Faz 84-85: Duyarlı kenar çubuğu / mobil çekmece durum makinesi */
  function computeDrawerState(viewportWidth, isOpen) {
    var w = Number(viewportWidth) || 375;
    if (w <= 768) {
      return { mode: "overlay", visible: Boolean(isOpen), showBackdrop: Boolean(isOpen), lockBodyScroll: Boolean(isOpen) };
    }
    if (w < 1200) {
      return { mode: "collapsible", visible: Boolean(isOpen), showBackdrop: false, lockBodyScroll: false };
    }
    return { mode: "persistent", visible: isOpen !== false, showBackdrop: false, lockBodyScroll: false };
  }

  /* Faz 87: Klavye kısayol yönlendiricisi (metin girişini bozmadan) */
  function resolveShortcut(ev) {
    if (!ev) return null;
    var key = String(ev.key || "").toLowerCase();
    var mod = Boolean(ev.ctrlKey || ev.metaKey);
    var tag = String(ev.targetTag || "").toUpperCase();
    var inEditable = tag === "INPUT" || tag === "TEXTAREA" || Boolean(ev.isContentEditable);

    if (key === "escape") return "close_active_overlay";
    if (mod && key === "k") return "toggle_command_palette";
    if (inEditable) return null;
    if (mod && ev.shiftKey && key === "n") return "new_chat";
    if (mod && key === "/") return "focus_composer";
    return null;
  }

  /* Faz 88: Türkçe aksan duyarsız komut paleti filtresi */
  function filterCommands(query, commands) {
    var q = trFoldJS(query);
    var list = Array.isArray(commands) ? commands : [];
    if (!q) return list.slice();
    return list.filter(function (cmd) {
      var hay = trFoldJS((cmd.label || "") + " " + (cmd.keywords || "") + " " + (cmd.id || ""));
      return hay.indexOf(q) !== -1;
    });
  }

  /* Faz 89: Kaynak / atıf çekmecesi normalleştirici */
  function buildCitationDrawerItems(sources) {
    if (!Array.isArray(sources)) return [];
    return sources
      .filter(function (s) { return s && (s.title || s.url); })
      .map(function (s, idx) {
        return {
          index: idx + 1,
          title: String(s.title || "Kaynak " + (idx + 1)).trim().slice(0, 140),
          url: /^https?:\/\//i.test(String(s.url || "")) ? String(s.url).trim() : "",
          domain: String(s.domain || "").trim(),
        };
      });
  }

  /* Faz 90: Kod bloğu araç çubuğu ve otomatik katlama eşiği */
  function classifyCodeBlock(language, codeText, collapseThreshold) {
    var thr = typeof collapseThreshold === "number" ? collapseThreshold : 25;
    var lines = String(codeText || "").split(/\r?\n/);
    return {
      language: String(language || "text").trim().toLowerCase(),
      lineCount: lines.length,
      collapsible: lines.length > thr,
      copyable: String(codeText || "").trim().length > 0,
    };
  }

  var api = {
    trFoldJS: trFoldJS,
    computeDrawerState: computeDrawerState,
    resolveShortcut: resolveShortcut,
    filterCommands: filterCommands,
    buildCitationDrawerItems: buildCitationDrawerItems,
    classifyCodeBlock: classifyCodeBlock,
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    root.GokboruWorkspaceUIV2 = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
