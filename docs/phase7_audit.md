# Phase 7 — Security and performance audit

## Scope and threat model
Tested the local development workspace and its actual offline retrieval pipeline. The hosted database, Auth and Storage, public deployment, real provider responses, and neural inference are not in scope of verified results this phase. No external production system was accessed. A previous model-related test triggered unexpected telemetry and was blocked; no neural execution was attempted in Phase 7.

## Changes
- Added a frozen public-demo-only FTS5 cache: the immutable sample corpus is indexed once per process, while filtered requests retain original query-local BM25 statistics. Private workspaces remain uncached and dynamically read the database, preventing stale or cross-owner index reuse. The persistent index is closed on application shutdown. Gold comparison checks full ranking, source metadata and score equality for 100 paired requests.
- Enforced a 32 KiB question payload cap at proxy and backend, plus existing 5 MiB uploads, parser constraints, top-k and question-length validation. Malformed request responses omit input values. Validate credentials before accepting private query bodies.
- Unauthorized non-ASCII token values are compared as encoded bytes instead of raising a compare_digest type error. Authentication provider outages return a sanitized 503, while denied credentials return 401. Real Supabase checks remain pending; tests use injected identities and mock HTTP only.
- Added sanitized SQLite error handling, conservative pre-mutation citation history clearing, lock-protected source/history reads and rate-bucket expiry cleanup. A deletion that succeeds before an injected failure cannot leave citation history behind. Failed destructive operations may clear otherwise valid history; this is a privacy-first trade-off.
- Demo initialization verifies exact expected document name set, source digests and ready state, refusing unknown documents. The local filesystem is a trusted administrator boundary, not tamper-proof storage. Demo document mutation remains denied.
- Added Phase 7 metrics to the workspace evaluation screen, separating current keyword results from historical Phase 4 comparisons.

## Security verification matrix
| Area | Verification | Status |
|---|---|---|
| Private authentication | Missing and invalid token, malformed non-ASCII token | Local test |
| Ownership | Simulated distinct UUIDs; direct document access, filtered retrieval and history | Local test |
| Demo | Read-only mutation rejection, foreign document rejection, unexpected sample document rejected | Local test |
| File validation | Format/signature, oversized, duplicate, corrupt/encrypted/scanned and unsafe archive fixtures | Local tests, no OCR |
| Prompt injection | Untrusted text isolated from system message, mock output validation | Mock test, not live model robustness |
| Citations | Exact chunk/source references and mock exact quote constraints | Automated, not semantic entailment |
| Provider failure | Mock rate limit, auth failure, fallback, abstention, unavailable Auth | Mock only |
| Database failure | Injected SQLite failure returns sanitized error; deletion failure leaves no stale history | Local fault injection |
| Rate limiting | Process-local demo limits; no trusted client IP identity | Local test |
| Cache isolation | Equality against original unfiltered ranker, filtered fallback, private uncached | Local test |
| Hosted Supabase/RLS/Storage | Prior local PGlite checks only; separate hosted project required | Blocked |
| Production security | TLS, persistent auth sessions, distributed quotas, dependency advisory scan, adversarial live LLM evaluation, load stress and backup tests | Not verified |

## Residual risks and free-tier recommendations
- The single-process quota and lock are intentionally not distributed; use one worker for local demo and apply persistent rate limits, workload concurrency caps and a separate ingress size/time limit before public release. The demo global query bucket is susceptible to deliberate quota exhaustion and read routes are not globally throttled. Do not expose development token authentication publicly.
- SQLite files are not encrypted, local access is an administrator trust boundary, and database paths persist per user. Owner enrolment/storage quotas and hosted persistence require explicit production design.
- BM25 is lexical search; matching words do not establish answerability. Excerpt-only fallback avoids fabricated answers, but can return irrelevant passages. No confidence calibration or semantic answerability claim.
- Exact source references only demonstrate provenance. Even valid quotes might not entail a model claim. No live output scored for truthfulness, groundedness, or document injection resistance.
- Parent and maximum parser child memory are separate high-water marks, not a measurement of simultaneous host RSS; compare against actual Render runtime limits in Phase 8. Never assume free-tier suitability from local process RSS.
- The previous neural model telemetry block remains; verify with a genuinely offline approved setup before enabling dense/hybrid/rerank. No new model execution this phase.
- No dependency vulnerability clearance is claimed; package versions pinned, but advisory scanning and patch evaluation belong to final release checks. Do not deploy until relevant gates pass.
