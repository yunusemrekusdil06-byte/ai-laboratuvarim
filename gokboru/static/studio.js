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

  const api = Object.freeze({ createPanelController });
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.GokboruStudio = api;
})(typeof window !== "undefined" ? window : globalThis);
