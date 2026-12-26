# DocuMind
AI-powered document intelligence and knowledge retrieval platform.

**v1.0 RC.5 — live private neural RAG and cinematic frontend.** The existing Vercel frontend and Render API use Neon PostgreSQL for accounts, sessions, documents, passages and history. The guest demo performs bounded read-only retrieval over a single fictional document in the browser; the private workspace remains authenticated. Connection recovery validates each checked-out PostgreSQL connection and retries transient auth transactions once, safely handling a lost commit acknowledgement. Core hosted RC.5 is live; remaining release acceptance checks are documented below.

- Frontend: https://documind-app-v2.vercel.app/
- API: https://documind-api-cyx4.onrender.com/health
- [Current production correction and acceptance runbook](docs/production_correction.md)
- [Historical v1.0 RC architecture and test evidence](docs/phase10_rc.md)

## RC.5 — public neural RAG verified

Real offline NumPy MiniLM inference, verified pinned weights, owner-scoped pgvector backfill, exact cosine and reciprocal rank fusion (RRF) are implemented. Hosted Render/Neon canary and real desktop preview verified persistent normalized 384-dimensional vectors, semantic and hybrid retrieval, grounded Groq citations, insufficient evidence, account separation and restart persistence. All users retain keyword retrieval, and per-document semantic indexing must complete before semantic/hybrid search. Public neural access is enabled and the canonical desktop browser verified both semantic and hybrid Groq answers with clickable citations. Authenticated mobile, live WebGL rendering, post-fix natural cold-start recovery and current browser re-login still require acceptance; see the release evidence. Read [measured results and controlled rollout](docs/rc5_offline_neural.md); keyword retrieval remains the production fallback. Weights are not in Git.

## Phase 7 — measured evaluation

Read [verified results and résumé bullet options](docs/phase7_results.md), [security audit](docs/phase7_audit.md), and [raw evaluation evidence](evals/phase7_workspace.json). Historical synthetic evaluation fixtures remain in the repository, separate from production. Private data is uncached. No live LLM accuracy or production performance claims.

## Launch the real workspace

For local multi-account signup/login (loopback-only), follow the steps below.

Use two PowerShell terminals. In terminal 1 (from the backend directory, after creating the Python environment and installing requirements below):

```powershell
$env:DOCUMIND_AUTH_MODE="accounts"
python -m uvicorn app.workspace_api:app --host 127.0.0.1 --port 8000
```

Terminal 2 (from the frontend directory):

```powershell
$env:NEXT_TELEMETRY_DISABLED="1"
npm ci
npm run dev -- --hostname 127.0.0.1
```

Open http://localhost:3000 and create a local development account. No cloud resource or API key is needed for local retrieval. Do not bind either server to a public interface. The API enforces private auth, with separate sample and private stores, document quotas and process-local request limiting.

Optional Supabase development auth: set backend DOCUMIND_AUTH_MODE=supabase, SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY; set matching NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY in frontend .env.local before building. Sign in using an existing user in a dedicated DocuMind project. The backend checks tokens using the configured Auth endpoint, derives user UUID and uses separate local storage. Hosted Storage/database, signup, and durable session management are deferred. Do not use an unrelated Supabase project.

## Development (earlier CLI and health checks)
Target Python 3.11 (CPU), Node.js LTS (Next.js frontend from Phase 6).
From `backend/`, on Windows PowerShell:
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Visit http://127.0.0.1:8000/health and /docs. Install `requirements-dev.txt` and run `python -m pytest -q` for the full test suite. Dependency inputs and platform-aware pinned requirements are included.
No credentials are needed for this phase. Copy only the env templates when configuration becomes necessary. Never commit real .env files.

