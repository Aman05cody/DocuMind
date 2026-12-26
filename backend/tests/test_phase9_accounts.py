"""Real SQLite accounts and ingestion; injected provider is explicitly a test double."""
import json, sqlite3, time
from fastapi.testclient import TestClient
from app.workspace_api import create_app
from app.generation.provider import ProviderError

def register(c,email):
    creds={"email":email,"password":"unique test passphrase 123"}
    assert c.post("/api/auth/signup",json=creds).status_code==201
    r=c.post("/api/auth/login",json=creds)
    assert r.status_code==200
    return {"Authorization":"Bearer "+r.json()["token"]}

def test_account_lifecycle_and_isolation(monkeypatch,tmp_path):
    monkeypatch.setenv("DOCUMIND_AUTH_MODE","accounts")
    with TestClient(create_app(tmp_path)) as c:
        a=register(c,"alice@example.invalid")
        b=register(c,"bob@example.invalid")
        raw=b"Purple lantern records. Seven spare lanterns are stored in the cabinet."
        d=c.post("/api/private/documents",headers={**a,"x-document-name":"../lantern.txt"},content=raw).json()
        assert d["status"]=="ready" and d["name"]=="lantern.txt"
        doc=d["id"];path="/api/private/documents/"+doc
        assert c.get(path+"/download",headers=a).content==raw
        assert "attachment" in c.get(path+"/download",headers=a).headers["content-disposition"]
        for route in [path,path+"/download"]:
            assert c.get(route,headers=b).status_code==404
        assert c.delete(path,headers=b).status_code==404
        assert c.get("/api/demo/documents/"+doc).status_code==404
        assert c.post("/api/private/ask",headers=b,json={"question":"lanterns","document_ids":[doc]}).status_code==404
        first=c.post("/api/private/ask",headers=a,json={"question":"lanterns","document_ids":[doc]}).json()
        follow=c.post("/api/private/ask",headers=a,json={"question":"How many?","document_ids":[doc],"follow_up":True}).json()
        assert first["result"]["sources"] and follow["result"]["sources"]
        assert c.get("/api/private/history",headers=b).json()==[]
        assert c.get("/api/private/documents",headers=b).json()==[]
        assert c.post("/api/auth/logout",headers=a).status_code==200
        assert c.get(path,headers=a).status_code==401
    # Application reconstruction, real on-disk account/database.
    with TestClient(create_app(tmp_path)) as c:
        creds={"email":"alice@example.invalid","password":"unique test passphrase 123"}
        a2={"Authorization":"Bearer "+c.post("/api/auth/login",json=creds).json()["token"]}
        assert c.get(path+"/download",headers=a2).content==raw
        assert len(c.get("/api/private/history",headers=a2).json())==2
        assert c.delete(path,headers=a2).status_code==200
        assert c.get(path+"/download",headers=a2).status_code==404
        assert c.get("/api/private/history",headers=a2).json()==[]
        with sqlite3.connect(tmp_path/"accounts.sqlite") as db:
            assert db.execute("select count(*) from users").fetchone()[0]==2
            assert all(len(x[0])==32 for x in db.execute("select password_hash from users"))
            assert all(len(x[0])==32 for x in db.execute("select digest from sessions"))
            db.execute("update sessions set expires=?",(time.time()-1,))
        assert c.get("/api/private/documents",headers=a2).status_code==401

def test_provider_opt_in_and_public_lock(monkeypatch,tmp_path):
    monkeypatch.setenv("DOCUMIND_AUTH_MODE","accounts")
    monkeypatch.setenv("DOCUMIND_ENABLE_GROQ","1")
    class Fake:
        model="synthetic-test-double"
        calls=[]
        fail=False
        def complete(self,messages):
            self.calls.append(messages)
            if self.fail: raise ProviderError("simulated timeout")
            src=json.loads(messages[1]["content"])["sources"][0]
            return json.dumps({"status":"answered","claims":[{"text":"The lantern count is seven.","evidence":[{"source_id":src["source_id"],"quote":src["text"]}]}]})
    fake=Fake()
    with TestClient(create_app(tmp_path/"local",provider_override=fake)) as c:
        a=register(c,"local@example.invalid")
        doc=c.post("/api/private/documents",headers={**a,"x-document-name":"a.txt"},content=b"There are seven spare lanterns in storage.").json()
        assert doc["status"]=="ready" and doc["chunk_count"]>0
        assert c.post("/api/private/ask",headers=a,json={"question":"lanterns"}).json()["result"]["status"]=="retrieval_only"
        assert len(fake.calls)==0
        r=c.post("/api/private/ask",headers=a,json={"question":"lanterns","allow_provider":True}).json()["result"]
        assert r["status"]=="answered" and r["claims"][0]["evidence"][0]["source_id"]=="S1"
        citation=r["claims"][0]["evidence"][0]
        detail=c.get("/api/private/documents/"+doc["id"],headers=a).json()
        assert r["sources"][0]["document_id"]==doc["id"]
        assert any(chunk["id"]==citation["chunk_id"] and citation["quote"] in chunk["text"] for chunk in detail["chunks"])
        assert c.post("/api/private/ask",headers=a,json={"question":"unrelatedxyzquery","allow_provider":True}).json()["result"]["status"]=="insufficient_evidence"
        fake.fail=True
        assert c.post("/api/private/ask",headers=a,json={"question":"lanterns","allow_provider":True}).json()["result"]["status"]=="retrieval_only"
    with TestClient(create_app(tmp_path/"public",public_only=True,provider_override=fake)) as c:
        assert c.post("/api/auth/signup",json={"email":"a@example.invalid","password":"test passphrase 123"}).status_code==403
        assert c.post("/api/demo/ask",json={"question":"thermistor","allow_provider":True}).json()["result"]["status"]=="retrieval_only"
        assert len(fake.calls)==2
        assert not (tmp_path/"public"/"accounts.sqlite").exists()

def test_invalid_auth_and_rate_limit(monkeypatch,tmp_path):
    monkeypatch.setenv("DOCUMIND_AUTH_MODE","accounts")
    with TestClient(create_app(tmp_path)) as c:
        assert c.post("/api/auth/signup",json={"email":"a@example.invalid","password":"short"}).status_code==400
        assert c.post("/api/auth/login",json={"email":"a@example.invalid","password":"wrong"}).status_code==401
        assert c.post("/api/auth/signup",content=b"x"*4097).status_code==413
        for _ in range(9): assert c.post("/api/auth/login",json={}).status_code==422
        assert c.post("/api/auth/login",json={}).status_code==429
