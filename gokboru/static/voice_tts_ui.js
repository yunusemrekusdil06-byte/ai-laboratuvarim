/*
 * GÖKBÖRÜ AI v8 — Almilla & Bora Cümle Kuyruklu Doğal Türkçe TTS + <2 sn Başlangıç + 2 Paralel Prefetch
 * Dosya: gokboru/static/voice_tts_ui.js
 *
 * - İlk parça en fazla 138 karakter (120–150 krk aralığı): <2.0 sn içinde ses başlar.
 * - 1. parça çalarken arka planda en fazla 2 paralel ön-yükleme (prefetch) çalışır; geçişlerde bekleme 0 ms.
 * - Hız kaydırıcısı (1.0x–2.0x) sunucuya yeniden istek atmadan doğrudan <audio>.playbackRate ile anında çalışır.
 * - Sohbet değiştiğinde, Durdur'a basıldığında veya yeni tur gönderildiğinde window.gbCancelAllVoiceTasks()
 *   tüm kuyruğu atomik keser: pause + currentTime=0 + src/blob temizliği + AbortController ile prefetch iptali.
 */
(function () {
  const VOICE_KEY = 'gokboru_tts_voice_v6';
  const SPEED_KEY = 'gokboru_tts_speed_v6';
  const FIRST_CHUNK_MAX = 138;
  const NEXT_CHUNK_MAX = 280;
  const MAX_PREFETCH_CONCURRENCY = 2;

  const SPEED_PRESETS = [1.0, 1.25, 1.5, 1.75, 2.0];
  const validVoiceIds = new Set(['almila', 'almilla', 'bora']);

  function normalizeVoiceId(v) {
    const s = String(v || 'almila').trim().toLowerCase();
    if (s === 'almilla') return 'almila';
    return validVoiceIds.has(s) ? s : 'almila';
  }

  function readVoice() {
    return normalizeVoiceId(localStorage.getItem(VOICE_KEY) || 'almila');
  }

  function readSpeed() {
    const n = parseFloat(localStorage.getItem(SPEED_KEY) || '1.05');
    if (Number.isNaN(n)) return 1.05;
    return Math.min(2.0, Math.max(1.0, Math.round(n * 100) / 100));
  }

  function prettyEngineBadge(engineId) {
    const s = String(engineId || '').toLowerCase();
    if (s.includes('cartesia') || s.includes('sonic')) return 'Cartesia Sonic 3.6';
    if (s.includes('elevenlabs')) return 'ElevenLabs Flash v2.5';
    if (s.includes('edge')) return 'Acil Yedek';
    return 'Cartesia Sonic 3.6';
  }

  let activeVoice = readVoice();
  let activeSpeed = readSpeed();
  let activeEngineLabel = 'Cartesia Sonic 3.6';
  let playSessionId = 0;
  let activeAudio = null;
  let activeAbort = null;
  let activeTimers = new Set();
  let activeObjectUrls = new Set();
  let activeListenBtn = null;
  let activeChunkStop = null; // çalan parçanın askıda kalan await'ini bitiren atomik iptal kancası
  let settingsMountTimer = null;

  function removeLegacyFloatingBar() {
    const oldBar = document.getElementById('gbFloatingTtsBar');
    if (oldBar) oldBar.remove();
  }

  function resetListenButton() {
    if (activeListenBtn) {
      if (activeListenBtn.dataset.origLabel) {
        activeListenBtn.textContent = activeListenBtn.dataset.origLabel;
      }
      activeListenBtn.classList.remove('text-sky-300', 'font-semibold');
      activeListenBtn = null;
    }
  }

  function applyLiveSpeed(audioEl) {
    if (!audioEl) return;
    try {
      audioEl.preservesPitch = true;
      audioEl.mozPreservesPitch = true;
      audioEl.webkitPreservesPitch = true;
      audioEl.playbackRate = activeSpeed;
    } catch (_) {}
  }

  function clearAllTtsTimers() {
    activeTimers.forEach((tid) => { try { clearTimeout(tid); } catch (_) {} });
    activeTimers.clear();
    if (settingsMountTimer !== null) {
      clearTimeout(settingsMountTimer);
      settingsMountTimer = null;
    }
  }

  function stopAudioNow() {
    playSessionId += 1;
    clearAllTtsTimers();
    if (activeAbort) {
      try { activeAbort.abort(); } catch (_) {}
      activeAbort = null;
    }
    if (activeAudio) {
      try {
        activeAudio.onplaying = null;
        activeAudio.onended = null;
        activeAudio.onerror = null;
        activeAudio.pause();
        try { activeAudio.currentTime = 0; } catch (_) {}
        activeAudio.removeAttribute('src');
        activeAudio.load();
      } catch (_) {}
      activeAudio = null;
    }
    document.querySelectorAll('audio').forEach((el) => {
      try {
        el.pause();
        try { el.currentTime = 0; } catch (_) {}
        el.removeAttribute('src');
        el.load();
      } catch (_) {}
    });
    activeObjectUrls.forEach((u) => { try { URL.revokeObjectURL(u); } catch (_) {} });
    activeObjectUrls.clear();
    // Askıda bekleyen parça vaadini çöz: kuyruk döngüsü asılı kalmasın (atomik iptal)
    if (activeChunkStop) {
      const stopNow = activeChunkStop;
      activeChunkStop = null;
      try { stopNow(); } catch (_) {}
    }
    resetListenButton();
  }

  window._gbCancelTtsTask = stopAudioNow;
  // window.gbCancelAllVoiceTasks tek kaynak: voice_wave.js

  function updateEngineBadges(engineRaw) {
    activeEngineLabel = prettyEngineBadge(engineRaw);
    ['plusTtsEngineBadge', 'settingsTtsEngineBadge'].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.textContent = activeEngineLabel;
    });
  }

  async function refreshVoiceStatus() {
    try {
      const res = await fetch('/api/voice/status', { credentials: 'same-origin' });
      if (!res.ok) return;
      const data = await res.json();
      if (data && (data.tts_active_engine || data.tts_active_label)) {
        updateEngineBadges(data.tts_active_engine || data.tts_active_label);
      }
    } catch (_) {}
  }

  function setVoice(newVoice, silent) {
    activeVoice = normalizeVoiceId(newVoice);
    localStorage.setItem(VOICE_KEY, activeVoice);
    syncAllVoiceUIs();
    if (!silent && typeof window.showToast === 'function') {
      window.showToast(`Ses: ${activeVoice === 'almila' ? 'Almilla (Kadın)' : 'Bora (Erkek)'}`, 'info');
    }
  }

  function setSpeed(newSpeed, silent) {
    const clamped = Math.min(2.0, Math.max(1.0, Math.round(Number(newSpeed) * 100) / 100));
    activeSpeed = Number.isNaN(clamped) ? 1.05 : clamped;
    localStorage.setItem(SPEED_KEY, String(activeSpeed));
    applyLiveSpeed(activeAudio);
    applyLiveSpeed(document.getElementById('globalAudioPlayer'));
    syncAllVoiceUIs();
    if (!silent && typeof window.showToast === 'function') {
      window.showToast(`Konuşma hızı: ${activeSpeed.toFixed(2).replace(/\.00$/, '.0')}x`, 'info');
    }
  }

  function splitIntoClientChunks(raw) {
    const clean = String(raw || '')
      .replace(/\[\[GRAFIK_\d+\]\]/g, ' ')
      .replace(/```[\s\S]*?```/g, ' Kod bloğu ekranda gösterildi. ')
      .replace(/!\[[^\]]*\]\([^)]*\)/g, ' ')
      .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
      .replace(/https?:\/\/\S+/g, '')
      .replace(/\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\]/g, ' Denklem ekranda gösterildi. ')
      .replace(/\$([^$\n]{90,})\$/g, ' matematiksel ifade ')
      .replace(/\n\s*[-*•]\s+/g, '. ')
      .replace(/\n+/g, ' ')
      .replace(/[#*_`>|~]/g, ' ')
      .replace(/\s+/g, ' ')
      .trim()
      .slice(0, 3600);

    if (!clean) return [];

    const rawSents = clean.split(/(?<=[.!?…;:])\s+/).map((s) => s.trim()).filter(Boolean);
    if (!rawSents.length) return [clean.slice(0, FIRST_CHUNK_MAX)];

    // İlk parçayı kesinlikle <= FIRST_CHUNK_MAX (138 krk) sınırında böl
    const atoms = [];
    for (const sent of rawSents) {
      const cap = atoms.length === 0 ? FIRST_CHUNK_MAX : NEXT_CHUNK_MAX;
      if (sent.length <= cap) {
        atoms.push(sent);
        continue;
      }
      let rem = sent;
      while (rem.length > 0) {
        const curCap = atoms.length === 0 ? FIRST_CHUNK_MAX : NEXT_CHUNK_MAX;
        if (rem.length <= curCap) {
          atoms.push(rem);
          break;
        }
        let cut = -1;
        const commaIdx = rem.lastIndexOf(', ', curCap);
        if (commaIdx >= 55) cut = commaIdx + 1;
        if (cut < 0) {
          const spIdx = rem.lastIndexOf(' ', curCap);
          cut = spIdx >= 45 ? spIdx : curCap;
        }
        atoms.push(rem.slice(0, cut).trim());
        rem = rem.slice(cut).trim();
      }
    }

    const out = [];
    for (const piece of atoms) {
      if (!piece) continue;
      if (out.length === 0) {
        out.push(piece);
        continue;
      }
      const prev = out[out.length - 1];
      const prevCap = out.length === 1 ? FIRST_CHUNK_MAX : NEXT_CHUNK_MAX;
      if ((prev + ' ' + piece).length <= prevCap) {
        out[out.length - 1] = prev + ' ' + piece;
      } else {
        out.push(piece);
      }
    }
    return out;
  }

  async function fetchChunkBlobUrl(textChunk, voice, mySession, parentSignal) {
    const reqCtrl = new AbortController();
    const onParentAbort = () => { try { reqCtrl.abort(); } catch (_) {} };
    if (parentSignal) {
      if (parentSignal.aborted) throw new DOMException('Aborted', 'AbortError');
      parentSignal.addEventListener('abort', onParentAbort, { once: true });
    }
    const reqTimer = setTimeout(() => { try { reqCtrl.abort(); } catch (_) {} }, 9000);
    activeTimers.add(reqTimer);

    try {
      const res = await fetch('/api/voice/speak', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        signal: reqCtrl.signal,
        body: JSON.stringify({ text: textChunk, voice }),
      });
      if (!res.ok) {
        let msg = `HTTP ${res.status}`;
        try { const j = await res.json(); if (j && j.detail) msg = j.detail; } catch (_) {}
        throw new Error(msg);
      }
      const engHdr = res.headers.get('X-TTS-Engine');
      if (engHdr) updateEngineBadges(engHdr);

      const buf = await res.arrayBuffer();
      if (!buf || buf.byteLength < 256) throw new Error('Boş ses verisi döndü');
      const mime = res.headers.get('Content-Type') || 'audio/mpeg';
      const blob = new Blob([buf], { type: mime });
      const url = URL.createObjectURL(blob);
      if (mySession !== playSessionId) {
        try { URL.revokeObjectURL(url); } catch (_) {}
        throw new DOMException('Aborted', 'AbortError');
      }
      activeObjectUrls.add(url);
      return url;
    } finally {
      clearTimeout(reqTimer);
      activeTimers.delete(reqTimer);
      if (parentSignal) parentSignal.removeEventListener('abort', onParentAbort);
    }
  }

  async function playSentenceQueueWithPrefetch(text, voice, mySession, originChatId, signal, onStarted) {
    const chunks = splitIntoClientChunks(text);
    if (!chunks.length) return;

    const slotPromises = new Array(chunks.length).fill(null);
    let inFlight = 0;
    let nextToStart = 0;
    let currentPlaying = 0;

    function pumpPrefetch() {
      if (mySession !== playSessionId || signal.aborted) return;
      // 1. parça çalarken arka planda en fazla 2 paralel ön-yükleme (currentPlaying + 2 penceresi)
      const maxWindowIdx = Math.min(chunks.length - 1, currentPlaying + MAX_PREFETCH_CONCURRENCY);
      while (inFlight < MAX_PREFETCH_CONCURRENCY && nextToStart <= maxWindowIdx) {
        const idx = nextToStart++;
        inFlight += 1;
        slotPromises[idx] = fetchChunkBlobUrl(chunks[idx], voice, mySession, signal)
          .finally(() => {
            inFlight = Math.max(0, inFlight - 1);
            pumpPrefetch();
          });
        // İptal anında reddedilen ama hiç beklenmeyen prefetch unhandledrejection üretmesin
        slotPromises[idx].catch(() => {});
      }
    }

    // Önce 0. parçayı hemen başlat; o biter bitmez veya paralel slotta 1. ve 2. parçalar hazırlanır
    pumpPrefetch();

    for (let i = 0; i < chunks.length; i++) {
      if (mySession !== playSessionId || signal.aborted) return;
      if (typeof state !== 'undefined' && state.activeChatId !== originChatId) {
        stopAudioNow();
        return;
      }

      currentPlaying = i;
      pumpPrefetch();
      if (!slotPromises[i]) {
        slotPromises[i] = fetchChunkBlobUrl(chunks[i], voice, mySession, signal);
      }

      const url = await slotPromises[i].catch((err) => {
        if (err && err.name === 'AbortError') throw err;
        if (typeof window.showToast === 'function') {
          window.showToast(`Ses parçası atlandı (PRIMARY_FAIL): ${err && err.message ? err.message : 'Ağ hatası'}`, 'warning');
        }
        return null;
      });
      if (!url) continue;
      if (mySession !== playSessionId || signal.aborted) return;
      if (typeof state !== 'undefined' && state.activeChatId !== originChatId) {
        stopAudioNow();
        return;
      }

      // i. parça çalmaya başlarken i+1 ve i+2 kuyrukta (max 2 paralel) hazır beklesin
      pumpPrefetch();

      await new Promise((resolve) => {
        const audio = new Audio(url);
        activeAudio = audio;
        applyLiveSpeed(audio);
        let settled = false;
        const cleanup = () => {
          try { URL.revokeObjectURL(url); } catch (_) {}
          activeObjectUrls.delete(url);
        };
        const finish = () => {
          if (settled) return;
          settled = true;
          if (activeChunkStop === finish) activeChunkStop = null;
          cleanup();
          resolve();
        };
        // stopAudioNow() bu kanca ile askıdaki parça vaadini anında çözer (atomik iptal)
        activeChunkStop = finish;
        audio.onplaying = () => {
          applyLiveSpeed(audio);
          if (i === 0 && onStarted) onStarted();
        };
        audio.onended = finish;
        audio.onerror = finish;
        const p = audio.play();
        if (p && typeof p.catch === 'function') p.catch(finish);
      });
    }
  }

  function installGlobals() {
    removeLegacyFloatingBar();

    window.stopSpeaking = stopAudioNow;
    window.stopAudio = stopAudioNow;
    window.stopTts = stopAudioNow;
    window.setGokboruVoice = (v) => setVoice(v, false);
    window.setGokboruSpeed = (s) => setSpeed(s, false);

    window.speakMessage = async function (text, voiceOverride) {
      const rawText = String(text || '').trim();
      if (!rawText) return;

      let clickedBtn = null;
      try {
        const ev = window.event;
        if (ev && ev.currentTarget && ev.currentTarget.tagName === 'BUTTON') {
          clickedBtn = ev.currentTarget;
        } else if (ev && ev.target && ev.target.closest) {
          clickedBtn = ev.target.closest('button');
        }
      } catch (_) {}

      stopAudioNow();
      const mySession = playSessionId;
      const originChatId = typeof state !== 'undefined' ? state.activeChatId : null;
      activeVoice = readVoice();
      activeSpeed = readSpeed();

      const chosenVoice = (voiceOverride && validVoiceIds.has(String(voiceOverride).toLowerCase()))
        ? normalizeVoiceId(voiceOverride)
        : activeVoice;

      if (clickedBtn) {
        activeListenBtn = clickedBtn;
        if (!clickedBtn.dataset.origLabel) {
          clickedBtn.dataset.origLabel = clickedBtn.textContent.trim() || 'Dinle';
        }
        clickedBtn.textContent = 'Hazırlanıyor...';
        clickedBtn.classList.add('text-sky-300', 'font-semibold');
      }

      const vName = chosenVoice === 'almila' ? 'Almilla' : 'Bora';
      const onStarted = () => {
        if (activeListenBtn && mySession === playSessionId) {
          activeListenBtn.textContent = `${vName} konuşuyor...`;
        }
      };

      activeAbort = new AbortController();
      const signal = activeAbort.signal;

      try {
        await playSentenceQueueWithPrefetch(rawText, chosenVoice, mySession, originChatId, signal, onStarted);
      } catch (err) {
        if (mySession === playSessionId && err && err.name !== 'AbortError') {
          if (typeof window.showToast === 'function') {
            window.showToast(`Ses hatası: ${err.message}`, 'error');
          }
        }
      } finally {
        if (mySession === playSessionId) {
          resetListenButton();
        }
      }
    };
  }

  function buildVoicePanelHtml(prefix) {
    const speedBtns = SPEED_PRESETS.map((s) =>
      `<button type="button" data-gb-speed="${s}" class="${prefix}-speed-btn flex-1 py-1 rounded-lg text-[10px] font-semibold transition-all">${s}x</button>`
    ).join('');

    return (
      '<div class="flex items-center justify-between text-[10px] text-zinc-400 px-0.5">' +
        `<span class="inline-flex items-center gap-1.5"><span>Ses &amp; Hız</span><span id="${prefix}TtsEngineBadge" class="px-1.5 py-0.5 rounded bg-sky-500/10 border border-sky-400/25 text-[9px] text-sky-300 font-mono">${activeEngineLabel}</span></span>` +
        `<span id="${prefix}SpeedVal" class="text-sky-300 font-semibold">${activeSpeed.toFixed(2).replace(/\.00$/, '.0')}x</span>` +
      '</div>' +
      '<div class="flex items-center gap-1.5">' +
        `<button type="button" data-gb-voice="almila" class="${prefix}-voice-btn flex-1 py-1.5 px-2 rounded-xl text-[11px] font-semibold transition-all">Almilla (Kadın)</button>` +
        `<button type="button" data-gb-voice="bora" class="${prefix}-voice-btn flex-1 py-1.5 px-2 rounded-xl text-[11px] font-semibold transition-all">Bora (Erkek)</button>` +
      '</div>' +
      `<div class="flex items-center gap-1">${speedBtns}</div>` +
      `<input type="range" min="1.0" max="2.0" step="0.05" value="${activeSpeed}" data-gb-speed-slider="1" class="w-full accent-sky-400 h-1.5 cursor-pointer" />`
    );
  }

  function bindPanelEvents(container) {
    container.addEventListener('click', (e) => e.stopPropagation());
    container.querySelectorAll('[data-gb-voice]').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        setVoice(btn.getAttribute('data-gb-voice'), false);
      });
    });
    container.querySelectorAll('[data-gb-speed]').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        setSpeed(parseFloat(btn.getAttribute('data-gb-speed')), false);
      });
    });
    const slider = container.querySelector('[data-gb-speed-slider]');
    if (slider) {
      slider.addEventListener('input', (e) => {
        e.stopPropagation();
        setSpeed(parseFloat(e.target.value), true);
      });
      slider.addEventListener('change', (e) => {
        e.stopPropagation();
        setSpeed(parseFloat(e.target.value), false);
      });
    }
  }

  function syncAllVoiceUIs() {
    document.querySelectorAll('[data-gb-voice]').forEach((btn) => {
      const isAct = btn.getAttribute('data-gb-voice') === activeVoice;
      btn.classList.remove('bg-sky-500/20', 'text-sky-200', 'border-sky-400/50', 'bg-obsidian/70', 'text-zinc-400', 'hover:text-zinc-200', 'border-white/[0.08]');
      if (isAct) btn.classList.add('bg-sky-500/20', 'text-sky-200', 'border', 'border-sky-400/50');
      else btn.classList.add('bg-obsidian/70', 'text-zinc-400', 'hover:text-zinc-200', 'border', 'border-white/[0.08]');
    });

    document.querySelectorAll('[data-gb-speed]').forEach((btn) => {
      const val = parseFloat(btn.getAttribute('data-gb-speed'));
      const isAct = Math.abs(val - activeSpeed) < 0.03;
      btn.classList.remove('bg-sky-500/25', 'text-sky-200', 'border-sky-400/50', 'bg-obsidian/70', 'text-zinc-400', 'border-white/[0.08]');
      if (isAct) btn.classList.add('bg-sky-500/25', 'text-sky-200', 'border', 'border-sky-400/50');
      else btn.classList.add('bg-obsidian/70', 'text-zinc-400', 'border', 'border-white/[0.08]');
    });

    document.querySelectorAll('[data-gb-speed-slider]').forEach((sl) => {
      sl.value = String(activeSpeed);
    });

    const prettySpeed = `${activeSpeed.toFixed(2).replace(/\.00$/, '.0')}x`;
    ['plusSpeedVal', 'settingsSpeedVal'].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.textContent = prettySpeed;
    });
  }

  function mountPlusMenuControls() {
    const plusMenu = document.getElementById('plusPopoverMenu');
    if (!plusMenu) return;
    const old = document.getElementById('gbVoicePickerWrap');
    if (old) old.remove();

    const wrap = document.createElement('div');
    wrap.id = 'gbVoicePickerWrap';
    wrap.className = 'flex flex-col gap-1.5 px-1.5 pt-2 border-t border-white/[0.08] mt-1';
    wrap.innerHTML = buildVoicePanelHtml('plus');
    plusMenu.appendChild(wrap);
    bindPanelEvents(wrap);
    syncAllVoiceUIs();
  }

  function mountSettingsModalControls() {
    const candidateIds = ['settingsModal', 'profileModal', 'userSettingsModal', 'systemSettingsModal'];
    let targetBody = null;
    for (const cid of candidateIds) {
      const m = document.getElementById(cid);
      if (m) {
        targetBody = m.querySelector('.overflow-y-auto') || m.querySelector('.space-y-4') || m.querySelector('.space-y-3') || m.firstElementChild || m;
        break;
      }
    }
    if (!targetBody) {
      const headings = Array.from(document.querySelectorAll('h2, h3'));
      const settingsH = headings.find((h) => /ayar|profil/i.test(h.textContent || '') && h.closest('[id*="Modal"], [id*="modal"], .fixed'));
      if (settingsH) {
        const modalRoot = settingsH.closest('[id*="Modal"], [id*="modal"], .fixed');
        if (modalRoot) targetBody = modalRoot.querySelector('.overflow-y-auto') || settingsH.parentElement.parentElement;
      }
    }
    if (!targetBody || document.getElementById('gbSettingsVoiceSection')) return;

    const card = document.createElement('div');
    card.id = 'gbSettingsVoiceSection';
    card.className = 'mt-3 p-3 rounded-2xl bg-obsidian/70 border border-white/[0.08] flex flex-col gap-2';
    card.innerHTML =
      '<div class="text-xs font-semibold text-zinc-100">Sesli Okuma Ayarları (Almilla &amp; Bora)</div>' +
      buildVoicePanelHtml('settings');
    targetBody.appendChild(card);
    bindPanelEvents(card);
    syncAllVoiceUIs();
  }

  document.addEventListener('click', (e) => {
    const btn = e.target && e.target.closest ? e.target.closest('button') : null;
    if (btn && (btn.textContent || '').trim().toLowerCase() === 'durdur') {
      window.gbCancelAllVoiceTasks();
    }
    if (btn && ((btn.title || '').toLowerCase().includes('ayar') || (btn.id || '').toLowerCase().includes('setting'))) {
      if (settingsMountTimer !== null) clearTimeout(settingsMountTimer);
      settingsMountTimer = setTimeout(() => {
        settingsMountTimer = null;
        mountSettingsModalControls();
      }, 80);
    }
  }, true);

  installGlobals();
  function bootAll() {
    removeLegacyFloatingBar();
    installGlobals();
    mountPlusMenuControls();
    mountSettingsModalControls();
    refreshVoiceStatus();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', bootAll);
  else bootAll();
  window.addEventListener('load', bootAll);
})();
// === DOSYA SONU ===
