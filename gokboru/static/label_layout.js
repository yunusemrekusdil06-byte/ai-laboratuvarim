/**
 * Faz 60 — 8-Yönlü AABB Akıllı Etiket Çakışma Çözücüsü (gokboru/static/label_layout.js)
 *
 * Eğri ve denge noktası etiketlerinin birbirinin üstüne binmesini veya grafik
 * sınırlarından taşmasını 8 yönlü eksen-hizalı sınırlayıcı kutu (AABB) aramasıyla
 * önler. Yaklaşık 80 satırlık sıfır-bağımlılık saf JS modülü.
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.GokboruLabelLayout = factory();
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const DIRS = [
    [1, -1],
    [-1, -1],
    [1, 1],
    [-1, 1],
    [0, -1],
    [0, 1],
    [1, 0],
    [-1, 0],
  ];

  function intersects(a, b, pad) {
    const p = pad || 2;
    return !(
      a.x + a.w + p <= b.x ||
      b.x + b.w + p <= a.x ||
      a.y + a.h + p <= b.y ||
      b.y + b.h + p <= a.y
    );
  }

  function clampBox(box, bounds) {
    const minX = bounds.x_min;
    const maxX = Math.max(minX, bounds.x_max - box.w);
    const minY = bounds.y_min;
    const maxY = Math.max(minY, bounds.y_max - box.h);
    return {
      x: Math.min(maxX, Math.max(minX, box.x)),
      y: Math.min(maxY, Math.max(minY, box.y)),
      w: box.w,
      h: box.h,
    };
  }

  function resolveLabelCollisions(labels, bounds) {
    const b = bounds || { x_min: 0, x_max: 680, y_min: 0, y_max: 400 };
    const placed = [];

    return (labels || []).map(function (item) {
      const w = Math.max(16, Number(item.w) || String(item.text || "").length * 7.2 + 8);
      const h = Math.max(14, Number(item.h) || 18);
      const ax = Number(item.x) || 0;
      const ay = Number(item.y) || 0;

      let chosen = clampBox({ x: ax + 6, y: ay - h - 4, w: w, h: h }, b);
      let ok = false;

      for (let ring = 1; ring <= 4 && !ok; ring += 1) {
        const stepX = 8 * ring + (ring - 1) * 14;
        const stepY = 6 * ring + (ring - 1) * 12;
        for (let d = 0; d < DIRS.length; d += 1) {
          const dx = DIRS[d][0] * stepX;
          const dy = DIRS[d][1] * stepY;
          const cand = clampBox(
            {
              x: ax + dx - (DIRS[d][0] < 0 ? w : 0),
              y: ay + dy - (DIRS[d][1] < 0 ? h : 0),
              w: w,
              h: h,
            },
            b
          );
          const hit = placed.some(function (p) {
            return intersects(cand, p, 3);
          });
          if (!hit) {
            chosen = cand;
            ok = true;
            break;
          }
        }
      }

      placed.push(chosen);
      return Object.assign({}, item, {
        placed_x: chosen.x,
        placed_y: chosen.y,
        w: chosen.w,
        h: chosen.h,
        collision_free: ok,
      });
    });
  }

  return {
    intersects,
    resolveLabelCollisions,
  };
});
