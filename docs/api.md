# API contract (planned unless indicated)
Phase 2 exposes the document lifecycle through a local CLI/service only. HTTP document endpoints below remain planned until workspace authentication and authorization in Phase 3. No unauthenticated document routes exist.

JSON with UUID resource identifiers, ISO timestamps, cursor pagination and bounded limits. API receives Bearer JWT; derives identity from verified token, never accepts owner_id as authority. Errors: { "error": { "code": "string", "message": "safe string", "request_id": "uuid" } }. 401 invalid token, 404 missing or inaccessible object, 409 conflict, 413 too large, 415 unsupported, 422 corrupt or invalid, 429 quota, 503 provider unavailable.
| Method + route | Request | Response | Phase |
|---|---|---|---|
| GET /health | none | status/service/phase (liveness only) | 1 implemented |
| GET /ready | none | non-sensitive readiness flags | 3 |
| GET /v1/workspaces | cursor | owned workspaces | 3 |
| POST /v1/workspaces | name | new workspace | 3 |
| POST /v1/workspaces/{w}/documents | multipart file | 202 document_id, state (or 409 duplicate) | 2/3 |
| GET /v1/workspaces/{w}/documents | cursor,status | document list | 2/3 |
| GET /v1/workspaces/{w}/documents/{d} | none | safe metadata and status | 2/3 |
| DELETE /v1/workspaces/{w}/documents/{d} | none | 202 cleanup pending or 204 | 2/3 |
| POST /v1/workspaces/{w}/documents/{d}/reprocess | none | 202 new version | 2/3 |
| GET /v1/workspaces/{w}/documents/{d}/preview | none | bounded, short-lived authorized access | 3/6 |
| POST /v1/workspaces/{w}/search | query, document_ids, strategy, top_k | passages with document/version/chunk IDs, page, section and scores | 4 |
| POST /v1/workspaces/{w}/conversations | title | conversation | 5 |
| GET /v1/workspaces/{w}/conversations | cursor | list | 5 |
| GET /v1/workspaces/{w}/conversations/{c}/messages | cursor | messages + citations | 5 |
| POST /v1/workspaces/{w}/conversations/{c}/messages | question, document_ids, stream | answer, status, source refs, trace ID; SSE optional | 5 |
POST search: top_k 1–20, default 5; strategy dense/lexical/hybrid/rerank if available; max query 2000 chars. Citation format includes source_id, document_id, version_id, chunk_id, nullable page_start/page_end, section and bounded excerpt. Grounded answers may abstain; retrieval-only results clearly labeled.
