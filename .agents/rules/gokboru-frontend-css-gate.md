---
trigger: glob
globs: "gokboru/static/**"
description: "Frontend static Tailwind CSS constraint, cache-busting, JS syntax checks, and UI/UX invariants for Gökbörü."
---
# Gökbörü Frontend & Static CSS Invariants

1. **Static Tailwind Constraint (CRITICAL):** `gokboru/static/vendor_tailwind.css` is pre-compiled static CSS (NOT a JIT CDN). Never introduce uncompiled arbitrary Tailwind utility classes (like `bg-[#123456]` or `max-w-[420px]`) in `index.html` or `static/*.js`. Always define custom styles as semantic classes (e.g., `.gb-*`) inside `gokboru/static/theme_v8.css`.
2. **Mandatory Cache-Busting:** Whenever `theme_v8.css` or any `gokboru/static/*.js` file changes, increment its `?v=N` query parameter in `gokboru/static/index.html` so mobile/tablet browsers drop stale cached assets immediately.
3. **Auth & Navigation UX:** Keep the ChatGPT/Gemini style top-right header login (`#gbHeaderAuthHost` -> `#gbAuthModal`) supporting both Google Sign-In and Email/Password registration/login. Never restore a hardcoded developer account card in the bottom-left sidebar.
4. **Opaque Overlays:** All dropdowns (`#gokboruMentionPluginMenu`) and modals (`#gbAuthModal`, `#gbCodeCanvasModal`) must use opaque dark surfaces (`#0d121d`) and high `z-index` (`>= 9998`) with click-through protection.
5. **JS Verification:** Always run `node --check` on every modified external JS file and all inline `<script>` blocks inside `index.html`, and verify `test_zero_missing_arbitrary_tailwind_classes_across_entire_frontend` passes.
