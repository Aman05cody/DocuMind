# Phase 8 continuation — version 0.9.0
## Architecture and deployment gates
- Real local multi-account mode: SQLite accounts database, scrypt password hashing with unique 16-byte salts, SHA-256 of random 256-bit session tokens, 12-hour expiry, revocable logout. No email ownership verification, MFA, password reset or production session-cookie service. Use loopback only. Existing local token mode and Supabase adapter remain.
- Each owner UUID maps to a distinct SQLite document database: original bytes, deterministic chunks, optional existing vector schema, and history. Foreign-key cascade and history invalidation on deletion/reprocess. Process-local quotas, single process, no cloud durability, no encryption at rest beyond host OS controls.
- Local opt-in generation: set DOCUMIND_ENABLE_GROQ=1 with an authorized GROQ_API_KEY in the server process. Each question requires explicit disclosure/consent to send selected excerpts, question, doc names and optionally previous questions to Groq. Unchecked => retrieval only. Public sample never calls provider. Strict JSON quotes checked against evidence; not semantic entailment.
- Follow-up pulls up to three prior QA questions from the same owner's history, with identical document filter, and only when requested. Search remains BM25. No ONNX execution or unexpected network calls; historical neural results retained but never claimed current. The existing parser uses pypdf and bounded DOCX XML, not OCR.
- Original downloads are attachment-only with ownership enforced; UI uses a Blob and a Bearer header. Local web upload displays actual XHR byte progress followed by extraction/indexing status. Status is not a durable background job.
- Neon free plan is a candidate for dedicated pgvector storage (official plans: https://neon.com/docs/introduction/plans; https://neon.com/docs/extensions/pgvector). Requires separately authorized account/project, TLS role, migration, budgeted original bytes and verified persistence. No such account or database provisioned. Render free PostgreSQL expires after 30 days and local filesystem is ephemeral; neither is suitable as durable private storage. Both existing Supabase projects untouched.
- Vercel frontend manually created by user: https://frontend-gilt-eight-34.vercel.app/ . Initial root HTTP 200, API requests and Render /health 502. After redeploy, verified health/config/documents/ask HTTP 200, private documents HTTP 403. Desktop live browser verified 12 documents, 36 chunks, keyword query greenhouse irrigation and exact S1 source inspector. One natural-language sample (lake temperatures) returned no matching passages. Hosted frontend revision not independently confirmed; the public flow is retrieval-only.
- Render existing service: https://documind-api-cyx4.onrender.com (Free Singapore), no second service. Public-only gate stays in place. Optional same-origin static export script for local test/future host fallback; separate Vercel app is preferred.
## Reproduce
PowerShell terminal 1 (backend directory):
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-public.txt pytest
$env:DOCUMIND_AUTH_MODE="accounts"
python -m uvicorn app.workspace_api:app --host 127.0.0.1 --port 8000
```
Terminal 2 (frontend): npm ci; set NEXT_TELEMETRY_DISABLED=1; npm run dev -- --hostname 127.0.0.1. Open localhost:3000.
For provider validation, privately set GROQ_API_KEY and DOCUMIND_ENABLE_GROQ=1 in backend terminal, restart, choose a synthetic document and opt in. No real API success claimed.
Vercel manual import: repository Aman05cody/DocuMind, root frontend, Next.js, Hobby, DOCUMIND_BACKEND_URL=https://documind-api-cyx4.onrender.com, NEXT_TELEMETRY_DISABLED=1, no provider keys. Redeploy after latest commit if not auto-linked.
## Tests
Python 3.12.16, lean recorded requirements, 61 selected non-neural tests passed in 73.61 s; one external TestClient deprecation warning. New tests: real SQLite signup/login, expiry, revocation, private original-byte downloads, private cross-owner search/detail/delete/download, history and app reconstruction, follow-up, account quota/rate; mock injected provider only, no real Groq. Prior synthetic benchmark (20 answerable held-out, 8 unanswerable, 12 docs/36 chunks): keyword Recall@5 .775, Precision@5 .170, MRR .750; 75/75 source references. Final production build passed after proxy error-message improvement. Static export passed. Local browser binary missing; attempt to obtain official Chromium was denied by network, not bypassed. Reproducible browser script included.

Fresh reproduced synthetic benchmark: 100 paired cached/rebuild queries, Recall@5 .775, Precision@5 .170, MRR .750, exact source references 75/75. Median rebuilt 5.904 ms vs cached 0.256 ms; cached p95 5.004 ms, rebuild p95 77.022 ms; ASGI median 16.214 ms, p95 1079.160 ms on this run. Measurements are machine-specific and serial, not production latency. Raw evidence: evals/phase9_workspace.json.
