# Dedicated DocuMind Supabase
The Phase 3 migration creates only DocuMind-specific tables, one private bucket, owner RLS and a SECURITY INVOKER cosine query function. **Do not run on SnapClass or RetainIQ.** No hosted resources changed.
Locally verified against actual PGlite Postgres + pgvector, with simulated Auth and Storage catalog, not the full Supabase server. Run:
```
cd supabase/tests
npm ci
npm test
```
See docs/embeddings.md for manual free-project setup, live verification gates and limitations. An actual Supabase environment must run the migration and repeat negative tests with two real authenticated users and the Storage API. Never use a service-role key in the client.

Phase 4 adds a GIN FTS expression index and an invoker-only filtered candidate RPC for dense and lexical retrieval. To test both migrations locally: from supabase/tests run npm ci then node phase3.mjs --phase4. Real Auth/Storage API and live deployment still pending.
