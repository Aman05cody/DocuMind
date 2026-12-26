"""Genuine local PostgreSQL/pgvector + offline MiniLM integration.

Requires an explicitly dedicated test DB, never use a production URL. The test
creates synthetic accounts; the disposable test database can be discarded.
"""
import os
import uuid

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.embeddings.offline import OfflineMiniLM
from app.postgres_store import Database
from app.workspace_api import create_app


@pytest.mark.skipif(not (os.getenv("DOCUMIND_TEST_OFFLINE_MODEL") and ((os.getenv("DOCUMIND_TEST_DATABASE_URL")
                         and os.getenv("DOCUMIND_TEST_LOCAL_POSTGRES")=="1") or os.getenv("DOCUMIND_TEST_PGLITE_BRIDGE"))),reason="Dedicated local PostgreSQL and pinned model required")
def test_neural_backfill_is_additive_owner_version_scoped(tmp_path):
    uri=os.getenv("DOCUMIND_TEST_DATABASE_URL")
    bridge=os.getenv("DOCUMIND_TEST_PGLITE_BRIDGE")
    def database(embedder=None):
        if bridge:
            from tests.pglite_transport import PipePool
            # Actual PostgreSQL SQL semantics through the embedded engine. No
            # production connection/configuration or psycopg pool validation.
            db=object.__new__(Database)
            db.embedder=embedder
            db.pool=PipePool(bridge,tmp_path/"pgdata")
            return db
        return Database(uri,allow_local=True,embedder=embedder)
    model=OfflineMiniLM(os.environ["DOCUMIND_TEST_OFFLINE_MODEL"])
    suffix=uuid.uuid4().hex
    ea,eb=f"neural-{suffix}-a@example.invalid",f"neural-{suffix}-b@example.invalid"
    pw="Synthetic private account passphrase"
    data_a=b"# Sensors\nA sensor records the temperature of lake water every hour.\n# Reports\nThe readings are submitted each Monday.\n# Budget\nThe cost ceiling is 80 dollars."
    data_b=b"# Kitchen\nThe chef prepares violet pasta on Thursdays."
    def login(c,email,signup=False):
        body={"email":email,"password":pw}
        if signup: assert c.post("/api/auth/signup",json=body).status_code==201
        res=c.post("/api/auth/login",json=body)
        assert res.status_code==200,res.text
        return {"Authorization":"Bearer "+res.json()["token"]}
    def upload(c,h,name,data):
        res=c.post("/api/private/documents",headers={**h,"x-document-name":name},content=data)
        assert res.status_code==200,res.text
        return res.json()
    def question(c,h,ids,strategy,q="How often is water temperature measured?"):
        return c.post("/api/private/ask",headers=h,json={"question":q,"document_ids":ids,"strategy":strategy,"mode":"search"})
    # Legacy documents arrive when keyword-only. Record immutable originals/chunks/history.
    db=database()
    with TestClient(create_app(tmp_path,hosted_db=db,production=True)) as c:
        a,b=login(c,ea,True),login(c,eb,True)
        assert c.get("/api/config").json()["strategies"]==["keyword"]
        a_doc=upload(c,a,"lake.md",data_a);b_doc=upload(c,b,"food.md",data_b)
        aid,bid=a_doc["id"],b_doc["id"]
        ar=f"/api/private/documents/{aid}";br=f"/api/private/documents/{bid}"
        assert a_doc["status"]=="ready" and a_doc["chunk_count"]>=3
        original=c.get(ar,headers=a).json()["chunks"]
        assert question(c,a,[aid],"keyword").status_code==200
        history=c.get("/api/private/history",headers=a).json()
    # Start the same local database with the actual offline model.
    db=database(model)
    with TestClient(create_app(tmp_path,hosted_db=db,production=True)) as c:
        a,b=login(c,ea),login(c,eb)
        assert c.get(ar,headers=a).json()["document"]["embedded_count"]==0
        assert question(c,a,[aid],"dense").status_code==409
        assert question(c,a,[aid],"keyword").status_code==200
        assert c.post(ar+"/index",headers=b).status_code==404
        assert c.post(br+"/index",headers=a).status_code==404
        first=c.post(ar+"/index",headers=a)
        assert first.status_code==200,first.text
        assert first.json()["embedded_count"]==2
        assert question(c,a,[aid],"hybrid").status_code==409
        second=c.post(ar+"/index",headers=a)
        assert second.status_code==200,second.text
        assert second.json()["embedded_count"]==a_doc["chunk_count"]
        assert c.post(ar+"/index",headers=a).json()["embedded_count"]==a_doc["chunk_count"]
        assert c.get(ar,headers=a).json()["chunks"]==original
        assert c.get(ar+"/download",headers=a).content==data_a
        assert c.get(ar,headers=a).json()["document"]["version"]==a_doc["version"]
        assert any(e["id"]==history[0]["id"] for e in c.get("/api/private/history",headers=a).json())
        assert c.get(br,headers=b).json()["document"]["embedded_count"]==0
        for strategy in ("dense","hybrid"):
            r=question(c,a,[aid],strategy)
            assert r.status_code==200,r.text
            assert r.json()["result"]["sources"][0]["text"]==original[0]["text"]
            assert all(s["document_id"]==aid for s in r.json()["result"]["sources"])
            assert question(c,b,[aid],strategy).status_code==404
        assert c.post(br+"/index",headers=b).status_code==200
        with db.pool.connection() as conn:
            rows=conn.execute("""SELECT e.owner,e.model_key,vector_dims(e.embedding) AS dim,sqrt(-(e.embedding <#> e.embedding)) AS norm
                FROM dm_embeddings e WHERE e.owner IN (SELECT id FROM dm_users WHERE email=ANY(%s))""",([ea,eb],)).fetchall()
            assert len(rows)==a_doc["chunk_count"]+b_doc["chunk_count"]
            assert len({r["owner"] for r in rows})==2
            assert all(r["model_key"]==model.model_key and r["dim"]==384 and abs(r["norm"]-1)<1e-5 for r in rows)
    # Real persistence across backend startup; cascade only this synthetic document.
    db=database(model)
    with TestClient(create_app(tmp_path,hosted_db=db,production=True)) as c:
        a,b=login(c,ea),login(c,eb)
        assert question(c,a,[aid],"dense").status_code==200
        assert question(c,b,[bid],"hybrid","Which day is pasta prepared?").status_code==200
        assert c.delete(ar,headers=a).status_code==200
        assert c.get(ar,headers=a).status_code==404
        assert c.get(br,headers=b).json()["document"]["embedded_count"]==b_doc["chunk_count"]
        with db.pool.connection() as conn:
            assert conn.execute("SELECT count(*) AS n FROM dm_embeddings WHERE owner=(SELECT id FROM dm_users WHERE email=%s)",(ea,)).fetchone()["n"]==0

    # Staged deploy: only exact synthetic owner IDs can use the loaded encoder,
    # public capabilities remain keyword-only, and other users can still use
    # keyword, originals, and persistent history.
    db=database(model)
    db.start()
    try:
        with db.pool.connection() as conn:
            allowed=conn.execute("SELECT id FROM dm_users WHERE email=%s",(eb,)).fetchone()["id"]
    finally:
        db.close()
    db=database(model)
    with TestClient(create_app(tmp_path,hosted_db=db,production=True,neural_owners={allowed})) as c:
        a,b=login(c,ea),login(c,eb)
        assert c.get("/api/config").json()["strategies"]==["keyword"]
        assert c.get("/api/auth/session").status_code==401
        assert c.get("/api/auth/session",headers=a).json()["strategies"]==["keyword"]
        assert c.get("/api/auth/session",headers=b).json()["strategies"]==["keyword","dense","hybrid"]
        new=upload(c,a,"unindexed.txt",b"Twenty-five notebooks are in cabinet Kappa.")
        assert c.post("/api/private/documents/"+new["id"]+"/index",headers=a).status_code==503
        assert question(c,a,[new["id"]],"dense").status_code==503
        assert question(c,a,[new["id"]],"keyword","notebooks").status_code==200
        assert question(c,b,[bid],"dense","pasta").status_code==200
