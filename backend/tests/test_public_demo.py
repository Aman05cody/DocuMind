from fastapi.testclient import TestClient
from app.workspace_api import create_app

def test_public_demo_denies_private_even_with_valid_token(tmp_path,monkeypatch):
    monkeypatch.setenv("DOCUMIND_LOCAL_TOKEN","a"*32)
    monkeypatch.setenv("DOCUMIND_AUTH_MODE","local")
    with TestClient(create_app(tmp_path,public_only=True,verify=lambda _: "11111111-1111-1111-1111-111111111111")) as c:
        assert c.get("/health").json()["mode"]=="public_demo"
        assert c.get("/api/config").json()["private_configured"] is False
        auth={"authorization":"Bearer "+"a"*32}
        for path in ("/api/private/documents","/api/private/history"):
            assert c.get(path,headers=auth).status_code==403
        assert c.post("/api/private/ask",headers=auth,json={"question":"lake"}).status_code==403
        assert c.post("/api/private/documents",headers=auth,content=b"test").status_code==403
        assert not (tmp_path/"private").exists()
        assert len(c.get("/api/demo/documents").json())==12
        assert c.post("/api/demo/ask",json={"question":"thermistor"}).json()["result"]["status"]=="retrieval_only"