## Local document library (Phase 2)
From `backend/` after installing requirements:
```powershell
python -m app.ingestion.cli add "C:\path\to\document.pdf"
python -m app.ingestion.cli list
python -m app.ingestion.cli get DOCUMENT_UUID
python -m app.ingestion.cli chunks DOCUMENT_UUID
python -m app.ingestion.cli --chunk-tokens 160 --overlap-tokens 24 reprocess DOCUMENT_UUID
python -m app.ingestion.cli delete DOCUMENT_UUID
```
Replace DOCUMENT_UUID with the actual returned ID. Optional `--db` before the command selects a different local database. The default local SQLite DB is `backend/data/documind.sqlite` when run from backend; ignored by Git. CLI errors return nonzero; parser failures persist error_code and failed status. Do not expose this local-only store over the network, or use it for sensitive/untrusted documents on Windows before stronger isolation. The Phase 6 workspace API is separate from the earlier CLI store.

Reproduce the synthetic fixture measurements: `python -m tests.measure_ingestion`.
See [ingestion details](docs/ingestion.md) for metadata semantics, limits, security and limitations.

## Embeddings and local vector search (Phase 3)
From backend after installing pinned requirements:
```powershell
python -m app.embeddings.cli download
python -m app.embeddings.cli index DOCUMENT_UUID
python -m app.embeddings.cli similarity "What do the notes say about temperature?"
```
The command downloads a hash-verified pinned INT8 graph once (~23 MB); weights are not bundled. If the CPU cannot run the AVX2 graph, download and use `--variant fp32` before the subcommand. Use the same variant for indexing and query. Model weights are ignored by Git.
See [vector design, benchmarks and hosted setup](docs/embeddings.md). All cloud writes are opt-in to a dedicated authorized project. No existing project was altered.

## Retrieval (Phase 4)
From backend:
```powershell
python -m app.retrieval.cli "What do the notes say about temperature?"
python -m app.retrieval.cli "sensor calibration" --strategy keyword
python -m app.retrieval.cli "sensor calibration" --strategy hybrid --top-k 5 --context-budget 800
python -m app.retrieval.reranker
python -m app.retrieval.cli "sensor calibration" --strategy rerank --candidates 12
```
Default auto chooses dense (empirically selected) when weights exist and reports keyword fallback if local embedding assets are unavailable. Explicit strategy does not silently fall back. Filter by repeated --document-id, --mime, --page or --section. Index documents first for dense; keyword uses ready text even without vectors. See [retrieval evaluation](docs/retrieval.md). Reranker is optional; not loaded by default.
Reproduce benchmark: install dev requirements, download pinned embedding and reranker assets, then `python -m tests.evaluate_retrieval` from backend. Use --without-reranker only if assets unavailable.

## Grounded generation (Phase 5)
From backend:
```powershell
python -m app.generation.cli "How often is water temperature measured?"
python -m app.generation.cli "Summarize the excerpts" --mode summary --document-id DOCUMENT_UUID
python -m app.generation.cli "How often?" --history "water temperature"
```
Offline mode uses actual BM25 retrieval without ONNX or external calls and returns sources only. For a dedicated authorized Groq account, configure GROQ_API_KEY privately in your terminal and pass --online (sends only selected excerpts and user question/history to Groq). Never send a key in chat or commit it. Default model openai/gpt-oss-20b; verify account availability/free limits. Dense/hybrid available explicitly when offline model regression is cleared. Read [generation details](docs/generation.md).
### Preview
Open `preview/DocuMind_Preview.html` in any browser; 3 interactive sample questions precomputed from actual offline retrieval. No arbitrary live search or Groq generation in this snapshot. Rebuild from backend: `python -m tests.build_phase5_preview`. The current Next.js app replaces that earlier preview for live local retrieval.

## Design documents
- [Architecture & resource constraints](docs/architecture.md)
- [Database design](docs/database.md)
- [API contract](docs/api.md)
- [Security model](docs/security.md)
- [Roadmap](docs/roadmap.md)
- [Project status](PROJECT_STATUS.md)

