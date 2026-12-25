/* Gökbörü AI — Canlı V2 Ön Yüz Başlatıcı (gokboru/static/v2_bootstrap.js)
 * Mevcut index.html işlevlerini kırmadan Blok II–V modüllerini canlıya bağlar:
 * - Mobil klavye dengeleme (GokboruComposerV2)
 * - Ferah karşılama kahramanı + 4 tıklanabilir başlangıç kartı
 * - Ctrl/Cmd+K Türkçe komut paleti (GokboruWorkspaceUIV2)
 * - Akıllı mesaj kutusu yüksekliği ve mobil placeholder koruması
 */
(function (root) {
  &quot;use strict&quot;;

  var STARTERS = [
    {
      title: &quot;IS-LM &amp; Arz-Talep Grafiği&quot;,
      desc: &quot;Sürgülerle canlı oynanabilen vektörel iktisat grafiği çiz&quot;,
      prompt: &quot;IS-LM eğrisini çiz ve para politikası şokunun faiz dengesine etkisini göster.&quot;,
    },
    {
      title: &quot;Akademik Literatür Tara&quot;,
      desc: &quot;OpenAlex ve doğrulanmış atıflarla konu sentezi yap&quot;,
      prompt: &quot;Enflasyon beklentileri ve merkez bankası kredibilitesi üzerine güncel akademik bulguları özetle.&quot;,
    },
    {
      title: &quot;Makro Veri &amp; Reel Analiz&quot;,
      desc: &quot;TCMB, TÜİK ve Fisher denklemiyle nominal-reel ayrımı yap&quot;,
      prompt: &quot;TCMB politika faizi ve TÜFE enflasyonu üzerinden kesin Fisher reel faiz hesabını yorumla.&quot;,
    },
    {
      title: &quot;Kod &amp; Sistem Mimarisi&quot;,
      desc: &quot;Güvenli, test edilmiş Python/JS kodu ve akış şeması üret&quot;,
      prompt: &quot;FastAPI için kayan pencere hız sınırlayıcı yaz ve çalışma akışını şemayla göster.&quot;,
    },
  ];

  function applyMobilePlaceholder() {
    var inp = document.getElementById(&quot;messageInput&quot;);
    if (!inp) return;
    if (window.innerWidth &lt;= 480) {
      inp.setAttribute(&quot;placeholder&quot;, &quot;GÖKBÖRÜ&#39;ye sor...&quot;);
    } else {
      inp.setAttribute(&quot;placeholder&quot;, &quot;GÖKBÖRÜ&#39;ye sor ya da detaylı analiz iste...&quot;);
    }
  }

  function enhanceWelcomeHero() {
    var inner = document.getElementById(&quot;messagesInner&quot;);
    if (!inner) return;
    var h1 = inner.querySelector(&quot;h1&quot;);
    if (!h1 || inner.querySelector(&quot;.gb-hero-v2&quot;)) return;
    if (inner.querySelector(&quot;.msg-row, [data-msg-id]&quot;)) return;

    var greetingText = (h1.textContent || &quot;İyi günler&quot;).trim();
    var wrap = document.createElement(&quot;div&quot;);
    wrap.className = &quot;gb-hero-v2 gb-no-select&quot;;

    var badge = document.createElement(&quot;div&quot;);
    badge.className = &quot;gb-hero-badge&quot;;
    badge.textContent = &quot;GÖKBÖRÜ AI • ANALİTİK ZEKA&quot;;

    var title = document.createElement(&quot;h1&quot;);
    title.className = &quot;gb-hero-title&quot;;
    title.textContent = greetingText;

    var sub = document.createElement(&quot;p&quot;);
    sub.className = &quot;gb-hero-sub&quot;;
    sub.textContent = &quot;İktisat, akademik araştırma, etkileşimli vektörel grafik ve güvenli kod analizi için hazır.&quot;;

    var grid = document.createElement(&quot;div&quot;);
    grid.className = &quot;gb-starter-grid&quot;;

    STARTERS.forEach(function (item) {
      var btn = document.createElement(&quot;button&quot;);
      btn.type = &quot;button&quot;;
      btn.className = &quot;gb-starter-card&quot;;

      var t = document.createElement(&quot;span&quot;);
      t.className = &quot;gb-starter-card-title&quot;;
      t.textContent = item.title;

      var d = document.createElement(&quot;span&quot;);
      d.className = &quot;gb-starter-card-desc&quot;;
      d.textContent = item.desc;

      btn.appendChild(t);
      btn.appendChild(d);
      btn.addEventListener(&quot;click&quot;, function () {
        var inp = document.getElementById(&quot;messageInput&quot;);
        if (!inp) return;
        inp.value = item.prompt;
        inp.focus();
        inp.dispatchEvent(new Event(&quot;input&quot;, { bubbles: true }));
      });
      grid.appendChild(btn);
    });

    wrap.appendChild(badge);
    wrap.appendChild(title);
    wrap.appendChild(sub);
    wrap.appendChild(grid);

    inner.textContent = &quot;&quot;;
    inner.appendChild(wrap);
  }

  function wireComposerAutoHeight() {
    var inp = document.getElementById(&quot;messageInput&quot;);
    if (!inp || !root.GokboruComposerV2) return;
    inp.addEventListener(&quot;input&quot;, function () {
      inp.style.height = &quot;auto&quot;;
      var h = root.GokboruComposerV2.computeTextareaHeight(inp.scrollHeight, 44, 180);
      inp.style.height = h + &quot;px&quot;;
      inp.style.overflowY = h &gt;= 180 ? &quot;auto&quot; : &quot;hidden&quot;;
    });
  }

  function wireCommandPalette() {
    if (!root.GokboruWorkspaceUIV2) return;
    document.addEventListener(&quot;keydown&quot;, function (ev) {
      var action = root.GokboruWorkspaceUIV2.resolveShortcut({
        key: ev.key,
        ctrlKey: ev.ctrlKey,
        metaKey: ev.metaKey,
        shiftKey: ev.shiftKey,
        targetTag: ev.target &amp;&amp; ev.target.tagName ? ev.target.tagName : &quot;&quot;,
        isContentEditable: Boolean(ev.target &amp;&amp; ev.target.isContentEditable),
      });
      if (action === &quot;toggle_command_palette&quot;) {
        ev.preventDefault();
        var existing = document.getElementById(&quot;gbCmdPaletteV2&quot;);
        if (existing) {
          existing.remove();
          return;
        }
        var bd = document.createElement(&quot;div&quot;);
        bd.id = &quot;gbCmdPaletteV2&quot;;
        bd.className = &quot;gb-cmd-backdrop&quot;;
        bd.addEventListener(&quot;click&quot;, function (e) {
          if (e.target === bd) bd.remove();
        });
        var dlg = document.createElement(&quot;div&quot;);
        dlg.className = &quot;gb-cmd-dialog&quot;;
        dlg.setAttribute(&quot;role&quot;, &quot;dialog&quot;);
        dlg.setAttribute(&quot;aria-label&quot;, &quot;Hızlı Komut Paleti&quot;);

        var search = document.createElement(&quot;input&quot;);
        search.type = &quot;text&quot;;
        search.placeholder = &quot;Komut ara... (ör. grafik, yeni sohbet, rapor)&quot;;
        search.style.cssText =
          &quot;width:100%;padding:14px 16px;background:transparent;border:none;border-bottom:1px solid rgba(148,163,184,0.18);color:#f8fafc;font-size:14px;outline:none;&quot;;
        var listEl = document.createElement(&quot;div&quot;);
        listEl.style.cssText = &quot;padding:8px;max-height:280px;overflow-y:auto;&quot;;

        var cmds = STARTERS.map(function (s, idx) {
          return { id: &quot;starter-&quot; + idx, label: s.title, keywords: s.desc, prompt: s.prompt };
        });

        function renderList(q) {
          listEl.textContent = &quot;&quot;;
          var filtered = root.GokboruWorkspaceUIV2.filterCommands(q, cmds);
          filtered.forEach(function (c) {
            var itemBtn = document.createElement(&quot;button&quot;);
            itemBtn.type = &quot;button&quot;;
            itemBtn.style.cssText =
              &quot;width:100%;text-align:left;padding:10px 12px;border-radius:10px;background:transparent;border:none;color:#f1f5f9;cursor:pointer;display:block;font-size:13.5px;&quot;;
            itemBtn.textContent = c.label + &quot; — &quot; + c.keywords;
            itemBtn.addEventListener(&quot;click&quot;, function () {
              bd.remove();
              var inp = document.getElementById(&quot;messageInput&quot;);
              if (inp) {
                inp.value = c.prompt;
                inp.focus();
                inp.dispatchEvent(new Event(&quot;input&quot;, { bubbles: true }));
              }
            });
            listEl.appendChild(itemBtn);
          });
        }
        search.addEventListener(&quot;input&quot;, function () { renderList(search.value); });
        dlg.appendChild(search);
        dlg.appendChild(listEl);
        bd.appendChild(dlg);
        document.body.appendChild(bd);
        renderList(&quot;&quot;);
        search.focus();
      } else if (action === &quot;close_active_overlay&quot;) {
        var openPal = document.getElementById(&quot;gbCmdPaletteV2&quot;);
        if (openPal) openPal.remove();
      }
    });
  }

  function boot() {
    applyMobilePlaceholder();
    window.addEventListener(&quot;resize&quot;, applyMobilePlaceholder);
    if (root.GokboruComposerV2 &amp;&amp; root.GokboruComposerV2.bindVisualViewportKeyboardOffset) {
      root.GokboruComposerV2.bindVisualViewportKeyboardOffset(document, window);
    }
    wireComposerAutoHeight();
    wireCommandPalette();
    enhanceWelcomeHero();

    var inner = document.getElementById(&quot;messagesInner&quot;);
    if (inner &amp;&amp; typeof MutationObserver !== &quot;undefined&quot;) {
      var obs = new MutationObserver(function () { enhanceWelcomeHero(); });
      obs.observe(inner, { childList: true });
    }
  }

  if (document.readyState === &quot;loading&quot;) {
    document.addEventListener(&quot;DOMContentLoaded&quot;, boot);
  } else {
    boot();
  }

  root.GokboruV2Bootstrap = { boot: boot, enhanceWelcomeHero: enhanceWelcomeHero };
})(typeof globalThis !== &quot;undefined&quot; ? globalThis : this);
