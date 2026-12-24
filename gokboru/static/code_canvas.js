/**
 * GÖKBÖRÜ AI — Faz 11: "Aç" Butonlu Daraltılabilir Kod Kartı & Canvas Kod Görüntüleyici
 * Dosya: gokboru/static/code_canvas.js
 *
 * Sorumluluklar:
 * 1. Uzun kod bloklarını sohbette daraltılabilir kompakt karta dönüştürmek (önizleme + satır sayısı)
 * 2. "Aç" butonu ile tam ekran/Canvas kod görüntüleyici modalını (satır numaralı, kopyala, indir, sözcük kaydır) açmak
 * 3. renderMarkdownSafe() innerHTML serileştirmesi ile %100 uyumlu delege tıklama yönetimi
 */
(function () {
  'use strict';

  const MODAL_ID = 'gokboruCodeCanvasModal';
  const COLLAPSE_MIN_LINES = 5;
  const COLLAPSE_MIN_CHARS = 220;
  const PREVIEW_LINES = 4;

  const LANG_EXT_MAP = {
    python: 'py',
    py: 'py',
    javascript: 'js',
    js: 'js',
    typescript: 'ts',
    ts: 'ts',
    jsx: 'jsx',
    tsx: 'tsx',
    html: 'html',
    css: 'css',
    json: 'json',
    sql: 'sql',
    bash: 'sh',
    sh: 'sh',
    shell: 'sh',
    yaml: 'yaml',
    yml: 'yml',
    markdown: 'md',
    md: 'md',
    c: 'c',
    cpp: 'cpp',
    java: 'java',
    go: 'go',
    rust: 'rs',
    r: 'r',
    tex: 'tex',
    latex: 'tex',
    xml: 'xml',
    csv: 'csv',
  };

  let modalState = {
    code: '',
    lang: 'kod',
    title: 'gokboru_kod.txt',
    wordWrap: false,
  };

  function getExtension(lang) {
    const key = String(lang || '').trim().toLowerCase();
    return LANG_EXT_MAP[key] || 'txt';
  }

  function buildFilename(lang) {
    const ext = getExtension(lang);
    return `gokboru_kod.${ext}`;
  }

  function notify(msg, type) {
    if (typeof window.showToast === 'function') {
      window.showToast(msg, type || 'info');
    } else if (typeof showToast === 'function') {
      showToast(msg, type || 'info');
    }
  }

  function copyCode(code) {
    const text = String(code || '');
    if (typeof window.copyTextFallback === 'function') {
      window.copyTextFallback(text, 'Kod panoya kopyalandı.');
      return;
    }
    if (typeof copyTextFallback === 'function') {
      copyTextFallback(text, 'Kod panoya kopyalandı.');
      return;
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(
        () => notify('Kod panoya kopyalandı.', 'success'),
        () => notify('Kopyalama başarısız oldu.', 'error')
      );
      return;
    }
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand('copy');
      notify('Kod panoya kopyalandı.', 'success');
    } catch (_err) {
      notify('Kopyalama başarısız oldu.', 'error');
    } finally {
      ta.remove();
    }
  }

  function downloadCode(code, lang, filename) {
    const text = String(code || '');
    const outName = filename || buildFilename(lang);
    const blob = new Blob([text], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = outName;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
    notify(`${outName} indirildi.`, 'success');
  }

  function ensureModalDom() {
    let modal = document.getElementById(MODAL_ID);
    if (modal) return modal;

    modal = document.createElement('div');
    modal.id = MODAL_ID;
    modal.className = 'hidden fixed inset-0 flex items-center justify-center p-2 sm:p-5 gb-code-canvas-modal';
    modal.style.zIndex = '9998';
    modal.style.backgroundColor = 'rgba(2, 6, 14, 0.86)';
    modal.setAttribute('role', 'dialog');
    modal.setAttribute('aria-modal', 'true');
    modal.setAttribute('aria-label', 'Gökbörü Kod Canvas Görüntüleyici');

    modal.innerHTML = `
      <div id="gbCodeCanvasDialog" style="height:88vh;background:#0b0f17;border:1px solid rgba(255,255,255,0.16);" class="w-full max-w-5xl rounded-2xl shadow-2xl flex flex-col overflow-hidden text-zinc-100">
        <div style="background:#111726;" class="px-4 py-3 border-b border-white/10 flex flex-wrap items-center justify-between gap-2 shrink-0">
          <div class="flex items-center gap-2.5 min-w-0">
            <span id="gbCodeCanvasLangBadge" class="px-2 py-0.5 rounded-md bg-sky-500/15 border border-sky-400/30 text-sky-300 font-mono text-[11px] uppercase font-semibold">KOD</span>
            <span id="gbCodeCanvasTitle" class="text-xs font-mono text-zinc-200 truncate">gokboru_kod.txt</span>
            <span id="gbCodeCanvasMeta" class="text-[11px] text-zinc-400 hidden sm:inline">0 satır</span>
          </div>
          <div class="flex items-center gap-1.5 shrink-0">
            <button type="button" id="gbCodeCanvasWrapBtn" class="px-2.5 py-1.5 rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 text-[11px] text-zinc-300 transition-colors">Satır Kaydır</button>
            <button type="button" id="gbCodeCanvasCopyBtn" class="px-2.5 py-1.5 rounded-lg bg-sky-500/15 hover:bg-sky-500/25 border border-sky-400/35 text-[11px] text-sky-200 font-medium transition-colors">Kopyala</button>
            <button type="button" id="gbCodeCanvasDownloadBtn" class="px-2.5 py-1.5 rounded-lg bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-400/35 text-[11px] text-emerald-200 font-medium transition-colors">İndir</button>
            <button type="button" id="gbCodeCanvasCloseBtn" class="px-2.5 py-1.5 rounded-lg bg-white/5 hover:bg-red-500/20 border border-white/10 text-xs text-zinc-300 hover:text-red-200 transition-colors" title="Kapat (Esc)">✕</button>
          </div>
        </div>
        <div id="gbCodeCanvasBody" style="background:#06090f;" class="flex-1 overflow-auto font-mono text-xs leading-6 flex">
          <div id="gbCodeCanvasGutter" style="background:#0a0e17;" class="select-none text-right pr-3 pl-3 py-4 text-zinc-600 border-r border-white/[0.07] shrink-0"></div>
          <pre id="gbCodeCanvasPre" class="flex-1 m-0 p-4 text-zinc-100 whitespace-pre overflow-x-auto"><code id="gbCodeCanvasCode"></code></pre>
        </div>
      </div>
    `;

    document.body.appendChild(modal);

    modal.addEventListener('click', (ev) => {
      if (ev.target === modal) closeModal();
    });
    document.getElementById('gbCodeCanvasCloseBtn').addEventListener('click', closeModal);
    document.getElementById('gbCodeCanvasCopyBtn').addEventListener('click', () => {
      copyCode(modalState.code);
      const btn = document.getElementById('gbCodeCanvasCopyBtn');
      if (btn) {
        const prev = btn.textContent;
        btn.textContent = 'Kopyalandı ✓';
        setTimeout(() => { btn.textContent = prev; }, 1400);
      }
    });
    document.getElementById('gbCodeCanvasDownloadBtn').addEventListener('click', () => {
      downloadCode(modalState.code, modalState.lang, modalState.title);
    });
    document.getElementById('gbCodeCanvasWrapBtn').addEventListener('click', () => {
      modalState.wordWrap = !modalState.wordWrap;
      applyWrapState();
    });
    document.addEventListener('keydown', (ev) => {
      if (ev.key === 'Escape' && !modal.classList.contains('hidden')) {
        closeModal();
      }
    });

    return modal;
  }

  function applyWrapState() {
    const pre = document.getElementById('gbCodeCanvasPre');
    const btn = document.getElementById('gbCodeCanvasWrapBtn');
    if (pre) {
      pre.classList.toggle('whitespace-pre-wrap', modalState.wordWrap);
      pre.classList.toggle('break-words', modalState.wordWrap);
      pre.classList.toggle('whitespace-pre', !modalState.wordWrap);
    }
    if (btn) {
      btn.classList.toggle('bg-sky-500/20', modalState.wordWrap);
      btn.classList.toggle('text-sky-200', modalState.wordWrap);
      btn.classList.toggle('border-sky-400/40', modalState.wordWrap);
    }
  }

  function openModal(opts) {
    const modal = ensureModalDom();
    const code = String((opts && opts.code) || '');
    const lang = String((opts && opts.lang) || 'kod').trim() || 'kod';
    const lines = code.split('\n');
    const title = (opts && opts.title) || buildFilename(lang);

    modalState.code = code;
    modalState.lang = lang;
    modalState.title = title;

    const badge = document.getElementById('gbCodeCanvasLangBadge');
    const titleEl = document.getElementById('gbCodeCanvasTitle');
    const metaEl = document.getElementById('gbCodeCanvasMeta');
    const gutterEl = document.getElementById('gbCodeCanvasGutter');
    const codeEl = document.getElementById('gbCodeCanvasCode');

    if (badge) badge.textContent = lang.toUpperCase();
    if (titleEl) titleEl.textContent = title;
    if (metaEl) metaEl.textContent = `${lines.length} satır • ${code.length} karakter`;
    if (gutterEl) {
      const nums = [];
      for (let i = 1; i <= lines.length; i += 1) nums.push(String(i));
      gutterEl.textContent = nums.join('\n');
      gutterEl.style.whiteSpace = 'pre';
    }
    if (codeEl) codeEl.textContent = code;

    applyWrapState();
    modal.classList.remove('hidden');
  }

  function closeModal() {
    const modal = document.getElementById(MODAL_ID);
    if (modal) modal.classList.add('hidden');
  }

  function enhanceCodeBlock(pre) {
    if (!pre || !pre.parentNode) return;
    const codeEl = pre.querySelector('code');
    const rawCode = (codeEl ? codeEl.textContent : pre.textContent) || '';
    const langMatch = (codeEl && codeEl.className || '').match(/language-([\w+-]+)/);
    const lang = (langMatch && langMatch[1]) ? langMatch[1].toLowerCase() : 'kod';
    const lines = rawCode.replace(/\n$/, '').split('\n');
    const lineCount = rawCode.trim() ? lines.length : 0;
    const shouldCollapse = lineCount >= COLLAPSE_MIN_LINES || rawCode.length >= COLLAPSE_MIN_CHARS;
    const encodedPayload = encodeURIComponent(rawCode);

    const container = document.createElement('div');
    container.className = 'my-3 rounded-2xl overflow-hidden border border-white/[0.1] bg-[#06080c] shadow-lg';
    container.setAttribute('data-gb-code-card', '1');
    container.setAttribute('data-gb-code-collapsed', shouldCollapse ? '1' : '0');

    const header = document.createElement('div');
    header.className = 'flex items-center justify-between gap-2 px-3.5 py-2 gb-code-header border-b border-white/[0.07] gb-no-select select-none';

    const leftGroup = document.createElement('div');
    leftGroup.className = 'flex items-center gap-2 min-w-0';

    const langSpan = document.createElement('span');
    langSpan.className = 'text-[10px] font-mono text-sky-300 bg-sky-500/10 border border-sky-400/25 px-1.5 py-0.5 rounded uppercase font-semibold';
    langSpan.textContent = lang;

    const metaSpan = document.createElement('span');
    metaSpan.className = 'text-[11px] font-mono text-zinc-400 truncate';
    metaSpan.textContent = `${lineCount} satır`;

    leftGroup.appendChild(langSpan);
    leftGroup.appendChild(metaSpan);

    const btnGroup = document.createElement('div');
    btnGroup.className = 'flex items-center gap-1.5 shrink-0';

    if (shouldCollapse) {
      const toggleBtn = document.createElement('button');
      toggleBtn.type = 'button';
      toggleBtn.className = 'text-[11px] text-zinc-400 hover:text-zinc-100 px-2 py-1 rounded-lg bg-white/[0.04] hover:bg-white/[0.09] transition-colors';
      toggleBtn.textContent = 'Genişlet';
      toggleBtn.setAttribute('data-gb-code-toggle', '1');
      btnGroup.appendChild(toggleBtn);
    }

    const copyBtn = document.createElement('button');
    copyBtn.type = 'button';
    copyBtn.className = 'text-[11px] text-zinc-300 hover:text-sky-300 px-2 py-1 rounded-lg bg-white/[0.04] hover:bg-white/[0.09] transition-colors';
    copyBtn.textContent = 'Kopyala';
    copyBtn.setAttribute('data-copy-code', encodedPayload);
    btnGroup.appendChild(copyBtn);

    const openBtn = document.createElement('button');
    openBtn.type = 'button';
    openBtn.className = 'text-[11px] font-semibold text-sky-200 hover:text-white px-2.5 py-1 rounded-lg bg-sky-500/20 hover:bg-sky-500/35 border border-sky-400/35 transition-colors';
    openBtn.textContent = 'Aç';
    openBtn.setAttribute('data-gb-code-open', encodedPayload);
    openBtn.setAttribute('data-gb-code-lang', lang);
    btnGroup.appendChild(openBtn);

    header.appendChild(leftGroup);
    header.appendChild(btnGroup);

    const bodyWrap = document.createElement('div');
    bodyWrap.className = shouldCollapse ? 'relative overflow-hidden gb-code-collapsed' : 'relative';
    if (shouldCollapse) bodyWrap.style.maxHeight = '116px';
    bodyWrap.setAttribute('data-gb-code-body', '1');

    pre.className = 'p-3.5 overflow-x-auto text-xs font-mono leading-6 text-zinc-200 m-0';
    pre.parentNode.insertBefore(container, pre);
    bodyWrap.appendChild(pre);

    if (shouldCollapse) {
      const fade = document.createElement('div');
      fade.className = 'pointer-events-none absolute inset-x-0 bottom-0 h-12 gb-code-fade';
      fade.setAttribute('data-gb-code-fade', '1');
      bodyWrap.appendChild(fade);
    }

    container.appendChild(header);
    container.appendChild(bodyWrap);

    if (shouldCollapse) {
      const footer = document.createElement('div');
      footer.className = 'px-3.5 py-1.5 gb-code-footer border-t border-white/[0.06] flex items-center justify-between text-[11px] text-zinc-400 gb-no-select select-none';
      footer.setAttribute('data-gb-code-footer', '1');

      const hint = document.createElement('span');
      hint.textContent = `İlk ${Math.min(PREVIEW_LINES, lineCount)} satır gösteriliyor (${lineCount} satır)`;

      const openLink = document.createElement('button');
      openLink.type = 'button';
      openLink.className = 'text-sky-300 hover:text-sky-200 font-medium';
      openLink.textContent = 'Canvas’ta Aç →';
      openLink.setAttribute('data-gb-code-open', encodedPayload);
      openLink.setAttribute('data-gb-code-lang', lang);

      footer.appendChild(hint);
      footer.appendChild(openLink);
      container.appendChild(footer);
    }
  }

  document.addEventListener('click', (ev) => {
    const openBtn = ev.target && ev.target.closest ? ev.target.closest('[data-gb-code-open]') : null;
    if (openBtn) {
      const code = decodeURIComponent(openBtn.getAttribute('data-gb-code-open') || '');
      const lang = openBtn.getAttribute('data-gb-code-lang') || 'kod';
      openModal({ code, lang });
      return;
    }

    const toggleBtn = ev.target && ev.target.closest ? ev.target.closest('[data-gb-code-toggle]') : null;
    if (toggleBtn) {
      const card = toggleBtn.closest('[data-gb-code-card]');
      if (!card) return;
      const body = card.querySelector('[data-gb-code-body]');
      const fade = card.querySelector('[data-gb-code-fade]');
      const isCollapsed = card.getAttribute('data-gb-code-collapsed') === '1';
      if (isCollapsed) {
        card.setAttribute('data-gb-code-collapsed', '0');
        if (body) body.className = 'relative';
        if (fade) fade.classList.add('hidden');
        toggleBtn.textContent = 'Daralt';
      } else {
        card.setAttribute('data-gb-code-collapsed', '1');
        if (body) body.className = 'relative gb-code-collapsed overflow-hidden';
        if (fade) fade.classList.remove('hidden');
        toggleBtn.textContent = 'Genişlet';
      }
    }
  });

  window.GokboruCodeCanvas = {
    enhanceCodeBlock,
    openModal,
    closeModal,
    copyCode,
    downloadCode,
    getExtension,
  };
})();
