# DocuMind workspace (Phase 6)

Next.js App Router, TypeScript, Tailwind CSS 4, Lucide icons and local shadcn-style button primitive. The interface uses a same-origin, allowlisted API proxy. No document content is fabricated by the frontend.

## Run locally

Install dependencies using the checked-in lockfile: `npm ci`. Set `NEXT_TELEMETRY_DISABLED=1` before building. Copy `.env.local.example` to `.env.local` if you need custom settings. Start the FastAPI workspace backend as described in the root README. Run `npm run dev -- --hostname 127.0.0.1`, then visit http://localhost:3000.

The read-only demo has 12 synthetic documents and arbitrary search questions; no cloud keys are needed. Local access token sign-in opens a distinct private SQLite store. In Supabase auth mode, configure public URL/key here and matching backend values. Existing user accounts can sign in with email/password. Auth is validated by Supabase on the server, but document persistence remains local development storage, scoped by verified user UUID. No signup, session refresh UX, production hosted persistence, Groq UI, dense or hybrid controls are enabled in this phase. Do not expose this development server publicly.

Private history is saved locally (latest 40 requests); delete/reprocess clears history to eliminate stale citations. Demo history stays in browser memory. Document processing is synchronous with a bounded upload and visible request/status feedback.

## Reproduce browser smoke check
Use a disposable local backend data path and a test-only token; export that same token in the frontend test terminal. Install Playwright separately (`npm install --no-save --package-lock=false playwright`, then `npx playwright install chromium`). With both servers running at 127.0.0.1:8000 and 127.0.0.1:3000, execute `node tests/smoke.mjs`. The script uploads a synthetic private document; discard the temporary test database afterward. Screenshots are written in smoke-output/.
