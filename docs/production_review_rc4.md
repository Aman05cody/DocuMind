# RC.4 production review — 26 December 2026

## Live release and diagnosis
- Frontend: https://documind-app-v2.vercel.app/ (canonical); old frontend URL returned HTTP 404 `DEPLOYMENT_NOT_FOUND`.
- Backend: https://documind-api-cyx4.onrender.com ; existing Render Free service, RC.3 runtime unchanged.
- First direct health request returned HTTP 502 with `x-render-routing: no-deploy` at 04:50:57 UTC. Render logs recorded shutdown on 24 December, process launch 04:51:08 UTC, startup complete 04:51:22 UTC, and successful API configuration at 04:51:23 UTC. Both current frontend proxy and backend returned HTTP 200; accounts, PostgreSQL, opt-in Groq and keyword strategy were enabled. This is consistent with idle free-service cold startup; the earlier user's exact exception was not captured. RC.3 had already implemented stale PostgreSQL pool recovery.
- RC.4 frontend code commit: `3f644bbf74dd35102ab7d1da04de23f92f079180`. GitHub main was verified at this commit. Public HTTP requests confirmed new /demo, /privacy, /terms, /forgot-password, /signup, /robots.txt, /sitemap.xml; unknown route 404. The Vercel connector lacks visibility into this deployed project, so the current deployment's commit metadata cannot be directly inspected.
- Browser: enabled signup form and 12-character password prompt observed; guest demo independently opened, expanded citation S2, and displayed exact source excerpt. Authenticated desktop/mobile interaction not completed: browser requires user-controlled signup or secure credential entry, and mobile viewport automation was unavailable. Do not count API tests as browser tests.

## Hosted API smoke — actual current frontend proxy
Script: `scripts/review_smoke_20261226.py`. One isolated synthetic account on 26 December; genuine user data neither read nor changed. All four synthetic documents and their chunks were removed and the empty library confirmed; the synthetic account and its history were intentionally retained, with final logout. Previous RC.2/3 two-account isolation and restart checks remain prior evidence, not a new RC.4 browser pass.

| Test | Observed result | Elapsed |
|---|---|---:|
| Signup | 201 | 5.69 s |
| Login, cookie authentication | pass | 3.75 s |
| Session on subsequent request | pass | 3.94 s |
| Empty initial library | pass | 3.67 s |
| Duplicate signup rejected | pass | 4.26 s |
| PDF upload / ready, extracted | pass | 6.31 / 4.63 s |
| DOCX upload / ready, extracted | pass | 3.75 / 8.56 s |
| TXT upload / ready, extracted | pass | 5.26 / 6.79 s |
| Markdown upload / ready, extracted | pass | 5.99 / 3.52 s |
| Keyword source retrieval | pass | 3.42 s |
| Real Groq answer with matching citation quote and chunk ID | pass | 6.02 s |
| Insufficient evidence abstention | pass | 4.01 s |
| History persisted | pass | 3.13 s |
| Original bytes match | pass | 4.20 s |
| Logout, session rejected | pass | 3.50 / 4.63 s |
| Login again, library persisted | pass | 11.73 s |
| Four own document deletions, subsequent 404s, empty library and logout | pass | — |

Actual provider: openai/gpt-oss-20b. Synthetic question: how many violet notebooks does the lab store in cabinet Kappa? Answer: "Seventeen violet notebooks. [S1]". Each cited evidence quote was verified against the retrieved chunk and document identifier. No-evidence question returned no answer. These are single-run wall-clock timings including network/proxy; not p95 or load-test measurements. Render memory telemetry (14 one-minute samples 04:52–05:05 UTC) peaked at 108,130,300 bytes (~103.12 MiB) vs 512 MiB limit, keyword-only runtime. Not a neural inference memory benchmark.

Read-only Neon query: pgvector 0.8.7, total stored vectors 0, synthetic account documents 0 and chunks 0. Vector schema is present, actual dense retrieval is not live. No DB writes via connector.

## Regression and release gate
- Four RC.4 frontend unit tests passed; Next production build and type checking passed.
- Lean backend test suite 72 passed, 5 skipped; full collection blocked by missing onnxruntime retrieval module. Strengthened upload/citation test individually passed. No ONNX execution or control bypass.
- Current MiniLM tokenizer revision: `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. No pretrained model weights in the workspace. ONNX was previously blocked on unexpected telemetry. OpenVINO official quantized assets exist (22.9 MB weight binary), but published telemetry guidance and unmeasured runtime behavior make it unsuitable for immediate approval.
- Candidate offline data-only weights: official pinned [model.safetensors](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/blob/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/model.safetensors) (90.9 MB, Apache-2.0, SHA-256 `53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db`). Consider a bounded CPU-only NumPy/safetensors runtime after approved asset transfer, validate actual vectors and memory, compare local held-out metrics, and stage safe owner/version-scoped backfill before any production semantic/hybrid feature flag. No replacement runtime has been verified or enabled yet.
- Email verification, password reset, and account deletion are not implemented or advertised as working; no configured email provider; privacy and terms are draft and require operator contact/retention details.
- Keep current Render, Neon and Vercel infrastructure, no paid resources. Do not modify portfolio/resume or release final learning/screenshots until semantic/hybrid and authenticated desktop/mobile gates pass.
