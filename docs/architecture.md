# Architecture and decisions
## Component flow
```mermaid
flowchart LR
    U[Browser: Next.js] --> A[Supabase Auth]
    U -->|Bearer token| B[FastAPI]
    B -->|User JWT; RLS| D[(Supabase Postgres + pgvector)]
    B -->|Private files| S[Supabase Storage]
    B --> P[Parser + token-aware chunker]
    P --> E[CPU sentence embedding]
    E --> D
    B --> R[Dense + lexical retrieval / RRF]
    R --> D
    R --> G[Context + Groq generation]
    G --> B
```
Upload: authorize workspace, validate bytes, fingerprint, store privately, parse text with bounded work, create immutable chunk IDs for an ingestion version, embed normalized vectors, and mark ready only after successful completion. Delete invalidates access immediately and retries cleanup. Question: authorize/filter, embed query, retrieve, fuse ranks, optionally rerank, construct bounded context, generate, validate citation identifiers and return source references. No model may directly call privileged tools.

## Deployment constraints checked 2026-12-22
- Render Free: 512 MB RAM, 0.1 CPU; idle cold starts after 15 minutes; local files ephemeral. One worker, bounded concurrency; never use it as source of truth. https://render.com/docs/compute-plans and https://render.com/docs/free
- Supabase Free: 500 MB DB, 1 GB file storage, two active free projects; inactivity pause. Check existing project capacity before creation. https://supabase.com/pricing
- Vercel Hobby: free for personal portfolio use; frontend only. https://vercel.com/docs/plans/hobby
- Groq: provider configured later; verify model and key-specific quotas in Phase 5. No paid API required.

## Model decision (provisional, not benchmarked)
Candidate: English-focused sentence-transformers/all-MiniLM-L6-v2, 384 dimensions; 256-wordpiece input ceiling, 90.9 MB safetensors weight file (runtime memory is larger). https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2
Use official tokenizer; target <= 200 tokens per chunk including headings, 32 overlap, verify actual special-token ceiling. Preserve original page/section location. Pin model revision and backend. Phase 3 compares CPU PyTorch local and compatible quantized ONNX runtime on representative data; test quality parity and peak RSS under container constraint. Hosted acceptance target <= 400 MiB measured peak RSS including parsing, query and embedding, leaving headroom. Start batch size 4, one concurrent compute job; reranker off by default. Never claim a fit from file size. If runtime fails 512 MB limit, keep local real dense retrieval; hosted demo can use explicitly labeled lexical retrieval/fallback until an independently verified free dense runtime fits. Do not mix incompatible model revisions.
Raw 384-float32 vector uses 1536 bytes before DB/index overhead. Set caps conservatively and measure actual DB usage before scaling. Use exact search first, evaluate HNSW vs exact only on representative corpus. Lexical FTS via generated tsvector/GIN; fuse RRF with k=60 initial tuning value, compare against baseline. Avoid OCR/heavy transformer reranker unless feasible.
## Job model
Short synchronous bounded ingestion or durable job state with leases/idempotency; no promise of always-on background workers on free tier. Do not mark ready on partial indexing. Store originals and state externally. Use staged versions; resume/reprocess with quotas and safe cleanup. 
