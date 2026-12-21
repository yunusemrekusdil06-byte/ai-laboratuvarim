(function () {
  const MODAL_ID = 'gokboruPdfStudioModal';
  let studioState = {
    msgIdx: -1,
    scope: 'message', // 'message' | 'chat'
    files: [],
    busy: false,
  };

  const esc = window.gbEsc;

  function cleanTitle(raw) {
    const t = String(raw || '')
      .trim()
      .replace(/^["'“”‘’]+|["'“”‘’]+$/g, '')
      .replace(/\s+/g, ' ')
      .trim();
    return (t || 'GÖKBÖRÜ AI Analiz Raporu').slice(0, 140);
  }

  function notify(msg, type) {
    if (typeof showToast === 'function') showToast(msg, type || 'info');
    else console.log('[PDF Stüdyo]', msg);
  }

  function getAuthorName() {
    if (typeof state === 'undefined') return 'GÖKBÖRÜ AI';
    const prof = (state.profiles || []).find(x => x.id === state.activeProfileId);
    return (prof && (prof.display_name || prof.name)) || 'GÖKBÖRÜ AI';
  }

  function getDefaultTitle() {
    if (typeof state === 'undefined') return 'GÖKBÖRÜ AI Analiz Raporu';
    const chat = (state.chats || []).find(c => c.id === state.activeChatId);
    return cleanTitle(chat && chat.title ? chat.title : 'GÖKBÖRÜ AI Analiz Raporu');
  }

  function collectChartsFromMeta(meta) {
    const out = [];
    if (!meta || typeof meta !== 'object') return out;
    const rawPlots = Array.isArray(meta.plots) ? meta.plots : [];
    for (const item of rawPlots) {
      if (typeof item === 'string' && item.trim()) {
        out.push(item.trim());
      } else if (item && typeof item === 'object') {
        const u = item.url || item.path || item.image_url || '';
        if (u) out.push({ path: String(u), caption: String(item.title || item.caption || '') });
      }
    }
    if (typeof meta.plot_url === 'string' && meta.plot_url.trim()) {
      out.push(meta.plot_url.trim());
    }
    return out;
  }

  function buildPayloadContent(scope, msgIdx) {
    const msgs = (typeof state !== 'undefined' && Array.isArray(state.messages)) ? state.messages : [];
    if (scope === 'message' && msgIdx >= 0 && msgs[msgIdx]) {
      const m = msgs[msgIdx];
      return {
        markdown: String(m.content || ''),
        charts: collectChartsFromMeta(m.meta),
      };
    }
    const blocks = [];
    const charts = [];
    let turn = 0;
    for (const m of msgs) {
      if (!m || !m.content) continue;
      const role = String(m.role || '').toLowerCase();
      if (role === 'user') {
        turn += 1;
        const q = String(m.content).trim().replace(/\n+/g, ' ');
        blocks.push(`## Soru ${turn}\n\n> ${q}`);
      } else {
        const offset = charts.length;
        const turnPlots = collectChartsFromMeta(m.meta);
        const renumbered = String(m.content).trim().replace(/\[\[GRAFIK_(\d+)\]\]/g, (_, n) => {
          const idxNum = parseInt(n, 10);
          return Number.isFinite(idxNum) && idxNum >= 1 ? `[[GRAFIK_${offset + idxNum}]]` : '';
        });
        blocks.push(renumbered);
        charts.push(...turnPlots);
      }
    }
    return { markdown: blocks.join('\n\n---\n\n'), charts };
  }

  async function triggerDownload(url, filename) {
    const relUrl = String(url || '').replace(/^\/(api|static)\//, './$1/');
    const fname = filename || 'gokboru_rapor.pdf';
    if (typeof window.gbDownloadFile === 'function') {
      await window.gbDownloadFile(relUrl, fname);
      return;
    }
    const res = await fetch(relUrl, { credentials: 'same-origin' });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const blob = await res.blob();
    if (blob.size < 100) throw new Error('PDF dosyası boş veya bozuk.');
    const objUrl = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = objUrl;
    a.download = fname;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(objUrl), 60000);
  }

  function formatReportToast(report) {
    if (!report) return 'PDF indirildi.';
    const parts = [`${report.page_count || '?'} sayfa`];
    if (report.rendered_formulas > 0) parts.push(`${report.rendered_formulas} LaTeX formül`);
    if (report.embedded_charts > 0) parts.push(`${report.embedded_charts} grafik`);
    if (report.appended_pdfs > 0) parts.push(`${report.appended_pdfs} ek PDF`);
    return `PDF hazırlandı (${parts.join(' • ')}).`;
  }

  async function fastExportMessageToPdf(idx) {
    if (typeof state !== 'undefined' && !state.backendOnline) {
      notify('Sunucu bağlantısı yok.', 'error');
      return;
    }
    const { markdown, charts } = buildPayloadContent('message', idx);
    if (!markdown.trim()) {
      notify('PDF için içerik bulunamadı.', 'error');
      return;
    }
    notify('Akademik PDF hazırlanıyor (300 DPI LaTeX + Grafikler)...', 'info');
    try {
      const res = await fetch('./api/reports/pdf', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          markdown_text: markdown,
          title: getDefaultTitle(),
          subtitle: 'GÖKBÖRÜ AI Analiz Raporu',
          author: getAuthorName(),
          charts,
        }),
      });
      const data = await res.json();
      if (!res.ok || !data.download_url) throw new Error(data.detail || 'PDF üretilemedi.');
      await triggerDownload(data.download_url, data.report && data.report.filename);
      notify(formatReportToast(data.report), 'success');
    } catch (err) {
      notify(`PDF hatası: ${err.message}`, 'error');
    }
  }

  function ensureModalDom() {
    let el = document.getElementById(MODAL_ID);
    if (el) return el;
    el = document.createElement('div');
    el.id = MODAL_ID;
    el.className = 'hidden fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-3';
    el.innerHTML = `
      <div class="w-full max-w-xl bg-[#0E1117] border border-white/15 rounded-2xl shadow-2xl overflow-hidden text-zinc-100">
        <div class="px-5 py-3.5 border-b border-white/10 flex items-center justify-between">
          <div>
            <div class="text-sm font-semibold text-amber-300 tracking-wide">GÖKBÖRÜ PDF Stüdyosu</div>
            <div class="text-[11px] text-zinc-400">300 DPI LaTeX • Otomatik Grafik • Ekstra PDF Birleştirme</div>
          </div>
          <button type="button" id="pdfStudioCloseBtn" class="p-1.5 rounded-lg hover:bg-white/10 text-zinc-400 hover:text-white">✕</button>
        </div>

        <div class="p-5 space-y-4 max-h-[78vh] overflow-y-auto text-xs">
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label class="block text-zinc-400 mb-1">Rapor Başlığı</label>
              <input id="pdfStudioTitle" type="text" class="w-full bg-[#161B26] border border-white/10 focus:border-sky-400/60 rounded-xl px-3 py-2 text-zinc-100 focus:outline-none" />
            </div>
            <div>
              <label class="block text-zinc-400 mb-1">Alt Başlık</label>
              <input id="pdfStudioSubtitle" type="text" value="GÖKBÖRÜ AI Akademik Analiz Raporu" class="w-full bg-[#161B26] border border-white/10 focus:border-sky-400/60 rounded-xl px-3 py-2 text-zinc-100 focus:outline-none" />
            </div>
          </div>

          <div>
            <label class="block text-zinc-400 mb-1.5">İçerik Kapsamı</label>
            <div class="grid grid-cols-2 gap-2">
              <button type="button" id="pdfScopeMsgBtn" class="px-3 py-2 rounded-xl border text-center font-medium transition-colors">Sadece Bu Yanıt</button>
              <button type="button" id="pdfScopeChatBtn" class="px-3 py-2 rounded-xl border text-center font-medium transition-colors">Tüm Sohbet</button>
            </div>
          </div>

          <div class="bg-[#141924] border border-white/10 rounded-xl p-3.5 space-y-2.5">
            <div class="flex items-center justify-between gap-2">
              <div>
                <div class="font-medium text-zinc-200">Ekstra PDF Belgeleri Ekle (İsteğe Bağlı)</div>
                <div class="text-[11px] text-zinc-400">Seçtiğin PDF dosyaları raporun sonuna düzenli ek kapaklarıyla birleştirilir.</div>
              </div>
              <label class="cursor-pointer px-3 py-1.5 rounded-lg bg-sky-400/15 hover:bg-sky-400/25 border border-sky-400/35 text-sky-300 font-medium shrink-0">
                + PDF Seç
                <input id="pdfStudioFileInput" type="file" accept=".pdf,application/pdf" multiple class="hidden" />
              </label>
            </div>
            <div id="pdfStudioFileList" class="space-y-1.5"></div>
            <label class="flex items-center gap-2 text-[11px] text-zinc-300 pt-1 cursor-pointer">
              <input id="pdfStudioDividers" type="checkbox" checked class="rounded border-white/20 bg-[#0E1117]" />
              Her ek PDF önüne kurumsal ayırıcı kapak sayfası ekle
            </label>
          </div>

          <div class="border-t border-white/10 pt-3">
            <div class="text-[11px] text-zinc-400 mb-2">Son Üretilen Raporlar</div>
            <div id="pdfStudioRecentList" class="space-y-1 max-h-28 overflow-y-auto text-[11px] text-zinc-400">Yükleniyor...</div>
          </div>
        </div>

        <div class="px-5 py-3.5 border-t border-white/10 flex items-center justify-end gap-2 bg-[#111520]">
          <button type="button" id="pdfStudioCancelBtn" class="px-3.5 py-2 rounded-xl bg-white/5 hover:bg-white/10 text-zinc-300 text-xs">Vazgeç</button>
          <button type="button" id="pdfStudioSubmitBtn" class="px-4 py-2 rounded-xl bg-amber-400 hover:bg-amber-300 text-[#0E1117] font-semibold text-xs transition-colors">PDF Oluştur &amp; İndir</button>
        </div>
      </div>
    `;
    document.body.appendChild(el);

    el.addEventListener('click', (ev) => { if (ev.target === el) closePdfStudio(); });
    document.getElementById('pdfStudioCloseBtn').onclick = closePdfStudio;
    document.getElementById('pdfStudioCancelBtn').onclick = closePdfStudio;
    document.getElementById('pdfScopeMsgBtn').onclick = () => setScope('message');
    document.getElementById('pdfScopeChatBtn').onclick = () => setScope('chat');
    document.getElementById('pdfStudioSubmitBtn').onclick = submitPdfStudio;
    document.getElementById('pdfStudioFileInput').onchange = (ev) => {
      const picked = Array.from(ev.target.files || []);
      ev.target.value = '';
      for (const f of picked) {
        if (!f.name.toLowerCase().endsWith('.pdf')) {
          notify(`Sadece PDF eklenebilir: ${f.name}`, 'error');
          continue;
        }
        studioState.files.push(f);
      }
      renderFileList();
    };
    document.addEventListener('keydown', (ev) => {
      if (ev.key === 'Escape' && !el.classList.contains('hidden')) closePdfStudio();
    });
    return el;
  }

  function setScope(scope) {
    studioState.scope = scope;
    const bMsg = document.getElementById('pdfScopeMsgBtn');
    const bChat = document.getElementById('pdfScopeChatBtn');
    const activeCls = 'px-3 py-2 rounded-xl border border-amber-400/60 bg-amber-400/15 text-amber-200 text-center font-medium';
    const idleCls = 'px-3 py-2 rounded-xl border border-white/10 bg-[#161B26] text-zinc-400 hover:text-zinc-200 text-center font-medium';
    if (bMsg) bMsg.className = scope === 'message' ? activeCls : idleCls;
    if (bChat) bChat.className = scope === 'chat' ? activeCls : idleCls;
  }

  function renderFileList() {
    const box = document.getElementById('pdfStudioFileList');
    if (!box) return;
    if (!studioState.files.length) {
      box.innerHTML = '<div class="text-[11px] text-zinc-500 italic">Henüz ek PDF seçilmedi.</div>';
      return;
    }
    box.innerHTML = studioState.files.map((f, i) => {
      const kb = Math.max(1, Math.round(f.size / 1024));
      return `
        <div class="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg bg-[#0E1117] border border-white/10">
          <div class="truncate text-zinc-200"><span class="text-amber-300 font-medium">Ek ${i + 1}:</span> ${esc(f.name)} <span class="text-zinc-500">(${kb} KB)</span></div>
          <button type="button" data-rm-pdf="${i}" class="text-rose-400 hover:text-rose-300 px-1.5">Sil</button>
        </div>
      `;
    }).join('');
    box.querySelectorAll('[data-rm-pdf]').forEach(btn => {
      btn.onclick = () => {
        studioState.files.splice(Number(btn.getAttribute('data-rm-pdf')), 1);
        renderFileList();
      };
    });
  }

  async function loadRecentReports() {
    const box = document.getElementById('pdfStudioRecentList');
    if (!box) return;
    try {
      const res = await fetch('/api/reports/list?limit=6');
      const data = await res.json();
      const items = (data && data.reports) || [];
      if (!items.length) {
        box.innerHTML = '<div class="text-zinc-500">Henüz kayıtlı rapor yok.</div>';
        return;
      }
      box.innerHTML = items.map(r => `
        <div class="flex items-center justify-between gap-2 py-1 border-b border-white/5 last:border-0">
          <a href="${esc(r.download_url)}" download="${esc(r.filename)}" class="truncate text-sky-300 hover:underline">${esc(r.filename)}</a>
          <span class="text-zinc-500 shrink-0">${Math.max(1, Math.round((r.size_bytes || 0) / 1024))} KB</span>
        </div>
      `).join('');
    } catch {
      box.innerHTML = '<div class="text-zinc-500">Rapor listesi alınamadı.</div>';
    }
  }

  function openPdfStudio(msgIdx) {
    ensureModalDom();
    studioState.msgIdx = typeof msgIdx === 'number' ? msgIdx : -1;
    studioState.files = [];
    document.getElementById('pdfStudioTitle').value = getDefaultTitle();
    setScope(studioState.msgIdx >= 0 ? 'message' : 'chat');
    renderFileList();
    loadRecentReports();
    document.getElementById(MODAL_ID).classList.remove('hidden');
  }

  function closePdfStudio() {
    const el = document.getElementById(MODAL_ID);
    if (el) el.classList.add('hidden');
  }

  async function submitPdfStudio() {
    if (studioState.busy) return;
    const { markdown, charts } = buildPayloadContent(studioState.scope, studioState.msgIdx);
    if (!markdown.trim()) {
      notify('Seçili kapsamda PDF üretilecek metin yok.', 'error');
      return;
    }
    const title = cleanTitle(document.getElementById('pdfStudioTitle').value);
    const subtitle = String(document.getElementById('pdfStudioSubtitle').value || '').trim();
    const dividers = Boolean(document.getElementById('pdfStudioDividers').checked);
    const submitBtn = document.getElementById('pdfStudioSubmitBtn');

    studioState.busy = true;
    submitBtn.disabled = true;
    submitBtn.textContent = 'Hazırlanıyor...';

    try {
      const fd = new FormData();
      fd.append('markdown_text', markdown);
      fd.append('title', title);
      fd.append('subtitle', subtitle);
      fd.append('author', getAuthorName());
      fd.append('charts_json', JSON.stringify(charts));
      fd.append('chart_specs_json', '[]');
      fd.append('insert_appendix_dividers', dividers ? 'true' : 'false');
      for (const f of studioState.files) fd.append('attachments', f);

      const res = await fetch('/api/reports/pdf-with-attachments', { method: 'POST', body: fd });
      const data = await res.json();
      if (!res.ok || !data.download_url) throw new Error(data.detail || 'Birleşik PDF üretilemedi.');
      triggerDownload(data.download_url, data.report && data.report.filename);
      notify(formatReportToast(data.report), 'success');
      closePdfStudio();
    } catch (err) {
      notify(`PDF Stüdyo hatası: ${err.message}`, 'error');
    } finally {
      studioState.busy = false;
      submitBtn.disabled = false;
      submitBtn.textContent = 'PDF Oluştur & İndir';
    }
  }

  window.exportMessageToPdf = fastExportMessageToPdf;
  window.openPdfStudio = openPdfStudio;
})();
// === DOSYA SONU ===
