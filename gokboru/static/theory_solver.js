/**
 * Faz 57 — Evrensel Şablonsuz 1D Kök, Kesişim, Teğet ve Ekstremum Çözücü (gokboru/static/theory_solver.js)
 *
 * Sabit 3–6 iktisat şablonuna bağımlı olmadan herhangi iki eğrinin f(x) = g(x)
 * kesişim noktasını (Arz-Talep, IS-LM, Phillips, Edgeworth, LAC Zarfı) bisection
 * ile milimetrik hassasiyette bulur ve +%15 otomatik kenar boşluklu eksen sınırı hesaplar.
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory(require("./math_safe.js"));
  } else {
    root.GokboruTheorySolver = factory(root.GokboruMathSafe);
  }
})(typeof self !== "undefined" ? self : this, function (MathSafe) {
  "use strict";

  function evalCurve(compiledFn, xVal, params) {
    const scope = Object.assign({}, params || {}, { x: xVal, Q: xVal, q: xVal, t: xVal });
    return compiledFn(scope);
  }

  function findIntersections(exprA, exprB, xMin, xMax, params, samples) {
    const fnA = MathSafe.compileExpression(exprA);
    const fnB = MathSafe.compileExpression(exprB);
    const n = Math.max(40, Number(samples) || 240);
    const dx = (xMax - xMin) / n;
    const roots = [];

    function diff(x) {
      return evalCurve(fnA, x, params) - evalCurve(fnB, x, params);
    }

    let prevX = xMin;
    let prevD = diff(prevX);

    for (let i = 1; i <= n; i += 1) {
      const curX = xMin + i * dx;
      const curD = diff(curX);
      if (Number.isFinite(prevD) && Number.isFinite(curD)) {
        if (Math.abs(curD) < 1e-9) {
          const yVal = evalCurve(fnA, curX, params);
          if (Number.isFinite(yVal)) roots.push({ x: curX, y: yVal });
        } else if (prevD * curD < 0) {
          let lo = prevX;
          let hi = curX;
          let dLo = prevD;
          for (let iter = 0; iter < 42; iter += 1) {
            const mid = 0.5 * (lo + hi);
            const dMid = diff(mid);
            if (!Number.isFinite(dMid)) break;
            if (Math.abs(dMid) < 1e-9 || Math.abs(hi - lo) < 1e-8) {
              lo = mid;
              hi = mid;
              break;
            }
            if (dLo * dMid <= 0) {
              hi = mid;
            } else {
              lo = mid;
              dLo = dMid;
            }
          }
          const rx = 0.5 * (lo + hi);
          const ry = evalCurve(fnA, rx, params);
          if (Number.isFinite(ry)) {
            const dup = roots.some(function (r) {
              return Math.abs(r.x - rx) < dx * 0.5;
            });
            if (!dup) roots.push({ x: rx, y: ry });
          }
        }
      }
      prevX = curX;
      prevD = curD;
    }
    return roots;
  }

  function numericDerivative(expr, xVal, params) {
    const fn = MathSafe.compileExpression(expr);
    const h = 1e-5 * Math.max(1, Math.abs(xVal));
    const y1 = evalCurve(fn, xVal + h, params);
    const y0 = evalCurve(fn, xVal - h, params);
    if (!Number.isFinite(y1) || !Number.isFinite(y0)) return NaN;
    return (y1 - y0) / (2 * h);
  }

  function computeAutoBounds(curves, baseBounds, params, marginRatio) {
    const b = baseBounds || { x_min: 0, x_max: 100, y_min: 0, y_max: 100 };
    const xMin = Number(b.x_min);
    const xMax = Number(b.x_max);
    const m = Number.isFinite(Number(marginRatio)) ? Number(marginRatio) : 0.15;
    let yLo = Infinity;
    let yHi = -Infinity;

    (curves || []).forEach(function (c) {
      let fn;
      try {
        fn = MathSafe.compileExpression(c.expr);
      } catch (_e) {
        return;
      }
      const d0 = Array.isArray(c.domain) ? Number(c.domain[0]) : xMin;
      const d1 = Array.isArray(c.domain) ? Number(c.domain[1]) : xMax;
      for (let i = 0; i <= 80; i += 1) {
        const xv = d0 + ((d1 - d0) * i) / 80;
        const yv = evalCurve(fn, xv, params);
        if (Number.isFinite(yv)) {
          if (yv < yLo) yLo = yv;
          if (yv > yHi) yHi = yv;
        }
      }
    });

    if (!Number.isFinite(yLo) || !Number.isFinite(yHi) || yHi <= yLo) {
      yLo = Number(b.y_min);
      yHi = Number(b.y_max);
    }
    const spanX = Math.max(1e-6, xMax - xMin);
    const spanY = Math.max(1e-6, yHi - yLo);
    return {
      x_min: xMin >= 0 ? Math.max(0, xMin - spanX * 0.05) : xMin - spanX * m,
      x_max: xMax + spanX * m,
      y_min: yLo >= 0 ? Math.max(0, yLo - spanY * 0.08) : yLo - spanY * m,
      y_max: yHi + spanY * m,
    };
  }

  return {
    evalCurve,
    findIntersections,
    numericDerivative,
    computeAutoBounds,
  };
});
