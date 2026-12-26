"""Repeatable, small self-authored retrieval benchmark (not external/human-independent validation)."""
import argparse,json,time,statistics,tempfile,platform,resource
from pathlib import Path
from app.ingestion.service import DocumentStore
from app.embeddings.model import MiniLM
from app.embeddings.local import VectorStore
from app.retrieval.search import SearchEngine,pack_context

ROOT=Path(__file__).parent/"retrieval_fixtures"

def metrics(rows,rels,k):
    ids=[r["name"]+"|"+r["section_path"][-1] for r in rows[:k]]
    relevant=set(rels);matches=set(ids)&relevant
    rr=next((1/(i+1) for i,x in enumerate(ids) if x in relevant),0)
    return {"precision":len(matches)/k,"recall":len(matches)/len(relevant),"mrr":rr}

def evaluate(engine,questions,strategy,candidates):
    output=[];lat=[]
    for q in questions:
        start=time.perf_counter()
        rows=engine.search(q["query"],strategy=strategy,top_k=5,candidates=candidates)
        elapsed=(time.perf_counter()-start)*1000;lat.append(elapsed)
        output.append({"id":q["id"],"query":q["query"],"relevant":q["relevant"],
                      "ranked":[{"label":r["name"]+"|"+r["section_path"][-1],"score":r["score"]} for r in rows],
                      "elapsed_ms":round(elapsed,3),
                      "metrics":{str(k):metrics(rows,q["relevant"],k) for k in (1,3,5)}})
    aggregate={str(k):{m:round(statistics.mean(x["metrics"][str(k)][m] for x in output),6) for m in ("precision","recall","mrr")} for k in (1,3,5)}
    return {"metrics":aggregate,"latency_ms":{"median":round(statistics.median(lat),3),"p95":round(sorted(lat)[max(0,__import__("math").ceil(.95*len(lat))-1)],3)},"queries":output}

def main():
    p=argparse.ArgumentParser();p.add_argument("--without-reranker",action="store_true");a=p.parse_args()
    corpus=json.loads((ROOT/"corpus.json").read_text());qs=json.loads((ROOT/"questions.json").read_text())
    m=MiniLM();r=None
    if not a.without_reranker:
        from app.retrieval.reranker import CrossEncoder
        r=CrossEncoder()
    with tempfile.TemporaryDirectory() as tmp:
        s=DocumentStore(Path(tmp)/"eval.db");v=VectorStore(s,m)
        count=0;labels=set()
        for name,sections in corpus.items():
            body="\n\n".join("# "+h+"\n"+text for h,text in sections.items())
            meta=s.add(name,body.encode())
            assert meta["status"]=="ready",meta
            count+=v.index(meta["id"])["vectors"]
            for ch in s.chunks(meta["id"]): labels.add(name+"|"+ch["section_path"][-1])
        assert all(set(q["relevant"])<=labels for split in qs.values() for q in split)
        engine=SearchEngine(v,r);methods=["dense","keyword","hybrid"]+([] if r is None else ["rerank"])
        # fixed candidate depth and RRF constant. Select on tuning only, with simple latency-aware tie-breaking.
        tuning={method:evaluate(engine,qs["tune"],method,12) for method in methods}
        winner=max(methods,key=lambda x:(tuning[x]["metrics"]["5"]["recall"],tuning[x]["metrics"]["5"]["mrr"],-tuning[x]["latency_ms"]["median"]))
        test={method:evaluate(engine,qs["test"],method,12) for method in methods}
        print(json.dumps({"dataset":"Self-authored synthetic knowledge base; relevance labels authored before evaluation, not independently human validated",
                          "documents":len(corpus),"chunks":count,"tune_queries":len(qs["tune"]),"test_queries":len(qs["test"]),
                          "candidate_depth":12,"rrf_constant":60,"selection":"Tune-only Recall@5 then MRR@5 then lowest median latency",
                          "selected":winner,"platform":platform.platform(),"peak_parent_rss_mib":round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,2),
                          "tune":tuning,"test":test},indent=2))
if __name__=="__main__":main()
