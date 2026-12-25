---
trigger: model_decision
description: "Apply whenever modifying authentication, Google OAuth, local email/password accounts, Turso database, or Render deployment settings."
---
# Gökbörü Auth, Isolation & Render Deployment Rules

1. **OAuth URL Sanitization:** Always pass `GOOGLE_OAUTH_REDIRECT_URI` through `sanitize_redirect_uri()` in `gokboru/app/google_auth.py` so accidental Markdown link wrappers (`[url](url)`) or stray quotes can never trigger Google `400 invalid_request`.
2. **Account & Memory Isolation:**
   - Google users map to `g_<sha256[:12]>` profiles; Email/Password users (`PBKDF2-HMAC-SHA256`, 120,000 iterations) map to `u_<sha256[:12]>` profiles.
   - Only emails listed in `GOKBORU_ADMIN_EMAILS` receive `is_admin=True` and access to admin panels (`beta`, `selfcode`).
   - Session cookies (`gokboru_session`) must remain HMAC-SHA256 signed, `HttpOnly`, `SameSite=Lax`, and `Secure` when `RENDER` env is set.
3. **Zero-Friction Render Deployment:** Push verified commits directly to `origin deploy/render-live`. Never push untested commits or leave temporary PNG/DB test files untracked in the repository.
