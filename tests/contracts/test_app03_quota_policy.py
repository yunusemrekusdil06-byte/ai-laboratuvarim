"""APP-03-QUOTA-POLICY contracts: D5 policy (Founder 100%, Guest 10/2/0, Registered <=35% cap), exact Turkish lock messages, and monochrome 1.75px SVG lock UI."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
GOKBORU_DIR = REPO_ROOT / "gokboru"
STATIC = GOKBORU_DIR / "static"
if str(GOKBORU_DIR) not in sys.path:
    sys.path.insert(0, str(GOKBORU_DIR))

from app.dynamic_quota import (  # noqa: E402
    LOCK_MSG_BUSY_ALAZ,
    LOCK_MSG_BUSY_KUN,
    LOCK_MSG_GUEST_KUN,
    DynamicQuotaEngine,
)


def _engine_with_capacity(monkeypatch, cap: int = 100) -> DynamicQuotaEngine:
    engine = DynamicQuotaEngine()
    monkeypatch.setattr(engine, "compute_tier_capacity", lambda tier, providers=None: cap)
    return engine


def test_app03_founder_gets_full_100_percent_and_bypasses_35_cap(monkeypatch):
    assert os.environ.get("GOKBORU_TEST_MODE") == "1"
    assert os.environ.get("GOKBORU_DB_GUARD") == "1"

    engine = _engine_with_capacity(monkeypatch, 100)

    # Exhaust registered users' 35% pool completely
    for i in range(35):
        engine.record_turn(f"user-{i}", "alaz", now=10.0)

    # Registered user is now locked on Alaz and Kün
    assert engine.evaluate("user-x", "alaz", now=11.0).locked is True
    assert engine.evaluate("user-x", "kun", now=11.0).locked is True

    # Founder/admin is NOT blocked by registered 35% cap and gets full 100%
    adm_kun = engine.evaluate("yunus", "kun", is_admin=True, now=12.0)
    assert adm_kun.allowed is True
    assert adm_kun.locked is False
    assert adm_kun.remaining == 100
    assert adm_kun.dynamic_limit == 100

    status = engine.user_status_payload("yunus", is_admin=True)
    assert status["policy"] == "d5"
    assert status["is_admin"] is True
    assert status["locked_tiers"] == []
    assert status["tiers"]["kun"]["unlimited"] is True


def test_app03_guest_limits_10_yalin_2_alaz_kun_locked(monkeypatch):
    engine = _engine_with_capacity(monkeypatch, 100)

    # Kün always locked for guest with exact Turkish message
    kun0 = engine.evaluate("guest", "kun", now=1.0)
    assert kun0.allowed is False
    assert kun0.locked is True
    assert kun0.dynamic_limit == 0
    assert kun0.lock_message == "Kün modunu kullanmak için hesap oluşturun"
    assert kun0.lock_message == LOCK_MSG_GUEST_KUN

    # Yalın allows exactly 10 turns
    for i in range(10):
        dec = engine.evaluate("guest", "yalin", now=2.0 + i)
        assert dec.allowed is True
        engine.record_turn("guest", "yalin", now=2.0 + i)
    y11 = engine.evaluate("guest", "yalin", now=20.0)
    assert y11.allowed is False
    assert y11.locked is True
    assert y11.dynamic_limit == 10

    # Alaz allows exactly 2 turns
    for i in range(2):
        dec = engine.evaluate("guest", "alaz", now=30.0 + i)
        assert dec.allowed is True
        engine.record_turn("guest", "alaz", now=30.0 + i)
    a3 = engine.evaluate("guest", "alaz", now=40.0)
    assert a3.allowed is False
    assert a3.locked is True
    assert a3.dynamic_limit == 2
    assert a3.effective_tier == "yalin"

    st = engine.user_status_payload("guest")
    assert st["authenticated"] is False
    assert set(st["locked_tiers"]) == {"yalin", "alaz", "kun"}
    assert st["lock_messages"]["kun"] == LOCK_MSG_GUEST_KUN


def test_app03_registered_35_percent_cap_locks_alaz_and_kun_keeps_yalin(monkeypatch):
    engine = _engine_with_capacity(monkeypatch, 100)

    day = ""
    # Spend 20 on Alaz + 15 on Kün = 35 (exact 35% ceiling across registered users)
    for i in range(20):
        day = engine.record_turn("alice", "alaz", now=1.0 + i)
    for i in range(15):
        day = engine.record_turn("bob", "kun", now=30.0 + i)

    alaz_dec = engine.evaluate("carol", "alaz", now=50.0)
    kun_dec = engine.evaluate("carol", "kun", now=50.0)
    yalin_dec = engine.evaluate("carol", "yalin", now=50.0)

    assert alaz_dec.allowed is False and alaz_dec.locked is True
    assert alaz_dec.effective_tier == "yalin" and alaz_dec.downgraded is True
    assert alaz_dec.lock_message == "Şu an Gökbörü'ye çok ilgi olduğundan geçici olarak Alaz modu kullanılamıyor"
    assert alaz_dec.lock_message == LOCK_MSG_BUSY_ALAZ

    assert kun_dec.allowed is False and kun_dec.locked is True
    assert kun_dec.effective_tier == "yalin" and kun_dec.downgraded is True
    assert kun_dec.lock_message == "Şu an Gökbörü'ye çok ilgi olduğundan geçici olarak Kün modu kullanılamıyor"
    assert kun_dec.lock_message == LOCK_MSG_BUSY_KUN

    assert yalin_dec.allowed is True and yalin_dec.locked is False

    st = engine.user_status_payload("carol")
    assert st["registered_cap_ratio"] == 0.35
    assert st["registered_cap_reached"] is True
    assert st["registered_used_pct"] == 35.0
    assert set(st["locked_tiers"]) == {"alaz", "kun"}
    assert st["lock_messages"]["alaz"] == LOCK_MSG_BUSY_ALAZ
    assert st["lock_messages"]["kun"] == LOCK_MSG_BUSY_KUN

    # release_turn frees 1 slot cleanly
    engine.release_turn("bob", "kun", day)
    reopened = engine.evaluate("carol", "kun", now=51.0)
    assert reopened.allowed is True and reopened.remaining == 1


def test_app03_main_py_routes_and_frontend_svg_lock_ui():
    main_src = (GOKBORU_DIR / "app" / "main.py").read_text(encoding="utf-8")
    assert 'if not account and tier == "kun":' in main_src
    assert LOCK_MSG_GUEST_KUN in main_src
    assert "decision.lock_message" in main_src
    assert '@api.get("/api/quota/status")' in main_src

    index_html = (STATIC / "index.html").read_text(encoding="utf-8")
    mode_js = (STATIC / "mode_switcher_v3.js").read_text(encoding="utf-8")
    glass_js = (STATIC / "glass_ui_v4.js").read_text(encoding="utf-8")
    glass_css = (STATIC / "glass_v4.css").read_text(encoding="utf-8")

    # Zero raw lock emoji in lock UI; require monochrome 1.75px SVG
    for content in (mode_js, glass_css):
        assert "🔒" not in content
    assert 'stroke-width="1.75"' in index_html
    assert 'stroke-width="1.75"' in mode_js
    assert 'stroke-width="1.75"' in glass_js
    assert "stroke-width: 1.75" in glass_css
    assert ".gb-tier-lock-slot" in glass_css
    assert ".gb-tier-lock-msg" in glass_css
    assert LOCK_MSG_GUEST_KUN in mode_js
    assert LOCK_MSG_BUSY_ALAZ in mode_js
    assert LOCK_MSG_BUSY_KUN in mode_js
    assert "applyQuotaStatus" in glass_js

    # Execute mode_switcher_v3.js quota lock logic in Node VM
    payload = {
        "policy": "d5",
        "locked_tiers": ["alaz", "kun"],
        "lock_messages": {"alaz": LOCK_MSG_BUSY_ALAZ, "kun": LOCK_MSG_BUSY_KUN},
        "tiers": {
            "yalin": {"locked": False, "lock_message": ""},
            "alaz": {"locked": True, "lock_message": LOCK_MSG_BUSY_ALAZ},
            "kun": {"locked": True, "lock_message": LOCK_MSG_BUSY_KUN},
        },
    }
    script = r"""
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const src = fs.readFileSync(process.argv[1], 'utf8');
const payload = JSON.parse(process.argv[2]);

