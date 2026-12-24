/**
 * GÖKBÖRÜ AI — Faz 20-21: "@" Eklenti & Komut Menüsü
 * Dosya: gokboru/static/mention_plugins.js
 *
 * Kullanıcı mesaj kutusuna "@" yazdığında açılan, klavye (Yukarı/Aşağı/Enter/Tab/Esc)
 * ve tıklama destekli akıllı eklenti/mod seçici.
 */
(function () {
  'use strict';

  const MENU_ID = 'gokboruMentionPluginMenu';
  const INPUT_ID = 'messageInput';

  const PLUGINS = [
    { tag: '@konsey', icon: '⚖', label: 'Konsey', desc: 'Çoklu uzman tartışması ve kanıta dayalı sentez (Kün)' },
    { tag: '@curut', icon: '⚡', label: 'Çürüt', desc: 'Şeytanın Avukatı — varsayım stres testi' },
    { tag: '@grafik', icon: '◔', label: 'Grafik Motoru', desc: 'Matplotlib / Vektör SVG akademik çizim üret' },
    { tag: '@evds', icon: '₺', label: 'TCMB EVDS', desc: 'Canlı Türkiye makroekonomik serileri (faiz, TÜFE, kur)' },
    { tag: '@fred', icon: '$', label: 'FRED ABD', desc: 'Canlı ABD/küresel makroekonomik veriler (Fed, CPI, GDP)' },
    { tag: '@web', icon: '🌐', label: 'Canlı Web', desc: 'Güncel internet araması ile doğrulanmış yanıt' },
    { tag: '@akademik', icon: '🎓', label: 'Akademik', desc: 'Gerçek DOI ve bilimsel makale taraması' },
    { tag: '@resmigazete', icon: '§', label: 'Resmî Gazete', desc: 'Güncel mevzuat ve Resmî Gazete taraması' },
    { tag: '@gmail', icon: '✉', label: 'Gmail (OAuth2)', desc: 'Bağlı Google hesabındaki e-postaları ara (salt okunur)' },
    { tag: '@drive', icon: '▣', label: 'Google Drive', desc: 'Bağlı Google Drive dosyalarını bul (salt okunur)' },
    { tag: '@takvim', icon: '◷', label: 'Google Takvim', desc: 'Yaklaşan takvim etkinliklerini listele (salt okunur)' },
  ];

  let activeIndex = 0;
  let visibleItems = [];
  let activeRange = null; // { start, end }

  function getInput() {
    return document.getElementById(INPUT_ID);
  }

  function ensureMenuDom() {
    let menu = document.getElementById(MENU_ID);
    if (menu) return menu;
    menu = document.createElement('div');
    menu.id = MENU_ID;
    menu.className = 'hidden fixed rounded-2xl p-1.5 text-zinc-100 gb-mention-menu';
    menu.style.zIndex = '9999';
    menu.style.backgroundColor = '#0d121d';
    menu.style.border = '1px solid rgba(56, 189, 248, 0.35)';
    menu.style.boxShadow = '0 22px 54px rgba(0, 0, 0, 0.88)';
    menu.style.maxHeight = '288px';
    menu.style.overflowY = 'auto';
    menu.setAttribute('role', 'listbox');
    menu.setAttribute('aria-label', 'Gökbörü @ Eklentileri');
    document.body.appendChild(menu);
    return menu;
  }

  function hideMenu() {
    const menu = document.getElementById(MENU_ID);
    if (menu) menu.classList.add('hidden');
    activeRange = null;
    visibleItems = [];
  }

  function positionMenu(inputEl, menu) {
    const rect = inputEl.getBoundingClientRect();
    const menuWidth = Math.min(320, Math.max(240, window.innerWidth - 24));
    const left = Math.max(12, Math.min(rect.left, window.innerWidth - menuWidth - 12));
    const bottomOffset = Math.max(12, window.innerHeight - rect.top + 8);
    menu.style.left = `${left}px`;
    menu.style.bottom = `${bottomOffset}px`;
    menu.style.width = `${menuWidth}px`;
  }

  function insertPlugin(tag) {
    const input = getInput();
    if (!input || !activeRange) return;
    const val = input.value || '';
    const before = val.slice(0, activeRange.start);
    const after = val.slice(activeRange.end);
    const spacer = after.startsWith(' ') ? '' : ' ';
    input.value = `${before}${tag}${spacer}${after}`;
    const newPos = before.length + tag.length + spacer.length;
    input.setSelectionRange(newPos, newPos);
    input.focus();
    input.dispatchEvent(new Event('input', { bubbles: true }));
    hideMenu();
  }

  function renderMenu(inputEl) {
    const menu = ensureMenuDom();
    if (!visibleItems.length) {
      hideMenu();
      return;
    }
    menu.innerHTML = '';

    const hdr = document.createElement('div');
    hdr.className = 'px-2.5 py-1 text-[10px] font-mono uppercase tracking-widest text-sky-300/80 border-b border-white/[0.06] mb-1';
    hdr.textContent = '@ Eklenti ve Modlar';
    menu.appendChild(hdr);

    visibleItems.forEach((item, idx) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.setAttribute('role', 'option');
      btn.setAttribute('aria-selected', idx === activeIndex ? 'true' : 'false');
      btn.className = idx === activeIndex
        ? 'w-full flex items-start gap-2.5 px-2.5 py-2 rounded-xl bg-sky-500/20 border border-sky-400/35 text-left transition-colors'
        : 'w-full flex items-start gap-2.5 px-2.5 py-2 rounded-xl hover:bg-white/[0.06] border border-transparent text-left transition-colors';

      const iconSpan = document.createElement('span');
      iconSpan.className = 'w-6 h-6 rounded-lg bg-white/[0.06] flex items-center justify-center text-xs text-sky-300 shrink-0 mt-0.5';
      iconSpan.textContent = item.icon;

      const textWrap = document.createElement('div');
      textWrap.className = 'min-w-0 flex-1';

      const topRow = document.createElement('div');
      topRow.className = 'flex items-center gap-1.5';

      const tagSpan = document.createElement('span');
      tagSpan.className = 'font-mono text-xs font-semibold text-sky-200';
      tagSpan.textContent = item.tag;

      const lblSpan = document.createElement('span');
      lblSpan.className = 'text-[11px] text-zinc-400 truncate';
      lblSpan.textContent = item.label;

      topRow.appendChild(tagSpan);
      topRow.appendChild(lblSpan);

      const descDiv = document.createElement('div');
      descDiv.className = 'text-[10px] text-zinc-400 leading-snug mt-0.5';
      descDiv.textContent = item.desc;

      textWrap.appendChild(topRow);
      textWrap.appendChild(descDiv);
      btn.appendChild(iconSpan);
      btn.appendChild(textWrap);

      const pickItem = (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
        if (typeof ev.stopImmediatePropagation === 'function') ev.stopImmediatePropagation();
        insertPlugin(item.tag);
      };
      btn.addEventListener('pointerdown', pickItem);
      btn.addEventListener('mousedown', pickItem);
      btn.addEventListener('click', (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
      });
      menu.appendChild(btn);
    });

    positionMenu(inputEl, menu);
    menu.classList.remove('hidden');
  }

  function detectMentionToken(inputEl) {
    const val = inputEl.value || '';
    const pos = typeof inputEl.selectionStart === 'number' ? inputEl.selectionStart : val.length;
    const prefix = val.slice(0, pos);
    const match = prefix.match(/(?:^|\s)(@[a-zA-ZçğıöşüÇĞİÖŞÜ0-9_]*)$/);
    if (!match) {
      hideMenu();
      return;
    }
    const token = match[1].toLowerCase();
    const start = pos - token.length;
    const query = token.slice(1);
    const filtered = PLUGINS.filter(
      (p) => p.tag.slice(1).includes(query) || p.label.toLowerCase().includes(query)
    );
    if (!filtered.length) {
      hideMenu();
      return;
    }
    activeRange = { start, end: pos };
    visibleItems = filtered;
    if (activeIndex >= visibleItems.length) activeIndex = 0;
    renderMenu(inputEl);
  }

  function bindMentionMenu() {
    const input = getInput();
    if (!input || input.dataset.gbMentionsBound === '1') return;
    input.dataset.gbMentionsBound = '1';

    input.addEventListener('input', () => detectMentionToken(input));
    input.addEventListener('click', () => detectMentionToken(input));
    input.addEventListener('keydown', (ev) => {
      const menu = document.getElementById(MENU_ID);
      if (!menu || menu.classList.contains('hidden') || !visibleItems.length) return;
      if (ev.key === 'ArrowDown') {
        ev.preventDefault();
        activeIndex = (activeIndex + 1) % visibleItems.length;
        renderMenu(input);
      } else if (ev.key === 'ArrowUp') {
        ev.preventDefault();
        activeIndex = (activeIndex - 1 + visibleItems.length) % visibleItems.length;
        renderMenu(input);
      } else if (ev.key === 'Enter' || ev.key === 'Tab') {
        ev.preventDefault();
        ev.stopImmediatePropagation();
        insertPlugin(visibleItems[activeIndex].tag);
      } else if (ev.key === 'Escape') {
        ev.preventDefault();
        hideMenu();
      }
    });

    document.addEventListener('click', (ev) => {
      const menu = document.getElementById(MENU_ID);
      if (!menu || menu.classList.contains('hidden')) return;
      if (ev.target !== input && !menu.contains(ev.target)) {
        hideMenu();
      }
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', bindMentionMenu);
  } else {
    bindMentionMenu();
  }

  window.GokboruMentions = {
    PLUGINS,
    bindMentionMenu,
    hideMenu,
    insertPlugin,
  };
})();