## Repository layout
backend/ — FastAPI and tests; frontend/ — reserved for Next.js, Tailwind, shadcn/ui; supabase/ — reserved for tested database migrations, storage and RLS; evals/ — benchmark datasets, scripts and reports.

### RC.4 guest demonstration and hosted configuration

- Frontend: `https://documind-app-v2.vercel.app`; backend: `https://documind-api-cyx4.onrender.com`.
- The `/demo` route runs bounded keyword matching over one fictional Markdown-style project brief in the browser. It needs no signup, stores no user questions or uploads, makes no AI provider or database request, and labels exact cited excerpts as retrieval-only. Production backend demo endpoints remain disabled, so demo cannot access private records.
- Hosting: Render uses `DOCUMIND_ENABLE_HOSTED`, `DOCUMIND_DATABASE_URL`, `DOCUMIND_ENABLE_GROQ`, `GROQ_API_KEY`, `PYTHON_VERSION`; Vercel uses optional `DOCUMIND_BACKEND_URL` (the verified production Render URL is the default on Vercel). Never commit real values. `DOCUMIND_ENABLE_NEURAL` is intentionally not enabled. `DOCUMIND_AUTH_MODE=accounts` selects local development authentication.
- Run the lean local backend from `backend/`: create/activate a venv, install `requirements-public.txt`, set `DOCUMIND_AUTH_MODE=accounts`, then `python -m uvicorn app.workspace_api:app --host 127.0.0.1 --port 8000`. From `frontend/`, run `npm ci`, then `npm run dev`. Frontend tests: `node --test tests/release-rc4.test.mjs`; production build: `npm run build`.
- Password reset email delivery, email ownership verification, support/contact address and account-deletion process are not implemented. See `/privacy` and `/terms` for the project's current data practices and owner TODOs.
- 26 Dec 2026 production review: direct Render health first returned HTTP 502 with `x-render-routing: no-deploy`; runtime logs recorded the prior shutdown and new startup, then direct Render and canonical Vercel `/api/config` returned HTTP 200, hosted accounts + opt-in Groq. The old Vercel URL returned deployment-not-found. No paid service or keepalive added.


## RC.5 final acceptance follow-up — 2026-12-26

**Status: core production release remains live; final browser acceptance and portfolio publication are not signed off.** No code, design, infrastructure, account or document changes were made during this follow-up.

- Fresh local regression against the existing RC.5 source and pinned offline model: **83 passed, 2 skipped** (direct socket PostgreSQL and legacy ONNX reranker unavailable/not used; embedded pgvector integration ran), 2 dependency deprecation warnings, 40.59 s. Frontend: **4 passed, 0 failed**, TypeScript typecheck and Next.js optimized production build passed.
- Canonical desktop rendered at 1348 CSS px; document scrollWidth 1348 px, no page-width overflow on landing. Source-evidence stage selection changed the actual accessible stage state. Theme changed dark to light and remained light after full page reload. Signup showed bounded 85-second readiness and subsequently rendered its account form. Browser reported Three.js context creation errors specifically identifying disabled GL vendor/renderer; the interactive 2D fallback rendered, with zero canvas elements. Browser extension console errors are separate from application logs. WebGL rendering and real GSAP motion, mobile responsiveness, reduced-motion and low-power behavior not certified.
- One direct backend health request returned HTTP 200 in 3.980 s and canonical frontend /api/config returned HTTP 200 in 4.441 s (client-observed, not p95, not a measured cold-start). Configuration: accounts, private configured, PostgreSQL, keyword/dense/hybrid, explicit opt-in Groq, private sample disabled. No forced suspension, keepalive, or paid upgrades. Natural idle recovery not established.
- Local browser automation launch failed because /usr/lib/chromium/chromium is missing; the available remote browser exposes no viewport-resize operation. Fresh synthetic signup requires user-managed credential creation; no real credentials were entered and no synthetic records were created this follow-up. RC.5 previous hosted desktop/canary evidence remains valid for private signup, indexing, retrieval, Groq cited answers, abstention, reload/redeploy document/history persistence, isolation, logout, vector cleanup. Older RC.3/RC.4 API re-login/expiry/recovery evidence is historical and is not substituted for RC.5 browser re-login. Mandatory 360/390/430px authenticated browser tests and latest logout/re-login remain unverified.
- Existing four private Library artifacts re-materialized and checked without regeneration: 84-page masterclass, 6-page metrics report (text extraction and first-page render successful), 159-entry learning ZIP including 120 + 20 interview questions, 9-entry screenshots ZIP (both CRC tests passed). Metrics remain the existing 20-question/12-document/36-passage synthetic holdout; sampled hosted workload memory 87.02 MiB, not absolute peak.
- No new application defect demonstrated. WebGL absence is an environment limitation with visible functioning fallback; earlier signup failures from cold Render/closed PostgreSQL connections were addressed in earlier releases, with natural post-fix cold/reconnect not independently repeated. Password recovery, email verification and self-service account deletion remain unimplemented. Existing 12-character password minimum, session, owner, consent and quota controls unchanged. Portfolio intentionally **not modified or deployed** pending manual acceptance; no résumé/other-project change, no additional hosting costs incurred.

