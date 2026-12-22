# Eight-phase implementation gates
1. Foundation: design, repo, security and health tests; no accounts needed.
2. Ingestion: local deterministic PDF/DOCX/TXT/MD extraction, metadata, chunking/dedup/lifecycle and parser tests; no OCR claims.
3. Embeddings: CPU baseline + hosted memory measurement, real vectors, pgvector/RLS/private storage, two-user tests; local fallback; confirm free Supabase project slot.
4. Retrieval: dense, lexical, RRF, optional rerank; ground-truth retrieval metrics and latency.
5. Generation: Groq key supplied only in local/host secrets; current model/quota checks; validated citations, abstention, prompt injection and provider-failure tests.
6. UI: Next.js + Supabase Auth, real API integrations, responsive tests, isolated public demo.
7. Evaluation: independently authored benchmark, security regression, actual resource and quality metrics; quantified resume bullets only where supported.
8. Release: free hosting only, real production checks, GitHub push, portfolio addition after verified deployment, study PDF/ZIP and handoff. Do not edit resume.

After every phase update PROJECT_STATUS.md with changed files, test evidence, unresolved items and manual work. Stop at phase gate; never represent a design as working functionality.
