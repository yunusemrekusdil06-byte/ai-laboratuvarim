(function () {
  const ALL_TABS = ['notes', 'reports', 'brier', 'fsrs', 'graph', 'jobs', 'selfcode', 'beta'];
  const ACTIVE_CLS = 'px-2.5 py-1.5 rounded-lg text-[11px] font-medium whitespace-nowrap bg-sky-500/15 text-sky-300 border border-sky-400/30';
  const IDLE_CLS = 'px-2.5 py-1.5 rounded-lg text-[11px] font-medium whitespace-nowrap text-zinc-400 hover:text-zinc-200 hover:bg-surfaceHover';

  let cachedReports = [];
  let reportsRequestSeq = 0;

  const esc = window.gbEsc || ((v) => String(v == null ? '' : v)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;'));

  function isAdminUser() {
    try {
      if (typeof window.getActiveProfileMeta === 'function') {
        return Boolean(window.getActiveProfileMeta().is_admin);
      }
    } catch (_) {}
    return false;
  }

  function formatSize(bytes) {
    const b = Number(bytes || 0);
    if (b >= 1024 * 1024) return `${(b / (1024 * 1024)).toFixed(2)} MB`;
    return `${Math.max(1, Math.round(b / 1024))} KB`;
  }

  function formatDate(isoStr) {
    if (!isoStr) return '';
    return String(isoStr).replace('T', ' ').slice(0, 16);
  }

  function syncTabVisuals(activeTab) {
    for (const t of ALL_TABS) {
      const btn = document.getElementById(`wsTab_${t}`);
      if (!btn) continue;
      const isHidden = btn.classList.contains('hidden');
      btn.className = (t === activeTab ? ACTIVE_CLS : IDLE_CLS) + (isHidden ? ' hidden' : '');
    }
  }

  function renderFilteredList(query, rootBox) {
    const scope = rootBox || document;
    const listEl = scope.querySelector ? (scope.querySelector('#wsReportsList') || document.getElementById('wsReportsList')) : document.getElementById('wsReportsList');
    if (!listEl) return;
    const q = String(query || '').trim().toLowerCase();
    const filtered = q
      ? cachedReports.filter(r => String(r.filename || '').toLowerCase().includes(q))
      : cachedReports;

    if (!filtered.length) {
      listEl.innerHTML = `
        <div class="rounded-2xl border border-white/[0.07] bg-surface/60 p-4 text-center space-y-1.5">
          <div class="text-xs font-medium text-zinc-300">${q ? 'Eşleşen rapor bulunamadı.' : 'Henüz oluşturulmuş PDF raporu yok.'}</div>
          <div class="text-[11px] text-zinc-500">Sohbette <code class="text-amber-300">/pdf Başlık</code> yazabilir veya yukarıdan PDF Stüdyosu'nu açabilirsin.</div>
        </div>
      `;
      return;
    }

    listEl.innerHTML = filtered.map(r => `
      <div class="rounded-xl border border-white/[0.08] bg-surface/75 hover:border-sky-400/30 p-3 flex items-center justify-between gap-2.5 transition-colors">
        <div class="min-w-0">
          <div class="text-xs font-medium text-zinc-100 truncate" title="${esc(r.filename)}">${esc(r.filename)}</div>
          <div class="text-[10px] text-zinc-400 mt-0.5 flex items-center gap-2">
            <span>${esc(formatDate(r.updated_at))}</span>
            <span>•</span>
            <span class="font-mono text-amber-300/90">${esc(formatSize(r.size_bytes))}</span>
          </div>
        </div>
        <a href="${esc(r.download_url)}" download="${esc(r.filename)}"
          class="px-2.5 py-1.5 rounded-lg bg-sky-500/15 hover:bg-sky-500/25 border border-sky-400/30 text-[11px] font-medium text-sky-300 shrink-0 transition-colors">
          İndir
        </a>
      </div>
    `).join('');
  }

  async function renderReportsWorkspaceTab(targetBox, isStaleFn) {
    const box = targetBox || document.getElementById('gbAcademicContent') || document.getElementById('workspaceContent');
    if (!box) return;
    const reqId = ++reportsRequestSeq;
    const stillActive = () => {
      if (reqId !== reportsRequestSeq) return false;
      if (typeof isStaleFn === 'function' && isStaleFn()) return false;
      if (!targetBox && typeof state !== 'undefined' && state.workspaceTab && state.workspaceTab !== 'reports') return false;
      return true;
    };

    box.innerHTML = `
      <div class="rounded-2xl border border-amber-400/25 bg-gradient-to-br from-surface via-surface to-amber-500/[0.05] p-3.5 space-y-2.5">
        <div class="flex items-center justify-between gap-2">
          <div>
            <div class="text-xs font-semibold text-amber-300">Akademik PDF Arşivi</div>
            <div class="text-[11px] text-zinc-400">300 DPI LaTeX • Grafik • Ek PDF Birleştirme</div>
          </div>
          <button type="button" id="wsReportsRefreshBtn"
            class="px-2.5 py-1 rounded-lg bg-white/5 hover:bg-white/10 text-[11px] text-zinc-300 transition-colors">Yenile</button>
        </div>
        <button type="button" id="wsOpenPdfStudioBtn"
          class="w-full py-2 px-3 rounded-xl bg-amber-400 hover:bg-amber-300 text-[#080a0f] font-semibold text-xs transition-colors">
          + Yeni Rapor / Ek PDF Birleştir
        </button>
      </div>

      <div>
        <input id="wsReportsSearchInput" type="search" placeholder="Rapor dosyalarında ara..."
          class="w-full bg-obsidian/80 border border-white/[0.08] focus:border-sky-400/50 rounded-xl px-3 py-1.5 text-xs text-zinc-200 placeholder-zinc-500 focus:outline-none" />
      </div>

      <div id="wsReportsList" class="space-y-2">
        <div class="text-xs text-zinc-400 py-4 text-center">Raporlar yükleniyor...</div>
      </div>
    `;

    const studioBtn = box.querySelector ? box.querySelector('#wsOpenPdfStudioBtn') : document.getElementById('wsOpenPdfStudioBtn');
    if (studioBtn) {
      studioBtn.onclick = () => {
        if (typeof window.openPdfStudio === 'function') window.openPdfStudio(-1);
      };
    }

    const refreshBtn = box.querySelector ? box.querySelector('#wsReportsRefreshBtn') : document.getElementById('wsReportsRefreshBtn');
    if (refreshBtn) {
      refreshBtn.onclick = () => renderReportsWorkspaceTab(box, isStaleFn);
    }

    const searchInput = box.querySelector ? box.querySelector('#wsReportsSearchInput') : document.getElementById('wsReportsSearchInput');
    if (searchInput) {
      searchInput.oninput = () => renderFilteredList(searchInput.value, box);
    }

    try {
      const res = await fetch('/api/reports/list?limit=50');
      const data = await res.json();
      if (!stillActive()) return;
      cachedReports = (data && Array.isArray(data.reports)) ? data.reports : [];
      renderFilteredList(searchInput ? searchInput.value : '', box);
    } catch {
      if (!stillActive()) return;
      const listEl = box.querySelector ? box.querySelector('#wsReportsList') : document.getElementById('wsReportsList');
      if (listEl) {
        listEl.innerHTML = '<div class="text-xs text-rose-400 text-center py-4">Rapor listesi yüklenemedi.</div>';
      }
    }
  }

  function injectPdfStudioIntoPlusMenu() {
    const plusMenu = document.getElementById('plusPopoverMenu');
    if (!plusMenu || document.getElementById('plusPdfStudioBtn')) return;
    const uploadBtn = plusMenu.querySelector('button[onclick*="triggerFileUploadFromPlus"]');
    if (!uploadBtn) return;

    const btn = document.createElement('button');
    btn.type = 'button';
    btn.id = 'plusPdfStudioBtn';
    btn.className = 'w-full flex items-center justify-between gap-2 px-3 py-2 rounded-xl hover:bg-surfaceHover text-xs font-medium text-zinc-200 transition-colors text-left';
    btn.innerHTML = `
      <span class="flex items-center gap-2.5">
        <svg class="w-4 h-4 text-amber-300 shrink-0" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M19.5 14.25v-2.625a3.375 3.375 0 00-3.375-3.375h-1.5A1.125 1.125 0 0113.5 7.125v-1.5a3.375 3.375 0 00-3.375-3.375H8.25m2.25 0H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 00-9-9z"/>
        </svg>
        <span>PDF Stüdyosu &amp; Birleştir</span>
      </span>
      <span class="text-[9px] font-mono px-1.5 py-0.5 rounded bg-amber-400/15 text-amber-300 border border-amber-400/30">PDF</span>
    `;
    btn.onclick = () => {
      plusMenu.classList.add('hidden');
      if (typeof window.openPdfStudio === 'function') window.openPdfStudio(-1);
    };
    uploadBtn.insertAdjacentElement('afterend', btn);
  }

  function hookWorkspaceFunctions() {
    const origSwitch = window.switchWorkspaceTab;
    const origRender = window.renderWorkspaceTab;

    window.switchWorkspaceTab = function (tab) {
      const studio = window.GokboruStudio;
      const allowed = studio && typeof studio.canAccessAcademicTab === 'function'
        ? studio.canAccessAcademicTab(tab, isAdminUser())
        : !((tab === 'selfcode' || tab === 'beta') && !isAdminUser());
      if (!allowed) return false;
      if (tab === 'reports') {
        if (typeof state !== 'undefined') state.workspaceTab = 'reports';
        syncTabVisuals('reports');
        return renderReportsWorkspaceTab();
      }
      reportsRequestSeq += 1;
      const repBtn = document.getElementById('wsTab_reports');
      if (repBtn) repBtn.className = IDLE_CLS;
      if (typeof origSwitch === 'function') return origSwitch.apply(this, arguments);
    };

    window.renderWorkspaceTab = function () {
      if (typeof state !== 'undefined' && state.workspaceTab === 'reports') {
        return renderReportsWorkspaceTab();
      }
      if (typeof origRender === 'function') return origRender.apply(this, arguments);
    };
  }

  function boot() {
    injectPdfStudioIntoPlusMenu();
    hookWorkspaceFunctions();
  }

  window.renderReportsWorkspaceTab = renderReportsWorkspaceTab;
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
// === DOSYA SONU ===

window.gbQuickPrompt = function (t) { const i = document.getElementById('messageInput') || document.querySelector('#composerBox textarea'); if (!i) return; i.value = String(t || ''); i.focus(); i.dispatchEvent(new Event('input', { bubbles: true })); };
