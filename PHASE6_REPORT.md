# Phase 6 report

## Done
App shell with sign-in/registration, sidebar pages (dashboard charts, knowledge base with upload and ask, audits,
findings, risks, actions and approvals, PDF viewer, organisation and users), typed api.ts for new pages,
sign-in required on data APIs, viewer read-only, migration 0008 (organisation table).

## Limits
- Upload shares the Knowledge base page; audit creation and monitor share the Audits page.
- Existing pages keep their own fetch calls and styles; they were not retyped against api.ts.
- One organisation; no per-organisation isolation, login rate limit or password change.
- One JavaScript bundle of about 580 kB (not code-split). PDF preview may not render on some mobile browsers.
- Not run: Docker, PostgreSQL, browser testing, real Gemini.

## Fix: authentication
The first Phase 6 build never attached the bearer token (main.tsx only handled 401), so signed-in pages failed.
Its earlier "build passed" result did not catch this because no browser test was run.
Now all requests go through apiFetch in frontend/src/api.ts. Also restored: system status and Gemini test
(on the Organisation page).
Browser test (Chromium, Vite preview, real backend on SQLite; Qdrant and Gemini not running), viewer and reviewer:
all 8 sidebar pages sent the token; only /health/ready returned 503 (expected there). PDF 200, /auth/me 200 after
refresh, sign-out worked, viewer upload 403, reviewer upload accepted and organisation saved.
Not tested: Docker/nginx, PostgreSQL, document processing, audits with Gemini, approval buttons in the browser.
