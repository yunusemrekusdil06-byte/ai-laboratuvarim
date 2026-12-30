/* ============================================================================
 * GÖKBÖRÜ AI — Part 4 (Faz 19–23) Flagship Interactive Frontend Controller
 * - Faz 19: Gemini-style 90% Glass Canvas Cards (PDF & Code) + 'Aç' Viewer + '⋮' Menu
 *           (İndir / Metni kopyala; zero legacy PDF Stüdyosu)
 * - Faz 20: Clean Message Stream (zero 'G' avatar, zero engine tag, 3-btn assistant
 *           footer, 2-btn user footer, attachments rendered ABOVE user message bubble)
 * - Faz 21: Live Step-by-Step Thinking Trace + Persistent Inline Charts (/api/chats/{id}/charts)
 * - Faz 22: Voice Dictation Monochrome Waveform (Dark & Light) + Icon-only Controls
 * - Faz 23: Interactive Geliştirme Modu Right Panel (Önizleme + Desktop/Mobile toggle,
 *           Dosyalar & Kod, Plan & Konsol)
 * ============================================================================ */
(function () {
  "use strict";

  const stateV4 = {
    activeCanvas: null,
    devViewport: "desktop",
    devFiles: [],
    devLogs: [
      { ts: new Date().toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" }), msg: "Geliştirme oturumu hazır — kod blokları otomatik algılanır." },
    ],
    hydratedChats: new Set(),
  };

  function esc(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function toast(msg, type) {
    if (document.getElementById("gbCanvasViewerV4")?.open) {
      document.getElementById("gbCanvasSub").textContent = msg;
    } else if (typeof window.showToast === "function") {
      window.showToast(msg, type || "info");
    }
  }

  /* ── FAZ 19: GEMINI-STYLE CANVAS CARDS & 90% GLASS VIEWER ─────────────── */
  function ensureCanvasOverlay() {
    let ov = document.getElementById("gbCanvasViewerV4");
    if (ov) return ov;
    ov = document.createElement("dialog");
    ov.setAttribute("aria-labelledby", "gbCanvasTitle");
    ov.id = "gbCanvasViewerV4";
    ov.className = "gb-canvas-overlay-v4";
    ov.setAttribute("role", "dialog");
    ov.setAttribute("aria-modal", "true");
    ov.innerHTML = `
      <div class="gb-canvas-shell-v4">
        <div class="gb-canvas-head-v4">
          <div class="gb-canvas-head-left">
            <button type="button" id="gbCanvasCloseBtn" class="gb-sb-icon-btn" title="Kapat" aria-label="Kapat">
              <svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" d="M6 6l12 12M18 6L6 18"/></svg>
            </button>
            <div class="gb-canvas-title-wrap">
              <div id="gbCanvasTitle" class="gb-canvas-title">Belge</div>
              <div role="status" id="gbCanvasSub" class="gb-canvas-sub">GÖKBÖRÜ Canvas</div>
            </div>
          </div>
          <div class="gb-canvas-head-right" style="position:relative;">
            <button type="button" id="gbCanvasMenuBtn" class="gb-sb-icon-btn" title="Dışa Aktar ve Seçenekler" aria-label="Seçenekler">
              <svg width="18" height="18" fill="currentColor" viewBox="0 0 24 24"><circle cx="12" cy="5" r="1.8"/><circle cx="12" cy="12" r="1.8"/><circle cx="12" cy="19" r="1.8"/></svg>
            </button>
            <div id="gbCanvasMenuDrop" class="gb-canvas-menu-v4" hidden>
              <button type="button" class="gb-canvas-menu-item" data-canvas-act="download">
                <svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M12 4v11m0 0l-4-4m4 4l4-4M4 19h16"/></svg>
                <span>İndir</span>
              </button>
              <button type="button" class="gb-canvas-menu-item" data-canvas-act="drive">Drive'a kaydet</button>
              <button type="button" class="gb-canvas-menu-item" data-canvas-act="docs">Google Dokümanlara kaydet</button>
              <button type="button" class="gb-canvas-menu-item" data-canvas-act="copy">
                <svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><rect x="9" y="9" width="11" height="11" rx="2"/><path stroke-linecap="round" stroke-linejoin="round" d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1"/></svg>
                <span>Metni kopyala</span>
              </button>
            </div>
          </div>
        </div>
        <div id="gbCanvasBody" class="gb-canvas-body-v4"></div>
      </div>
    `;
    document.body.appendChild(ov);

    ov.addEventListener("click", (e) => {
      if (e.target === ov) closeCanvasViewer();
    });
    document.getElementById("gbCanvasCloseBtn").onclick = closeCanvasViewer;
    const menuBtn = document.getElementById("gbCanvasMenuBtn");
    const menuDrop = document.getElementById("gbCanvasMenuDrop");
    menuBtn.setAttribute("aria-controls", menuDrop.id);
    ov.addEventListener("cancel", event => {
      event.preventDefault();
      if (menuDrop.hidden) closeCanvasViewer();
      else {
        setCanvasMenu(false);
        menuBtn.focus();
      }
    });
    ov.addEventListener("keydown", event => {
      if (event.key === "Escape") event.stopPropagation();
    });
    menuBtn.onclick = (e) => {
      e.stopPropagation();
      for (const button of menuDrop.querySelectorAll("[data-canvas-act]")) {
        const pdf = stateV4.activeCanvas?.kind === "pdf";
        const act = button.dataset.canvasAct;
        button.style.display = ((act === "copy" && pdf) || (["docs","drive"].includes(act) && !pdf)) ? "none" : "";
      }
      setCanvasMenu(menuDrop.hidden);
    };
    document.addEventListener("click", (e) => {
      if (!menuDrop.hidden && !menuDrop.contains(e.target) && e.target !== menuBtn) {
        setCanvasMenu(false);
      }
    });

    menuDrop.querySelectorAll("[data-canvas-act]").forEach((btn) => {
      btn.onclick = () => {
        setCanvasMenu(false);
        handleCanvasExportAction(btn.getAttribute("data-canvas-act"));
      };
    });
    return ov;
  }

  function setCanvasMenu(open) {
    document.getElementById("gbCanvasMenuDrop").hidden = !open;
    document.getElementById("gbCanvasMenuBtn").setAttribute("aria-expanded", String(open));
  }

  function releaseCanvas() {
    const active = stateV4.activeCanvas;
    stateV4.activeCanvas = null;
    active?.controller?.abort();
    if (active?.downloadUrl?.startsWith("blob:")) URL.revokeObjectURL(active.downloadUrl);
  }

  function showCanvas(ov) {
    setCanvasMenu(false);
    ov.classList.add("open");
    if (!ov.open) ov.showModal();
    document.getElementById("gbCanvasCloseBtn").focus();
  }

  function closeCanvasViewer() {
    const ov = document.getElementById("gbCanvasViewerV4");
    if (!ov) return;
    releaseCanvas();
    setCanvasMenu(false);
    ov.classList.remove("open");
    ov.close();
    document.getElementById("gbCanvasBody").replaceChildren();
  }

  async function handleCanvasExportAction(action) {
    const item = stateV4.activeCanvas;
    if (!item) return;

    if (action === "drive" || action === "docs") {
      if (item.kind !== "pdf" || item.sending) return;
      item.sending = true;
      try {
        let content = item.rawText;
        if (action === "drive") {
          if (!item.downloadUrl) throw new Error("PDF henüz hazır değil.");
          const file = await fetch(item.downloadUrl);
          if (!file.ok) throw new Error("PDF alınamadı. Belgeyi yeniden oluşturun.");
          const bytes = new Uint8Array(await file.arrayBuffer());
          if (bytes.length > 4950000) throw new Error("PDF tek aktarım için çok büyük.");
          const chunks = [];
          for (let i=0; i<bytes.length; i+=16384) chunks.push(String.fromCharCode(...bytes.subarray(i,i+16384)));
          content = btoa(chunks.join(""));
        }
        const response = await fetch("/api/google/canvas/export", {
          method:"POST", headers:{"Content-Type":"application/json"},
          body:JSON.stringify({target:action,title:item.title.slice(0,180),content})
        });
        const data = await response.json();
        if (!response.ok || !data.id) throw new Error(typeof data.detail === "string" ? data.detail : "Aktarım doğrulanamadı.");
        toast(action === "drive" ? "PDF Drive’a kaydedildi." : "Metin Google Dokümanlar’a kaydedildi.", "success");
      } catch (error) {
        toast(error.message || "Aktarım doğrulanamadı.", "error");
      } finally {
        item.sending = false;
      }
      return;
    }

    if (action === "download") {
      if (item.kind === "pdf") {
        const url = item.downloadUrl || (item.docId ? `/api/canvas/pdf/${encodeURIComponent(item.docId)}?download=1` : "");
        if (url) {
          const a = document.createElement("a");
          a.href = url;
          a.download = `${(item.title || "gokboru_belge").replace(/[^\w\u00C0-\u024F-]+/g, "_")}.pdf`;
          document.body.appendChild(a);
          a.click();
          a.remove();
          toast("PDF belgesi indiriliyor.", "success");
          return;
        }
      }
      if (item.kind === "pdf") return toast("PDF henüz hazır değil.", "info");
      const blob = new Blob([item.rawText || ""], { type: "text/plain;charset=utf-8" });
      const blobUrl = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = blobUrl;
      a.download = item.filename || `${(item.title || "gokboru_dosya").replace(/[^\w-]+/g, "_")}.${item.ext || "txt"}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(blobUrl), 2500);
      toast("İndirme başlatıldı.", "info");
      return;
    }

    if (action === "copy") {
      if (navigator.clipboard && item.rawText) {
        try {
          await navigator.clipboard.writeText(item.rawText);
          toast("İçerik panoya kopyalandı.", "success");
          return;
        } catch (_) {}
      }
      toast("Panoya kopyalama desteklenmiyor.", "info");
    }
  }

  function renderEditorialPreviewHtml(title, subtitle, contentMd) {
    const text = String(contentMd == null ? "" : contentMd);
    const shared = window.GokboruStudio && typeof window.GokboruStudio.renderSafeMarkdownHtml === "function"
      ? window.GokboruStudio.renderSafeMarkdownHtml
      : null;
    const fallback = () => `<p>${esc(text).replace(/\n/g, "<br>")}</p>`;
    let safeHtml;
    if (shared) {
      safeHtml = shared(text, { window });
    } else if (window.marked && typeof window.marked.parse === "function" &&
               window.DOMPurify && window.DOMPurify.isSupported === true &&
               typeof window.DOMPurify.sanitize === "function") {
      try {
        const parsed = window.marked.parse(text);
        const cleaned = typeof parsed === "string"
          ? window.DOMPurify.sanitize(parsed, { FORBID_TAGS: ["script", "style", "iframe", "object", "embed"] })
          : null;
        safeHtml = typeof cleaned === "string" ? cleaned : fallback();
      } catch (_) {
        safeHtml = fallback();
      }
    } else {
      safeHtml = fallback();
    }
    return `
      <article class="gb-canvas-paper-v4">
        <div class="gb-canvas-paper-kicker">GÖKBÖRÜ AI · CANLI BELGE</div>
        <h1 class="gb-canvas-paper-title">${esc(title || "GÖKBÖRÜ AI Belgesi")}</h1>
        ${subtitle ? `<p class="gb-canvas-paper-sub">${esc(subtitle)}</p>` : ""}
        <div class="gb-canvas-paper-body markdown-body">${safeHtml}</div>
      </article>
    `;
  }

  async function openPdfCanvas(opts) {
    const o = opts || {};
    const title = String(o.title || "GÖKBÖRÜ AI Raporu").trim();
    const subtitle = String(o.subtitle || "PDF Canvas").trim();
    const contentMd = String(o.contentMd || "").trim();
    const ov = ensureCanvasOverlay();
    releaseCanvas();
    const active = stateV4.activeCanvas = {
      kind: "pdf", title, subtitle, rawText: contentMd, controller: new AbortController()
    };
    const sub = document.getElementById("gbCanvasSub");
    const body = document.getElementById("gbCanvasBody");
    const menu = document.getElementById("gbCanvasMenuBtn");
    document.getElementById("gbCanvasTitle").textContent = title;
    sub.textContent = "PDF hazırlanıyor…";
    body.innerHTML = renderEditorialPreviewHtml(title, subtitle, contentMd);
    menu.disabled = true;
    showCanvas(ov);
    const signal = active.controller.signal;
    const timer = setTimeout(() => active.controller.abort(), 30000);
    try {
      let url = o.downloadUrl;
      let id = o.docId;
      if (!url && !id) {
        if (!contentMd) throw new Error();
        const response = await fetch("/api/canvas/pdf", {
          method: "POST", signal, headers: {"Content-Type":"application/json"},
          body: JSON.stringify({title, subtitle, content_md: contentMd})
        });
        if (!response.ok) throw new Error();
        const data = await response.json();
        id = data.id || data.doc_id;
        if (!id) throw new Error();
      }
      if (!url) {
        if (!/^pdf_[a-f0-9]{12}$/.test(id)) throw new Error();
        url = "/api/canvas/pdf/" + id;
      }
      if (stateV4.activeCanvas !== active) return;
      const response = await fetch(url, {signal});
      if (!response.ok || !/^application\/pdf\b/i.test(response.headers.get("Content-Type") || "")) throw new Error();
      const file = await response.blob();
      if (await file.slice(0, 5).text() !== "%PDF-" || !(await file.slice(-1024).text()).includes("%%EOF")) throw new Error();
      if (stateV4.activeCanvas !== active) return;
      active.downloadUrl = URL.createObjectURL(file);
      menu.disabled = false;
      sub.textContent = "PDF hazır · " + Math.ceil(file.size / 1024) + " KB";
      const toggle = document.createElement("button");
      toggle.type = "button";
      toggle.className = "gb-canvas-open-btn";
      const text = body.firstElementChild;
      const frame = document.createElement("iframe");
      frame.title = "PDF ön izleme";
      frame.className = "gb-pdf-frame";
      let shown = false;
      function switchView() {
        shown = !shown;
        if (shown && !frame.src) frame.src = active.downloadUrl;
        text.hidden = shown;
        frame.hidden = !shown;
        toggle.textContent = shown ? "Metni göster" : "PDF’yi göster";
      }
      body.prepend(toggle);
      body.append(frame);
      frame.hidden = true;
      toggle.textContent = "PDF’yi göster";
      toggle.onclick = switchView;
      if (navigator.pdfViewerEnabled) switchView();
    } catch {
      if (stateV4.activeCanvas !== active) return;
      sub.textContent = "PDF alınamadı. Metin ön izlemesi açık.";
      const retry = document.createElement("button");
      retry.className = "gb-canvas-open-btn";
      retry.type = "button";
      retry.textContent = "Tekrar dene";
      retry.onclick = () => openPdfCanvas(o);
      body.prepend(retry);
    } finally {
      clearTimeout(timer);
    }
  }


  function openCodeCanvas(opts) {
    const o = opts || {};
    const title = String(o.title || "Kod Dosyası").trim();
    const lang = String(o.lang || "txt").trim();
    const code = String(o.code || "");
    const ov = ensureCanvasOverlay();
    releaseCanvas();
    document.getElementById("gbCanvasMenuBtn").disabled = false;
    document.getElementById("gbCanvasTitle").textContent = title;
    document.getElementById("gbCanvasSub").textContent = `Kod Canvas · ${lang.toUpperCase()}`;
    document.getElementById("gbCanvasBody").innerHTML = `
      <pre class="gb-canvas-code-v4"><code>${esc(code)}</code></pre>
    `;
    stateV4.activeCanvas = {
      kind: "code",
      title,
      ext: lang.toLowerCase().replace(/[^a-z0-9]/g, "") || "txt",
      rawText: code,
    };
    showCanvas(ov);
  }

  function createCanvasCardEl(opts) {
    const o = opts || {};
    const card = document.createElement("div");
    card.className = "gb-canvas-card-v4 gb-no-select";
    const isPdf = o.kind === "pdf";
    const iconSvg = isPdf
      ? `<svg width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.75" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M14 3H7a2 2 0 00-2 2v14a2 2 0 002 2h10a2 2 0 002-2V8l-5-5z"/><path stroke-linecap="round" d="M14 3v5h5M9 13h6M9 17h4"/></svg>`
      : `<svg width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.75" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M8 9l-3 3 3 3m8-6l3 3-3 3M13 6l-2 12"/></svg>`;
    card.innerHTML = `
      <div class="gb-canvas-card-icon">${iconSvg}</div>
      <div class="gb-canvas-card-meta">
        <div class="gb-canvas-card-title">${esc(o.title || (isPdf ? "PDF Belgesi" : "Kod Dosyası"))}</div>
        <div class="gb-canvas-card-sub">${esc(o.subtitle || (isPdf ? "GÖKBÖRÜ PDF Canvas" : "Etkileşimli Kod"))}</div>
      </div>
      <button type="button" class="gb-canvas-open-btn">Aç</button>
    `;
    card.querySelector(".gb-canvas-open-btn").onclick = () => {
      if (isPdf) openPdfCanvas(o);
      else openCodeCanvas(o);
    };
    return card;
  }

  /* ── FAZ 20: CLEAN MESSAGE STREAM & ATTACHMENTS ABOVE USER BUBBLE ─────── */
  function buildAttachmentPill(att) {
    if (att.type === "image" && att.src) {
      return `<div class="gb-att-thumb-v4"><img src="${esc(att.src)}" alt="${esc(att.name || "Görsel")}" /></div>`;
    }
    const extLabel = att.type === "pdf" ? "PDF" : (att.type === "txt" ? "TXT" : "DOSYA");
    return `
      <div class="gb-att-pill-v4">
        <span class="gb-att-badge">${extLabel}</span>
        <span class="gb-att-name">${esc(att.name || "Ek Dosya")}</span>
      </div>
    `;
  }

  function normalizeUserMessageRow(row) {
    if (!row || row.dataset.gbCleanUser === "1") return;
    row.dataset.gbCleanUser = "1";
    row.classList.add("gb-user-row-v4");

    // Collapse long text (>1200 chars) into a .txt attachment pill ABOVE the bubble
    const bubble = row.firstElementChild;
    if (bubble && bubble.textContent && bubble.textContent.trim().length > 1200) {
      const fullTxt = bubble.textContent.trim();
      const preview = fullTxt.slice(0, 180) + "…";
      bubble.textContent = preview;
      let attHost = row.querySelector(".gb-user-attachments-above");
      if (!attHost) {
        attHost = document.createElement("div");
        attHost.className = "gb-user-attachments-above";
        row.insertBefore(attHost, bubble);
      }
      attHost.insertAdjacentHTML("beforeend", buildAttachmentPill({ type: "txt", name: "uzun_metin.txt" }));
    }

    // Keep STRICTLY 2 buttons in user footer: Düzenle & Kopyala
    const footer = Array.from(row.children).find((el) => el.querySelector && el.querySelector("button"));
    if (footer) {
      footer.className = "gb-msg-actions-v4 gb-user-actions-v4 gb-no-select select-none";
      Array.from(footer.querySelectorAll("button")).forEach((btn) => {
        const txt = (btn.textContent || "").toLowerCase();
        if (txt.includes("alıntı")) {
          btn.remove();
        } else if (txt.includes("düzenle")) {
          btn.className = "gb-act-btn-v4";
          btn.innerHTML = `<svg width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M16.862 4.487l1.687-1.688a1.875 1.875 0 112.652 2.652L10.582 16.07a4.5 4.5 0 01-1.897 1.13L6 18l.8-2.685a4.5 4.5 0 011.13-1.897l8.932-8.931z"/></svg><span>Düzenle</span>`;
        } else if (txt.includes("kopyala")) {
          btn.className = "gb-act-btn-v4";
          btn.innerHTML = `<svg width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1"/></svg><span>Kopyala</span>`;
        }
      });
    }
  }

  function normalizeAssistantMessageRow(row) {
    if (!row || row.dataset.gbCleanAsst === "1") return;
    row.dataset.gbCleanAsst = "1";
    row.classList.add("gb-asst-row-v4");

    // 1. Replace legacy 'G' text box with high-DPI 34px Gökbörü Şekli Logo emblem
    const first = row.firstElementChild;
    if (first && first.textContent && first.textContent.trim() === "G" && first.className && first.className.includes("w-7")) {
      first.remove();
    }
    if (!row.querySelector(".gb-asst-emblem-v4")) {
      const emb = document.createElement("div");
      emb.className = "gb-asst-emblem-v4 gb-no-select select-none";
      emb.innerHTML = `<img src="/static/splash_assets/gokboru_shape_avatar.webp" alt="Gökbörü" width="42" height="42" decoding="async" draggable="false" />`;
      row.insertBefore(emb, row.firstChild);
    }

    // 2. Remove model/engine footer badge (e.g., 'Yalın Qwen...')
    row.querySelectorAll(".gb-footer-model-badge").forEach((el) => {
      const parent = el.parentElement;
      el.remove();
      if (parent && !parent.textContent.trim()) parent.remove();
    });

    // 3. Remove raw 'Grafik Python Kodu' accordion
    row.querySelectorAll("details").forEach((det) => {
      const sum = det.querySelector("summary");
      if (sum && /grafik python kodu/i.test(sum.textContent || "")) {
        det.remove();
      }
    });

    // Scope chart cleanup to the figure itself. Parent containers also hold
    // the explanation, subsequent charts, actions and the PDF slot.
    row.querySelectorAll("figure, .gb-plot-card").forEach((figure) => {
      const caption = figure.querySelector("figcaption");
      if (caption && /evrensel grafik motoru/i.test(caption.textContent || "")) {
        figure.classList.add("gb-inline-chart-v4");
        const label = caption.querySelector("span");
        if (label) label.textContent = label.textContent.split("•")[0].trim();
      }
    });

    // 5. Normalize Assistant Footer to STRICTLY 3 buttons: Tekrar dene, Dinle, Kopyala
    const actionBars = Array.from(row.querySelectorAll("div")).filter((d) => {
      const btns = d.querySelectorAll(":scope > button");
      if (btns.length < 2) return false;
      const joined = Array.from(btns).map((b) => (b.textContent || "").toLowerCase()).join(" ");
      return joined.includes("tekrar") && joined.includes("kopyala");
    });

    actionBars.forEach((bar) => {
      bar.className = "gb-msg-actions-v4 gb-asst-actions-v4 gb-no-select select-none";
      Array.from(bar.querySelectorAll(":scope > button")).forEach((btn) => {
        const txt = (btn.textContent || "").toLowerCase();
        if (txt.includes("durdur") || txt.includes("pdf")) {
          btn.remove();
        } else if (txt.includes("tekrar")) {
          btn.className = "gb-act-btn-v4";
          btn.innerHTML = `<svg width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M4 4v5h5M20 20v-5h-5M5.6 15A7 7 0 0019 12M18.4 9A7 7 0 005 12"/></svg><span>Tekrar dene</span>`;
        } else if (txt.includes("dinle")) {
          btn.className = "gb-act-btn-v4";
          btn.innerHTML = `<svg width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M11 5L6 9H3v6h3l5 4V5zM15.5 8.5a5 5 0 010 7M18.5 5.5a9 9 0 010 13"/></svg><span>Dinle</span>`;
        } else if (txt.includes("kopyala")) {
          btn.className = "gb-act-btn-v4";
          btn.innerHTML = `<svg width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1"/></svg><span>Kopyala</span>`;
        }
      });
    });

    // 6. Auto-extract code blocks for Dev Panel & Canvas Card when in Geliştirme mode or long code
    const mdBody = row.querySelector(".markdown-body");
    if (mdBody) {
      const codeBlocks = Array.from(mdBody.querySelectorAll("pre > code"));
      codeBlocks.forEach((codeEl, i) => {
        const rawCode = codeEl.textContent || "";
        if (rawCode.trim().length >= 80) {
          const cls = codeEl.className || "";
          const m = cls.match(/language-([a-z0-9]+)/i);
          const lang = m ? m[1] : "html";
          const fname = lang === "html" ? `onizleme_${i + 1}.html` : `kod_${i + 1}.${lang}`;
          registerDevFile(fname, lang, rawCode);
        }
      });
    }
  }

  function cleanMessageStream() {
    const inner = document.getElementById("messagesInner");
    if (!inner) return;
    Array.from(inner.children).forEach((row) => {
      if (row.classList.contains("gb-welcome-v4")) return;
      if (row.classList.contains("items-end")) {
        normalizeUserMessageRow(row);
      } else if (row.querySelector(".markdown-body") || row.classList.contains("items-start")) {
        normalizeAssistantMessageRow(row);
      }
    });
  }

  /* ── FAZ 21: LIVE STEP-BY-STEP THINKING TRACE & PERSISTENT CHARTS ─────── */
  function renderThinkingTrace(steps) {
    const list = Array.isArray(steps) && steps.length ? steps : [
      { label: "Sorgu analiz ediliyor", status: "done" },
      { label: "Veriler ve kaynaklar doğrulanıyor", status: "active" },
    ];
    const el = document.createElement("div");
    el.className = "gb-thinking-live-v4 gb-no-select";
    el.innerHTML = `
      <div class="gb-thinking-head">
        <span class="gb-sq8"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></span>
        <span>Düşünme adımları</span>
      </div>
      <ul class="gb-thinking-list">
        ${list.map((s) => `
          <li class="gb-thinking-step ${s.status === "done" ? "is-done" : "is-active"}">
            <span class="gb-thinking-dot"></span>
            <span>${esc(s.label || s)}</span>
          </li>
        `).join("")}
      </ul>
    `;
    return el;
  }

  async function hydratePersistentCharts(chatId) {
    if (!chatId || stateV4.hydratedChats.has(String(chatId))) return [];
    stateV4.hydratedChats.add(String(chatId));
    try {
      const res = await fetch(`/api/chats/${encodeURIComponent(chatId)}/charts`);
      if (!res.ok) return [];
      const data = await res.json();
      return Array.isArray(data.charts) ? data.charts : [];
    } catch (_) {
      return [];
    }
  }

  async function saveChartForChat(chatId, payload) {
    if (!chatId) return null;
    try {
      const res = await fetch(`/api/chats/${encodeURIComponent(chatId)}/charts`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload || {}),
      });
      if (!res.ok) return null;
      return await res.json();
    } catch (_) {
      return null;
    }
  }

  /* ── FAZ 22: VOICE DICTATION POLISH (MONOCHROME WAVEFORM + ICON-ONLY) ── */
  function polishVoiceBar() {
    const bar = document.getElementById("composerWaveRow") || document.getElementById("voiceRecordingBar");
    if (!bar || bar.dataset.gbV4Voice === "1") return;
    bar.dataset.gbV4Voice = "1";
    bar.classList.add("gb-voice-bar-v4");

    // Strip any literal 'Durdur' text from voice bar buttons (keep icon-only)
    bar.querySelectorAll("button").forEach((btn) => {
      if ((btn.textContent || "").trim().toLowerCase() === "durdur") {
        btn.innerHTML = `<svg width="16" height="16" fill="currentColor" viewBox="0 0 24 24"><rect x="6" y="6" width="12" height="12" rx="2.5"/></svg>`;
        btn.title = "Kaydı Durdur";
        btn.setAttribute("aria-label", "Kaydı Durdur");
      }
    });

    // Ensure pure monochrome animated waveform bars are visible in both Dark & Light themes
    const waveHost = document.getElementById("gbWaveBars") || bar;
    if (!waveHost.querySelector(".gb-voice-bars-v4") && !waveHost.children.length) {
      const wave = document.createElement("div");
      wave.className = "gb-voice-bars-v4";
      wave.setAttribute("aria-hidden", "true");
      wave.innerHTML = Array.from({ length: 16 }, (_, i) => `<i style="animation-delay:${(i * 0.07).toFixed(2)}s"></i>`).join("");
      waveHost.appendChild(wave);
    }
  }

  /* ── FAZ 23: INTERACTIVE GELİŞTİRME MODU RIGHT PANEL ──────────────────── */
  function registerDevFile(name, lang, content) {
    const existing = stateV4.devFiles.find((f) => f.name === name);
    if (existing) {
      existing.content = content;
    } else {
      stateV4.devFiles.unshift({ name, lang, content });
    }
    stateV4.devLogs.push({
      ts: new Date().toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" }),
      msg: `Dosya algılandı: ${name} (${lang})`,
    });
  }

  function sanitizePreviewHtml(rawHtml) {
    return String(rawHtml || "")
      .replace(/<meta[^>]*http-equiv\s*=\s*["']?refresh["']?[^>]*>/gi, "")
      .replace(/<base\b[^>]*>/gi, "");
  }

  function getLatestPreviewHtml() {
    const htmlFile = stateV4.devFiles.find((f) => /html/i.test(f.lang) || /\.html?$/i.test(f.name));
    const cssFiles = stateV4.devFiles.filter((f) => /^css$/i.test(f.lang) || /\.css$/i.test(f.name));
    const jsFiles = stateV4.devFiles.filter((f) => /^(js|javascript)$/i.test(f.lang) || /\.js$/i.test(f.name));

    if (htmlFile) {
      let out = sanitizePreviewHtml(htmlFile.content);
      if (cssFiles.length) {
        const cssBlock = `<style>\n${cssFiles.map((c) => c.content).join("\n")}\n</style>`;
        out = /<\/head>/i.test(out) ? out.replace(/<\/head>/i, `${cssBlock}\n</head>`) : `${cssBlock}\n${out}`;
      }
      if (jsFiles.length) {
        const jsBlock = `<script>\n${jsFiles.map((j) => j.content).join("\n")}\n<\/script>`;
        out = /<\/body>/i.test(out) ? out.replace(/<\/body>/i, `${jsBlock}\n</body>`) : `${out}\n${jsBlock}`;
      }
      return out;
    }

    if (cssFiles.length || jsFiles.length) {
      return `<!doctype html><html lang="tr"><head><meta charset="utf-8"><style>body{margin:0;padding:16px;background:#0a0b0e;color:#f4f4f5;font-family:Inter,system-ui,sans-serif;}${cssFiles.map((c) => c.content).join("\n")}</style></head><body><div id="app"></div><script>${jsFiles.map((j) => j.content).join("\n")}<\/script></body></html>`;
    }

    return `<!doctype html><html lang="tr"><head><meta charset="utf-8"><style>
      body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0a0b0e;color:#f4f4f5;font-family:Inter,system-ui,sans-serif;}
      .card{padding:24px 28px;border-radius:18px;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.14);text-align:center;max-width:320px;}
      h2{margin:0 0 8px;font-size:17px;} p{margin:0;font-size:13px;color:#a1a1aa;line-height:1.5;}
    </style></head><body><div class="card"><h2>GÖKBÖRÜ Canlı Önizleme</h2><p>Geliştirme modunda üretilen HTML / CSS / JS arayüzleri burada güvenli <code>sandbox="allow-scripts"</code> içinde anında çalışır.</p></div></body></html>`;
  }

  function renderDevTab(tab) {
    const ws = document.getElementById("workspaceDrawer");
    const body = document.getElementById("gbDevTabBody");
    if (!ws || !body) return;

    ws.querySelectorAll("[data-devtab]").forEach((b) => {
      b.classList.toggle("gb-dev-tab-active", b.getAttribute("data-devtab") === tab);
    });

    if (tab === "preview") {
      const isMob = stateV4.devViewport === "mobile";
      body.innerHTML = `
        <div class="gb-dev-toolbar-v4">
          <div style="display:flex;gap:6px;">
            <button type="button" class="gb-dev-pill-btn ${!isMob ? "active" : ""}" data-vp="desktop">Masaüstü</button>
            <button type="button" class="gb-dev-pill-btn ${isMob ? "active" : ""}" data-vp="mobile">Mobil (390px)</button>
          </div>
          <div style="display:flex;gap:6px;">
            <button type="button" class="gb-dev-pill-btn" id="gbDevDownloadHtmlBtn">İndir (.html)</button>
            <button type="button" class="gb-dev-pill-btn" id="gbDevRefreshBtn">Yenile</button>
          </div>
        </div>
        <div class="gb-dev-frame-stage ${isMob ? "is-mobile" : ""}">
          <iframe id="gbDevPreviewIframe" sandbox="allow-scripts" referrerpolicy="no-referrer" title="Canlı Önizleme" class="gb-dev-iframe-v4"></iframe>
        </div>
      `;
      const iframe = document.getElementById("gbDevPreviewIframe");
      if (iframe) {
        iframe.setAttribute("sandbox", "allow-scripts");
        iframe.srcdoc = getLatestPreviewHtml();
      }
      body.querySelectorAll("[data-vp]").forEach((btn) => {
        btn.onclick = () => {
          stateV4.devViewport = btn.getAttribute("data-vp");
          renderDevTab("preview");
        };
      });
      const refBtn = document.getElementById("gbDevRefreshBtn");
      if (refBtn) refBtn.onclick = () => renderDevTab("preview");
      const dlHtmlBtn = document.getElementById("gbDevDownloadHtmlBtn");
      if (dlHtmlBtn) {
        dlHtmlBtn.onclick = () => {
          const blob = new Blob([getLatestPreviewHtml()], { type: "text/html;charset=utf-8" });
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = "gokboru_preview.html";
          a.click();
          setTimeout(() => URL.revokeObjectURL(url), 1000);
        };
      }
      return;
    }

    if (tab === "files") {
      if (!stateV4.devFiles.length) {
        body.innerHTML = `<div class="gb-v4-group" style="padding:14px;">Bu sohbette henüz kod dosyası üretilmedi. Geliştirme modunda kod istediğinizde otomatik listelenir.</div>`;
        return;
      }
      body.innerHTML = `
        <div class="gb-v4-group">
          ${stateV4.devFiles.map((f, idx) => `
            <div class="gb-v4-group-row" style="cursor:default;">
              <div>
                <div style="font-weight:600;color:var(--gb-text);">${esc(f.name)}</div>
                <div style="font-size:11.5px;color:var(--gb-text-muted);">${esc(f.lang.toUpperCase())} · ${f.content.length} karakter</div>
              </div>
              <div style="display:flex;gap:6px;">
                <button type="button" class="gb-dev-pill-btn" data-open-devfile="${idx}">Aç</button>
              </div>
            </div>
          `).join("")}
        </div>
      `;
      body.querySelectorAll("[data-open-devfile]").forEach((btn) => {
        btn.onclick = () => {
          const f = stateV4.devFiles[Number(btn.getAttribute("data-open-devfile"))];
          if (f) openCodeCanvas({ title: f.name, lang: f.lang, code: f.content });
        };
      });
      return;
    }

    // Plan & Konsol (+ Yönetici Salt-Okunur Kod Köprüsü)
    const isAdmin = Boolean(window.__gbAuthMe && window.__gbAuthMe.authenticated && window.__gbAuthMe.is_admin);
    body.innerHTML = `
      <div class="gb-v4-group" style="padding:12px 14px;display:flex;flex-direction:column;gap:8px;margin-bottom:10px;">
        <div style="font-size:11px;font-weight:600;letter-spacing:0.06em;text-transform:uppercase;color:var(--gb-text-dim);">Oturum Konsolu</div>
        ${stateV4.devLogs.map((l) => `
          <div style="font-family:'JetBrains Mono',monospace;font-size:11.5px;color:var(--gb-text-muted);line-height:1.5;">
            <span style="color:var(--gb-text-dim);">[${esc(l.ts)}]</span> ${esc(l.msg)}
          </div>
        `).join("")}
      </div>
      ${isAdmin ? `
        <div class="gb-v4-group" style="padding:12px 14px;display:flex;flex-direction:column;gap:8px;">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
            <span style="font-size:11px;font-weight:600;letter-spacing:0.06em;text-transform:uppercase;color:var(--gb-text-dim);">Yönetici Kod Köprüsü</span>
            <button type="button" class="gb-dev-pill-btn" id="gbAdminManifestBtn">Manifest Yükle</button>
          </div>
          <div id="gbAdminManifestOut" style="font-family:'JetBrains Mono',monospace;font-size:11.5px;color:var(--gb-text-muted);line-height:1.5;">
            Salt-okunur kaynak haritası için yükle butonuna basın.
          </div>
        </div>
      ` : ""}
    `;
    const manBtn = document.getElementById("gbAdminManifestBtn");
    if (manBtn) {
      manBtn.onclick = async () => {
        const out = document.getElementById("gbAdminManifestOut");
        if (out) out.textContent = "Yükleniyor...";
        try {
          const r = await fetch("/api/admin/code/manifest", { credentials: "same-origin" });
          const d = await r.json();
          if (!r.ok) throw new Error(d.detail || "Erişim reddedildi");
          if (out) out.textContent = `Toplam ${d.file_count} kaynak dosya · ${d.total_lines} satır (Salt-okunur)`;
        } catch (err) {
          if (out) out.textContent = "Hata: " + (err.message || "Bağlantı başarısız");
        }
      };
    }
  }

  function wireInteractiveDevPanel() {
    const ws = document.getElementById("workspaceDrawer");
    if (!ws || ws.dataset.gbDevWired === "1") return;
    ws.dataset.gbDevWired = "1";
    ws.querySelectorAll("[data-devtab]").forEach((b) => {
      b.onclick = () => renderDevTab(b.getAttribute("data-devtab"));
    });
    renderDevTab("preview");
  }

  /* ── BOOTSTRAP & GLOBAL API ───────────────────────────────────────────── */
  function mountReports(inner) {
    if (!inner) return;
    for (const slot of inner.querySelectorAll("[data-pdf-index]")) {
      if (slot.childNodes.length) continue;
      const message = window.state?.messages?.[Number(slot.dataset.pdfIndex)];
      const report = message?.meta?.pdf_report;
      if (!report || report.error || !report.filename || !/^[^/\\]+\.pdf$/i.test(report.filename)) {
        slot.textContent = "PDF oluşturulamadı. Yanıt metni kaydedildi.";
        continue;
      }
      slot.appendChild(createCanvasCardEl({
        kind:"pdf", title:report.title || report.filename,
        subtitle:report.page_count + " sayfa · PDF",
        downloadUrl:"/api/reports/download/" + encodeURIComponent(report.filename),
        contentMd:message.content
      }));
    }
  }

  function initPart4() {
    // Override legacy PDF Stüdyosu with modern Canvas PDF Viewer
    window.exportMessageToPdf = function (idx) {
      const msg = window.state && Array.isArray(window.state.messages) ? window.state.messages[idx] : null;
      const content = msg ? String(msg.content || "") : "";
      if (!content.trim()) return toast("Belge için mesaj bulunamadı.", "error");
      openPdfCanvas({
        title: "GÖKBÖRÜ AI Belgesi",
        subtitle: "Sohbet Çıktısı · Modern PDF",
        contentMd: content,
      });
    };

    cleanMessageStream();
    polishVoiceBar();
    setTimeout(wireInteractiveDevPanel, 250);

    const inner = document.getElementById("messagesInner");
    if (inner && typeof MutationObserver !== "undefined") {
      new MutationObserver(() => cleanMessageStream()).observe(inner, { childList: true, subtree: true });
    }

    mountReports(inner);
    window.GbCanvasV4 = {
      mountReports,
      openPdfCanvas,
      openCodeCanvas,
      closeCanvasViewer,
      createCanvasCardEl,
      renderThinkingTrace,
      hydratePersistentCharts,
      saveChartForChat,
      registerDevFile,
      renderDevTab,
      cleanMessageStream,
      buildAttachmentPill,
    };
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initPart4);
  } else {
    initPart4();
  }
})();
