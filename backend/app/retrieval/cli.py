import argparse,json
from pathlib import Path
from app.ingestion.service import DocumentStore
from app.embeddings.model import MiniLM
from app.embeddings.local import VectorStore
from app.retrieval.search import SearchEngine,Filters,pack_context

def main():
    p=argparse.ArgumentParser(description="DocuMind advanced retrieval")
    p.add_argument("query")
    p.add_argument("--db",type=Path,default=Path("data/documind.sqlite"))
    p.add_argument("--strategy",choices=["auto","dense","keyword","hybrid","rerank"],default="auto")
    p.add_argument("--variant",choices=["int8","fp32"],default="int8")
    p.add_argument("--top-k",type=int,default=5)
    p.add_argument("--candidates",type=int,default=20)
    p.add_argument("--document-id",action="append",default=[])
    p.add_argument("--mime");p.add_argument("--page",type=int);p.add_argument("--section")
    p.add_argument("--context-budget",type=int,default=1000)
    a=p.parse_args()
    # Keyword fallback needs no loaded graph; model key unused.
    requested=a.strategy
    if a.strategy=="auto":
        try:
            model=MiniLM(a.variant)
            a.strategy="dense"
        except FileNotFoundError:
            a.strategy="keyword"
            model=type("LexicalOnly",(),{"model_key":"lexical-only"})()
    else:
        model=MiniLM(a.variant) if a.strategy!="keyword" else type("LexicalOnly",(),{"model_key":"lexical-only"})()
    reranker=None
    if a.strategy=="rerank":
        from app.retrieval.reranker import CrossEncoder
        reranker=CrossEncoder()
    engine=SearchEngine(VectorStore(DocumentStore(a.db),model),reranker)
    rows=engine.search(a.query,strategy=a.strategy,top_k=a.top_k,candidates=a.candidates,
                       filters=Filters(tuple(a.document_id),a.mime,a.page,a.section))
    print(json.dumps({"requested_strategy":requested,"strategy":a.strategy,"results":rows,"context":pack_context(rows,a.context_budget)},ensure_ascii=True,indent=2))

if __name__=="__main__":main()
