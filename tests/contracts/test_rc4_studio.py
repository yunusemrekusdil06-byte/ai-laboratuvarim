"""RC4-STUDIO contracts: fail-closed Canvas Markdown, separate Academic Dialog, stale race, guest RBAC, and no-write opening."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "gokboru/static"


def run_node(script, *args):
    return subprocess.run(
        ["node", "-e", script, *map(str, args)],
        text=True,
        capture_output=True,
        check=True,
        timeout=30,
    ).stdout


def test_rc4_studio_shared_sanitizer_fails_closed():
    script = r"""
const assert = require('node:assert/strict');
const studio = require(process.argv[1]);
const payload = '<script>alert(1)</script><img src=x onerror="evil()"><a href="javascript:evil()">x</a>\nline';
const expectedFallback = studio.escapeHtml(payload).replace(/\n/g, '<br>');
assert.ok(!expectedFallback.includes('<script'));
assert.ok(!expectedFallback.includes('<img'));
assert.ok(expectedFallback.includes('&lt;script&gt;'));

// Missing marked and DOMPurify
assert.equal(studio.renderSafeMarkdownHtml(payload, { window: {} }), expectedFallback);
// marked present, DOMPurify missing
assert.equal(studio.renderSafeMarkdownHtml(payload, {
  window: { marked: { parse: () => '<script>boom()</script>' } }
}), expectedFallback);
// DOMPurify unsupported / throwing / non-string
for (const bad of [
  { isSupported: false, sanitize: x => x },
  { isSupported: true, sanitize: () => { throw new Error('boom'); } },
  { isSupported: true, sanitize: () => 123 },
]) {
  assert.equal(studio.renderSafeMarkdownHtml(payload, {
    window: { marked: { parse: () => '<img src=x onerror=1>' }, DOMPurify: bad }
  }), expectedFallback);
}
// Supported DOMPurify receives FORBID_TAGS and returns sanitized output
let receivedOpts = null;
const clean = studio.renderSafeMarkdownHtml('**ok**', {
  window: {
    marked: { parse: () => '<strong>ok</strong>' },
    DOMPurify: {
      isSupported: true,
      sanitize: (html, opts) => { receivedOpts = opts; return html; }
    }
  }
});
assert.equal(clean, '<strong>ok</strong>');
assert.ok(receivedOpts && Array.isArray(receivedOpts.FORBID_TAGS));
assert.ok(receivedOpts.FORBID_TAGS.includes('script'));

// RBAC helper
assert.equal(studio.canAccessAcademicTab('notes', false), true);
assert.equal(studio.canAccessAcademicTab('reports', false), true);
assert.equal(studio.canAccessAcademicTab('selfcode', false), false);
assert.equal(studio.canAccessAcademicTab('beta', false), false);
assert.equal(studio.canAccessAcademicTab('selfcode', true), true);
assert.equal(studio.canAccessAcademicTab('beta', true), true);
assert.equal(studio.canAccessAcademicTab('unknown', true), false);

// Request sequence guard
const guard = studio.createRequestGuard();
const s1 = guard.next();
const s2 = guard.next();
assert.equal(guard.isLatest(s1), false);
assert.equal(guard.isLatest(s2), true);
console.log('STUDIO_CORE_OK');
"""
    assert run_node(script, STATIC / "studio.js").strip() == "STUDIO_CORE_OK"


def test_rc4_canvas_markdown_fails_closed_and_shares_studio_boundary():
    script = r"""
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const studio = require(process.argv[1]);
const canvasSrc = fs.readFileSync(process.argv[2], 'utf8');
const idxHtml = fs.readFileSync(process.argv[3], 'utf8');

// Extract renderEditorialPreviewHtml from canvas_cards_v4.js
const start = canvasSrc.indexOf('  function renderEditorialPreviewHtml(');
const stop = canvasSrc.indexOf('  async function openPdfCanvas(', start);
assert.ok(start >= 0 && stop > start);
const fnSrc = canvasSrc.slice(start, stop);

const xss = '<script>probe()</script><img src=x onerror="probe()">';
const ctx = vm.createContext({
  window: {
    GokboruStudio: studio,
    marked: { parse: () => xss },
    // DOMPurify deliberately missing
  },
  esc: studio.escapeHtml,
});
vm.runInContext(fnSrc, ctx);
const out = ctx.renderEditorialPreviewHtml('Başlık', 'Alt', xss);
assert.ok(!out.includes('<script>'));
assert.ok(!out.includes('<img src=x'));
assert.ok(out.includes('&lt;script&gt;'));

// Without GokboruStudio AND without DOMPurify, still fails closed
const ctx2 = vm.createContext({
  window: { marked: { parse: () => xss } },
  esc: studio.escapeHtml,
});
vm.runInContext(fnSrc, ctx2);
const out2 = ctx2.renderEditorialPreviewHtml('Başlık', 'Alt', xss);
assert.ok(!out2.includes('<script>'));
assert.ok(out2.includes('&lt;script&gt;'));

