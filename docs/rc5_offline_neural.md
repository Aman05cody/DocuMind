# RC.5 candidate — offline neural embeddings (2026-12-26)

**Release gate:** local evidence passed; hosted canary pending. RC.4 remains the production release. No production documents, vectors, configuration or credentials were changed during this candidate's local verification.

## Model and inference

`sentence-transformers/all-MiniLM-L6-v2`, pinned revision
`1110a243fdf4706b3f48f1d95db1a4f5529b4d41` (Apache-2.0).
Official weights: 90,868,376 bytes; SHA-256
`53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db`.
The supplied artifact and the locally provisioned copy match. Tokenizer SHA-256:
`be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037`.
Weights are not committed. The runtime validates tensor names, shapes, sizes and offsets, maps float32 safetensors read-only, computes six BERT layers, masked mean pooling and L2 normalization using NumPy (bounded native threads); no ONNX, remote inference, telemetry or runtime downloads. Failed startup probe leaves keyword available. Existing ONNX development paths remain historical and are not used by this hosted entry point.

18 real embeddings were finite, 384-dimensional, and normalized (maximum norm error 5.96e-8); all six semantic comparisons passed. Maximum absolute similarity deviation versus 12 previously recorded pinned FP32 ONNX pair similarities: 2.38e-7. This compares archived reference similarities, not a fresh reference run or per-coordinate parity; it is not a universal model-quality guarantee.

## Measured local results

Same held-out set: 12 synthetic documents, 36 chunks, 20 labeled questions, top 5.

| Mode | Recall@5 | Precision@5 | MRR@5 | Median query ms | p95 ms |
|---|---:|---:|---:|---:|---:|
| Keyword | .775 | .170 | .750 | 2.104 | 4.535 |
| Dense | 1.000 | .220 | .975 | 41.257 | 77.104 |
| Hybrid RRF | 1.000 | .220 | .825 | 34.129 | 67.147 |

Dense had the highest MRR. No general claim of hybrid superiority. Raw results: [offline benchmark](../evals/rc5_offline_neural.json), [CPU approximation](../evals/rc5_free_cpu.json). Local model init 264.791 ms; 18 short texts 519.143 ms; 184-token median 259.434 ms; peak inference-only RSS 121.86 MiB. Under a 10ms runnable/90ms paused local approximation of Render's 0.1 CPU, full backend import/probe sampled peak RSS 164.867 MiB versus Render Free 512 MiB; startup probe 9.124 s; 256-token single 11.127 s; two 256-token calls 12.987 s and 7.551 s. Approximation, not actual Render throughput, concurrency, cold boot or memory guarantees.

## Persistence and rollout

Keyword-ready uploads remain unchanged. Each authenticated owner can build their own model-version index in bounded resumable batches. Only missing vectors for that owner/document/current chunk set and model are inserted; lock and snapshot check reject concurrent document changes. Existing document and chunk content, IDs, history and previous-version vectors are preserved. Deleting documents cascades vector deletion. Semantic/hybrid require complete current-version vectors for the selected scope; keyword does not load vectors. Search uses exact cosine over owner-filtered pgvector-backed rows (not ANN), and hybrid uses RRF; no production reranker. Guest data never populates a private account.

Full local regression before canary gate: 82 passed, 2 skipped. Targeted suite after canary gate: 10 passed, 1 skipped. Embedded PostgreSQL/PGlite with real pgvector verified two synthetic accounts, additive legacy backfill, persisted finite normalized vectors, retrieval, isolation, restart persistence, deletion, and canary restriction; this is not a live Neon/psycopg integration result. Direct socket PostgreSQL test was skipped due to sandbox socket restriction; ONNX reranker was excluded.

Reproduce from backend using public requirements and pytest; set `DOCUMIND_TEST_OFFLINE_MODEL` to the supplied pinned file. Use `python -m tests.benchmark_offline --help` and `python -m tests.measure_free_cpu --help` (see scripts for CLI options). Optional embedded PG harness: install exact test-only npm packages @electric-sql/pglite@0.6.4 and @electric-sql/pglite-pgvector@0.2.0 in an isolated directory, copy tests/pglite_bridge.mjs there, set `DOCUMIND_TEST_PGLITE_BRIDGE` to its path, and run `pytest tests/test_neural_postgres.py`. No live user data.

## Hosted acceptance gate (pending)

Use only existing DocuMind Render Free and Neon resources. Candidate branch is for review/canary, not an instruction to enable public neural modes now. Build-time provisioning may use an authorized local model path (`cd backend && python -m app.embeddings.provision_offline --source /path/to/model.safetensors`) or official pinned HTTPS download **only if allowed by the hosting build environment**. The script checks size and digest and atomically publishes. Explicit build command from repository root:

```sh
pip install -r backend/requirements-public.txt && cd backend && python -m app.embeddings.provision_offline --download
```

No runtime download; no restriction bypass. Leave existing database, auth, Groq and CORS settings intact. Set `DOCUMIND_ENABLE_NEURAL=1`, `DOCUMIND_NEURAL_PUBLIC=0`, and `DOCUMIND_NEURAL_CANARY_OWNERS` to the comma-separated UUIDs of exactly two newly created synthetic accounts. Optional `DOCUMIND_MODEL_PATH` overrides the default local model path. No public capability flag before canary acceptance. If required build access is denied, stop and preserve RC.4. Verify actual hosted cold recovery, memory, bounded inference latencies, empty accounts, extraction/index, Neon pgvector rows, semantic and hybrid questions, Groq answer and cited source, no-evidence handling, cross-owner rejection, reload/logout/login/restart, and synthetic-only cleanup. Verify real authenticated desktop and mobile UI, including citations. If any gate fails, keep keyword fallback and revert candidate deployment. Only after success allow public neural capability and promote frontend; verify public flow again. No new paid infrastructure.

Cinematic changes, final screenshots, portfolio update and private learning package are intentionally deferred until hosted neural acceptance.
