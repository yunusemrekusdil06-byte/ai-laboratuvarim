(function () {
  "use strict";

  var STORAGE_KEY = "gb_d01_notes_v1";

  var DEFAULT_NOTES = [
    {
      id: "note-q1-strateji",
      title: "Q1 Strateji ve Analiz Notları",
      category: "Strateji",
      tag: "#analiz",
      pinned: true,
      updated: "Bugün",
      tasks: [
        { text: "Pazar analiz raporunu tamamla (15 Ocak)", done: true },
        { text: "Yönetim kuruluna sunum hazırla", done: false }
      ],
      body:
        "2026 yılı ilk çeyrek stratejik hedefleri doğrultusunda, yerel ve küresel pazar dinamiklerindeki değişimleri analiz etmek önceliğimizdir. Bu doğrultuda geliştirilecek [[Makro Model]] entegrasyonu ile operasyonel verimlilik ve tahminleme yeteneklerimizi artırmayı hedefliyoruz.\n\n" +
        "Öncelikli yatırım alanlarımız, veri altyapısının ölçeklenebilirliği ve gerçek zamanlı analiz kapasitelerinin genişletilmesini kapsamaktadır."
    },
    {
      id: "note-toplantilar",
      title: "Toplantılar",
      category: "Toplantılar",
      tag: "#proje",
      pinned: true,
      updated: "Bugün",
      tasks: [{ text: "DESIGN-01 Faz 2 tasarım incelemesi", done: false }],
      body: "Haftalık ürün ve mühendislik toplantısı karar notları burada toplanır."
    },
    {
      id: "note-arastirma",
      title: "Araştırma",
      category: "Araştırma",
      tag: "#analiz",
      pinned: true,
      updated: "Bugün",
      tasks: [{ text: "EVDS 3 ve FRED seri eşleştirmesini doğrula", done: false }],
      body: "Makro veri kaynakları, enflasyon dinamikleri ve politika faizi aktarım mekanizması notları."
    },
    {
      id: "note-haftalik",
      title: "Haftalık Plan",
      category: "Plan",
      tag: "#acil",
      pinned: true,
      updated: "Bugün",
      tasks: [{ text: "Canlı demo son kontrolleri", done: false }],
      body: "Bu haftanın öncelikli teslimatları ve doğrulama kapıları."
    }
  ];

  var state = {
    notes: [],
    activeId: "note-q1-strateji",
    tagFilter: "all",
    query: ""
  };

  function esc(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function loadNotes() {
    try {
      var raw = JSON.parse(localStorage.getItem(STORAGE_KEY) || "null");
      if (Array.isArray(raw) && raw.length) return raw;
    } catch (_e) { /* noop */ }
    return DEFAULT_NOTES.slice();
  }

  function saveNotes() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state.notes));
    } catch (_e) { /* noop */ }
    var st = document.getElementById("noteSaveStatus");
    if (st) st.textContent = "Kaydedildi";
  }

  function activeNote() {
    return state.notes.find(function (n) { return n.id === state.activeId; }) || state.notes[0];
  }

  function renderNoteList() {
    var list = document.getElementById("noteList");
    if (!list) return;
    var q = state.query.trim().toLowerCase();
    var items = state.notes.filter(function (n) {
      if (state.tagFilter !== "all" && n.tag !== state.tagFilter) return false;
      if (q && (n.title + " " + n.body).toLowerCase().indexOf(q) === -1) return false;
      return true;
    });

    list.innerHTML = items.map(function (n) {
      var cls = n.id === state.activeId ? "ws-nav-item is-active" : "ws-nav-item";
      return '<button type="button" class="' + cls + '" data-note-id="' + esc(n.id) + '">' + esc(n.title) + "</button>";
    }).join("");
  }

  function updateWordCount(text) {
    var words = String(text || "").trim().split(/\s+/).filter(Boolean).length;
    var mins = Math.max(1, Math.ceil(words / 180));
    var wc = document.getElementById("noteWordCount");
    if (wc) wc.textContent = words + " kelime · Kaydedildi";
    var meta = document.getElementById("noteMetaLine");
    if (meta) meta.textContent = "Son düzenleme: Bugün · " + mins + " dk okuma";
  }

  function renderActiveNote() {
    var n = activeNote();
    if (!n) return;
    var titleEl = document.getElementById("noteTitleInput");
    var bodyEl = document.getElementById("noteBodyInput");
    var bc = document.getElementById("noteBreadcrumb");
    var tagBadge = document.getElementById("noteTagBadge");
    if (titleEl) titleEl.value = n.title || "";
    if (bodyEl) bodyEl.value = n.body || "";
    if (bc) bc.textContent = n.category || n.title || "Not";
    if (tagBadge) tagBadge.textContent = n.tag || "#analiz";
    updateWordCount(n.body || "");

    var tasksEl = document.getElementById("noteTasksList");
    if (tasksEl) {
      tasksEl.innerHTML = (n.tasks || []).map(function (t, idx) {
        return (
          '<label class="ws-task-row">' +
            '<input type="checkbox" data-task-idx="' + idx + '"' + (t.done ? " checked" : "") + ' />' +
            '<span style="' + (t.done ? "text-decoration:line-through;color:#71717a;" : "") + '">' + esc(t.text) + '</span>' +
          '</label>'
        );
      }).join("");
    }
  }

  function appendChat(text, isUser) {
    var feed = document.getElementById("noteChatFeed");
    if (!feed) return;
    var div = document.createElement("div");
    div.className = "ws-bubble" + (isUser ? " is-user" : "");
    div.textContent = text;
    feed.appendChild(div);
    feed.scrollTop = feed.scrollHeight;
  }

  async function askAboutNote(prompt, customContext) {
    var n = activeNote();
    var q = String(prompt || "").trim();
    if (!q || !n) return;
    appendChat(q, true);
    try {
      var res = await fetch("/api/economy/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt: q,
          context: customContext || (n.title + "\n" + n.body)
        })
      });
      var data = await res.json();
      appendChat(data.answer || "Yanıt oluşturuldu.", false);
    } catch (_e) {
      appendChat("Not analizi şu an tamamlanamadı.", false);
    }
  }

  async function syncServerNotebooks() {
    try {
      var res = await fetch("/api/notebooks");
      if (!res.ok) return;
      var data = await res.json();
      var serverList = Array.isArray(data) ? data : (data.notebooks || []);
      serverList.forEach(function (nb) {
        var sid = "srv-" + nb.id;
        if (!state.notes.some(function (x) { return x.id === sid; })) {
          state.notes.push({
            id: sid,
            title: nb.name || nb.title || "Sunucu Notu",
            category: "Sunucu",
            tag: "#proje",
            pinned: true,
            updated: "Sunucu",
            tasks: [],
            body: nb.description || ""
          });
        }
      });
      renderNoteList();
    } catch (_e) { /* noop */ }
  }

  function init() {
    state.notes = loadNotes();
    state.activeId = state.notes[0].id;
    renderNoteList();
    renderActiveNote();
    syncServerNotebooks();

    var list = document.getElementById("noteList");
    if (list) {
      list.addEventListener("click", function (e) {
        var btn = e.target.closest("[data-note-id]");
        if (!btn) return;
        state.activeId = btn.getAttribute("data-note-id");
        renderNoteList();
        renderActiveNote();
      });
    }

    var titleEl = document.getElementById("noteTitleInput");
    if (titleEl) {
      titleEl.addEventListener("input", function () {
        var n = activeNote();
        if (!n) return;
        n.title = titleEl.value;
        saveNotes();
        renderNoteList();
      });
    }

    var bodyEl = document.getElementById("noteBodyInput");
    if (bodyEl) {
      bodyEl.addEventListener("input", function () {
        var n = activeNote();
        if (!n) return;
        n.body = bodyEl.value;
        updateWordCount(n.body);
        saveNotes();
      });
    }

    var tasksEl = document.getElementById("noteTasksList");
    if (tasksEl) {
      tasksEl.addEventListener("change", function (e) {
        var idx = Number(e.target.getAttribute("data-task-idx"));
        var n = activeNote();
        if (!n || !n.tasks || !n.tasks[idx]) return;
        n.tasks[idx].done = Boolean(e.target.checked);
        saveNotes();
        renderActiveNote();
      });
    }

    var addTaskBtn = document.getElementById("noteAddTaskBtn");
    if (addTaskBtn) {
      addTaskBtn.addEventListener("click", function () {
        var n = activeNote();
        if (!n) return;
        n.tasks = n.tasks || [];
        n.tasks.push({ text: "Yeni görev adımı", done: false });
        saveNotes();
        renderActiveNote();
      });
    }

    var newBtn = document.getElementById("noteNewBtn");
    if (newBtn) {
      newBtn.addEventListener("click", function () {
        var item = {
          id: "note-" + Date.now(),
          title: "Yeni Not",
          category: "Notlar",
          tag: "#proje",
          pinned: true,
          updated: "Az önce",
          tasks: [],
          body: ""
        };
        state.notes.unshift(item);
        state.activeId = item.id;
        saveNotes();
        renderNoteList();
        renderActiveNote();
      });
    }

    var focusBtn = document.getElementById("noteFocusBtn");
    if (focusBtn) {
      focusBtn.addEventListener("click", function () {
        var g = document.getElementById("noteGrid");
        if (g) g.classList.toggle("is-focus");
      });
    }

    var actionBar = document.getElementById("noteActionBar");
    if (actionBar) {
      actionBar.addEventListener("click", function (e) {
        var btn = e.target.closest("[data-action]");
        if (!btn) return;
        var act = btn.getAttribute("data-action");
        var selected = "";
        if (bodyEl && bodyEl.selectionEnd > bodyEl.selectionStart) {
          selected = bodyEl.value.slice(bodyEl.selectionStart, bodyEl.selectionEnd);
        }
        askAboutNote(act, selected);
      });
    }

    var tagList = document.getElementById("noteTagList");
    if (tagList) {
      tagList.addEventListener("click", function (e) {
        var btn = e.target.closest("[data-tag]");
        if (!btn) return;
        tagList.querySelectorAll(".ws-tag").forEach(function (t) { t.classList.remove("is-active"); });
        btn.classList.add("is-active");
        state.tagFilter = btn.getAttribute("data-tag");
        renderNoteList();
      });
    }

    var search = document.getElementById("noteSearchInput");
    if (search) {
      search.addEventListener("input", function () {
        state.query = search.value || "";
        renderNoteList();
      });
    }

    var rtabs = document.getElementById("noteRightTabs");
    if (rtabs) {
      rtabs.addEventListener("click", function (e) {
        var btn = e.target.closest("[data-rtab]");
        if (!btn) return;
        rtabs.querySelectorAll(".ws-tab").forEach(function (t) { t.classList.remove("is-active"); });
        btn.classList.add("is-active");
        var isSrc = btn.getAttribute("data-rtab") === "sources";
        var srcPane = document.getElementById("noteSourcesPane");
        var chatFeed = document.getElementById("noteChatFeed");
        if (srcPane) srcPane.style.display = isSrc ? "flex" : "none";
        if (chatFeed) chatFeed.style.display = isSrc ? "none" : "flex";
      });
    }

    var chatForm = document.getElementById("noteChatForm");
    if (chatForm) {
      chatForm.addEventListener("submit", function (e) {
        e.preventDefault();
        var inp = document.getElementById("noteChatInput");
        if (!inp || !inp.value.trim()) return;
        var q = inp.value.trim();
        inp.value = "";
        askAboutNote(q);
      });
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
