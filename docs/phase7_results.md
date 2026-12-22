# DocuMind — Phase 7 verified evaluation
**23 December 2026 · local Linux CPU · retrieval-only workspace**

## Verified metrics
| Metric | Observed |
|---|---:|
| Self-authored documents / indexed chunks | 12 / 36 |
| Held-out answerable queries / unanswerable queries | 20 / 8 |
| Sequential Markdown ingestion, total | 3.748 s |
| Ingestion per document, median / p95 | 273.783 / 536.894 ms |
| Keyword Precision@5 / Recall@5 / MRR@5 | 0.170 / 0.775 / 0.750 |
| All expected answer fragments appeared in returned API excerpts | 15/20 (75%) |
| Exact stored source references validated (document, chunk, version, text, section, page) | 75/75 |
| Unanswerable queries returning no matching passages | 5/8 |
| Unanswerable queries with no generated answer | 8/8 (generation disabled) |
| Rebuilt keyword index median / p95 (100 requests) | 2.390 / 7.251 ms |
| Frozen demo index median / p95 (100 requests) | 0.154 / 1.504 ms |
| Paired rankings, scores, and metadata exactly equal | 100/100 |
| Index cache build overhead | 3.725 ms |
| Demo API end-to-end ASGI median / p95 (28 requests) | 26.471 / 68.813 ms |
| Parent process peak RSS | 82.367 MiB |
| Maximum parser child peak RSS (not concurrent with parent measure) | 82.367 MiB |
| Parent / child CPU time for benchmark | 1.672 / 3.606 s |
| Benchmark wall time | 5.367 s |
| Generated answer correctness / groundedness, semantic abstention | NOT MEASURED — no live LLM |
| Automated offline regression | 56 passes + 1 targeted mock Auth outage pass |
| Next.js production build / TypeScript | Passed |

**93.6% lower median retrieval latency** compared with the rebuild path, on the same immutable public demo corpus. No production speedup claim.

## Current keyword quality by cutoff
| K | Precision@K | Recall@K | MRR@K |
|---:|---:|---:|---:|
| 1 | .700 | .700 | .700 |
| 3 | .283333 | .775 | .750 |
| 5 | .170 | .775 | .750 |

Precision counts unique relevant passages divided by K, even if fewer passages are returned. Recall is unique relevant retrieved divided by labeled relevant passages; MRR averages inverse rank of first relevant result, or zero if absent. All reported metrics are macro averages over 20 answerable questions. Source validity does not equal semantic citation relevance.

## Historical Phase 4 retrieval comparison — recorded earlier, not rerun
| Strategy | Precision@5 | Recall@5 | MRR@5 | Median retrieval ms |
|---|---:|---:|---:|---:|
| Dense | .220 | 1.000 | .975 | 17.718 |
| Keyword | .170 | .775 | .750 | 2.823 |
| Hybrid (RRF) | .220 | 1.000 | .875 | 11.979 |
| Hybrid + reranking | .220 | 1.000 | .904167 | 168.539 |

These Phase 4 results used a common corpus, test split and candidate depth of 12. Phase 7 uses candidate depth 20, matching the actual API; latency and selection must not be compared as if from the same execution. Phase 4 dense was selected using six separate tuning queries. Dense, hybrid and rerank remain disabled in the current workspace until a genuinely offline neural-runtime validation. No model was executed in Phase 7.

## Methodology
- Twelve Markdown documents, three passages per document, authored for the synthetic evaluation. The pre-existing 20 held-out questions contain manually authored passage labels. Phase 7 adds explicit gold answer fragments inspected against each labeled source, with automated exact-fragment verification. No independent human assessor, external dataset, or LLM judge was used.
- Eight new unanswerable questions contrast missing vocabulary, out-of-scope topics and lexical overlap. Three lexical-overlap questions returned passages, so keyword retrieval is not a reliable answerability detector. No generated response was attempted for any question.
- Each ranker processed the same 20 queries five times, alternating execution order; equality asserted on full returned objects. Cache restricted to immutable sample data. Filtered and private searches preserve the uncached path. Latency measured via perf_counter, nearest-rank p95.
- FastAPI TestClient made 28 sequential ASGI requests on seeded database, including initial lazy cached-index construction. The measured response includes request handling, context packing, JSON serialization and TestClient overhead, but not browser/network/host cold start.
- Verified returned IDs, original text, version and page/section fields against the actual stored chunk for every returned source; confirmed consecutive S1..Sn IDs. This is provenance validation, not accuracy of factual claims.
- CPU time and Linux ru_maxrss are process metrics; parent peak and child maximum peak reported separately. Not actual simultaneous host memory or load capacity.
- Regression includes ingest, health, generation mock contracts, workspace and Phase 7 security tests. One FastAPI TestClient dependency deprecation warning; no failed tests in the two selected runs. Existing model suite excluded due to prior telemetry safety block. New frontend compiled; prior Phase 6 desktop/mobile smoke tests retained, no new full browser smoke test claimed.

## Reproducibility
From backend/ with pinned requirements and Python 3.11:
```bash
python -m tests.evaluate_phase7 --output ../evals/phase7_workspace_reproduced.json
python -m pytest -q tests/test_phase7_security.py tests/test_workspace.py tests/test_generation.py tests/test_ingestion.py tests/test_health.py
```
Raw results: evals/phase7_workspace.json; prior comparison: evals/phase4_retrieval.json; gold facts: backend/tests/retrieval_fixtures/phase7_gold.json; security audit: docs/phase7_audit.md. Test data are synthetic, and local timings vary with load.

## Three quantified résumé bullet options
1. Developed a document intelligence platform with FastAPI and Next.js, indexing 12 self-authored documents into 36 passages and achieving 77.5% Recall@5 and 0.750 MRR on 20 held-out retrieval questions.
2. Optimized immutable demo BM25 retrieval by caching its FTS5 index, reducing median local retrieval latency 93.6% (2.390 to 0.154 ms), preserving identical rankings and scores across 100 paired queries.
3. Validated 75/75 returned source references against stored chunks and passed 57 selected offline regression tests across ingestion, authorization, retrieval, provider mocks and storage-failure cases.

These describe small local benchmarks, not live LLM answer accuracy or production throughput. No résumé file edited.
