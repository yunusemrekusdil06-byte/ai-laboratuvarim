/*
 * GÖKBÖRÜ AI — Ses Kayıt & STT İstemcisi (Sıfır Yazılı Sayaç, Minimalist Spinner, Tam Sohbet İzolasyonu)
 * Dosya: gokboru/static/voice_wave.js
 */
(function () {
  const BAR_COUNT = 26;
  const MIC_SVG_HTML =
    '<svg class="w-5 h-5" fill="none" stroke="currentColor" stroke-width="1.9" viewBox="0 0 24 24">' +
    '<path stroke-linecap="round" stroke-linejoin="round" d="M12 18.75a6 6 0 006-6v-1.5m-6 7.5a6 6 0 01-6-6v-1.5m6 7.5v3.75m-3.75 0h7.5M12 15.75a3 3 0 01-3-3V4.5a3 3 0 116 0v8.25a3 3 0 01-3 3z"/>' +
    '</svg>';
  const SPINNER_HTML = '<span class="gb-mic-spinner" aria-hidden="true"></span>';

  let audioCtx = null;
  let analyser = null;
  let rafId = null;
  let activeStream = null;
  let activeSttController = null;
  let activeAbortTimer = null;
  let recordingStartedAt = 0;
  let sttSessionId = 0;
  let cancelFlag = false;
  let autoSendFlag = false;
  let isTranscribing = false;

  function removeLegacySttStatusRow() {
    const oldRow = document.getElementById('gbSttStatusRow');
    if (oldRow) oldRow.remove();
  }

  function setMicSpinner(active) {
    const btn = document.getElementById('micBtn');
    if (!btn) return;
    btn.disabled = false;
    btn.classList.remove('opacity-40', 'pointer-events-none');
    if (active) {
      btn.innerHTML = SPINNER_HTML;
      btn.title = 'Ses işlemini iptal et';
      btn.classList.add('text-sky-300');
    } else {
      btn.innerHTML = MIC_SVG_HTML;
      btn.title = 'Sesli Konuş';
      btn.classList.remove('text-sky-300');
    }
  }

  function pickRecorderOptions() {
    const candidates = [
      'audio/webm;codecs=opus',
      'audio/webm',
      'audio/mp4',
      'audio/ogg;codecs=opus',
    ];
    if (typeof MediaRecorder !== 'undefined' && typeof MediaRecorder.isTypeSupported === 'function') {
      for (const mime of candidates) {
        if (MediaRecorder.isTypeSupported(mime)) {
          return { mimeType: mime, audioBitsPerSecond: 32000 };
        }
      }
    }
    return { audioBitsPerSecond: 32000 };
  }

  function filenameForMime(mime) {
    const m = String(mime || '').toLowerCase();
    if (m.includes('mp4') || m.includes('m4a')) return 'voice.m4a';
    if (m.includes('ogg')) return 'voice.ogg';
    if (m.includes('wav')) return 'voice.wav';
    if (m.includes('mpeg') || m.includes('mp3')) return 'voice.mp3';
    return 'voice.webm';
  }

  function buildBars() {
    const wrap = document.getElementById('gbWaveBars');
    if (!wrap || wrap.children.length === BAR_COUNT) return;
    wrap.innerHTML = Array.from({ length: BAR_COUNT }, () =>
      '<span class="w-[3px] h-[3px] rounded-full bg-sky-400/80 transition-[height,background-color] duration-75"></span>'
    ).join('');
  }

  function resetBars() {
    const wrap = document.getElementById('gbWaveBars');
    if (!wrap) return;
    for (const el of wrap.children) {
      el.style.height = '3px';
      el.style.backgroundColor = 'rgba(148, 163, 184, 0.55)';
    }
  }

  function showWaveUI(active) {
    const norm = document.getElementById('composerNormalRow');
    const wave = document.getElementById('composerWaveRow');
    if (!norm || !wave) return;
    norm.classList.toggle('hidden', active);
    wave.classList.toggle('hidden', !active);
    if (active) {
      buildBars();
      resetBars();
    }
  }

  function stopActiveStreamTracks() {
    if (activeStream) {
      try {
        activeStream.getTracks().forEach((t) => { try { t.stop(); } catch (_) {} });
      } catch (_) {}
      activeStream = null;
    }
  }

  function cleanupAudio() {
    if (rafId !== null) {
      cancelAnimationFrame(rafId);
      rafId = null;
    }
    if (audioCtx) {
      try { audioCtx.close().catch(() => {}); } catch (_) {}
      audioCtx = null;
    }
    analyser = null;
  }

  function cancelSttTasksOnly() {
    sttSessionId += 1;
    cancelFlag = true;
    autoSendFlag = false;
    isTranscribing = false;

    if (activeAbortTimer !== null) {
      clearTimeout(activeAbortTimer);
      activeAbortTimer = null;
    }
    if (activeSttController) {
      try { activeSttController.abort(); } catch (_) {}
      activeSttController = null;
    }
    if (typeof state !== 'undefined') {
      if (state.mediaRecorder) {
        try {
          if (state.mediaRecorder.state !== 'inactive') {
            state.mediaRecorder.stop();
          }
        } catch (_) {}
        state.mediaRecorder = null;
      }
      state.isRecording = false;
      state.audioChunks = [];
    }
    cleanupAudio();
    stopActiveStreamTracks();
    showWaveUI(false);
    setMicSpinner(false);
    removeLegacySttStatusRow();
  }

  window._gbCancelSttTask = cancelSttTasksOnly;
  window.gbCancelAllVoiceTasks = function () {
    if (typeof window._gbCancelSttTask === 'function') window._gbCancelSttTask();
    if (typeof window._gbCancelTtsTask === 'function') window._gbCancelTtsTask();
  };

  function startVisualizer(stream) {
    if (rafId !== null) {
      cancelAnimationFrame(rafId);
      rafId = null;
    }
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      audioCtx = new AC();
      const src = audioCtx.createMediaStreamSource(stream);
      analyser = audioCtx.createAnalyser();
      analyser.fftSize = 128;
      analyser.smoothingTimeConstant = 0.72;
      src.connect(analyser);
      const data = new Uint8Array(analyser.frequencyBinCount);

      const tick = () => {
        if (!analyser) return;
        analyser.getByteFrequencyData(data);
        const wrap = document.getElementById('gbWaveBars');
        if (wrap) {
          const bars = wrap.children;
          for (let i = 0; i < bars.length; i++) {
            const idx = Math.min(data.length - 1, Math.floor((i / bars.length) * (data.length * 0.65)));
            const v = data[idx] / 255;
            if (v < 0.08) {
              bars[i].style.height = '3px';
              bars[i].style.backgroundColor = 'rgba(148, 163, 184, 0.55)';
            } else {
              const h = Math.round(4 + Math.pow(v, 1.15) * 22);
              bars[i].style.height = `${h}px`;
              bars[i].style.backgroundColor = v > 0.55 ? '#e5c158' : '#38bdf8';
            }
          }
        }
        rafId = requestAnimationFrame(tick);
      };
      rafId = requestAnimationFrame(tick);
    } catch (_) {
      resetBars();
    }
  }

  window.toggleVoiceRecording = async function () {
    removeLegacySttStatusRow();
    // Kullanıcı ses işlenirken tekrar basarsa anında merkezi iptal çalışır
    if (isTranscribing) {
      window.gbCancelAllVoiceTasks();
      return;
    }
    if (typeof state !== 'undefined' && state.isRecording) {
      window.stopVoiceRecording(false);
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      if (typeof showToast === 'function') showToast('Tarayıcı mikrofonu desteklemiyor.', 'error');
      return;
    }

    // Kayıt başlarken aktif TTS konuşmasını da kes
    if (typeof window._gbCancelTtsTask === 'function') window._gbCancelTtsTask();

    const originChatId = typeof state !== 'undefined' ? state.activeChatId : null;
    const originProfileId = typeof state !== 'undefined' ? state.activeProfileId : null;
    const mySession = ++sttSessionId;

    let stream = null;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (mySession !== sttSessionId) {
        stream.getTracks().forEach((t) => { try { t.stop(); } catch (_) {} });
        return;
      }
      activeStream = stream;
      cancelFlag = false;
      autoSendFlag = false;
      recordingStartedAt = performance.now();
      if (typeof state !== 'undefined') state.audioChunks = [];

      let recorder;
      const recOpts = pickRecorderOptions();
      try {
        recorder = new MediaRecorder(stream, recOpts);
      } catch (_) {
        recorder = new MediaRecorder(stream);
      }
      if (typeof state !== 'undefined') state.mediaRecorder = recorder;

      recorder.ondataavailable = (e) => {
        if (mySession !== sttSessionId) return;
        if (e.data && e.data.size > 0 && typeof state !== 'undefined') {
          state.audioChunks.push(e.data);
        }
      };

      recorder.onstop = async () => {
        const durationMs = Math.max(0, Math.round(performance.now() - recordingStartedAt));
        cleanupAudio();
        // Parazit engelleme: Tüm track'leri durdur
        try { 
          if (stream) stream.getTracks().forEach((t) => { try { t.stop(); } catch (_) {} }); 
        } catch (_) {}
        if (activeStream === stream) activeStream = null;
        showWaveUI(false);

        if (cancelFlag || mySession !== sttSessionId) {
          setMicSpinner(false);
          return;
        }
        if (typeof state !== 'undefined' && (state.activeChatId !== originChatId || state.activeProfileId !== originProfileId)) {
          setMicSpinner(false);
          return;
        }

        const chunks = (typeof state !== 'undefined' && Array.isArray(state.audioChunks)) ? state.audioChunks.slice() : [];
        if (typeof state !== 'undefined') state.audioChunks = [];
        const chosenMime = recorder.mimeType || recOpts.mimeType || 'audio/webm';
        const blob = new Blob(chunks, { type: chosenMime });
        if (durationMs < 300 || blob.size < 512) {
          setMicSpinner(false);
          if (!cancelFlag && durationMs >= 10) {
             if (typeof showToast === 'function') showToast('Ses kaydı çok kısa veya boş.', 'error');
          }
          return;
        }

        const shouldAutoSend = autoSendFlag;
        isTranscribing = true;
        setMicSpinner(true);

        const controller = typeof AbortController !== 'undefined' ? new AbortController() : null;
        activeSttController = controller;
        activeAbortTimer = controller ? setTimeout(() => {
          try { controller.abort(); } catch (_) {}
        }, 12500) : null;

        try {
          const fd = new FormData();
          fd.append('file', blob, filenameForMime(chosenMime));
          fd.append('duration_ms', String(durationMs));
          const fetchOpts = { method: 'POST', body: fd };
          if (controller) fetchOpts.signal = controller.signal;
          const res = await apiFetch('/api/voice/transcribe', fetchOpts);

          // Sohbet veya profil değiştiyse ya da görev iptal edildiyse ASLA başka sohbete yapıştırma
          if (mySession !== sttSessionId) return;
          if (typeof state !== 'undefined' && (state.activeChatId !== originChatId || state.activeProfileId !== originProfileId)) {
            return;
          }

          if (res && res.text && String(res.text).trim()) {
            const cleanText = String(res.text).trim();
            const input = document.getElementById('messageInput');
            if (input) {
              input.value = (input.value ? input.value + ' ' : '') + cleanText;
              if (typeof onComposerInput === 'function') onComposerInput(input);
              input.focus();
            }
            if (shouldAutoSend && typeof handleSendOrStop === 'function') {
              handleSendOrStop();
            }
          }
        } catch (err) {
          if (mySession !== sttSessionId) return;
          const isAbort = err && err.name === 'AbortError';
          if (!isAbort && typeof showToast === 'function') {
            showToast(`Ses hatası: ${err?.message || 'Çözümlenemedi'}`, 'error');
          }
        } finally {
          if (activeAbortTimer !== null) {
            clearTimeout(activeAbortTimer);
            activeAbortTimer = null;
          }
          if (activeSttController === controller) {
            activeSttController = null;
          }
          if (mySession === sttSessionId) {
            isTranscribing = false;
            setMicSpinner(false);
          }
        }
      };

      recorder.start(1000);
      if (typeof state !== 'undefined') state.isRecording = true;
      showWaveUI(true);
      startVisualizer(stream);
    } catch (err) {
      if (stream) {
        try { stream.getTracks().forEach((t) => { try { t.stop(); } catch (_) {} }); } catch (_) {}
      }
      if (activeStream === stream) activeStream = null;
      cleanupAudio();
      showWaveUI(false);
      setMicSpinner(false);
      if (typeof showToast === 'function') showToast(`Mikrofon izni alınamadı: ${err.message}`, 'error');
    }
  };

  window.stopVoiceRecording = function (sendNow) {
    autoSendFlag = Boolean(sendNow);
    if (typeof state !== 'undefined') {
      if (state.mediaRecorder && state.isRecording) {
        if (state.mediaRecorder.state === 'recording' && typeof state.mediaRecorder.requestData === 'function') {
          try { state.mediaRecorder.requestData(); } catch (_) {}
        }
        try { state.mediaRecorder.stop(); } catch (_) {}
      }
      state.isRecording = false;
    }
  };

  window.cancelVoiceRecording = function () {
    cancelSttTasksOnly();
  };

  removeLegacySttStatusRow();
})();
// === DOSYA SONU ===
