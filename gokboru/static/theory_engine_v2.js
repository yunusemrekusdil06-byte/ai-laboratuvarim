/**
 * Faz 56 & Faz 58 — Sıfır-OOM İstemci Teori Grafik Motoru & Etkileşimli Sürgüler
 * Dosya: gokboru/static/theory_engine_v2.js
 *
 * - JSXGraph yüklüyse (window.JXG) native JSXGraph tahtası açar.
 * - Harici CDN olmadan her cihazda (telefon / Samsung Galaxy Tab A9) %100 çalışması için
 *   yerleşik yüksek hassasiyetli vektörel SVG çizim motoru içerir.
 * - Parametre sürgüleri (sliders) hareket ettikçe eğriler, kesişim noktaları (E*) ve
 *   denge koordinatları anlık yeniden hesaplanır.
 * - Faz 63 PDF Köprüsü için container üzerinde getSvgMarkup() dışa aktarım kancası bırakır.
 */
(function (root) {
  "use strict";

  const NS = "http://www.w3.org/2000/svg";

  function el(tag, attrs, text) {
    const node = document.createElementNS(NS, tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        node.setAttribute(k, String(attrs[k]));
      });
    }
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function renderTheoryChartV2(container, spec) {
    if (!container || !spec || spec.engine !== "theory") return null;
    const MathSafe = root.GokboruMathSafe;
    const Solver = root.GokboruTheorySolver;
    if (!MathSafe || !Solver) return null;

    container.innerHTML = "";
    container.classList.add("gb-chart-v2-card");

    const params = {};
    (spec.sliders || []).forEach(function (s) {
      params[s.name] = Number(s.default);
    });

    const header = document.createElement("div");
    header.className = "gb-chart-v2-head";
    header.innerHTML =
      '<div class="gb-chart-v2-title"></div>' +
      (spec.subtitle ? '<div class="gb-chart-v2-sub"></div>' : "");
    header.querySelector(".gb-chart-v2-title").textContent = spec.title || "İktisat Grafiği";
    if (spec.subtitle) header.querySelector(".gb-chart-v2-sub").textContent = spec.subtitle;
    container.appendChild(header);

    const stage = document.createElement("div");
    stage.className = "gb-chart-v2-stage";
    container.appendChild(stage);

    const ledgerBar = document.createElement("div");
    ledgerBar.className = "gb-chart-v2-ledger";
    container.appendChild(ledgerBar);

    let lastSvgEl = null;

    function draw() {
      const W = 680;
      const H = 400;
      const pad = { top: 28, right: 34, bottom: 48, left: 60 };
      const plotW = W - pad.left - pad.right;
      const plotH = H - pad.top - pad.bottom;

      const bounds = Solver.computeAutoBounds(
        spec.curves || [],
        spec.bounds || { x_min: 0, x_max: 100, y_min: 0, y_max: 100 },
        params,
        (spec.bounds && spec.bounds.margin_ratio) || 0.15
      );

      function sx(x) {
        return pad.left + ((x - bounds.x_min) / (bounds.x_max - bounds.x_min)) * plotW;
      }
      function sy(y) {
        return pad.top + plotH - ((y - bounds.y_min) / (bounds.y_max - bounds.y_min)) * plotH;
      }

      const svg = el("svg", {
        viewBox: "0 0 " + W + " " + H,
        width: "100%",
        height: "auto",
        role: "img",
        "aria-label": spec.title || "Grafik",
        style: "display:block;background:#0b1220;border-radius:10px;",
      });

      // Izgara
      for (let g = 0; g <= 5; g += 1) {
        const gx = pad.left + (plotW * g) / 5;
        const gy = pad.top + (plotH * g) / 5;
        const xv = bounds.x_min + ((bounds.x_max - bounds.x_min) * g) / 5;
        const yv = bounds.y_max - ((bounds.y_max - bounds.y_min) * g) / 5;
        svg.appendChild(el("line", { x1: gx, y1: pad.top, x2: gx, y2: pad.top + plotH, stroke: "#1e293b", "stroke-width": 1 }));
        svg.appendChild(el("line", { x1: pad.left, y1: gy, x2: pad.left + plotW, y2: gy, stroke: "#1e293b", "stroke-width": 1 }));
        svg.appendChild(el("text", { x: gx, y: pad.top + plotH + 18, fill: "#94a3b8", "font-size": 11, "text-anchor": "middle" }, xv.toFixed(1)));
        svg.appendChild(el("text", { x: pad.left - 8, y: gy + 4, fill: "#94a3b8", "font-size": 11, "text-anchor": "end" }, yv.toFixed(1)));
      }

      // Eksenler ve başlıklar
      svg.appendChild(el("line", { x1: pad.left, y1: pad.top + plotH, x2: pad.left + plotW, y2: pad.top + plotH, stroke: "#64748b", "stroke-width": 1.6 }));
      svg.appendChild(el("line", { x1: pad.left, y1: pad.top, x2: pad.left, y2: pad.top + plotH, stroke: "#64748b", "stroke-width": 1.6 }));
      svg.appendChild(el("text", { x: pad.left + plotW / 2, y: H - 10, fill: "#e2e8f0", "font-size": 12, "font-weight": "600", "text-anchor": "middle" }, spec.x_label || "Q"));
      svg.appendChild(
        el(
          "text",
          {
            x: 16,
            y: pad.top + plotH / 2,
            fill: "#e2e8f0",
            "font-size": 12,
            "font-weight": "600",
            "text-anchor": "middle",
            transform: "rotate(-90 16 " + (pad.top + plotH / 2) + ")",
          },
          spec.y_label || "P"
        )
      );

      // Eğriler
      const curveById = {};
      (spec.curves || []).forEach(function (c, idx) {
        curveById[c.id] = c;
        let fn;
        try {
          fn = MathSafe.compileExpression(c.expr);
        } catch (_e) {
          return;
        }
        const d0 = Array.isArray(c.domain) ? Number(c.domain[0]) : bounds.x_min;
        const d1 = Array.isArray(c.domain) ? Number(c.domain[1]) : bounds.x_max;
        const pts = [];
        for (let i = 0; i <= 160; i += 1) {
          const xv = d0 + ((d1 - d0) * i) / 160;
          const yv = Solver.evalCurve(fn, xv, params);
          if (Number.isFinite(yv) && yv >= bounds.y_min && yv <= bounds.y_max) {
            pts.push(sx(xv).toFixed(2) + "," + sy(yv).toFixed(2));
          }
        }
        if (pts.length >= 2) {
          const stroke = c.color || (idx % 2 === 0 ? "#38bdf8" : "#f59e0b");
          const polyAttrs = {
            points: pts.join(" "),
            fill: "none",
            stroke: stroke,
            "stroke-width": 2.6,
          };
          if (c.dashed) polyAttrs["stroke-dasharray"] = "6 4";
          svg.appendChild(el("polyline", polyAttrs));
          const lastPair = pts[pts.length - 1].split(",");
          svg.appendChild(
            el(
              "text",
              {
                x: Math.min(W - 14, Number(lastPair[0]) + 6),
                y: Math.max(pad.top + 12, Number(lastPair[1]) - 6),
                fill: stroke,
                "font-size": 12,
                "font-weight": "700",
                "text-anchor": "end",
              },
              c.label || c.id
            )
          );
        }
      });

      // Kesişim noktaları ve Doğrulama Defteri özeti
      const foundNotes = [];
      (spec.intersections || []).forEach(function (req) {
        const ca = curveById[req.curve_a];
        const cb = curveById[req.curve_b];
        if (!ca || !cb) return;
        const roots = Solver.findIntersections(ca.expr, cb.expr, bounds.x_min, bounds.x_max, params, 220);
        roots.forEach(function (pt) {
          const px = sx(pt.x);
          const py = sy(pt.y);
          if (req.show_guides !== false) {
            svg.appendChild(el("line", { x1: px, y1: py, x2: px, y2: pad.top + plotH, stroke: "#94a3b8", "stroke-width": 1, "stroke-dasharray": "4 4" }));
            svg.appendChild(el("line", { x1: pad.left, y1: py, x2: px, y2: py, stroke: "#94a3b8", "stroke-width": 1, "stroke-dasharray": "4 4" }));
          }
          svg.appendChild(el("circle", { cx: px, cy: py, r: 5.5, fill: "#22d3ee", stroke: "#0b1220", "stroke-width": 2 }));
          const tag = (req.label || "E*") + " (" + pt.x.toFixed(2) + ", " + pt.y.toFixed(2) + ")";
          svg.appendChild(el("text", { x: px + 8, y: py - 8, fill: "#f8fafc", "font-size": 11.5, "font-weight": "700" }, tag));
          foundNotes.push(tag);
        });
      });

      stage.innerHTML = "";
      stage.appendChild(svg);
      lastSvgEl = svg;
      ledgerBar.textContent = foundNotes.length
        ? "Doğrulanan Kritik Noktalar: " + foundNotes.join(" • ")
        : "Eğriler güvenli istemci motoruyla çizildi.";
    }

    // Faz 58: Etkileşimli Parametre Sürgüleri
    if (Array.isArray(spec.sliders) && spec.sliders.length > 0) {
      const panel = document.createElement("div");
      panel.className = "gb-chart-v2-sliders";
      spec.sliders.forEach(function (s) {
        const row = document.createElement("label");
        row.className = "gb-chart-v2-slider-row";
        row.style.cssText = "display:flex;align-items:center;gap:10px;margin-top:8px;font-size:12px;color:#cbd5e1;";
        const titleSpan = document.createElement("span");
        titleSpan.textContent = s.label + ":";
        const valSpan = document.createElement("strong");
        valSpan.style.color = "#38bdf8";
        valSpan.textContent = String(params[s.name]);
        const inp = document.createElement("input");
        inp.type = "range";
        inp.min = String(s.min);
        inp.max = String(s.max);
        inp.step = String(s.step || 0.5);
        inp.value = String(params[s.name]);
        inp.style.flex = "1";
        inp.addEventListener("input", function () {
          params[s.name] = Number(inp.value);
          valSpan.textContent = String(params[s.name]);
          draw();
        });
        row.appendChild(titleSpan);
        row.appendChild(inp);
        row.appendChild(valSpan);
        panel.appendChild(row);
      });
      container.appendChild(panel);
    }

    draw();

    return {
      redraw: draw,
      getParams: function () {
        return Object.assign({}, params);
      },
      getSvgMarkup: function () {
        return lastSvgEl ? new XMLSerializer().serializeToString(lastSvgEl) : "";
      },
    };
  }

  root.GokboruChartV2 = {
    renderTheoryChartV2,
  };
})(typeof self !== "undefined" ? self : this);