### Manual final acceptance gate

1. In Chrome DevTools device toolbar set Responsive width to 360, then 390 and 430 CSS px; repeat desktop. Use a disposable test account with a unique 12+ character password (never share it). Confirm empty private library, full reload, upload a fictional TXT/Markdown document, check extracted passages, build all semantic vectors.
2. Ask a literal and paraphrased question in keyword, semantic and hybrid; enable Groq only when intended, check the actual answer and click S1 to inspect exact supporting evidence. Ask an unsupported question and confirm abstention. Check nav, library, chat, inspector, keyboard focus, theme persistence and no horizontal page overflow at all widths. Sign out, sign in again, reload and confirm document/history persist; delete the document and verify no stale sources. Second isolated disposable account must have an empty library and cannot access the first owner's private content. Clean up only explicitly identified test accounts.
3. On a GPU-capable device check the live WebGL canvas responds to stage controls, scroll reveal/progress, reduced-motion settings, and fallback on a low-power or WebGL-unavailable device. Review console for unexpected app errors and layout overflow. Separately observe natural Render/Neon idle recovery without artificially suspending or keeping infrastructure awake.
4. Report each gate pass/fail and any screenshots/errors without credentials. Only after mandatory production acceptance, publish the existing portfolio card with honest synthetic metrics and genuine screenshots.


## Final targeted RC.5 corrections — 2026-12-26

Independent production review supplied by the owner reports five passing core checks: real signup/empty workspace; upload, extraction/index and keyword/dense/hybrid retrieval; opt-in Groq citations/abstention; actual browser logout/login/full-reload persistence; and document deletion with zero matching passages. Mobile (360/390/430px) was not tested; graphics motion was partial. This is user-provided independent evidence, not a new run by this agent.

The targeted frontend changes correct the privacy policy (server-side genuine MiniLM, account-scoped pgvector, opt-in Groq, all-history deletion), set the supplied public contact in `frontend/lib/site-config.ts`, preserve the honest unavailable-password-recovery notice, clarify readiness copy without changing the bounded 85-second retry window, make short-height navigation independently scrollable, replace native document-delete confirm with a labelled modal and clear local history immediately after successful deletion, retain retrieval preference with unavailable modes visible/disabled, reset Groq opt-in per submission, and make graphics respond to preference changes and check WebGL context before renderer creation. Existing Three.js/GSAP visual identity and backend are preserved. Workspace title is set by route metadata; branded 404 sets title in the browser. Landing redundant links removed. The existing backend intentionally deletes all owner-scoped saved history on document deletion; no database schema or server changes. No email provider, reset token flow, or paid services were introduced; recovery remains explicitly unavailable.

