"""Offline only: real BM25/ASGI pipeline, frozen-public index vs rebuild baseline.
No model execution, provider network, or private data. Run from backend/.
"""
import argparse, json, math, platform, statistics, tempfile, time, os
from pathlib import Path
try: import resource
except ImportError: resource=None
from fastapi.testclient import TestClient
from app.ingestion.service import DocumentStore
from app.embeddings.local import VectorStore
from app.retrieval.search import SearchEngine,FrozenDemoSearch
from app.workspace_api import create_app,LexicalOnly

FIX=Path(__file__).parent/"retrieval_fixtures"
def read(name):return json.loads((FIX/name).read_text())
def ms(t):return (time.perf_counter()-t)*1000
def summary(values):
    return {"n":len(values),"median_ms":round(statistics.median(values),3),
            "p95_ms":round(sorted(values)[math.ceil(.95*len(values))-1],3),
            "mean_ms":round(statistics.mean(values),3)}
def label(r):return r["name"]+"|"+r["section_path"][-1]
def metrics(rows,relevant,k):
    actual=[label(r) for r in rows[:k]]
    hits=set(actual)&set(relevant)
    return {"precision":len(hits)/k,"recall":len(hits)/len(relevant),
            "mrr":next((1/(i+1) for i,r in enumerate(actual) if r in relevant),0)}
def aggregate(rows):
    return {str(k):{m:round(statistics.mean(r["metrics"][str(k)][m] for r in rows),6)
                    for m in ("precision","recall","mrr")} for k in (1,3,5)}
def rss(who):
    if not resource:return None
    x=resource.getrusage(who).ru_maxrss
    return round(x/(1024**2 if platform.system()=="Darwin" else 1024),3)
