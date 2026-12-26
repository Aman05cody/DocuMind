import os
import json
import sqlite3
from pathlib import Path
import numpy as np
import httpx
import pytest

from app.embeddings.model import MiniLM, DEFAULT_MODELS, WEIGHTS
from app.embeddings.local import VectorStore
from app.embeddings.hosted import SupabaseVectors, HostedError
from app.ingestion.service import DocumentStore

@pytest.fixture(scope="module")
def model():
    if path:=os.getenv("DOCUMIND_TEST_OFFLINE_MODEL"):
        from app.embeddings.offline import OfflineMiniLM
        return OfflineMiniLM(path)
    if not (DEFAULT_MODELS/WEIGHTS["int8"][0]).exists():
        pytest.skip("Pinned real model file not downloaded (run embeddings CLI download)")
    return MiniLM()

def test_real_embeddings_shape_consistency(model):
    texts=["The committee meets every Monday.","A chef prepares lunch."]
    x=model.encode(texts)
    assert x.shape==(2,384)
    assert np.allclose(np.linalg.norm(x,axis=1),1,atol=1e-6)
    # Quantized dynamic batch can differ slightly with padding; test repeat and single/batch similarity.
    assert np.allclose(x,model.encode(texts),atol=1e-6)
    assert float(x[0]@model.encode([texts[0]])[0])>0.99
    with pytest.raises(ValueError,match="256"):
        model.encode(["water "*300])

def test_real_vector_store_lifecycle(tmp_path,model):
    db=DocumentStore(tmp_path/"test.db")
    a=db.add("weather.txt",b"The sensor measures water temperature each hour.")
    b=db.add("food.txt",b"A chef prepares fresh pasta for lunch.")
    v=VectorStore(db,model)
    assert v.index(a["id"])["vectors"]==1
    v.index(b["id"])
    v.index(a["id"])
    hits=v.similarity("How often is water temperature measured?")
    assert len(hits)==2 and hits[0]["document_id"]==a["id"]
    assert hits[0]["score"]>hits[1]["score"]
    assert len(v.similarity("water temperature",document_id=b["id"]))==1
    with sqlite3.connect(db.path) as c:
        assert c.execute("select count(*) from embeddings").fetchone()[0]==2
    db.reprocess(a["id"])
    assert all(h["document_id"]!=a["id"] for h in v.similarity("water temperature"))
    assert v.index(a["id"])["version"]==2
    db.delete(a["id"]);db.delete(b["id"])
    assert v.similarity("water temperature")==[]
    with sqlite3.connect(db.path) as c:
        assert c.execute("select count(*) from embeddings").fetchone()[0]==0

def test_missing_weights(tmp_path):
    with pytest.raises(FileNotFoundError):
        MiniLM(directory=tmp_path)

def test_variant_isolation(tmp_path,model):
    db=DocumentStore(tmp_path/"db")
    a=db.add("notes.txt",b"Water quality sensor")
    VectorStore(db,model).index(a["id"])
    class Different:
        model_key="different-model-revision"
        def encode(self, texts):return model.encode(texts)
    assert VectorStore(db,Different()).similarity("water")==[]

def test_hosted_adapter_rejects_privileged_key():
    with pytest.raises(ValueError):
        SupabaseVectors("https://example.supabase.co","sb_secret_fake","user")

def test_hosted_adapter_owner_and_publish_contract(tmp_path,model):
    owner="11111111-1111-4111-8111-111111111111"
    workspace="22222222-2222-4222-8222-222222222222"
    db=DocumentStore(tmp_path/"db")
    row=db.add("note.txt",b"Water quality sensor")
    local=VectorStore(db,model);local.index(row["id"])
    calls=[]
    def handler(req):
        calls.append((req.method,req.url.path))
        assert req.headers["Authorization"]=="Bearer fixture-token"
        if req.url.path=="/auth/v1/user":return httpx.Response(200,json={"id":owner})
        if req.method=="GET" and req.url.path.endswith("documind_workspaces"):
            return httpx.Response(200,json=[{"id":workspace,"owner_id":owner}] if req.url.params["id"]==f"eq.{workspace}" else [])
        if req.url.path.endswith("documind_documents") and req.method=="POST":
            assert json.loads(req.content)["status"]=="processing"
        if req.url.path.endswith("documind_documents") and req.method=="PATCH":
            return httpx.Response(200,json=[{"status":json.loads(req.content)["status"]}])
        if req.url.path.endswith("documind_embeddings"):
            assert len(json.loads(json.loads(req.content)[0]["embedding"]))==384
        if req.url.path.endswith("documind_match_vectors"):return httpx.Response(200,json=[])
        return httpx.Response(201)
    with SupabaseVectors("https://example.supabase.co","sb_publishable_fixture","fixture-token",httpx.MockTransport(handler)) as cloud:
        with pytest.raises(HostedError):cloud.publish_document(owner,local,row["id"])
        result=cloud.publish_document(workspace,local,row["id"])
        assert result["status"]=="ready"
        assert cloud.similarity(workspace,model.model_key,model.encode(["water"])[0])==[]
        cloud.delete_document(workspace,row["id"])
    assert ("POST",f"/storage/v1/object/documind-private/{owner}/{workspace}/{row['id']}/original") in calls
    assert calls[-1]==("DELETE","/rest/v1/documind_documents")
