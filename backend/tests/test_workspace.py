from fastapi.testclient import TestClient
from app.workspace_api import create_app
from uuid import UUID

def test_workspace(tmp_path):
    identities={"alice":"11111111-1111-1111-1111-111111111111","bob":"22222222-2222-2222-2222-222222222222"}
    c=TestClient(create_app(tmp_path,verify=identities.get))
    a={"Authorization":"Bearer alice"}; b={"Authorization":"Bearer bob"}
    assert c.get("/api/private/documents").status_code==401
    assert c.get("/api/private/documents",headers={"Authorization":"Bearer invalid"}).status_code==401
    docs=c.get("/api/demo/documents").json()
    assert len(docs)==12 and sum(d["chunk_count"] for d in docs)==36
    assert c.post("/api/demo/documents",content=b"test").status_code==403
    assert c.delete("/api/demo/documents/"+docs[0]["id"]).status_code==403
    r=c.post("/api/demo/ask",json={"question":"thermistor reference bath"}).json()
    assert r["result"]["status"]=="retrieval_only" and r["result"]["sources"]
    assert c.get("/api/demo/history").json()==[]
    d=c.post("/api/private/documents",headers={**a,"x-document-name":"private.txt"},content=b"Confidential purple lantern inventory. There are seven spare lanterns.").json()
    assert d["status"]=="ready"
    id=d["id"]
    assert c.get("/api/private/documents",headers=b).json()==[]
    assert c.get("/api/private/documents/"+id,headers=b).status_code==404
    assert c.get("/api/demo/documents/"+id).status_code==404
    assert c.get("/api/private/documents/"+id,headers=a).json()["chunks"]
    r=c.post("/api/private/ask",headers=a,json={"question":"lanterns","document_ids":[id]}).json()
    assert r["result"]["sources"][0]["document_id"]==id
    assert c.post("/api/private/ask",headers=b,json={"question":"lanterns","document_ids":[id]}).status_code==404
    assert len(c.get("/api/private/history",headers=a).json())==1
    assert c.get("/api/private/history",headers=b).json()==[]
    assert c.post("/api/private/documents/"+id+"/reprocess",headers=a).json()["version"]==2
    assert c.get("/api/private/history",headers=a).json()==[]
    assert c.delete("/api/private/documents/"+id,headers=a).status_code==200
    assert c.get("/api/private/documents",headers=a).json()==[]
    assert c.get("/api/evaluation").json()["test_queries"]==20
    assert c.post("/api/private/documents",headers={**a,"x-document-name":"large.txt"},content=b"x"*(5*1024*1024+1)).status_code==413

def test_demo_rate_limit(tmp_path):
    c=TestClient(create_app(tmp_path,demo_limit=1))
    assert c.post("/api/demo/ask",json={"question":"calibration"}).status_code==200
    assert c.post("/api/demo/ask",json={"question":"temperature"}).status_code==429
