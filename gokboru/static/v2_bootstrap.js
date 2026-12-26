/* Gökbörü AI — Canlı V2 Ön Yüz Başlatıcı (gokboru/static/v2_bootstrap.js)
 * Mevcut index.html işlevlerini kırmadan Blok II–V modüllerini canlıya bağlar:
 * - Mobil klavye dengeleme (GokboruComposerV2)
 * - Ferah karşılama kahramanı + 4 tıklanabilir başlangıç kartı
 * - Ctrl/Cmd+K Türkçe komut paleti (GokboruWorkspaceUIV2)
 * - Akıllı mesaj kutusu yüksekliği ve mobil placeholder koruması
 */
(function (root) {
  "use strict";

  var STARTERS = [
    {
      title: "IS-LM & Arz-Talep Grafiği",
      desc: "Sürgülerle canlı oynanabilen vektörel iktisat grafiği çiz",
      prompt: "IS-LM eğrisini çiz ve para politikası şokunun faiz dengesine etkisini göster.",
    },
    {
      title: "Akademik Literatür Tara",
      desc: "OpenAlex ve doğrulanmış atıflarla konu sentezi yap",
      prompt: "Enflasyon beklentileri ve merkez bankası kredibilitesi üzerine güncel akademik bulguları özetle.",
    },
    {
      title: "Makro Veri & Reel Analiz",
      desc: "TCMB, TÜİK ve Fisher denklemiyle nominal-reel ayrımı yap",
      prompt: "TCMB politika faizi ve TÜFE enflasyonu üzerinden kesin Fisher reel faiz hesabını yorumla.",
    },
    {
      title: "Kod & Sistem Mimarisi",
      desc: "Güvenli, test edilmiş Python/JS kodu ve akış şeması üret",
      prompt: "FastAPI için kayan pencere hız sınırlayıcı yaz ve çalışma akışını şemayla göster.",
    },
  ];

  function applyMobilePlaceholder() {
    var inp = document.getElementById("messageInput");
    if (!inp) return;
    if (window.innerWidth <= 480) {
      inp.setAttribute("placeholder", "GÖKBÖRÜ'ye sor...");
    } else {
      inp.setAttribute("placeholder", "GÖKBÖRÜ'ye sor ya da detaylı analiz iste...");
    }
  }

  function enhanceWelcomeHero() {
    return; /* V4: real 76353 logo welcome */
    return; /* V4 handles welcome logo & quota inside Settings */
    var inner = document.getElementById("messagesInner");
    if (!inner) return;
    var h1 = inner.querySelector("h1");
    if (!h1 || inner.querySelector(".gb-hero-v2")) return;
    if (inner.querySelector(".msg-row, [data-msg-id]")) return;

    var greetingText = (h1.textContent || "İyi günler").trim();
    var wrap = document.createElement("div");
    wrap.className = "gb-hero-v2 gb-no-select";

    var badge = document.createElement("div");
    badge.className = "gb-hero-badge";
    badge.textContent = "GÖKBÖRÜ AI • ANALİTİK ZEKA";

    var title = document.createElement("h1");
    title.className = "gb-hero-title";
    title.textContent = greetingText;

    var sub = document.createElement("p");
    sub.className = "gb-hero-sub";
    sub.textContent = "İktisat, akademik araştırma, etkileşimli vektörel grafik ve güvenli kod analizi için hazır.";

    var grid = document.createElement("div");
    grid.className = "gb-starter-grid";

    STARTERS.forEach(function (item) {
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "gb-starter-card";

      var t = document.createElement("span");
      t.className = "gb-starter-card-title";
      t.textContent = item.title;

      var d = document.createElement("span");
      d.className = "gb-starter-card-desc";
      d.textContent = item.desc;

      btn.appendChild(t);
      btn.appendChild(d);
      btn.addEventListener("click", function () {
        var inp = document.getElementById("messageInput");
        if (!inp) return;
        inp.value = item.prompt;
        inp.focus();
        inp.dispatchEvent(new Event("input", { bubbles: true }));
      });
      grid.appendChild(btn);
    });

    wrap.appendChild(badge);
    wrap.appendChild(title);
    wrap.appendChild(sub);
    wrap.appendChild(grid);

    inner.textContent = "";
    inner.appendChild(wrap);
  }

  function wireComposerAutoHeight() {
    var inp = document.getElementById("messageInput");
    if (!inp || !root.GokboruComposerV2) return;
    inp.addEventListener("input", function () {
      inp.style.height = "auto";
      var h = root.GokboruComposerV2.computeTextareaHeight(inp.scrollHeight, 44, 180);
      inp.style.height = h + "px";
      inp.style.overflowY = h >= 180 ? "auto" : "hidden";
    });
  }

  function wireCommandPalette() {
    if (!root.GokboruWorkspaceUIV2) return;
    document.addEventListener("keydown", function (ev) {
      var action = root.GokboruWorkspaceUIV2.resolveShortcut({
        key: ev.key,
        ctrlKey: ev.ctrlKey,
        metaKey: ev.metaKey,
        shiftKey: ev.shiftKey,
        targetTag: ev.target && ev.target.tagName ? ev.target.tagName : "",
        isContentEditable: Boolean(ev.target && ev.target.isContentEditable),
      });
      if (action === "toggle_command_palette") {
        ev.preventDefault();
        var existing = document.getElementById("gbCmdPaletteV2");
        if (existing) {
          existing.remove();
          return;
        }
        var bd = document.createElement("div");
        bd.id = "gbCmdPaletteV2";
        bd.className = "gb-cmd-backdrop";
        bd.addEventListener("click", function (e) {
          if (e.target === bd) bd.remove();
        });
        var dlg = document.createElement("div");
        dlg.className = "gb-cmd-dialog";
        dlg.setAttribute("role", "dialog");
        dlg.setAttribute("aria-label", "Hızlı Komut Paleti");

        var search = document.createElement("input");
        search.type = "text";
        search.placeholder = "Komut ara... (ör. grafik, yeni sohbet, rapor)";
        search.style.cssText =
          "width:100%;padding:14px 16px;background:transparent;border:none;border-bottom:1px solid rgba(148,163,184,0.18);color:#f8fafc;font-size:14px;outline:none;";
        var listEl = document.createElement("div");
        listEl.style.cssText = "padding:8px;max-height:280px;overflow-y:auto;";

        var cmds = STARTERS.map(function (s, idx) {
          return { id: "starter-" + idx, label: s.title, keywords: s.desc, prompt: s.prompt };
        });

        function renderList(q) {
          listEl.textContent = "";
          var filtered = root.GokboruWorkspaceUIV2.filterCommands(q, cmds);
          filtered.forEach(function (c) {
            var itemBtn = document.createElement("button");
            itemBtn.type = "button";
            itemBtn.style.cssText =
              "width:100%;text-align:left;padding:10px 12px;border-radius:10px;background:transparent;border:none;color:#f1f5f9;cursor:pointer;display:block;font-size:13.5px;";
            itemBtn.textContent = c.label + " — " + c.keywords;
            itemBtn.addEventListener("click", function () {
              bd.remove();
              var inp = document.getElementById("messageInput");
              if (inp) {
                inp.value = c.prompt;
                inp.focus();
                inp.dispatchEvent(new Event("input", { bubbles: true }));
              }
            });
            listEl.appendChild(itemBtn);
          });
        }
        search.addEventListener("input", function () { renderList(search.value); });
        dlg.appendChild(search);
        dlg.appendChild(listEl);
        bd.appendChild(dlg);
        document.body.appendChild(bd);
        renderList("");
        search.focus();
      } else if (action === "close_active_overlay") {
        var openPal = document.getElementById("gbCmdPaletteV2");
        if (openPal) openPal.remove();
      }
    });
  }

  function boot() {
    applyMobilePlaceholder();
    window.addEventListener("resize", applyMobilePlaceholder);
    if (root.GokboruComposerV2 && root.GokboruComposerV2.bindVisualViewportKeyboardOffset) {
      root.GokboruComposerV2.bindVisualViewportKeyboardOffset(document, window);
    }
    wireComposerAutoHeight();
    wireCommandPalette();
    enhanceWelcomeHero();

    var inner = document.getElementById("messagesInner");
    if (inner && typeof MutationObserver !== "undefined") {
      var obs = new MutationObserver(function () { enhanceWelcomeHero(); });
      obs.observe(inner, { childList: true });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }

  root.GokboruV2Bootstrap = { boot: boot, enhanceWelcomeHero: enhanceWelcomeHero };
})(typeof globalThis !== "undefined" ? globalThis : this);


/* Faz 11 — Canlı Dinamik Kota Göstergesi (/api/quota/status) */
(function () {
  'use strict';
  function refreshQuotaPill() {
    return; /* V4: quota % lives in Settings */
    return; /* V4 handles welcome logo & quota inside Settings */
    var host = document.getElementById('gbHeaderAuthHost');
    if (!host || !host.parentNode) return;
    var pill = document.getElementById('gbQuotaPillV4');
    if (!pill) {
      pill = document.createElement('div');
      pill.id = 'gbQuotaPillV4';
      pill.className = 'gb-quota-pill-v4';
      pill.title = 'Dinamik günlük katman kotası ve aktif API havuzu';
      host.parentNode.insertBefore(pill, host);
    }
    var pid = (window.activeProfileId || 'guest');
    fetch('/api/quota/status?profile_id=' + encodeURIComponent(pid), { credentials: 'same-origin' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (!d || !d.tiers) return;
        var k = d.tiers.kun || {};
        var a = d.tiers.alaz || {};
        var kTxt = k.unlimited ? '∞' : String(k.remaining != null ? k.remaining : '—');
        var aTxt = a.unlimited ? '∞' : String(a.remaining != null ? a.remaining : '—');
        var pCnt = Number(d.active_provider_count || 0);
        pill.innerHTML = '<span>Kün <strong>' + kTxt + '</strong></span><span>·</span><span>Alaz <strong>' + aTxt + '</strong></span>' + (pCnt > 0 ? '<span>·</span><span>' + pCnt + ' API</span>' : '');
      })
      .catch(function () {});
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function () { setTimeout(refreshQuotaPill, 400); });
  } else {
    setTimeout(refreshQuotaPill, 400);
  }
  window.refreshGokboruQuotaPill = refreshQuotaPill;
})();
