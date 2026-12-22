"""Offline hardening regression tests, no live network or model calls."""
import sqlite3
from fastapi.testclient import TestClient
from app.workspace_api import create_app
from app.ingestion.service import DocumentStore
from app.embeddings.local import VectorStore
from app.retrieval.search import SearchEngine,FrozenDemoSearch,Filters
from app.workspace_api import LexicalOnly

def test_local_invalid_nonascii_token_is_unauthorized(monkeypatch,tmp_path):
    monkeypatch.setenv("DOCUMIND_AUTH_MODE","local")
    monkeypatch.setenv("DOCUMIND_LOCAL_TOKEN","x"*32)
    with TestClient(create_app(tmp_path)) as c:
        assert c.get("/api/private/documents",headers=[(b"authorization",b"Bearer \xe9")]).status_code==401

def test_ask_bounded_and_sanitized(tmp_path):
    with TestClient(create_app(tmp_path,demo_limit=10)) as c:
        assert c.post("/api/demo/ask",content=b"x"*32769).status_code==413
        r=c.post("/api/demo/ask",json={"question":"secret sentinel","top_k":100})
        assert r.status_code==422 and "secret sentinel" not in r.text
        assert c.post("/api/demo/ask",content=b"not json").status_code==422
        assert c.post("/api/private/ask",content=b"x"*40000).status_code==401

def test_storage_error_sanitized(monkeypatch,tmp_path):
    def broken(self):raise sqlite3.OperationalError("secret diagnostic /private/path")
    monkeypatch.setattr(DocumentStore,"list",broken)
    with TestClient(create_app(tmp_path)) as c:
        r=c.get("/api/demo/documents")
        assert r.status_code==503 and "secret" not in r.text and "/private/path" not in r.text
        assert r.headers["cache-control"]=="no-store"

def test_cached_keyword_matches_baseline_and_filters(tmp_path):
    s=DocumentStore(tmp_path/"f.db")
    a=s.add("alpha.md",b"# Plants\nIrrigation at sunrise with water sensors.")
    b=s.add("beta.md",b"# Lakes\nWater sensors log readings hourly.")
    v=VectorStore(s,LexicalOnly());base=SearchEngine(v);fast=FrozenDemoSearch(v)
    try:
        for q in ("water sensors","irrigation","does not exist","water OR sensors"):
            for filt in (None,Filters((a["id"],)),Filters((b["id"],))):
                assert base.search(q,strategy="keyword",filters=filt)==fast.search(q,strategy="keyword",filters=filt)
    finally:fast.close()

def test_history_clear_before_destructive_operation_failure(monkeypatch,tmp_path):
    auth={"Authorization":"Bearer alice"}
    with TestClient(create_app(tmp_path,verify=lambda token:"11111111-1111-1111-1111-111111111111" if token=="alice" else None)) as c:
        d=c.post("/api/private/documents",headers={**auth,"x-document-name":"a.txt"},content=b"Unique violet flower records.").json()
        assert c.post("/api/private/ask",headers=auth,json={"question":"violet"}).status_code==200
        assert len(c.get("/api/private/history",headers=auth).json())==1
        original=DocumentStore.delete
        def fail_after_delete(self,doc):
            original(self,doc)
            raise sqlite3.OperationalError("failure after document deletion")
        monkeypatch.setattr(DocumentStore,"delete",fail_after_delete)
        assert c.delete("/api/private/documents/"+d["id"],headers=auth).status_code==503
        assert c.get("/api/private/history",headers=auth).json()==[]
        assert c.get("/api/private/documents/"+d["id"],headers=auth).status_code==404

def test_demo_rejects_non_sample_rows(tmp_path):
    s=DocumentStore(tmp_path/"demo-v1.sqlite")
    s.add("unexpected.txt",b"This must not be public.")
    with TestClient(create_app(tmp_path)) as c:
        r=c.get("/api/demo/documents")
        assert r.status_code==503 and "This must not be public" not in r.text

def test_supabase_auth_outage_not_invalid_credentials(monkeypatch,tmp_path):
    import httpx
    monkeypatch.setenv("DOCUMIND_AUTH_MODE","supabase")
    monkeypatch.setenv("SUPABASE_URL","https://example.invalid")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY","test-key")
    auth={"Authorization":"Bearer synthetic"}
    with TestClient(create_app(tmp_path)) as c:
        real=httpx.Client
        status=[503]
        def handler(request):
            assert request.url.host=="example.invalid"
            return httpx.Response(status[0],json={"message":"sensitive diagnostic"})
        monkeypatch.setattr(httpx,"Client",lambda **kwargs:real(transport=httpx.MockTransport(handler),**kwargs))
        r=c.get("/api/private/documents",headers=auth)
        assert r.status_code==503 and "sensitive" not in r.text
        status[0]=401
        assert c.get("/api/private/documents",headers=auth).status_code==401
        # Mock transport only; no actual Supabase service.