// index.html delegates to GokboruStudio.renderSafeMarkdownHtml
assert.ok(idxHtml.includes('studio.renderSafeMarkdownHtml(source, { window })'));
console.log('CANVAS_FAIL_CLOSED_OK');
"""
    assert run_node(
        script,
        STATIC / "studio.js",
        STATIC / "canvas_cards_v4.js",
        STATIC / "index.html",
    ).strip() == "CANVAS_FAIL_CLOSED_OK"


def test_rc4_academic_dialog_separation_rbac_and_no_write_open():
    index_html = (STATIC / "index.html").read_text(encoding="utf-8")
    glass_js = (STATIC / "glass_ui_v4.js").read_text(encoding="utf-8")
    glass_css = (STATIC / "glass_v4.css").read_text(encoding="utf-8")

    # Separate dialog with proper ARIA roles
    assert 'ov.id = "gbAcademicDialog"' in glass_js
    assert 'ov.setAttribute("role", "dialog")' in glass_js
    assert 'ov.setAttribute("aria-modal", "true")' in glass_js
    assert "openAcademicWorkspace" in glass_js
    assert "closeAcademicWorkspace" in glass_js
    assert ".gb-academic-overlay" in glass_css
    assert ".gb-academic-panel" in glass_css

    # Opening Academic Dialog does not touch devPanelOpen
    acad_start = glass_js.index("function openAcademicWorkspace(")
    acad_end = glass_js.index("// Override legacy global openers", acad_start)
    acad_code = "\n".join(
        line for line in glass_js[acad_start:acad_end].splitlines()
        if not line.strip().startswith("//")
    )
    assert "devPanelOpen" not in acad_code
    assert "setRightDevPanelOpen" not in acad_code

    # index.html openWorkspace routes to openAcademicWorkspace and has no auto POST /api/notebooks
    ws_start = index_html.index("function openWorkspace(")
    ws_end = index_html.index("async function renderAdminBetaReport(", ws_start)
    ws_block = index_html[ws_start:ws_end]
    assert "openAcademicWorkspace(tab)" in ws_block
    assert "workspaceRequestSeq" in ws_block
    assert "method: 'POST'" not in ws_block.split("else if (state.workspaceTab === 'brier')")[0]


def test_rc4_workspace_reports_stale_race_and_guest_rbac():
    script = r"""
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const studio = require(process.argv[1]);
const reportsSrc = fs.readFileSync(process.argv[2], 'utf8');

const resolvers = [];
const elements = {};
function makeEl(id) {
  const el = {
    id,
    innerHTML: '',
    className: '',
    value: '',
    classList: { contains: () => false },
    querySelector: (sel) => {
      if (sel.startsWith('#')) {
        const key = sel.slice(1);
        if (!elements[key]) elements[key] = makeEl(key);
        return elements[key];
      }
      return null;
    },
    insertAdjacentElement: () => {},
  };
  return el;
}
elements.gbAcademicContent = makeEl('gbAcademicContent');
elements.wsReportsList = makeEl('wsReportsList');

const windowObj = {
  GokboruStudio: studio,
  gbEsc: studio.escapeHtml,
  getActiveProfileMeta: () => ({ is_admin: false }),
  switchWorkspaceTab: () => 'orig',
  renderWorkspaceTab: () => 'orig',
};
const ctx = vm.createContext({
  window: windowObj,
  state: { workspaceTab: 'reports' },
  document: {
    readyState: 'complete',
    addEventListener: () => {},
    getElementById: (id) => elements[id] || null,
    createElement: () => makeEl('tmp'),
  },
  fetch: () => new Promise((resolve) => resolvers.push(resolve)),
});
vm.runInContext(reportsSrc, ctx);

(async () => {
  // Guest RBAC blocks admin-only tabs
  assert.equal(windowObj.switchWorkspaceTab('selfcode'), false);
  assert.equal(windowObj.switchWorkspaceTab('beta'), false);

  // Stale race: req1 resolves after req2; req1 must NOT overwrite req2 output
  const p1 = windowObj.renderReportsWorkspaceTab(elements.gbAcademicContent);
  const p2 = windowObj.renderReportsWorkspaceTab(elements.gbAcademicContent);
  assert.equal(resolvers.length, 2);

  resolvers[1]({ json: async () => ({ reports: [{ filename: 'NEW.pdf', size_bytes: 2048, updated_at: '2026-12-28T00:00', download_url: '/new' }] }) });
  await p2;
  assert.ok(elements.wsReportsList.innerHTML.includes('NEW.pdf'));

  resolvers[0]({ json: async () => ({ reports: [{ filename: 'STALE.pdf', size_bytes: 1024, updated_at: '2026-12-27T00:00', download_url: '/stale' }] }) });
  await p1;
  assert.ok(elements.wsReportsList.innerHTML.includes('NEW.pdf'));
  assert.ok(!elements.wsReportsList.innerHTML.includes('STALE.pdf'));
  console.log('REPORTS_RACE_RBAC_OK');
})();
"""
    assert run_node(script, STATIC / "studio.js", STATIC / "workspace_reports.js").strip() == "REPORTS_RACE_RBAC_OK"
