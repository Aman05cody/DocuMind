# RC.5 — offline neural embeddings and hosted release (2026-12-26)

**Current release:** RC.5 is live. The candidate and controlled rollout records below are historical evidence; see the final public production release section for current results and remaining checks.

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

## Original hosted acceptance runbook (historical)

Use only existing DocuMind Render Free and Neon resources. Candidate branch is for review/canary, not an instruction to enable public neural modes now. Build-time provisioning may use an authorized local model path (`cd backend && python -m app.embeddings.provision_offline --source /path/to/model.safetensors`) or official pinned HTTPS download **only if allowed by the hosting build environment**. The script checks size and digest and atomically publishes. Explicit build command from repository root:

```sh
pip install -r backend/requirements-public.txt && cd backend && python -m app.embeddings.provision_offline --download
```

No runtime download; no restriction bypass. Leave existing database, auth, Groq and CORS settings intact. Set `DOCUMIND_ENABLE_NEURAL=1`, `DOCUMIND_NEURAL_PUBLIC=0`, and `DOCUMIND_NEURAL_CANARY_OWNERS` to the comma-separated UUIDs of exactly two newly created synthetic accounts. Optional `DOCUMIND_MODEL_PATH` overrides the default local model path. No public capability flag before canary acceptance. If required build access is denied, stop and preserve RC.4. Verify actual hosted cold recovery, memory, bounded inference latencies, empty accounts, extraction/index, Neon pgvector rows, semantic and hybrid questions, Groq answer and cited source, no-evidence handling, cross-owner rejection, reload/logout/login/restart, and synthetic-only cleanup. Verify real authenticated desktop and mobile UI, including citations. If any gate fails, keep keyword fallback and revert candidate deployment. Only after success allow public neural capability and promote frontend; verify public flow again. No new paid infrastructure.

At this historical candidate stage, cinematic changes, final screenshots, portfolio and learning package were deferred until hosted neural acceptance.

## First controlled Render deployment — 2026-12-26

The existing Free service deployed candidate commit `20f73781e05681a4b3e6bb00237b19c399c16066`; model provisioning passed the pinned file check in the build, and the actual runtime logged "Verified offline MiniLM runtime initialized in 0.805 s". Deploy duration 67.15 s. Public neural access was explicitly disabled; only two synthetic account IDs were allowlisted. The Render metric samples from the new instance during the startup/idle window reached 73,785,340 bytes (70.37 MiB); the observed limit was 536,870,900 bytes and 0.15 CPU. These are sampled idle/initialization observations, not peak inference-load results.

Before deploying, the deployed signup UI returned HTTP 503 while the free service was cold, with /api/config failing during its 85-second readiness window. Direct navigation to the backend triggered Render's waking-up page; the app's startup logs subsequently showed successful startup, and a repeat of the same signup succeeded. Both synthetic accounts opened initially empty PostgreSQL workspaces, with exact matching owner records verified in Neon. No evidence of a Neon permission or account limit failure was observed for this incident; cold-start latency is not eliminable on the free instance. A one-shot, credential-free direct public health request on readiness failure plus a user-controlled backend status link was added on the canonical frontend; hosted cold-start acceptance of this change remains pending.

A follow-up adds the authenticated owner's actual retrieval capabilities to the session response, used by the workspace while keeping anonymous config keyword-only. PGlite integration tests prove non-canary rejection and the correct per-owner capability response; targeted suite 10 passed/1 skipped. Frontend RC.4 regression (4 tests), typecheck and production build passed. Hosted indexing, neural retrieval, Groq citations and authenticated mobile workflow remain pending.

## Authenticated hosted canary — 26 December 2026

The candidate `d79832d1cf74b186f159a2f9797b659511ec95c2` passed controlled private desktop browser tests through its Vercel preview and the canonical RC.4 site, with `DOCUMIND_NEURAL_PUBLIC=0`. Render deployment `dep-dcnse6n40ujc7383v5ig` ran the actual pinned CPU encoder. A third synthetic canary account was manually created on the preview, because automated password entry was not available; its library started empty. Two synthetic account workspaces had separate Markdown fixtures. No real account or document was inspected or modified.

