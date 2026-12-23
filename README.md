# DocuMind
AI-powered document intelligence and knowledge retrieval platform.

**Previous verified production release 0.9.0 — local multi-account document workspace and gated read-only hosted demo.** Next.js UI and authenticated FastAPI workspace endpoints. Keyword retrieval-only mode is active; hosted Supabase persistence and live Groq are not verified.

## v1.0 RC — new landing, authentication and storage adapter

[Release candidate architecture, security, setup and test evidence](docs/phase10_rc.md). Local browser verified signup, upload, retrieval, citations, logout/login and persistent session reload. Hosted private mode is configured on the authorized Neon database and live API readiness is verified. Real hosted signup/upload/isolation/restart integration tests remain pending; generation is retrieval-only until Groq is configured.

## Release

[Phase 8 continuation and verified scope](docs/phase9_completion.md). Public frontend: https://frontend-gilt-eight-34.vercel.app/ (verified live read-only keyword demo). API: https://documind-api-cyx4.onrender.com/health. Local account mode is opt-in via DOCUMIND_AUTH_MODE=accounts; use loopback only. Optional provider calls require server enablement, key and per-question consent. Existing Phase 6 local screenshots in release archive are historical. Latest public desktop browser verified real indexed documents and source inspector.

[Release runbook](docs/release.md) includes the public-only entry point and deployment verification checklist. Hosted private storage and live generation are not claimed.

## Phase 7 — measured evaluation

Read [verified results and résumé bullet options](docs/phase7_results.md), [security audit](docs/phase7_audit.md), and [raw evaluation evidence](evals/phase7_workspace.json). The public demo uses an immutable keyword index; private data is uncached. No live LLM accuracy or production performance claims.

## Launch the real workspace

For multi-account signup/login (loopback-only), follow [the v0.9 runbook](docs/phase9_completion.md). The token mode below remains supported.

Use two PowerShell terminals. In terminal 1 (from the backend directory, after creating the Python environment and installing requirements below):

```powershell
$env:DOCUMIND_AUTH_MODE="local"
$env:DOCUMIND_LOCAL_TOKEN=$(python -c "import secrets; print(secrets.token_urlsafe(32))")
Write-Host $env:DOCUMIND_LOCAL_TOKEN
python -m uvicorn app.workspace_api:app --host 127.0.0.1 --port 8000
```

Terminal 2 (from the frontend directory):

```powershell
$env:NEXT_TELEMETRY_DISABLED="1"
npm ci
npm run dev -- --hostname 127.0.0.1
```

Open http://localhost:3000. Demo is available without credentials; use the token printed in terminal 1 to enter the private workspace. Keep the token private. No cloud resource or API key is needed for local retrieval. Do not bind either server to a public interface. The API enforces private auth, with separate sample and private stores, document quotas and process-local request limiting.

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
