"""Generate a standalone snapshot preview from real local keyword retrieval.
No ONNX, Groq or external network. Preset questions are precomputed.
"""
import json
import tempfile
from html import escape
from pathlib import Path
from app.ingestion.service import DocumentStore
from app.embeddings.local import VectorStore
from app.retrieval.search import SearchEngine
from app.generation.pipeline import answer
from time import perf_counter

ROOT=Path(__file__).resolve().parents[2]
LABELS=["Lake temperature schedule","Private document access","Hotel reimbursement"]
QUESTIONS=["How often is lake water temperature measured?","How can users download private documents?","What is the hotel reimbursement limit for travel?"]

def main():
    corpus=json.loads((Path(__file__).parent/"retrieval_fixtures/corpus.json").read_text())
    with tempfile.TemporaryDirectory() as d:
        store=DocumentStore(Path(d)/"preview.db")
        for name,sections in corpus.items():
            r=store.add(name,("\n\n".join("# "+h+"\n"+body for h,body in sections.items())).encode())
            assert r["status"]=="ready",r
        engine=SearchEngine(VectorStore(store,type("KeywordOnly",(),{"model_key":"keyword-only"})()))
        entries=[]
        for q in QUESTIONS:
            start=perf_counter();result=answer(engine,q,top_k=3)
            entries.append({"question":q,"result":result,"latency_ms":round((perf_counter()-start)*1000,1)})
        docs=sorted(store.list(),key=lambda r:r["name"])
    payload={"documents":[{"name":d["name"],"chunks":d["chunk_count"]} for d in docs],"entries":entries}
    initial=entries[0]
    def cards(data):
        out=[]
        for s in data["result"]["sources"]:
            section=" › ".join(s["section_path"])
            out.append(f'<article class="source"><div class="source-top"><span class="source-id">{escape(s["source_id"])}</span><div><strong>{escape(s["name"])}</strong><small>{escape(section)}</small></div><span class="score">BM25 {s["score"]:.2f}</span></div><p>{escape(s["text"])}</p></article>')
        return "".join(out)
    template=(ROOT/"preview/template.html").read_text()
    rendered=template.replace("%%DOCS%%","".join(f'<li><span class="doc-icon">▤</span><span>{escape(d["name"])}</span><small>{d["chunk_count"]}</small></li>' for d in docs))
    rendered=rendered.replace("%%TOTAL_DOCS%%",str(len(docs))).replace("%%TOTAL_CHUNKS%%",str(sum(d["chunk_count"] for d in docs)))
    rendered=rendered.replace("%%QUESTION%%",escape(initial["question"])).replace("%%CARDS%%",cards(initial))
    rendered=rendered.replace("%%LATENCY%%",str(initial["latency_ms"])).replace("%%TOKENS%%",str(initial["result"]["context_tokens"]))
    rendered=rendered.replace("%%PRESETS%%","".join(f'<button type="button" class="preset{(" active" if i==0 else "")}" data-index="{i}">{escape(LABELS[i])}</button>' for i,q in enumerate(QUESTIONS)))
    rendered=rendered.replace("%%DATA%%",json.dumps(payload,ensure_ascii=True).replace("<","\\u003c"))
    (ROOT/"preview/DocuMind_Preview.html").write_text(rendered)
    print(json.dumps({"documents":len(docs),"chunks":sum(d["chunk_count"] for d in docs),"questions":[{"query":e["question"],"status":e["result"]["status"],"sources":len(e["result"]["sources"])} for e in entries]},indent=2))
if __name__=="__main__":main()
