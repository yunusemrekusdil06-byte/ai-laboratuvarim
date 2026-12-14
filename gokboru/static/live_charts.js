(function () {
  const VALID_TYPES = new Set(['function', 'line', 'bar', 'scatter']);
  const CHART_LANGS = ['language-chart', 'language-grafik', 'language-json-chart', 'language-gokboru-chart'];
  const chartCache = new Map();
  let scanTimer = null;

  function esc(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function hasChartClass(codeEl) {
    const cls = String(codeEl.className || '').toLowerCase();
    return CHART_LANGS.some(tag => cls.includes(tag));
  }

  function tryParseChartSpec(rawText, forceLang) {
    const trimmed = String(rawText || '').trim();
    if (!trimmed.startsWith('{') || !trimmed.endsWith('}')) return null;
    try {
      const obj = JSON.parse(trimmed);
      if (!obj || typeof obj !== 'object' || Array.isArray(obj)) return null;
      const t = String(obj.type || '').toLowerCase().trim();
      if (!VALID_TYPES.has(t)) return null;
      const hasData =
        Array.isArray(obj.curves) ||
        Array.isArray(obj.series) ||
        Array.isArray(obj.values) ||
        Array.isArray(obj.y);
      if (!hasData && !forceLang) return null;
      return obj;
    } catch {
      return null;
    }
  }

  function mountChartCard(preEl, data) {
    const wrapEl = (preEl.parentElement && preEl.parentElement.classList.contains('rounded-2xl') && preEl.parentElement.querySelector('button')) ? preEl.parentElement : preEl;
    let card = wrapEl.previousElementSibling;
    if (!card || !card.classList.contains('gb-live-chart-card')) {
      card = document.createElement('div');
      card.className =
        'gb-live-chart-card my-3 rounded-2xl border border-white/15 bg-[#0E1117] overflow-hidden shadow-xl';
      wrapEl.parentNode.insertBefore(card, wrapEl);
    }

    const title = data.caption || 'Analitik Grafik';
    const imgUrl = data.image_url;
    const fname = data.filename || 'gokboru_grafik.png';

    card.innerHTML = `
      <div class="px-3.5 py-2 bg-[#141924] border-b border-white/10 flex items-center justify-between gap-2 text-[11px]">
        <div class="flex items-center gap-2 min-w-0">
          <span class="w-2 h-2 rounded-full bg-amber-400 shrink-0"></span>
          <span class="font-medium text-zinc-200 truncate">${esc(title)}</span>
        </div>
        <div class="flex items-center gap-1.5 shrink-0">
          <a href="${esc(imgUrl)}" target="_blank" rel="noopener"
            class="px-2 py-0.5 rounded-lg bg-white/5 hover:bg-white/10 text-zinc-300 transition-colors">Büyüt</a>
          <a href="${esc(imgUrl)}" download="${esc(fname)}"
            class="px-2 py-0.5 rounded-lg bg-sky-400/15 hover:bg-sky-400/25 text-sky-300 transition-colors">PNG İndir</a>
          <button type="button" data-gb-toggle-json="1"
            class="px-2 py-0.5 rounded-lg bg-white/5 hover:bg-white/10 text-zinc-400 hover:text-zinc-200 transition-colors">JSON</button>
        </div>
      </div>
      <div class="p-3 bg-white flex items-center justify-center">
        <img src="${esc(imgUrl)}" alt="${esc(title)}"
          class="max-w-full max-h-[420px] w-auto h-auto rounded-lg object-contain" loading="lazy" />
      </div>
    `;

    wrapEl.style.display = 'none';
    const toggleBtn = card.querySelector('[data-gb-toggle-json]');
    if (toggleBtn) {
      toggleBtn.onclick = () => {
        const hidden = wrapEl.style.display === 'none';
        wrapEl.style.display = hidden ? '' : 'none';
        toggleBtn.textContent = hidden ? 'Gizle' : 'JSON';
      };
    }
  }

  async function processCodeBlock(codeEl) {
    const preEl = codeEl.closest('pre');
    if (!preEl || !preEl.parentNode) return;

    const rawText = (codeEl.textContent || '').trim();
    const spec = tryParseChartSpec(rawText, hasChartClass(codeEl));
    if (!spec) return;

    const sig = rawText;
    if (preEl.dataset.gbChartSig === sig && (preEl.dataset.gbChartState === 'done' || preEl.dataset.gbChartState === 'pending')) {
      return;
    }

    if (chartCache.has(sig)) {
      preEl.dataset.gbChartSig = sig;
      preEl.dataset.gbChartState = 'done';
      mountChartCard(preEl, chartCache.get(sig));
      return;
    }

    preEl.dataset.gbChartSig = sig;
    preEl.dataset.gbChartState = 'pending';

    try {
      const res = await fetch('/api/charts/render', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ spec }),
      });
      const data = await res.json();
      if (!res.ok || !data || !data.image_url) {
        throw new Error((data && data.detail) || 'Grafik üretilemedi.');
      }
      chartCache.set(sig, data);
      if (preEl.isConnected && preEl.dataset.gbChartSig === sig) {
        preEl.dataset.gbChartState = 'done';
        mountChartCard(preEl, data);
      }
    } catch (err) {
      preEl.dataset.gbChartState = 'error';
      console.warn('[GÖKBÖRÜ Canlı Grafik]', err.message);
    }
  }

  function scanCharts() {
    const blocks = document.querySelectorAll('.markdown-body pre code');
    blocks.forEach(codeEl => { processCodeBlock(codeEl); });
  }

  function scheduleScan() {
    if (scanTimer) clearTimeout(scanTimer);
    scanTimer = setTimeout(scanCharts, 320);
  }

  function init() {
    scanCharts();
    const observer = new MutationObserver((mutations) => {
      for (const m of mutations) {
        const target = m.target && m.target.nodeType === 1 ? m.target : m.target && m.target.parentElement;
        if (target && target.closest && target.closest('.gb-live-chart-card')) continue;
        scheduleScan();
        break;
      }
    });
    observer.observe(document.body, { childList: true, subtree: true, characterData: true });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
// === DOSYA SONU ===
