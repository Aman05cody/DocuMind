# DocuMind v1.0 release candidate — status
This is not a completed production private RAG release.

## Architecture
Existing Render public demo entry point supports explicit hosted mode: DOCUMIND_ENABLE_HOSTED=1 and DOCUMIND_DATABASE_URL. Without an authorized database or on startup connection failure, the sample stays read-only; no private SQLite fallback on Render. Demo is a rebuildable immutable sample only. Local workspace API still supports SQLite accounts and token development.

Browser → Next.js same-origin route proxy → FastAPI → dedicated PostgreSQL. Browser login receives HttpOnly SameSite=Strict session cookie; FastAPI authenticates incoming Bearer tokens against a persisted digest. Passwords use salted scrypt. Session expiry 12 hours; logout revokes persisted token. Unsafe cookie-based requests reject cross-origin requests. No email verification/reset/MFA. Do not treat the bounded public signup system as enterprise auth.

ER model: dm_users 1:N dm_sessions, dm_documents, dm_history. dm_documents (owner,id) 1:N dm_chunks (owner,document_id). Composite owner keys and parameterized queries on every private operation; deletion cascades chunks and clears potentially stale history. Original bytes stored alongside metadata (not on Render disk). Application scope enforced; no RLS claim. No private database test yet. A bounded 3-connection pool uses verified TLS and no prepared statements with the pooled Neon endpoint. 20 accounts, 12 docs/account, 3 MiB/file, 10 MiB/account original bytes, 150 MiB global original bytes, 1,200 passages/account, 40 history entries/account. Database overhead/version history additional; monitor free quota. PostgreSQL stored files are not end-to-end encrypted.

Ingestion: validate name/type/bytes → write durable processing record → bounded subprocess parsing (no provider/database credentials inherited) → chunk with overlap → store passages atomically and ready status. Failed parsers preserve status, reprocess can recover stale jobs. No OCR, no durable background queue. Keyword index/query is built from scoped ready passages. No current neural/pgvector embedding validation; previously documented neural runtime telemetry block not bypassed.

RAG: retrieve and pack source context, opt-in provider in private scope only, actual Groq calls require key and private provider enablement. Exact citations validated; no entailment claim. Unconfigured/error path is retrieval-only. Follow-up uses up to three prior question strings for matching document selection, never previous model answers. Individual hosted history entries may be renamed/deleted; not full threaded chat.

## Frontend
Landing /, sample /workspace, dedicated /login and /signup, persistent cookie-auth private /workspace?private=1. Real preview, clickable pipeline, dark/light workspace, mobile navigation, document cards/table, multi-document selection, real upload progress, status, source drawer, history and local account controls. Actual local browser screenshots available in release ZIP, not production.

## Neon setup
Neon existing project raspy-mud-21584646, org-frosty-star-46866758 supplied by user. Official CLI installed v9.23.0 but `neon me` reported no credential and no display. User connected Neon plugin, but its actions were not yet exposed in the current execution session at time of report. No project linked by CLI, migration or secret transfer claimed. When authenticated, command from repo root:
```sh
neon init -y --agent codex --org-id org-frosty-star-46866758 --project-id raspy-mud-21584646
```
Do not print or commit secrets. User can configure pooled URI in Render existing service Environment: DOCUMIND_DATABASE_URL (PostgreSQL URI with sslmode=require or verify-full; app enforces full certificate verification), DOCUMIND_ENABLE_HOSTED=1 only after code is deployed and database authorized. Configure GROQ_API_KEY and DOCUMIND_ENABLE_GROQ=1 only for consented provider generation. Do not change Vercel backend URL. Vercel dashboard root frontend, Next.js, Hobby, DOCUMIND_BACKEND_URL=https://documind-api-cyx4.onrender.com. Existing unrelated projects untouched.

Free plan documentation: https://neon.com/docs/introduction/plans and https://neon.com/pricing (1 GB database/project, 100 CU-hours/month and 5 GB monthly network transfer, subject to current terms); https://neon.com/docs/connect/connection-pooling (pooled connection). No billed resources created. Render free may sleep; no uptime guarantees.
## Evidence
61 existing tests passed in 40.32 s; separate 31 tests passed, one real PostgreSQL integration skipped without dedicated DB credential; one external dependency warning in each run. Production Next.js build passed. Actual installed Chromium local test passed landing, sample library, signup, private empty state, upload, keyword citation, logout/login, persistence across browser reload, theme, mobile width. Local test uses SQLite; not hosted. No real Groq call, live neural or live database test. Historical benchmark (keyword Recall@5=.775, Precision@5=.170, MRR=.750; exact references 75/75) retained, not remeasured here.

## Reproduce
Run local backend with DOCUMIND_AUTH_MODE=accounts and lean requirements from backend. Frontend npm ci, npm run dev; DOCUMIND_BACKEND_URL points to backend. Execute tests/test_phase10_postgres.py (real DB test requires explicit DOCUMIND_TEST_DATABASE_URL for separately authorized database). Browser script frontend/tests/phase10_browser.py uses CHROMIUM_PATH and DOCUMIND_BROWSER_URL. Never point the test at unrelated database.
