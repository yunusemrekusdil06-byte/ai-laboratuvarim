/**
 * GÖKBÖRÜ AI — Faz 41: ChatGPT / Gemini Tarzı Üst Çubuk Giriş + Google OAuth2 & E-posta/Şifre Modalı
 * Dosya: gokboru/static/google_auth_ui.js
 */
(function () {
  'use strict';

  const HOST_ID = 'gbHeaderAuthHost';
  const MODAL_ID = 'gbAuthModal';

  function applyAdminRbacUi(isAdmin) {
    const adminIds = ['sidebarSelfCodeBtn', 'sidebarAdminReportBtn', 'sidebarBetaAdminBtn', 'adminFeedbackBtn', 'wsTab_selfcode', 'wsTab_beta'];
    adminIds.forEach((id) => {
      const el = document.getElementById(id);
      if (!el) return;
      if (!isAdmin) {
        el.classList.add('hidden');
        el.setAttribute('data-gb-rbac-locked', '1');
      } else {
        el.removeAttribute('data-gb-rbac-locked');
      }
    });
  }

  function closeAuthModal() {
    const modal = document.getElementById(MODAL_ID);
    if (modal) modal.remove();
  }

  window.openGbAuthModal = openAuthModal;
  function openAuthModal(defaultMode) {
    closeAuthModal();
    const me = window.__gbAuthMe || {};
    let mode = defaultMode === 'register' ? 'register' : 'login';

    const overlay = document.createElement('div');
    overlay.id = MODAL_ID;
    overlay.className = 'gb-auth-modal';
    overlay.setAttribute('role', 'dialog');
    overlay.setAttribute('aria-modal', 'true');
    overlay.addEventListener('click', (e) => {
      if (e.target === overlay) closeAuthModal();
    });

    const card = document.createElement('div');
    card.className = 'gb-auth-card';

    const logoWrap = document.createElement('div');
    logoWrap.className = 'gb-auth-logo-wrap';
    const isLight = document.documentElement.getAttribute('data-theme') === 'light';
    logoWrap.innerHTML = '<img src="' + (isLight ? '/static/splash_assets/logo_header_light.webp' : '/static/splash_assets/logo_header.webp') + '" alt="GÖKBÖRÜ" class="gb-auth-logo-img" draggable="false"/>';
    card.appendChild(logoWrap);

    const topRow = document.createElement('div');
    topRow.className = 'flex items-center justify-between gap-2 mb-1';

    const titleEl = document.createElement('h2');
    titleEl.className = 'text-base font-semibold'; titleEl.style.color = 'var(--gb-text, #f4f4f5)';
    titleEl.textContent = 'Gökbörü Hesabınız';

    const closeBtn = document.createElement('button');
    closeBtn.type = 'button';
    closeBtn.className = 'p-1.5 rounded-lg text-zinc-400 hover:text-zinc-100 hover:bg-surfaceHover';
    closeBtn.setAttribute('aria-label', 'Kapat');
    closeBtn.textContent = '✕';
    closeBtn.addEventListener('click', closeAuthModal);

    topRow.appendChild(titleEl);
    topRow.appendChild(closeBtn);
    card.appendChild(topRow);

    const sub = document.createElement('p');
    sub.className = 'text-xs mb-4 leading-relaxed'; sub.style.color = 'var(--gb-text-muted, #a1a1aa)';
    sub.textContent = 'Kendi izole sohbet geçmişiniz, kişisel hafızanız ve not defterlerinizle devam edin.';
    card.appendChild(sub);

    // Google Sign-In Button
    if (me.oauth_configured) {
      const gBtn = document.createElement('a');
      gBtn.href = '/auth/google/login';
      gBtn.className = 'gb-auth-btn-google';
      gBtn.innerHTML = '<span class="font-bold text-sky-300">G</span><span>Google ile Devam Et</span>';
      card.appendChild(gBtn);
    } else {
      const gHint = document.createElement('div');
      gHint.className = 'text-xs text-zinc-400 text-center px-3 py-2 rounded-xl border border-white/10 bg-obsidian/60';
      gHint.textContent = 'Google ile Giriş şu an yapılandırılıyor — aşağıdan e-posta ve şifreyle hemen hesap oluşturabilirsiniz.';
      card.appendChild(gHint);
    }

    const divider = document.createElement('div');
    divider.className = 'gb-auth-divider';
    divider.innerHTML = '<span>veya e-posta ve şifre ile</span>';
    card.appendChild(divider);

    // Tabs: Giriş Yap / Hesap Oluştur
    const tabs = document.createElement('div');
    tabs.className = 'grid grid-cols-2 gap-1.5 mb-3';

    const tabLogin = document.createElement('button');
    tabLogin.type = 'button';
    tabLogin.textContent = 'Giriş Yap';

    const tabReg = document.createElement('button');
    tabReg.type = 'button';
    tabReg.textContent = 'Hesap Oluştur';

    tabs.appendChild(tabLogin);
    tabs.appendChild(tabReg);
    card.appendChild(tabs);

    // Form
    const form = document.createElement('form');
    form.className = 'space-y-2.5';

    const nameWrap = document.createElement('div');
    const nameInput = document.createElement('input');
    nameInput.type = 'text';
    nameInput.placeholder = 'Adınız Soyadınız';
    nameInput.autocomplete = 'name';
    nameInput.className = 'gb-auth-input';
    nameWrap.appendChild(nameInput);

    const emailInput = document.createElement('input');
    emailInput.type = 'email';
    emailInput.required = true;
    emailInput.placeholder = 'E-posta adresiniz';
    emailInput.autocomplete = 'email';
    emailInput.className = 'gb-auth-input';

    const passInput = document.createElement('input');
    passInput.type = 'password';
    passInput.required = true;
    passInput.minLength = 6;
    passInput.placeholder = 'Şifreniz (en az 6 karakter)';
    passInput.autocomplete = 'current-password';
    passInput.className = 'gb-auth-input';

    const errBox = document.createElement('div');
    errBox.className = 'hidden text-xs text-rose-300 bg-rose-500/10 border border-rose-400/25 rounded-xl px-3 py-2';

    const submitBtn = document.createElement('button');
    submitBtn.type = 'submit';
    submitBtn.className = 'gb-auth-btn-primary';

    form.appendChild(nameWrap);
    form.appendChild(emailInput);
    form.appendChild(passInput);
    form.appendChild(errBox);
    form.appendChild(submitBtn);
    card.appendChild(form);

    function syncTabUi() {
      const isReg = mode === 'register';
      tabLogin.className = isReg ? 'gb-auth-tab' : 'gb-auth-tab gb-auth-tab-active';
      tabReg.className = isReg ? 'gb-auth-tab gb-auth-tab-active' : 'gb-auth-tab';
      nameWrap.classList.toggle('hidden', !isReg);
      nameInput.required = isReg;
      passInput.autocomplete = isReg ? 'new-password' : 'current-password';
      submitBtn.textContent = isReg ? 'Hesap Oluştur ve Giriş Yap' : 'E-posta ile Giriş Yap';
      errBox.classList.add('hidden');
    }

    tabLogin.addEventListener('click', () => { mode = 'login'; syncTabUi(); });
    tabReg.addEventListener('click', () => { mode = 'register'; syncTabUi(); });
    syncTabUi();

    form.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      errBox.classList.add('hidden');
      submitBtn.disabled = true;
      const prevTxt = submitBtn.textContent;
      submitBtn.textContent = 'İşleniyor...';
      try {
        const endpoint = mode === 'register' ? '/auth/register' : '/auth/login';
        const payload = {
          email: emailInput.value.trim(),
          password: passInput.value,
        };
        if (mode === 'register') {
          payload.name = nameInput.value.trim();
        }
        const res = await fetch(endpoint, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'same-origin',
          body: JSON.stringify(payload),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          throw new Error(data.detail || 'Kimlik doğrulama başarısız.');
        }
        closeAuthModal();
        window.location.reload();
      } catch (err) {
        errBox.textContent = err.message || 'Bir hata oluştu.';
        errBox.classList.remove('hidden');
        submitBtn.disabled = false;
        submitBtn.textContent = prevTxt;
      }
    });

    const guestBtn = document.createElement('button');
    guestBtn.type = 'button';
    guestBtn.className = 'w-full mt-3 py-2 rounded-xl text-xs text-zinc-400 hover:text-zinc-200 hover:bg-white/[0.04] border border-white/[0.07] transition-colors';
    guestBtn.textContent = 'Misafir olarak devam et';
    guestBtn.addEventListener('click', closeAuthModal);
    card.appendChild(guestBtn);

    overlay.appendChild(card);
    document.body.appendChild(overlay);
    setTimeout(() => (mode === 'register' ? nameInput : emailInput).focus(), 30);
  }

  function renderHeaderAuth(me) {
    const isAuth = Boolean(me && me.authenticated);
    const isAdmin = Boolean(isAuth && me.is_admin);
    applyAdminRbacUi(isAdmin);

    if (!isAuth) {
      const greetEl = document.getElementById('welcomeGreeting');
      if (greetEl && /Yunus/i.test(greetEl.textContent || '')) {
        greetEl.textContent = 'Gökbörü hazır';
      }
      const adminRpt = document.getElementById('sidebarAdminReportBtn');
      if (adminRpt) adminRpt.style.display = 'none';
      const selfCode = document.getElementById('sidebarSelfCodeBtn');
      if (selfCode) selfCode.style.display = 'none';
    }

    try {
      window.dispatchEvent(new CustomEvent('gb:auth-updated', { detail: me || {} }));
    } catch (_e) {}

    // Delegate header button ownership to Glass v4 when active to prevent flicker/duplication
    if (window.GbGlassV4 && typeof window.GbGlassV4.syncTopRightAuth === 'function') {
      window.GbGlassV4.syncTopRightAuth();
      if (typeof window.GbGlassV4.syncAdminReportVisibility === 'function') {
        window.GbGlassV4.syncAdminReportVisibility();
      }
      return;
    }

    const host = document.getElementById(HOST_ID);
    if (!host) return;
    host.innerHTML = '';

    if (isAuth) {
      const pill = document.createElement('div');
      pill.className = 'gb-auth-user-pill';

      const avatar = document.createElement('span');
      avatar.className = 'w-6 h-6 rounded-full bg-sky-500/25 border border-sky-400/40 text-sky-200 text-xs font-bold flex items-center justify-center shrink-0';
      const labelTxt = (me.name || me.email || 'K').trim();
      avatar.textContent = labelTxt.charAt(0).toUpperCase();

      const nameEl = document.createElement('span');
      nameEl.className = 'hidden sm:inline text-xs font-medium text-zinc-100 truncate max-w-28';
      nameEl.textContent = me.name || me.email || 'Hesabım';

      const logoutBtn = document.createElement('button');
      logoutBtn.type = 'button';
      logoutBtn.className = 'text-xs px-2 py-0.5 rounded-lg bg-white/5 hover:bg-red-500/20 text-zinc-300 hover:text-red-200 shrink-0';
      logoutBtn.textContent = 'Çıkış';
      logoutBtn.addEventListener('click', async () => {
        try {
          await fetch('/auth/logout', { method: 'POST', credentials: 'same-origin' });
        } finally {
          window.location.reload();
        }
      });

      pill.appendChild(avatar);
      pill.appendChild(nameEl);
      pill.appendChild(logoutBtn);
      host.appendChild(pill);
      return;
    }

    const loginBtn = document.createElement('button');
    loginBtn.type = 'button';
    loginBtn.id = 'gbHeaderLoginBtn';
    loginBtn.className = 'gb-auth-header-btn';
    loginBtn.textContent = 'Giriş Yap';
    loginBtn.addEventListener('click', () => openAuthModal('login'));
    host.appendChild(loginBtn);
  }

  async function refreshAuthStatus() {
    try {
      const res = await fetch('/auth/me', { credentials: 'same-origin' });
      if (!res.ok) return null;
      const me = await res.json();
      window.__gbAuthMe = me;
      renderHeaderAuth(me);
      return me;
    } catch (_err) {
      return null;
    }
  }

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeAuthModal();
  });

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', refreshAuthStatus);
  } else {
    refreshAuthStatus();
  }

  window.GokboruGoogleAuth = {
    refreshAuthStatus,
    applyAdminRbacUi,
    openAuthModal,
    closeAuthModal,
  };
})();
