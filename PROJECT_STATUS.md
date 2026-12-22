# DocuMind — project status
Updated: 2026-12-23
Current phase: **7/8: offline evaluation, security hardening and demo retrieval optimization complete within available local scope. Live hosted/auth/Groq, neural-runtime validation and production release pending.** Next Phase 8.

## Completed
- Phase 1: architecture/schema/API/security design, project repo, health endpoint.
- Phase 2: four-format local ingestion with metadata, dedup, token chunks and persistent lifecycle; 33 tests at that phase.
- Phase 3: real normalized 384-dimensional MiniLM CPU ONNX embeddings, local exact cosine, pgvector/RLS/private storage migration and adapter; 39 tests then 22 SQL assertions.
- Phase 4: dense, BM25, RRF, cross-encoder, source filters, dedup, context budgeting; 12 documents/36 chunks/6 tune/20 test questions, dense selected by tuning. Held-out dense Recall@5 1.0 and MRR@5 .975 on synthetic corpus, not production claim. 32 local SQL assertions. New full regression blocked due unexpected Microsoft telemetry egress on previous model runs, even after documented disable API.
- Phase 5: opt-in Groq structured-output provider, current docs checked; default openai/gpt-oss-20b, no key configured/no live calls. Strict claim/evidence JSON validation, exact quote/source membership checks, stable server citations, excerpt summary and bounded follow-up retrieval, untrusted document prompt separation, abstention, timeout/bounded retry/provider-error fallback. Offline keyword path no ONNX import or network. No secret handling in browser. Buffered output not streamed (strict structured outputs currently unsupported with streaming).
- User-requested preview: standalone interactive HTML with three preset questions and actual local keyword results from 12 synthetic documents/36 chunks, source excerpts, metadata and query timings. PNG rendered from HTML; no fake live LLM or cloud claims. Not full live app UI.

## Verified evidence
- Linux Python 3.11.18: **48 passed in 39.12s** for selected health/ingestion/generation non-ONNX suites. Tests exercised real keyword retrieval, mock provider HTTP contract, 429 handling, auth failure, exact citation/quote membership, no evidence skip, abstention, invalid response fallback, follow-up, selected excerpt summary and injection data separation. Mock provider tests are not genuine LLM outputs. No live semantic correctness claimed. Offline CLI import verified no ONNX Runtime imported.
- HTML payload verified 12 documents/36 chunks/3 actual retrieval-only samples. JS syntax checked; desktop PNG rendered and visually inspected via HTML renderer, not browser screenshot. Browser binary unavailable for interaction test; full dynamic browser tests pending Phase 6.
- Prior Phase 4 benchmark and SQL results unchanged; no model re-execution after telemetry rejection. No new full-suite claim.

## Blockers and limitations
No dedicated Supabase project: SnapClass/RetainIQ untouched, live Auth/Storage/RLS/advisors pending. Groq live API key/quota absent; no paid resources created. Exact quotes do not prove claim entailment, document injection-resistant prompt not immunity; provider quality and abstention unverified live. Summary covers selected bounded excerpts, not guaranteed entire document. Context count MiniLM proxy plus conservative bytes; actual provider token counts pending. Retrieval scores not calibrated confidence. Offline UI preview precomputed preset interactions only. Local SQLite single-user unencrypted; direct hosted REST writes within own workspace need quota/integrity hardening. Windows/Render tests, full regression offline model validation, authentication frontend and deployment pending. No GitHub push.

## Manual work
For live Groq, create free key in Groq console and configure privately in environment/dashboard, do not share secret in chat. Confirm model and account free limits; use synthetic docs for verification. Need separate no-cost Supabase project or authorized alternative before hosted setup. Do not modify existing projects. Model tests require genuinely offline/approved environment before release.

