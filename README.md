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
