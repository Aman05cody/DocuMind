# Logical schema (design only)
Use UUID keys, timestamptz UTC, server-controlled lifecycle fields and composite foreign keys that include workspace_id. Initially owner-only workspaces; collaboration is out of scope for first release.
| Table | Essential fields / constraints |
|---|---|
| workspaces | id PK, owner_id FK auth.users, name, created_at |
| documents | id PK, workspace_id FK, original_name, mime_type, byte_size, sha256, storage_path, status, active_version_id, timestamps; unique(workspace_id,sha256); unique(workspace_id,id) |
| document_versions | id PK, workspace_id, document_id, processing_version, status, error_code, model_revision, created_at; composite FK documents; unique(workspace_id,document_id,id) |
| chunks | id PK, workspace_id, document_id, version_id, ordinal, text, page_start/page_end nullable, section_path, character offsets, token_count, text_sha256; unique(workspace_id,document_id,version_id,ordinal); composite FK version |
| chunk_embeddings | chunk_id, workspace_id, model_id, revision, dimension, embedding vector(384), created_at; composite FK chunk; unique(chunk_id,model_id,revision) |
| conversations | id PK, workspace_id, title, timestamps; unique(workspace_id,id) |
| messages | id PK, workspace_id, conversation_id, role, text, created_at; composite FK conversation |
| citations | id PK, workspace_id, message_id, chunk_id nullable, document_title, page references, excerpt snapshot; composite FK message/chunk; on document deletion redact snapshot and mark citation unavailable |
| processing_jobs | id PK, workspace_id, version_id, state, attempts, lease_until, error_code, timestamps; composite FK version |
Use version pointer FK constrained within same document/workspace; activate atomic transaction only after all chunks/embeddings complete. Keep search restricted to ready documents AND active version AND selected embedding revision. Use nullable page metadata for formats without reliable pagination. Storage path is server-generated owner/workspace/document/version/object; private bucket. Cascade chunk/vector deletion; storage cleanup is idempotent and retried. Conversation citation content referencing deleted documents must be redacted; do not retain private excerpts in evaluation logs.
## Access model
No anonymous grants on private content. Each table RLS predicate checks owned workspace through auth.uid(), including WITH CHECK for writes. Explicit grants; no user-editable metadata authorization. All RPCs SECURITY INVOKER by default, fixed search_path, no broad privileges, tested with two JWT identities. User-token data access by default; if processing worker needs privileged access, isolate narrow server-only role from public routes and independently enforce ownership. Prefer API-only writes to immutable processing fields; prevent arbitrary direct REST mutation with column grants / private schema. Verify schema exposure, grants, storage object path checks and foreign-key workspace consistency before Phase 3 pass.