## Next phase
Build full responsive frontend using Next.js, TypeScript, Tailwind/shadcn, authentication, workspace, upload/preview, chat/source viewer, semantic search/history, evaluation. Integrate real endpoints safely with server-side authorization and quota/privacy controls. Keep demo isolated with synthetic documents, distinguish offline/online, do not silently claim hosted login or AI generation works. Stop before Phase 7.

## Phase 6 — 2026-12-23
Local development workspace implemented. Next.js 16.5.3 / React / TypeScript / Tailwind 4, same-origin API proxy and separate authenticated FastAPI routes. Real sample overview, document library, file upload/drop, extracted passage preview, arbitrary keyword search, retrieval-only Q&A/selected-document excerpt mode, clickable source inspector, per-user local history, result count/document filters, and saved benchmark screen. Local token auth; conditional Supabase password sign-in and server token verification (not tested against live project). Read-only sample library is separate from private SQLite stores. No paid resources or deployment. 
- Production Next.js build and TypeScript compilation passed.
- 50 passed in 42.24s (health, ingestion, generation, new workspace tests). API tests include two simulated verified users, cross-owner/source isolation, sample read-only, real uploads, 5 MiB rejection, reprocess/delete, history, evaluation, and query rate limit. These are not live Supabase tests.
- An attempted wider regression reached the prior blocked model path and was rejected by safety review due to unexpected Microsoft telemetry. It was not retried; the 50-test run excluded model execution and retrieval model tests.
- Build tools and sample data are included; dependencies, generated databases, credentials, model weights and browser binary are excluded.
- No external server deployment, live Groq, or hosted Supabase persistence. Semantic/dense/hybrid controls are not exposed until an offline model run is verified. Demo queries are rate limited; local dev auth and process quota are not production-grade. See docs/phase6.md.
- Actual Chromium headless end-to-end smoke test completed successfully at 1440×1000 desktop and 390×844 mobile: sample data counts, arbitrary question retrieval, source viewer, private token sign-in, synthetic text upload and retrieval, logout scope isolation and mobile navigation/search. No horizontal page overflow at mobile width; document table scrolls within its container. Real screenshots included in preview/phase6. Browser smoke script included; test run used an installed headless Chromium executable.


## Phase 7 — 2026-12-23
- Added immutable public-demo keyword index, private/filtered uncached fallback, bounded question request, sanitized DB/Auth failures, sample manifest check, conservative history clearing and source read locking, expired rate-bucket cleanup.
- Added gold answer fragments to 20 prior held-out queries plus 8 unanswerable prompts, actual local reproduction script and raw results. No model inference or external generation/auth calls.
- Current benchmark: 12 documents/36 chunks; total ingestion 3.748 s; keyword Recall@5 .775, precision .170, MRR .750; 75/75 exact source references; all expected answer fragments present 15/20. Five of eight unanswerable queries yielded no passages; three had lexical matches. No generated answers; correctness/groundedness unverified.
- Frozen demo vs rebuild, 100 paired queries: 100/100 exact rankings and scores; median 2.390 → .154 ms (93.6% reduction), p95 7.251 → 1.504 ms. 28 local ASGI responses median 26.471/p95 68.813 ms. Parent peak RSS 82.367 MiB, max child RSS 82.367 MiB separately; no hosting SLA.
- 56 selected offline tests passed in 50.54 s; one additional targeted mock Auth outage test passed in 4.24 s (57 across two runs). One TestClient dependency deprecation warning. Production frontend build and TypeScript passed. Actual neural, hosted Supabase, LLM provider, production load, and new full browser smoke tests not run. Historical Phase 4 model measurements retained, marked historical in evaluation UI.
- Verified report: docs/phase7_results.md; raw metrics evals/phase7_workspace.json; security audit docs/phase7_audit.md; reproduction tests/evaluate_phase7.py. No deployment, paid resources, GitHub push, portfolio or resume change.
- Next Phase 8: final release, live verification only with authorized free resources/credentials; learning guide and ZIP, deployment/portfolio only if verified. Hosted auth/storage/provider and offline neural validation remain explicit gates. 
