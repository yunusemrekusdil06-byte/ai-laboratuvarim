/**
 * Faz 61 — Mermaid v13 Diyagram & Lazy-Load 3D Plotly Yönlendiricisi
 * Dosya: gokboru/static/diagram_and_3d_v2.js
 *
 * - engine="diagram" -> Mermaid v13 SVG çizimi (yüklü değilse temiz kod önizlemesi).
 * - 3D üretim fonksiyonu / yüzey -> yalnızca istendiğinde yerel vendor
 *   plotly.js-gl3d-dist-min.js betiğini tembel (lazy) yükler.
 * - window.GokboruChartRouterV2.render(container, spec) ile tüm chart-spec-v2
 *   motorlarını tek giriş noktasında birleştirir.
 */
(function (root) {
  "use strict";

  let _plotlyPromise = null;

  function loadPlotly3DLazy(scriptUrl) {
    if (root.Plotly) return Promise.resolve(root.Plotly);
    if (_plotlyPromise) return _plotlyPromise;
    _plotlyPromise = new Promise(function (resolve, reject) {
      const s = document.createElement("script");
      s.src = scriptUrl || "/static/vendor/plotly.js-gl3d-dist-min.js";
      s.async = true;
      s.onload = function () {
        resolve(root.Plotly);
      };
      s.onerror = function () {
        _plotlyPromise = null;
        reject(new Error("3D grafik modülü yüklenemedi."));
      };
      document.head.appendChild(s);
    });
    return _plotlyPromise;
  }

  async function renderDiagramV2(container, spec) {
    if (!container || !spec || spec.engine !== "diagram") return null;
    container.innerHTML = "";
    const code = String(spec.mermaid_code || "").trim();
    if (root.mermaid && typeof root.mermaid.render === "function") {
      const uid = "gb_mmd_" + Math.random().toString(36).slice(2, 9);
      const out = await root.mermaid.render(uid, code);
      container.innerHTML = out.svg || "";
      return {
        getSvgMarkup: function () {
          return out.svg || "";
        },
      };
    }
    const pre = document.createElement("pre");
    pre.className = "gb-mermaid-fallback";
    pre.textContent = code;
    container.appendChild(pre);
    return {
      getSvgMarkup: function () {
        return "";
      },
    };
  }

  function renderChartSpecV2(container, spec) {
    if (!spec || typeof spec !== "object") return null;
    if (spec.engine === "theory" && root.GokboruChartV2) {
      return root.GokboruChartV2.renderTheoryChartV2(container, spec);
    }
    if (spec.engine === "data" && root.GokboruDataChartV2) {
      return root.GokboruDataChartV2.renderDataChartV2(container, spec);
    }
    if (spec.engine === "diagram") {
      return renderDiagramV2(container, spec);
    }
    return null;
  }

  root.GokboruChartRouterV2 = {
    render: renderChartSpecV2,
    renderDiagramV2,
    loadPlotly3DLazy,
  };
})(typeof self !== "undefined" ? self : this);
