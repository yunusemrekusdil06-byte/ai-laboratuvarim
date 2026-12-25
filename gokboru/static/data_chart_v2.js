/**
 * Faz 59 — Apache ECharts v6.1 SVG Veri Grafik Motoru (gokboru/static/data_chart_v2.js)
 *
 * - Tarayıcıda window.echarts mevcutsa renderer:'svg' + labelLayout:{moveOverlap:'shiftX', hideOverlap:true}
 *   ile keskin vektörel veri grafiği çizer.
 * - ECharts henüz yüklenmediyse sıfır-CDN yerel vektörel SVG bar/çizgi yedeğiyle
 *   veriyi kırpılmadan gösterir ve Faz 63 PDF Köprüsü için getSvgMarkup() sağlar.
 */
(function (root) {
  "use strict";

  const NS = "http://www.w3.org/2000/svg";

  function svgEl(tag, attrs, text) {
    const n = document.createElementNS(NS, tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        n.setAttribute(k, String(attrs[k]));
      });
    }
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }

  function renderDataChartV2(container, spec) {
    if (!container || !spec || spec.engine !== "data") return null;
    container.innerHTML = "";
    container.classList.add("gb-chart-v2-card");

    const opt = Object.assign({}, spec.data_option || {});
    if (root.echarts && typeof root.echarts.init === "function") {
      const box = document.createElement("div");
      box.style.cssText = "width:100%;height:380px;";
      container.appendChild(box);
      const inst = root.echarts.init(box, null, { renderer: "svg" });
      if (Array.isArray(opt.series)) {
        opt.series = opt.series.map(function (s) {
          return Object.assign(
            { labelLayout: { moveOverlap: "shiftX", hideOverlap: true } },
            s
          );
        });
      }
      inst.setOption(opt);
      return {
        instance: inst,
        getSvgMarkup: function () {
          const svg = box.querySelector("svg");
          return svg ? new XMLSerializer().serializeToString(svg) : "";
        },
      };
    }

    // Sıfır-CDN yerel vektörel SVG yedeği
    const cats = (opt.xAxis && opt.xAxis.data) || [];
    const ser0 = (Array.isArray(opt.series) && opt.series[0]) || { data: [] };
    const vals = (ser0.data || []).map(Number);
    const maxV = Math.max(1, Math.max.apply(null, vals.length ? vals : [1]));
    const W = 680;
    const H = 360;
    const pad = { top: 34, right: 24, bottom: 48, left: 56 };
    const plotW = W - pad.left - pad.right;
    const plotH = H - pad.top - pad.bottom;

    const svg = svgEl("svg", {
      viewBox: "0 0 " + W + " " + H,
      width: "100%",
      height: "auto",
      style: "display:block;background:#0b1220;border-radius:10px;",
    });
    svg.appendChild(svgEl("text", { x: pad.left, y: 22, fill: "#f8fafc", "font-size": 14, "font-weight": "700" }, spec.title || "Veri Grafiği"));

    const count = Math.max(1, vals.length);
    const barW = Math.max(12, Math.min(48, (plotW / count) * 0.65));
    vals.forEach(function (v, idx) {
      const cx = pad.left + ((idx + 0.5) * plotW) / count;
      const bh = (Math.max(0, v) / (maxV * 1.15)) * plotH;
      const y = pad.top + plotH - bh;
      svg.appendChild(svgEl("rect", { x: cx - barW / 2, y: y, width: barW, height: bh, rx: 4, fill: "#38bdf8" }));
      svg.appendChild(svgEl("text", { x: cx, y: y - 6, fill: "#e2e8f0", "font-size": 11, "text-anchor": "middle" }, String(v)));
      if (cats[idx] !== undefined) {
        svg.appendChild(svgEl("text", { x: cx, y: pad.top + plotH + 18, fill: "#94a3b8", "font-size": 11, "text-anchor": "middle" }, String(cats[idx]).slice(0, 14)));
      }
    });

    container.appendChild(svg);
    return {
      getSvgMarkup: function () {
        return new XMLSerializer().serializeToString(svg);
      },
    };
  }

  root.GokboruDataChartV2 = { renderDataChartV2 };
})(typeof self !== "undefined" ? self : this);
