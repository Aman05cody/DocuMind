# DocuMind release runbook
## Two distinct modes
- **Local development:** backend `app.workspace_api:app`; local token or configured dedicated Supabase authentication. The workspace uses local SQLite and supports private uploads. Never expose the development entry point publicly. A separate user-scoped hosted pgvector adapter and SQL migrations exist but are not yet connected to this workspace API.
- **Hosted public demo:** backend `app.public_demo:app`; private endpoints hard-disabled even if credentials are present; 12 synthetic read-only Markdown docs, BM25 retrieval and exact source inspection. No provider call, no neural runtime, no private uploads. The service warms its sample database before readiness; sample data are reconstructible on an ephemeral filesystem. Query and read quotas are process-local and global, not a production SLA.

## Local verification
Python 3.11 from backend/:
```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q tests/test_public_demo.py tests/test_phase7_security.py tests/test_workspace.py tests/test_generation.py tests/test_ingestion.py tests/test_health.py
```
Frontend Node LTS from frontend/: `npm ci`, `npm run build`, `npm run typecheck`. Use `NEXT_TELEMETRY_DISABLED=1`. Do not run neural tests in an environment where runtime telemetry is unapproved. See docs/phase7_results.md for local benchmark.

## Free hosted demo (after source is pushed)
Render: existing authorized workspace, new **Free** web service from DocuMind main, Python runtime, repository root (not backend; needs shared evals), build `pip install -r backend/requirements-public.txt`, start `cd backend && python -m uvicorn app.public_demo:app --host 0.0.0.0 --port $PORT --workers 1`, health path `/health`, environment `PYTHON_VERSION=3.11.11`. Do not configure provider or database keys for the public demo. Confirm shared free usage quota in dashboard; free services may sleep and lose local storage. Do not attach disks or paid plans.
Vercel: import the same repository, framework Next.js, root directory `frontend`, use Hobby personal account only; environment `DOCUMIND_BACKEND_URL` = verified HTTPS service origin; `NEXT_TELEMETRY_DISABLED=1`. Deploy and check the actual deployment URL. No browser service role or provider key.
Use `GET /health`, `GET /api/config`, `GET /api/demo/documents`, `POST /api/demo/ask` with a synthetic question, get returned document and verify exact citation text. Verify private endpoints are 403 even with a supplied token. Test frontend document viewer and source inspector. Record cold-start latencies and CPU/RSS only if actually measured. Do not publish a portfolio link until the actual app works.

## Remaining cloud prerequisites
- Supabase free projects previously in use: SnapClass and RetainIQ; do not pause/delete/reuse either. Obtain a dedicated authorized free project slot first, then verify RLS/storage migration and independent two-user negative tests. Public demo does not need that database.
- If opting into live Groq, set the provider key in a private local or server secret. Never put it in Git, chat, or NEXT_PUBLIC variables. Verify current model availability and free quota first; current public workspace deliberately remains retrieval-only. Test generated answer correctness before claiming live RAG answer quality.
- Secure persistence, rate limiting across workers, user session policies, deployment security/advisory scans, live RLS/Storage, neural runtime offline regression are mandatory before exposing writable private workspace.
