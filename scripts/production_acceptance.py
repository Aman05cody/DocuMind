"""Opt-in deployed DocuMind acceptance. Two synthetic accounts, no real user data.
Run once with --state /tmp/dm-acceptance.json, then --after-restart after a real
Render restart. The private state file is never committed; no tokens printed.
"""
import argparse, http.cookiejar, json, os, secrets, sys, urllib.error, urllib.request
from pathlib import Path

FRONT="https://frontend-gilt-eight-34.vercel.app"
BACK="https://documind-api-cyx4.onrender.com"
DATA=b"The Aurora laboratory stores exactly seventeen violet notebooks in cabinet Kappa."
def req(path,method="GET",data=None,token=None,expected=200,origin=None,client=None,raw=False,base=BACK,headers=None):
    h={"Accept":"application/json",**(headers or {})}
    if token:h["Authorization"]="Bearer "+token
    if origin:h["Origin"]=origin
    if isinstance(data,dict):data=json.dumps(data).encode();h["Content-Type"]="application/json"
    q=urllib.request.Request(base+"/api/"+path,data=data,headers=h,method=method)
    try:r=(client or urllib.request.build_opener()).open(q,timeout=85)
    except urllib.error.HTTPError as exc:r=exc
    body=r.read()
    if r.code!=expected:raise AssertionError(f"{method} {path}: HTTP {r.code}, expected {expected}")
    return body if raw else json.loads(body)
def mark(x):print("PASS "+x,flush=True)
def login(form):return req("auth/login","POST",form)["token"]
def main():
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,required=True);p.add_argument("--after-restart",action="store_true");a=p.parse_args()
    config=req("config");front=req("config",base=FRONT)
    assert config["storage"]==front["storage"]=="postgresql" and config["private_configured"]==front["private_configured"]==True
    assert config["sample_enabled"]==front["sample_enabled"]==False
    mark("production config through both origins")
    req("demo/documents",expected=404);req("demo/documents",base=FRONT,expected=404);req("private/documents",expected=401);mark("sample disabled and unauthenticated access denied")
    if a.after_restart:
        s=json.loads(a.state.read_text()); t=login(s["forms"][0]);route="private/documents/"+s["doc"]
        assert req(route+"/download",token=t,raw=True)==DATA
        assert any(x["id"]==s["entry"] for x in req("private/history",token=t));mark("document and history after restart")
        req(route,"DELETE",token=t);req(route,token=t,expected=404);assert req("private/documents",token=t)==[]
        mark("synthetic document deleted")
        req("auth/logout","POST",token=t);mark("logout");return
    prefix=secrets.token_hex(6);forms=[{"email":f"dmtest-{prefix}-{i}@example.invalid","password":secrets.token_urlsafe(24)} for i in range(2)]
    s={"forms":forms};fd=os.open(a.state,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,"w") as f:json.dump(s,f)
    for f in forms:req("auth/signup","POST",f,expected=201,base=FRONT,origin=FRONT)
    mark("two isolated account registrations using Vercel proxy")
    req("auth/signup","POST",forms[0],expected=400,base=FRONT,origin=FRONT)
    req("auth/signup","POST",{**forms[0],"email":forms[0]["email"].upper()},expected=400,base=FRONT,origin=FRONT)
    mark("duplicate and case-insensitive duplicate signup rejected")
    a1,b=map(login,forms)
    for t in (a1,b):
        assert req("private/documents",token=t)==[] and req("private/history",token=t)==[]
    mark("successful login and empty private libraries")
    jar=http.cookiejar.CookieJar();client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    assert req("auth/login","POST",forms[0],base=FRONT,origin=FRONT,client=client)=={"authenticated":True}
    assert req("auth/session",base=FRONT,client=client)["email"]==forms[0]["email"]
    assert req("private/documents",base=FRONT,client=client)==[]
    mark("Vercel cookie session persistence")
    d=req("private/documents","POST",DATA,headers={"X-Document-Name":"aurora-test.txt","Content-Type":"text/plain"},origin=FRONT,base=FRONT,client=client)
    assert d["status"]=="ready" and d["chunk_count"]>0
    route="private/documents/"+d["id"];s["doc"]=d["id"];a.state.write_text(json.dumps(s))
    detail=req(route,token=a1);assert DATA.decode() in detail["chunks"][0]["text"];mark("real upload, extraction and chunking")
    assert req(route+"/download",token=a1,raw=True)==DATA
    req(route,token=b,expected=404);req(route+"/download",token=b,expected=404)
    req("private/ask","POST",{"question":"notebooks","document_ids":[d["id"]]},token=b,expected=404)
    assert req("private/history",token=b)==[];mark("cross-account document, download, retrieval and history isolation")
    answer=req("private/ask","POST",{"question":"How many violet notebooks are stored in cabinet Kappa?","document_ids":[d["id"]],"strategy":"keyword","allow_provider":True},base=FRONT,origin=FRONT,client=client)
    res=answer["result"];assert res["sources"] and res["sources"][0]["document_id"]==d["id"];mark("keyword retrieval and source references")
    print("GROQ_RESULT",res["status"],"provider",res.get("provider"),flush=True)
    if res["status"]=="answered" and res.get("provider") and res.get("claims"):mark("real Groq grounded answer with validated source claims")
    else:print("BLOCKED real Groq answer",flush=True)
    s["entry"]=answer["id"];a.state.write_text(json.dumps(s))
    assert any(x["id"]==answer["id"] for x in req("private/history",token=a1))
    req("private/history/"+answer["id"],"PATCH",{"title":"Aurora acceptance"},token=a1)
    req("private/history/"+answer["id"],"DELETE",token=b,expected=404);mark("persistent history, rename and cross-account history rejection")
    req("auth/logout","POST",base=FRONT,origin=FRONT,client=client)
    req("auth/session",base=FRONT,client=client,expected=401)
    req("auth/logout","POST",token=a1);req(route,token=a1,expected=401)
    t=login(forms[0]);assert req(route+"/download",token=t,raw=True)==DATA;mark("logout, token revocation, subsequent login and persisted original")
    if "dense" in config.get("strategies",[]):
        for strategy in ("dense","hybrid"):
            r=req("private/ask","POST",{"question":"notebooks","mode":"search","strategy":strategy,"document_ids":[d["id"]]},token=t)
            assert r["result"]["sources"];mark(strategy+" retrieval")
    else:print("BLOCKED semantic/hybrid: runtime not enabled",flush=True)
    req("auth/logout","POST",token=t);req("auth/logout","POST",token=b)
    print("READY for real backend restart and persistence/deletion checks",flush=True)
if __name__=="__main__":main()