def main():
    parser=argparse.ArgumentParser();parser.add_argument("--output",type=Path);args=parser.parse_args()
    cpu=time.process_time();wall=time.perf_counter()
    corpus=read("corpus.json");questions=read("questions.json")["test"];gold=read("phase7_gold.json")
    assert set(gold["answers"])=={q["id"] for q in questions}
    for q in questions:
        text=" ".join(corpus[n][h] for n,h in (r.split("|",1) for r in q["relevant"]))
        assert all(a.casefold() in text.casefold() for a in gold["answers"][q["id"]]),q
    with tempfile.TemporaryDirectory() as tmp:
        ds=DocumentStore(Path(tmp)/"demo-v1.sqlite")
        ingestion=[];lookup={}
        for n,sections in corpus.items():
            data="\n\n".join(f"## {h}\n{t}" for h,t in sections.items()).encode()
            t=time.perf_counter();d=ds.add(n,data);elapsed=ms(t)
            assert d["status"]=="ready",d
            chunks=ds.chunks(d["id"])
            ingestion.append({"document":n,"bytes":len(data),"chunks":len(chunks),"ms":round(elapsed,3)})
            for chunk in chunks: lookup[chunk["id"]]=(d,chunk)
        vector=VectorStore(ds,LexicalOnly());engine=SearchEngine(vector)
        t=time.perf_counter();cached=FrozenDemoSearch(vector);build=ms(t)
        times={"rebuild":[],"cached":[]};ranked={};equivalent=0
        # Alternate order each round; same fixed dataset/query/candidate depth.
        for repeat in range(5):
            for q in questions:
                outputs={}
                for name,obj in ([("rebuild",engine),("cached",cached)] if repeat%2==0 else [("cached",cached),("rebuild",engine)]):
                    t=time.perf_counter();rows=obj.search(q["query"],strategy="keyword",top_k=5,candidates=20)
                    times[name].append(ms(t));outputs[name]=rows
                assert outputs["rebuild"]==outputs["cached"],q["id"]
                equivalent+=1
                if repeat==0:ranked[q["id"]]=outputs["cached"]
        cached.close()
        records=[];negative=[];api_times=[];valid=total=0
        with TestClient(create_app(tmp,demo_limit=100)) as client:
            t=time.perf_counter();r=client.get("/api/demo/documents");startup=ms(t)
            assert r.status_code==200
            for q in questions+gold["unanswerable"]:
                t=time.perf_counter();response=client.post("/api/demo/ask",json={"question":q["query"],"top_k":5});elapsed=ms(t)
                assert response.status_code==200,response.text
                api_times.append(elapsed);result=response.json()["result"];sources=result["sources"]
                assert [s["source_id"] for s in sources]==[f"S{i+1}" for i in range(len(sources))]
                for s in sources:
                    total+=1;d,ch=lookup[s["chunk_id"]]
                    ok=s["document_id"]==d["id"] and s["name"]==d["name"] and s["text"]==ch["text"] and s["section_path"]==ch["section_path"] and s["page_start"]==ch["page_start"] and s["version"]==ch["version"]
                    valid+=int(ok);assert ok
                if q["id"].startswith("Q"):
                    rows=ranked[q["id"]];joined=" ".join(s["text"] for s in sources).casefold()
                    records.append({"id":q["id"],"question":q["query"],"relevant":q["relevant"],
                                    "gold_answer_fragments":gold["answers"][q["id"]],
                                    "ranked":[label(s) for s in rows],"api_sources":[label(s) for s in sources],
                                    "metrics":{str(k):metrics(rows,q["relevant"],k) for k in (1,3,5)},
                                    "all_gold_fragments_present":all(g.casefold() in joined for g in gold["answers"][q["id"]]),
                                    "all_relevant_passages_present":set(q["relevant"])<=set(label(s) for s in sources),
                                    "api_ms":round(elapsed,3),"generated_answer":result["answer"]})
                else:
                    negative.append({**q,"status":result["status"],"sources":len(sources),
                                     "api_ms":round(elapsed,3),"generated_answer":result["answer"]})
        child=resource.getrusage(resource.RUSAGE_CHILDREN) if resource else None
        report={"dataset":"Self-authored 12 Markdown documents; prior 20 held-out relevance labels and Phase 7 answer fragments inspected against source text; no independent human assessor or LLM judge",
                "platform":platform.platform(),"python":platform.python_version(),"logical_cpus":os.cpu_count(),
                "documents":len(ingestion),"chunks":len(lookup),"answerable_queries":len(records),"unanswerable_queries":len(negative),
                "ingestion":{"sum_ms":round(sum(r["ms"] for r in ingestion),3),"per_document":summary([r["ms"] for r in ingestion]),"documents":ingestion},
                "retrieval":{"metrics":aggregate(records),"candidate_depth":20,"rebuild":summary(times["rebuild"]),"cached":summary(times["cached"]),
                             "equal_rankings_and_scores":equivalent,"cache_build_ms":round(build,3)},
                "api":{"demo_list_existing_db_ms":round(startup,3),"end_to_end_asgi":summary(api_times),
                       "exact_source_references":{"valid":valid,"total":total},
                       "answerable_all_gold_fragments_present":sum(x["all_gold_fragments_present"] for x in records),
                       "answerable_all_relevant_passages_present":sum(x["all_relevant_passages_present"] for x in records),
                       "unanswerable_no_matches":sum(x["status"]=="insufficient_evidence" for x in negative),
                       "unanswerable_no_generated_answer":sum(x["generated_answer"] is None for x in negative),
                       "generated_answer_correctness":None,"generated_answer_groundedness":None,
                       "queries":records,"unanswerables":negative},
                "resource":{"parent_cpu_seconds":round(time.process_time()-cpu,3),"children_cpu_seconds":round(child.ru_utime+child.ru_stime,3) if child else None,
                            "parent_peak_rss_mib":rss(resource.RUSAGE_SELF) if resource else None,
                            "max_child_peak_rss_mib":rss(resource.RUSAGE_CHILDREN) if resource else None,
                            "wall_seconds":round(time.perf_counter()-wall,3)},
                "limitations":["Small synthetic corpus, no independent human grading or live LLM.","ASGI in-process serial latency excludes browser, internet, hosted cold start and model inference.","Parent and max-child RSS measured separately; not combined instantaneous host memory.","Cached index valid only for immutable demo; private retrieval remains uncached.","Historical Phase 4 dense/hybrid/reranking comparisons not re-run; no ONNX or provider calls."]}
    output=json.dumps(report,indent=2)
    if args.output:args.output.write_text(output+"\n")
    print(output)
if __name__=="__main__":main()
