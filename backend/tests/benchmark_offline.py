"""Reproducible offline neural release gate. Real weights, held-out synthetic IR fixture."""
import argparse
import json
from pathlib import Path
import platform
import resource
import statistics
import tempfile
import time
import numpy as np
from app.embeddings.offline import OfflineMiniLM, MODEL_SHA256
from app.embeddings.local import VectorStore
from app.ingestion.service import DocumentStore
from app.retrieval.search import SearchEngine
from tests.measure_embeddings import PAIRS
from tests.evaluate_retrieval import ROOT, evaluate

def timed(fn):
    start=time.perf_counter(); cpu=time.process_time()
    result=fn()
    return result, {"wall_ms":round((time.perf_counter()-start)*1000,3),"cpu_ms":round((time.process_time()-cpu)*1000,3)}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("weights",type=Path); p.add_argument("--batch-size",type=int,default=2)
    p.add_argument("--out",type=Path,required=True); a=p.parse_args()
    model,load=timed(lambda:OfflineMiniLM(a.weights,a.batch_size))
    texts=[s for pair in PAIRS for s in pair]
    vectors,short=timed(lambda:model.encode(texts))
    triples=vectors.reshape(len(PAIRS),3,384)
    pos=(triples[:,0]*triples[:,1]).sum(1); neg=(triples[:,0]*triples[:,2]).sum(1)
    reference=json.loads((ROOT.parents[2]/"evals"/"phase3_fp32.json").read_text())
    delta=max(float(np.max(abs(pos-reference["positive_cosines"]))),float(np.max(abs(neg-reference["negative_cosines"]))))
    norm_error=float(np.max(abs(np.linalg.norm(vectors,axis=1)-1)))
    assert vectors.shape==(18,384) and np.isfinite(vectors).all() and norm_error<1e-6 and delta<1e-5 and (pos>neg).all()
    independent=model.encode([texts[0]])[0]
    assert np.max(np.abs(independent-vectors[0]))<2e-6
    long_text="The field scientist measures water temperature and logs the observation every hour. "*14
    # Trim via repeated checks of actual tokenizer's token count.
    while len(model.tok.encode(long_text).ids)>256: long_text=long_text[:-20].rstrip()
    token_count=len(model.tok.encode(long_text).ids)
    long_times=[]
    for _ in range(5):
        v,t=timed(lambda:model.encode([long_text])); long_times.append(t)
        assert v.shape==(1,384) and np.isfinite(v).all()
    corpus=json.loads((ROOT/"corpus.json").read_text());questions=json.loads((ROOT/"questions.json").read_text())
    with tempfile.TemporaryDirectory() as d:
        store=DocumentStore(Path(d)/"eval.db"); vectorstore=VectorStore(store,model)
        chunks=0; start=time.perf_counter();cpu=time.process_time()
        for name,sections in corpus.items():
            data="\n\n".join("# "+heading+"\n"+text for heading,text in sections.items()).encode()
            doc=store.add(name,data);assert doc["status"]=="ready",doc
            chunks+=vectorstore.index(doc["id"])["vectors"]
        ingest={"wall_ms":round((time.perf_counter()-start)*1000,3),"cpu_ms":round((time.process_time()-cpu)*1000,3)}
        engine=SearchEngine(vectorstore)
        methods={method:evaluate(engine,questions["test"],method,12) for method in ("keyword","dense","hybrid")}
    metrics={
        "platform":platform.platform(),"python":platform.python_version(),"numpy":np.__version__,
        "model_key":model.model_key,"sha256":MODEL_SHA256,"batch_size":a.batch_size,
        "cold_model_init":load,"18_short_inputs":short,"shape":list(vectors.shape),
        "norm_max_error":norm_error,"max_reference_cosine_abs_error":delta,"reference":"previous pinned FP32 ONNX recorded fixture (12 cosine comparisons); no ONNX executed",
        "positive_wins":int((pos>neg).sum()),"positive_cosines":pos.tolist(),"negative_cosines":neg.tolist(),
        "long_input_tokens":token_count,"long_input_times":long_times,
        "long_cpu_median_ms":round(statistics.median(t["cpu_ms"] for t in long_times),3),
        "corpus":{"documents":len(corpus),"chunks":chunks,"held_out_questions":len(questions["test"]),"candidate_depth":12,"rrf_constant":60,"ingestion_and_index":ingest},
        "held_out_test":methods,
        "peak_process_rss_mib":round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,2),
        "note":"Local, one BLAS thread, one process. Synthetic held-out labels, not independently validated. CPU time x10 is a lower-bound estimate for 0.1 CPU; not Render measurement."
    }
    a.out.write_text(json.dumps(metrics,indent=2)+"\n")
    print(json.dumps({k:v for k,v in metrics.items() if k!="held_out_test"},indent=2),flush=True)
    print(json.dumps({k:{"at5":v["metrics"]["5"],"latency_ms":v["latency_ms"]} for k,v in methods.items()},indent=2),flush=True)
if __name__=="__main__":main()