function makeEl() {
  const attrs = {};
  const classes = new Set(['hidden']);
  return {
    innerHTML: '',
    textContent: '',
    attrs,
    classList: {
      add: (c) => classes.add(c),
      remove: (c) => classes.delete(c),
      toggle: (c, force) => {
        const next = force === undefined ? !classes.has(c) : Boolean(force);
        if (next) classes.add(c); else classes.delete(c);
        return next;
      },
      contains: (c) => classes.has(c),
    },
    setAttribute: (k, v) => { attrs[k] = String(v); },
    getAttribute: (k) => attrs[k],
    querySelector: () => null,
  };
}
const els = {};
for (const t of ['yalin', 'alaz', 'kun']) {
  els['tierOption_' + t] = makeEl();
  els['tierLock_' + t] = makeEl();
  els['tierLockMsg_' + t] = makeEl();
}
const state = { tier: 'kun' };
const windowObj = {
  state,
  setTier: (t) => { state.tier = t; },
  fetch: null,
};
const ctx = vm.createContext({
  window: windowObj,
  document: {
    readyState: 'loading',
    addEventListener: () => {},
    getElementById: (id) => els[id] || null,
    querySelectorAll: () => [],
  },
  localStorage: { getItem: () => null, setItem: () => {} },
});
vm.runInContext(src, ctx);
windowObj.GokboruModeV3.applyQuotaStatus(payload);

assert.equal(state.tier, 'yalin');
assert.equal(els.tierOption_yalin.getAttribute('data-locked'), 'false');
assert.equal(els.tierOption_alaz.getAttribute('data-locked'), 'true');
assert.equal(els.tierOption_kun.getAttribute('data-locked'), 'true');
assert.ok(!els.tierLock_alaz.classList.contains('hidden'));
assert.ok(els.tierLock_alaz.innerHTML.includes('stroke-width="1.75"'));
assert.ok(!els.tierLock_alaz.innerHTML.includes('🔒'));
assert.equal(els.tierLockMsg_alaz.textContent, payload.lock_messages.alaz);
assert.equal(els.tierLockMsg_kun.textContent, payload.lock_messages.kun);
console.log('QUOTA_UI_OK');
"""
    proc = subprocess.run(
        ["node", "-e", script, str(STATIC / "mode_switcher_v3.js"), json.dumps(payload)],
        text=True,
        capture_output=True,
        check=True,
        timeout=30,
    )
    assert proc.stdout.strip() == "QUOTA_UI_OK"
