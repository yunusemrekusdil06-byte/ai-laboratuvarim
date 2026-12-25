/**
 * Faz 62 — MathJax v4 `tex-svg` Uyarlayıcısı (gokboru/static/math_svg_v2.js)
 *
 * KaTeX `<foreignObject>` boş PDF dışa aktarım hatasını önlemek için
 * MathJax v4 `tex-svg` motorunu sarmalar ve uzun blok denklemlerde
 * mobil/tablet taşmasını engelleyen yatay kaydırma koruması uygular.
 */
(function (root) {
  "use strict";

  function renderTexToSvg(tex, displayMode) {
    const clean = String(tex || "").trim();
    if (!clean) return "";
    if (root.MathJax && typeof root.MathJax.tex2svg === "function") {
      const node = root.MathJax.tex2svg(clean, { display: Boolean(displayMode) });
      const svg = node && node.querySelector ? node.querySelector("svg") : null;
      return svg ? new XMLSerializer().serializeToString(svg) : "";
    }
    return "";
  }

  function enhanceMathContainer(el) {
    if (!el) return;
    if (root.MathJax && typeof root.MathJax.typesetPromise === "function") {
      root.MathJax.typesetPromise([el]).catch(function () {});
    }
    const blocks = el.querySelectorAll("mjx-container[display='true']");
    blocks.forEach(function (blk) {
      blk.style.overflowX = "auto";
      blk.style.maxWidth = "100%";
      blk.style.display = "block";
    });
  }

  root.GokboruMathSvgV2 = {
    renderTexToSvg,
    enhanceMathContainer,
  };
})(typeof self !== "undefined" ? self : this);
