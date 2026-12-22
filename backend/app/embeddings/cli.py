import argparse
import json
from pathlib import Path

from app.embeddings.model import MiniLM, download, DEFAULT_MODELS, DEFAULT_VARIANT
from app.embeddings.local import VectorStore
from app.ingestion.service import DocumentStore

def main():
    p=argparse.ArgumentParser(description="DocuMind local embeddings")
    p.add_argument("--variant",choices=["int8","fp32"],default=DEFAULT_VARIANT)
    p.add_argument("--models",type=Path,default=DEFAULT_MODELS)
    p.add_argument("--db",type=Path,default=Path("data/documind.sqlite"))
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("download")
    sub.add_parser("index").add_argument("document_id")
    sim=sub.add_parser("similarity")
    sim.add_argument("query")
    sim.add_argument("--top-k",type=int,default=5)
    sim.add_argument("--document-id")
    a=p.parse_args()
    if a.cmd=="download":
        print(download(a.variant,a.models))
        return
    s=VectorStore(DocumentStore(a.db),MiniLM(a.variant,a.models))
    result=s.index(a.document_id) if a.cmd=="index" else s.similarity(a.query,a.top_k,a.document_id)
    print(json.dumps(result,ensure_ascii=True,indent=2))

if __name__=="__main__":
    main()
