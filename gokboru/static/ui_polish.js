/* GÖKBÖRÜ AI — Blok H (Faz 31–34): Canlı Akış LaTeX, Tek Tık Seçim ve Modern UI Yardımcıları */
(function (globalScope) {
  'use strict';

  const CATEGORY_META = {
    course: { label: 'Ders', icon: '📘', cls: 'bg-sky-500/15 text-sky-300 border-sky-400/25' },
    project: { label: 'Proje', icon: '🚀', cls: 'bg-amber-500/15 text-amber-300 border-amber-400/25' },
    decision: { label: 'Karar', icon: '⚖️', cls: 'bg-emerald-500/15 text-emerald-300 border-emerald-400/25' },
    claim: { label: 'İddia / Tez', icon: '🎯', cls: 'bg-purple-500/15 text-purple-300 border-purple-400/25' },
    preference: { label: 'Tercih', icon: '✦', cls: 'bg-cyan-500/15 text-cyan-300 border-cyan-400/25' },
    general: { label: 'Genel', icon: '◈', cls: 'bg-zinc-500/15 text-zinc-300 border-white/[0.12]' },
  };

  /**
   * Akış sırasında yalnızca kapanmış LaTeX ifadelerini ayırır;
   * henüz kapanmamış (yarım kalmış) $$, $, \[ veya \( ifadelerine dokunmaz.
   */
  function extractStreamingMathBlocks(rawText) {
    const text = String(rawText || '');
    const mathItems = [];
    // Kod bloklarını (açık veya kapalı) koru
    const segments = text.split(/(```[\s\S]*?```|`[^`\n]+`)/g);

    const processed = segments.map((seg, idx) => {
      if (idx % 2 === 1) return seg;

      // Eğer bu parçanın sonunda kapanmamış bir kod çiti (```) varsa, sonrasına dokunma
      const openFenceIdx = seg.indexOf('```');
      let head = seg;
      let tail = '';
      if (openFenceIdx !== -1) {
        head = seg.slice(0, openFenceIdx);
        tail = seg.slice(openFenceIdx);
      }

      const stash = (expr, display) => {
        const cleaned = String(expr || '').trim();
        if (!cleaned) return '';
        const id = mathItems.length;
        mathItems.push({ expr: cleaned, display: Boolean(display) });
        return `GKBKSTREAMMATH${id}END`;
      };

      let out = head;
      // 1) Blok formüller: $$...$$ ve \[...\]
      out = out.replace(/\$\$([\s\S]+?)\$\$/g, (_, e) => stash(e, true));
      out = out.replace(/\\\[([\s\S]+?)\\\]/g, (_, e) => stash(e, true));
      // 2) Satır içi formüller: \(...\) ve $...$
      out = out.replace(/\\\(([^\n]+?)\\\)/g, (_, e) => stash(e, false));
      out = out.replace(/(?<!\\)\$(?!\s)([^\$\n]+?)(?<!\s)\$/g, (_, e) => {
        // Saf para birimi aralığı gibi durmayan (ör. 10$ ile 20$) gerçek matematik ifadelerini işle
        if (/^\d+(?:[.,]\d+)?$/.test(e.trim())) return `$${e}$`;
        return stash(e, false);
      });

      return out + tail;
    }).join('');

    return { processed, mathItems };
  }

  function escapeBasicHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function renderStreamingMathTokens(html, mathItems, katexLib) {
    if (!mathItems || !mathItems.length) return String(html || '');
    const katexRef = katexLib || (typeof globalScope !== 'undefined' ? globalScope.katex : null);
    return String(html || '').replace(/GKBKSTREAMMATH(\d+)END/g, (_, idxStr) => {
      const item = mathItems[Number(idxStr)];
      if (!item) return '';
      if (katexRef && typeof katexRef.renderToString === 'function') {
        try {
          return katexRef.renderToString(item.expr, {
            displayMode: item.display,
            throwOnError: false,
            strict: false,
            trust: false,
          });
        } catch (_) {}
      }
      const cls = item.display
        ? 'block my-2 px-3 py-2 rounded-xl bg-surface/90 border border-sky-400/20 font-mono text-xs text-sky-200 overflow-x-auto'
        : 'font-mono text-xs text-sky-200 bg-surface px-1.5 py-0.5 rounded-md';
      return `<code class="${cls}">${escapeBasicHtml(item.expr)}</code>`;
    });
  }

  function getMemoryCategoryMeta(category) {
    const key = String(category || 'general').toLowerCase();
    return CATEGORY_META[key] || CATEGORY_META.general;
  }

  function renderImportanceDots(importance) {
    const lvl = Math.max(1, Math.min(5, Number(importance) || 3));
    let dots = '';
    for (let i = 1; i <= 5; i += 1) {
      dots += `<span class="inline-block w-1.5 h-1.5 rounded-full ${i <= lvl ? 'bg-amber-300' : 'bg-white/15'}"></span>`;
    }
    return `<span class="inline-flex items-center gap-0.5" title="Önem ${lvl}/5">${dots}</span>`;
  }

  const api = {
    CATEGORY_META,
    extractStreamingMathBlocks,
    renderStreamingMathTokens,
    getMemoryCategoryMeta,
    renderImportanceDots,
  };

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
  if (globalScope) {
    globalScope.GokboruUiPolish = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
