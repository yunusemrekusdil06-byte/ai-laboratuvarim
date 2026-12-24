/**
 * GÖKBÖRÜ AI — Blok F (Faz 22–24): Google OAuth2 Giriş & Yönetici RBAC Ön Yüz Modülü
 * Dosya: gokboru/static/google_auth_ui.js
 */
(function () {
  'use strict';

  const BAR_ID = 'gbGoogleAuthBar';

  function applyAdminRbacUi(isAdmin) {
    const adminIds = ['sidebarSelfCodeBtn', 'wsTab_selfcode', 'wsTab_beta'];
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

  function renderAuthBar(me) {
    let host = document.getElementById(BAR_ID);
    if (!host) {
      const profBtn = document.getElementById('sidebarProfileName');
      const footer = profBtn ? profBtn.closest('.border-t') : null;
      if (!footer) return;
      host = document.createElement('div');
      host.id = BAR_ID;
      host.className = 'pt-1';
      footer.insertBefore(host, footer.firstChild);
    }

    host.innerHTML = '';
    if (me && me.authenticated) {
      const row = document.createElement('div');
      row.className = 'flex items-center justify-between gap-2 px-2 py-1.5 rounded-xl bg-emerald-500/10 border border-emerald-400/25 text-[11px]';

      const info = document.createElement('span');
      info.className = 'text-emerald-200 truncate font-medium';
      info.textContent = me.email || me.name || 'Google Hesabı';

      const logoutBtn = document.createElement('button');
      logoutBtn.type = 'button';
      logoutBtn.className = 'text-[10px] px-2 py-0.5 rounded-lg bg-white/5 hover:bg-red-500/20 text-zinc-300 hover:text-red-200 shrink-0';
      logoutBtn.textContent = 'Çıkış';
      logoutBtn.addEventListener('click', async () => {
        try {
          await fetch('/auth/logout', { method: 'POST', credentials: 'same-origin' });
          window.location.reload();
        } catch (_e) {
          window.location.reload();
        }
      });

      row.appendChild(info);
      row.appendChild(logoutBtn);
      host.appendChild(row);
      applyAdminRbacUi(Boolean(me.is_admin));
      return;
    }

    if (me && me.oauth_configured) {
      const btn = document.createElement('a');
      btn.href = '/auth/google/login';
      btn.className = 'w-full flex items-center justify-center gap-2 px-3 py-1.5 rounded-xl bg-white/[0.06] hover:bg-sky-500/20 border border-white/[0.1] hover:border-sky-400/35 text-[11px] font-medium text-zinc-100 transition-colors';
      btn.textContent = 'G • Google ile Giriş Yap';
      host.appendChild(btn);
    } else {
      const hint = document.createElement('div');
      hint.className = 'w-full flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-xl bg-white/[0.03] border border-white/[0.08] text-[10.5px] text-zinc-400';
      hint.textContent = 'G • Google Girişi (Kurulum Bekliyor)';
      host.appendChild(hint);
    }
  }

  async function refreshAuthStatus() {
    try {
      const res = await fetch('/auth/me', { credentials: 'same-origin' });
      if (!res.ok) return null;
      const me = await res.json();
      window.__gbAuthMe = me;
      renderAuthBar(me);
      return me;
    } catch (_err) {
      return null;
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', refreshAuthStatus);
  } else {
    refreshAuthStatus();
  }

  window.GokboruGoogleAuth = {
    refreshAuthStatus,
    applyAdminRbacUi,
  };
})();