Fresh local validation: 83 backend passed, 2 skipped (57.04 s); 7 frontend tests passed, TypeScript and optimized Next build passed. Frontend tests include retrieval preference fallback/storage and reduced-motion/data-saver/low-power decision policy, not actual mobile viewports or modal keyboard interaction. No new production synthetic records created. Production deployment and final authenticated browser/mobile/GPU checks still require confirmation. Do not certify new cold-start timing or GPU/frame performance. Preserve existing synthetic benchmark metrics and four private learning deliverables; this section is the corrective supplement. Portfolio remains gated until the required mobile and final acceptance evidence is available.

### Live corrective smoke verification

The canonical frontend served the corrected privacy (server-side CPU embeddings and real neural modes, public contact, history deletion), Terms and recovery disclosure, with HTTP 200. Desktop landing had exactly one Get started CTA, width 1348px and scrollWidth 1348px. Source evidence stage switched successfully with the no-WebGL 2D illustration, and no app-origin error was returned in the sampled browser console. The canonical /demo displayed fictional read-only exact excerpts with explicit no Groq transmission. GPU motion and mobile widths remain unverified.

Initial live /api/config returned HTTP 503; one ordinary direct backend health request subsequently returned HTTP 200 (3.568 s), then canonical /api/config returned HTTP 200 (3.733 s) with hosted accounts, PostgreSQL, keyword/dense/hybrid and opt-in Groq. These are observed client request times, not a measured total cold-start duration; no server/config changes, forced suspension, or ongoing keepalive. Frontend code commit `28f447958fea2481f5c00b05d8516974adac3bfb` is confirmed by the corrected content at the canonical URL; the deployment API did not expose a matching deployment ID in the available account scope. Backend code remains the previously verified deployed RC.5 service; no backend redeploy required.

The independent review's five authenticated passes are preserved. Fresh post-correction authentication/upload/ask/delete/modal interaction and 360/390/430px rendering remain unverified; local Chromium binary is missing and cloud browser does not expose exact viewport resize/manual test credential entry is required. Portfolio integration remains withheld as explicitly gated on mandatory acceptance. Learning artifacts remain private and unchanged; the corrective notes above are the supplement. ₹0 additional resources.


### RC.5 final closure — 26 December 2026

Owner accepts the independent production smoke tests for authentication, neural indexing, semantic/hybrid retrieval, grounded Groq citations, abstention, session persistence, deletion dialog and retrieval preference persistence. Final targeted frontend corrections: explicit no-match text, separate retrieved excerpts from generated-answer citation evidence, and pin sign-out outside the scrollable navigation. No backend, database, rendering policy or infrastructure changes. Focused frontend tests: 9 passed, 0 failed; TypeScript and Next.js production build passed. Earlier backend regression: 83 passed, 2 skipped; not rerun for this frontend-only patch. The fresh authenticated short-height interaction, mobile 360/390/430px, GPU rendering/performance, and natural service suspension recovery remain unverified. The owner explicitly authorizes portfolio publication despite these manual checks. Password recovery, email verification and self-service account deletion remain unavailable. Existing four private deliverables preserved; no paid resources or new features.

Final production verification: canonical /demo rendered the new “No matching passages found. Try another question.” message after an unrelated query in the actual browser. Frontend fix commit `568afd91332a1276184d35bd53d6320144dd6d25`. Portfolio commit `44a08471f511a6fa2b55bac41316c4441ae232f5` published to https://aman-prasad-bari-portfolio.vercel.app/; verified the live RC.5 card, all four labelled synthetic metrics, 15 stack tags, current project links, seven project cards, and both genuine 1348×926 production JPEGs (main card image loaded). This supersedes the earlier portfolio-publication gate by explicit owner authorization. Post-patch authenticated abstention/sign-out geometry remain unit/source-verified but not freshly browser-verified. Existing four private artifacts remain unchanged; both PDFs open (84 and 6 pages) and both ZIP integrity tests pass. No paid resources created. Project closed under accepted limitations.
