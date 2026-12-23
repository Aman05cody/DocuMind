"""Explicitly opt-in real PostgreSQL integration. Never run against unrelated databases."""
import os
import uuid
import pytest
from fastapi.testclient import TestClient
from app.workspace_api import create_app
from app.postgres_store import Database

def test_hosted_failure_keeps_public_read_only(tmp_path):
    class Failed:
        def start(self):raise RuntimeError("simulated database unavailable")
    with TestClient(create_app(tmp_path,hosted_db=Failed())) as c:
        assert c.get("/health").json()["mode"]=="public_demo"
        assert c.get("/api/config").json()["private_configured"] is False
        assert c.post("/api/auth/signup",json={"email":"a@example.invalid","password":"synthetic password 123"}).status_code==403
        assert len(c.get("/api/demo/documents").json())==12
        assert c.get("/api/private/documents").status_code==403
        assert not (tmp_path/"private").exists()

@pytest.mark.skipif(not os.getenv("DOCUMIND_TEST_DATABASE_URL"),reason="Dedicated PostgreSQL test connection required")
def test_real_postgres_roundtrip_and_isolation(tmp_path):
    uri=os.environ["DOCUMIND_TEST_DATABASE_URL"]
    prefix=uuid.uuid4().hex[:12]
    emails=[f"dmtest-{prefix}-{i}@example.invalid" for i in range(2)]
    password="Synthetic document passphrase 123"
    data=b"Eleven violet notebooks are held in station storage."
    db=Database(uri,allow_local=os.getenv("DOCUMIND_TEST_LOCAL_POSTGRES")=="1")
    def signin(c,email,signup=False):
        form={"email":email,"password":password}
        if signup: assert c.post("/api/auth/signup",json=form).status_code==201
        r=c.post("/api/auth/login",json=form);assert r.status_code==200
        return {"Authorization":"Bearer "+r.json()["token"]}
    try:
        with TestClient(create_app(tmp_path,hosted_db=db)) as c:
            assert c.get("/health").json()["mode"]=="hosted_private"
            a,b=[signin(c,e,True) for e in emails]
            assert c.get("/api/private/documents",headers=a).json()==[]
            doc=c.post("/api/private/documents",headers={**a,"x-document-name":"synthetic.txt"},content=data).json()
            assert doc["status"]=="ready";id=doc["id"];route="/api/private/documents/"+id
            answer=c.post("/api/private/ask",headers=a,json={"question":"violet notebooks"}).json()
            assert answer["result"]["sources"][0]["text"]==data.decode()
            assert c.get(route,headers=b).status_code==404
            assert c.get(route+"/download",headers=b).status_code==404
            assert c.post("/api/private/ask",headers=b,json={"question":"violet notebooks","document_ids":[id]}).status_code==404
            assert c.get("/api/private/history",headers=b).json()==[]
            entry=answer["id"];assert c.delete("/api/private/history/"+entry,headers=b).status_code==404
            assert c.patch("/api/private/history/"+entry,headers=a,json={"title":"test title"}).status_code==200
            assert c.post("/api/auth/logout",headers=a).status_code==200
            assert c.get(route,headers=a).status_code==401
        with TestClient(create_app(tmp_path,hosted_db=Database(uri,allow_local=os.getenv("DOCUMIND_TEST_LOCAL_POSTGRES")=="1"))) as c:
            a=signin(c,emails[0])
            assert c.get(route+"/download",headers=a).content==data
            assert c.get("/api/private/history",headers=a).json()[0]["title"]=="test title"
            assert c.delete(route,headers=a).status_code==200
            assert c.get(route,headers=a).status_code==404
            assert c.get("/api/private/history",headers=a).json()==[]
    finally:
        # Only the exact synthetic test accounts created above; no unrelated records.
        cleanup=Database(uri,allow_local=os.getenv("DOCUMIND_TEST_LOCAL_POSTGRES")=="1");cleanup.start()
        try:
            with cleanup.pool.connection() as conn:
                conn.execute("DELETE FROM dm_users WHERE email=ANY(%s)",(emails,))
        finally:cleanup.close()


def test_production_has_no_sample(tmp_path):
    class DatabaseReady:
        embedder=None
        def start(self): pass
        def close(self): pass
    with TestClient(create_app(tmp_path,hosted_db=DatabaseReady(),production=True)) as c:
        assert c.get("/api/config").json()["private_configured"] is True
        assert c.get("/api/config").json()["sample_enabled"] is False
        assert c.get("/api/demo/documents").status_code==404
        assert c.post("/api/demo/ask",json={"question":"test"}).status_code==404
        assert c.get("/api/private/documents").status_code==401
        assert not (tmp_path/"demo-v1.sqlite").exists()


def test_production_db_failure_is_not_sample(tmp_path):
    class Failed:
        def start(self): raise RuntimeError("simulated storage outage")
    with pytest.raises(RuntimeError,match="Hosted PostgreSQL startup failed"):
        with TestClient(create_app(tmp_path,hosted_db=Failed(),production=True)):
            pass