- Upload and extraction: Aurora fixture, 425 bytes, 3 passages; Boreal fixture, 224 bytes, 2 passages. Aurora index progress moved from 0/3 to 3/3 through the actual authenticated index UI. Two bounded index POST requests were logged with HTTP 200. Neon verified three 384-dimensional pgvector rows, norms 0.9999999404–1.0, exactly the current model key and only the authorized owner.
- Real dense paraphrase: "When are aquatic thermometers adjusted?" ranked the calibration passage first (Wednesday at 09:00). No external generation was used.
- Real hybrid + Groq: "Which day does the orchard harvest pears, and what color is the transport cart?" returned "The orchard harvests pears on Friday and uses a blue cart." with a clickable S1 cite. The inspector opened the exact supporting Orchard operations text.
- Isolation and abstention: Aurora account's hybrid question about Boreal's private synthetic locker code returned "The model reported insufficient document evidence" and exclusively Aurora-owned citations; Boreal's keyword query for Aurora's unique KAPPA-37 marker returned no source. The two libraries each listed only their own document. This is browser-level retrieval isolation; separate local pgvector tests cover two populated vector sets and explicit forbidden document IDs.
- Persistence: manually redeployed existing Render service (`dep-dcnshg5ckfvc73eto3k0`, status live). After actual restart, authenticated preview reload retained Aurora's document, 3/3 semantic index and all three history records. Deleted only the synthetic Aurora file using the browser and confirmed Neon counts for its documents, chunks and vectors were 0/0/0.
- Render observed memory samples during index/ask workload peaked at 91,242,500 bytes (87.02 MiB) of 512 MiB; actual service CPU limit 0.15 core. The latest pre-test runtime probe recorded 0.795 s. The sampling interval was 30 seconds, not an allocation high-water mark. Render's HTTP latency metric returned no data; no hosted p95 or cold-start latency claim. Local CPU timing and held-out evaluation are documented above.
- Signup initially failed on a cold Render instance before the first canary, succeeded following service wake. Preview signup and reload were genuine browser interactions. A one-shot direct wake fallback was implemented; a natural post-fix Render/Neon suspension retry, automated desktop logout/relogin with the latest version and actual authenticated mobile viewport were not verified. Previous RC.3/RC.4 live evidence includes re-login and controlled Neon suspension. Do not claim the free-tier cold-start problem is eliminated.

### Cinematic frontend candidate
Original interactive document-to-vector scene uses npm-pinned Three.js (MIT) and GSAP ScrollTrigger (standard no-charge license). The view is an illustrative projection and never reads private input. Lazy WebGL import is gated by visibility, reduced-motion, data saver and device resource hints; static interactive stage controls remain available without WebGL. Offscreen/background animation stops and resources are disposed. The existing real private auth, upload, citation panel, explicit Groq consent and guest separation are retained. No paid resource was created. Public deployment and authenticated mobile acceptance remain separate gates.

## RC.5 public production release — 2026-12-26

- Deployed code commit: `594bcafb792e586318774a7636ef1fba500051b8` (main); Render deployment `dep-dcnsnr7b9u1s73d5a8h0`; Vercel production deployment `3Xkw65gAweeibhRLCjLYNtdUqzKT`. Canonical https://documind-app-v2.vercel.app/; API https://documind-api-cyx4.onrender.com.
- Actual production config: accounts, PostgreSQL, sample disabled in private mode, keyword/dense/hybrid, explicit opt-in Groq. Public neural flag enabled only after real hosted canary inference and retrieval passed; keyword remains available. An independent read-only guest experience does not seed private libraries.
- Canonical desktop: existing synthetic Boreal document indexed from 0/2 to 2/2; Neon verified two current-version 384-dimensional vectors, norms 0.9999999702–1.0. Semantic + Groq answered “The kitchen makes purple noodles on Thursdays.” Clicked S1 to open the matching passage. After public flag rollout, hybrid + Groq answered the locker-code question correctly (LEMON-82) with S1. Authenticated library and source inspector were inspected in the real browser; logout and direct protected workspace navigation redirected to login.
- Preview canary verified Aurora upload, 3/3 actual embeddings, semantic paraphrase, hybrid Groq, insufficient evidence, cross-account isolation, and persistence of document, vectors and history after actual Render redeploy. Two synthetic documents removed via UI, all three exact synthetic test accounts removed via scoped Neon transaction. Final counts for those owners: zero accounts, documents, chunks, vectors, history and sessions. No genuine user records affected.
- New light/dark cinematic frontend deployed, interactive CSS fallback and stage controls verified. Three.js WebGL mode and GSAP motion quality on a supported GPU not browser-verified. Authenticated production mobile and browser re-login after logout were not executed; current authenticated signup, reload persistence and logout passed. Older RC.3/RC.4 live API re-login/expiry and controlled Neon suspend tests are historical. Natural cold-start wake fallback not re-tested after change; free-tier cold starts and quotas remain limitations.
- Model comparison (synthetic held-out 20 questions): keyword Recall@5 .775 / MRR@5 .750; dense 1.000 / .975; hybrid 1.000 / .825. Local normalized NumPy FP32 model verified against archived reference cosine pairs; sampled hosted workload memory 87.02 MiB of 512 MiB. Do not infer hosted p95 or all-corpus performance.
- No paid resources or other projects changed. Portfolio update deliberately withheld pending authenticated mobile/re-login acceptance. Resume unchanged.

### Minimal remaining manual acceptance
On a real mobile device at the canonical URL (also repeat desktop login after logout), create a disposable account with a 12+ character password. Confirm empty library; upload a fictional text or Markdown file; build its semantic index; ask a paraphrased question in Semantic, then Hybrid with Groq consent; open the citation, check no page-width overflow, sign out, log in again and confirm document/history persist. Delete the test document. Try the landing scene with motion enabled on a WebGL device and with reduced motion enabled. Verify cold recovery separately after natural idle; do not force suspend genuine users. Do not share credentials.
