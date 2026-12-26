"""Opt-in production API smoke test; synthetic account, generated harmless documents.
Run from the repo with backend requirements installed. No passwords or tokens printed.
Deletes only the test documents uploaded by this run, never an existing production row.
"""
import argparse, http.cookiejar, json, os, secrets, sys, time, urllib.request
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from tests.fixtures.sample_documents import docx,pdf
from production_acceptance import req,FRONT

def main():
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,required=True);a=p.parse_args()
    label="dmreview-"+secrets.token_hex(5)
    form={"email":label+"@example.invalid","password":secrets.token_urlsafe(24)}
    fd=os.open(a.state,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,"w") as f:json.dump({"form":form,"files":[]},f)
    print("Synthetic account:",form["email"],flush=True)
    jar=http.cookiejar.CookieJar();client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    def call(path,method="GET",data=None,expected=200,**kwargs):
        return req(path,method,data,expected=expected,base=FRONT,origin=FRONT if method!="GET" else None,client=client,**kwargs)
    def check(desc,work):
        start=time.monotonic()
        try:
            result=work();print(f"PASS {desc} ({time.monotonic()-start:.2f}s)",flush=True);return result
        except Exception as e:
            print(f"FAIL {desc}: {type(e).__name__}: {e}",flush=True);return None
    def insist(v):
        if not v:raise AssertionError("expected condition was false")
        return True
    if check("Production private account configuration and Groq enabled",lambda:insist((c:=call("config"))["private_configured"] and c["generation"]=="opt_in_groq")) is None:return
    if check("Signup HTTP 201",lambda:call("auth/signup","POST",form,expected=201)) is None:return
    if check("Login via Vercel HttpOnly cookie",lambda:insist(call("auth/login","POST",form)=={"authenticated":True})) is None:return
    check("Subsequent session request (cookie survives new request)",lambda:insist(call("auth/session")["email"]==form["email"]))
    check("Initially empty document library",lambda:insist(call("private/documents")==[]))
    check("Duplicate account rejected",lambda:call("auth/signup","POST",form,expected=400))
    files={
     label+".pdf":(pdf(("The fictional review greenhouse stores nineteen amber seed packets.",)),"amber seed packets"),
     label+".docx":(docx(),"Observations were recorded every Monday."),
     label+".txt":(b"The fictional review lab stores seventeen violet notebooks in cabinet Kappa.","seventeen violet notebooks"),
     label+".md":(b"# Test greenhouse\nThe fictional greenhouse has eleven silver watering cans.","eleven silver watering cans"),
    }
    ids={}
    try:
        for name,(data,fact) in files.items():
            result=check("Upload "+name,lambda n=name,d=data:call("private/documents","POST",d,headers={"X-Document-Name":n,"Content-Type":"application/octet-stream"}))
            if result and result.get("id"):
                ids[name]=result["id"]
                a.state.write_text(json.dumps({"form":form,"files":ids}))
                check("Ready/extracted "+name,lambda d=result,f=fact:insist(d["status"]=="ready" and d["chunk_count"]>=1 and any(f.lower() in x["text"].lower() for x in call("private/documents/"+d["id"])["chunks"])))
        target=label+".txt"
        if target in ids:
            doc=ids[target]
            query={"question":"violet notebooks","document_ids":[doc],"mode":"search","strategy":"keyword"}
            check("Keyword search returns correct source",lambda:insist(any(s["document_id"]==doc and "seventeen violet notebooks" in s["text"] for s in call("private/ask","POST",query)["result"]["sources"])))
            def grounded():
                r=call("private/ask","POST",{"question":"How many violet notebooks does the lab store in cabinet Kappa?","document_ids":[doc],"strategy":"keyword","allow_provider":True})["result"]
                source_map={s["source_id"]:s for s in r["sources"]}
                assert r["status"]=="answered" and r["provider"] and r["claims"],r["status"]
                assert "seventeen" in r["answer"].lower() or "17" in r["answer"]
                for claim in r["claims"]:
                    for e in claim["evidence"]:
                        s=source_map[e["source_id"]]
                        assert s["document_id"]==doc and e["quote"] in s["text"] and e["chunk_id"]==s["chunk_id"]
                print("  provider:",r["provider"],"answer:",r["answer"],flush=True)
                return True
            check("Real Groq answer and citation evidence",grounded)
            check("Absent evidence abstains without answer",lambda:insist((r:=call("private/ask","POST",{"question":"xylophonic quasar obelisk","document_ids":[doc],"allow_provider":True})["result"])["status"]=="insufficient_evidence" and r["answer"] is None))
            check("Persisted history",lambda:insist(len(call("private/history"))>=2))
            check("Original document bytes match",lambda:insist(call("private/documents/"+doc+"/download",raw=True)==files[target][0]))
        check("Logout",lambda:call("auth/logout","POST"))
        check("Logged out session rejected",lambda:call("auth/session",expected=401))
        check("Login again / persistent library",lambda:insist(call("auth/login","POST",form)=={"authenticated":True} and len(call("private/documents"))==len(ids)))
    finally:
        for name,doc in ids.items():
            check("Delete only synthetic document "+name,lambda doc=doc:call("private/documents/"+doc,"DELETE"))
            check("Deleted document no longer accessible "+name,lambda doc=doc:call("private/documents/"+doc,expected=404))
        check("Test library empty after deletion",lambda:insist(call("private/documents")==[]))
        check("Final logout",lambda:call("auth/logout","POST"))
    print("Test account is intentionally retained; no genuine records modified.",flush=True)
if __name__=="__main__":main()
