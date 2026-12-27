/* RC4: the V4 drawer transition policy, independent of the DOM renderer.
 * Legacy academic workspaceOpen is deliberately not the developer panel state.
 */
(function (root) {
  "use strict";

  function createPanelController({ state, getMode, isMobile, getLeftOpen, renderLeft, renderRight }) {
    function commitRight(open) {
      state.devPanelOpen = Boolean(open);
      renderRight(state.devPanelOpen);
      return state.devPanelOpen;
    }

    function setRightOpen(force) {
      const requested = typeof force === "boolean" ? force : !state.devPanelOpen;
      const next = requested && getMode() === "gelistirme";
      if (next && isMobile()) renderLeft(false);
      return commitRight(next);
    }

    function setLeftOpen(force) {
      const next = typeof force === "boolean" ? force : !getLeftOpen();
      if (next && isMobile()) commitRight(false);
      renderLeft(next);
      return next;
    }

    function reconcileViewport() {
      if (state.devPanelOpen && getMode() !== "gelistirme") commitRight(false);
      if (state.devPanelOpen && isMobile()) renderLeft(false);
    }

    return Object.freeze({ setRightOpen, setLeftOpen, reconcileViewport });
  }

  const ADMIN_ONLY_TABS = new Set(["selfcode", "beta"]);
  const ACADEMIC_TABS = new Set(["notes", "reports", "brier", "fsrs", "graph", "jobs", "selfcode", "beta"]);

  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function renderSafeMarkdownHtml(source, options) {
    const opts = options || {};
    const host = opts.window || root;
    const parser = opts.marked || (host && host.marked);
    const sanitizer = opts.DOMPurify || (host && host.DOMPurify);
    const text = String(source == null ? "" : source);
    const fallback = () => escapeHtml(text).replace(/\n/g, "<br>");
    if (!parser || typeof parser.parse !== "function" ||
        !sanitizer || sanitizer.isSupported !== true ||
        typeof sanitizer.sanitize !== "function") {
      return fallback();
    }
    try {
      const html = parser.parse(text);
      if (typeof html !== "string") return fallback();
      const safe = sanitizer.sanitize(html, {
        FORBID_TAGS: ["script", "style", "iframe", "object", "embed"],
      });
      return typeof safe === "string" ? safe : fallback();
    } catch (_) {
      return fallback();
    }
  }

  function createRequestGuard() {
    let seq = 0;
    return Object.freeze({
      next() { seq += 1; return seq; },
      isLatest(id) { return id === seq; },
      current() { return seq; },
      reset() { seq += 1; return seq; },
    });
  }

  function canAccessAcademicTab(tab, isAdmin) {
    const name = String(tab || "");
    if (!ACADEMIC_TABS.has(name)) return false;
    if (ADMIN_ONLY_TABS.has(name)) return Boolean(isAdmin);
    return true;
  }

  const api = Object.freeze({
    createPanelController,
    escapeHtml,
    renderSafeMarkdownHtml,
    createRequestGuard,
    canAccessAcademicTab,
  });
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.GokboruStudio = api;
})(typeof window !== "undefined" ? window : globalThis);
