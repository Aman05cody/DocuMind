"""Local CLI, offline by default. --online explicitly sends selected excerpts to Groq."""
import argparse,json
from pathlib import Path
from app.ingestion.service import DocumentStore
from app.embeddings.local import VectorStore
from app.retrieval.search import SearchEngine,Filters
from .pipeline import answer
from .provider import GroqProvider,ProviderError

def main():
    p=argparse.ArgumentParser(description="DocuMind grounded question answering")
    p.add_argument("question")
    p.add_argument("--db",type=Path,default=Path("data/documind.sqlite"))
    p.add_argument("--strategy",choices=["keyword","dense","hybrid"],default="keyword")
    p.add_argument("--document-id",action="append",default=[])
    p.add_argument("--history",action="append",default=[])
    p.add_argument("--mode",choices=["qa","summary"],default="qa")
    p.add_argument("--online",action="store_true",help="Send selected excerpts and question to Groq (user must authorize)")
    p.add_argument("--model",default="openai/gpt-oss-20b")
    a=p.parse_args()
    if a.strategy=="keyword":
        model=type("LexicalOnly",(),{"model_key":"lexical-only"})()
    else:
        from app.embeddings.model import MiniLM
        model=MiniLM()
    search=SearchEngine(VectorStore(DocumentStore(a.db),model))
    provider=None
    if a.online:
        try:provider=GroqProvider(model=a.model)
        except ProviderError:pass
    result=answer(search,a.question,provider=provider,strategy=a.strategy,
                  filters=Filters(tuple(a.document_id)),history=a.history,mode=a.mode)
    print(json.dumps(result,ensure_ascii=True,indent=2))
if __name__=="__main__":main()
