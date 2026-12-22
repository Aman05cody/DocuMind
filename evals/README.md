# Evaluation artifacts

- Phase 2 and 3: checked-in ingestion and model measurements from their original runs (see project status).
- Phase 4: `phase4_retrieval.json` contains historical dense, keyword, hybrid and reranker results on the same 12-document self-authored corpus, six tune and 20 held-out queries. Local SQL checks are separately documented.
- Phase 7: `phase7_workspace.json` contains current offline keyword results, raw per-query ranks, gold facts, exact-source validation, answerability cases, ingestion and response latency, cache comparison and resource observations.
- Current results are local small synthetic measurements, not production SLA or live generated answer correctness. No LLM judge and no independent human grading. The answer fragments were manually authored/reviewed against the provided synthetic documents, then programmatically verified.

Run from backend/ using the Python 3.11 environment:

```bash
python -m tests.evaluate_phase7 --output ../evals/phase7_workspace_reproduced.json
python -m pytest -q tests/test_phase7_security.py tests/test_workspace.py tests/test_generation.py tests/test_ingestion.py tests/test_health.py
```

Do not run the previous model benchmark or the full suite in an environment where neural runtime telemetry is unapproved; current Phase 7 script exercises no ONNX runtime and no Groq/Supabase calls. The results can vary with platform and scheduler. Do not overwrite the checked-in evidence unless intentionally performing a new recorded evaluation.
