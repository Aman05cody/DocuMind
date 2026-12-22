# Phase 6 implementation notes

- Same-origin Next.js API proxy, validated path allowlist, bounded raw request body; bearer auth on all private routes.
- Backend demo is seeded from the self-authored Phase 4 corpus into a separate database. Demo uploads, deletes, reprocess and history writes are forbidden. Questions use live BM25 keyword retrieval, not prerecorded results.
- Local authentication uses a configured token (minimum 24 characters), checked with constant-time comparison. Supabase mode validates access tokens against the configured HTTPS Auth user endpoint; verified UUID determines local database path. No client-provided owner or service role key.
- Private local storage is unencrypted, parser execution and quotas follow Phase 2. Process-level global locking and rate limiting are development-only; not suitable for multi-worker production. Request quota is 30 demo queries/minute globally, 60 private mutations/searches/minute per owner. Cap 20 files, 5 MiB per file, 3000 chunks. No provider or model call in workspace API.
- History stores bounded results; document deletion and reprocessing clear private history. Citation viewer shows the exact extracted text, page/section when available; no original PDF iframe or arbitrary HTML rendering.
- Dense/hybrid retrieval and Groq remain implemented in earlier phases but disabled in workspace API pending verified offline model runtime and live provider configuration. No new benchmark numbers; evaluation screen loads actual saved Phase 4 synthetic metrics.
- Browser sign-in token is kept in component state for local mode; optional Supabase SDK session is not automatically restored into workspace UI. Re-authenticate on expiration. No production session cookie/refresh policy or signup; no deployment.
