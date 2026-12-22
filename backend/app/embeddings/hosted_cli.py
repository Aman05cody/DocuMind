"""Optional hosted setup check, only after dedicated project migration."""
import argparse
import getpass
import json
import os
from pathlib import Path

from app.embeddings.hosted import SupabaseVectors
from app.embeddings.local import VectorStore
from app.embeddings.model import MiniLM, DEFAULT_VARIANT
from app.ingestion.service import DocumentStore

def main():
    p=argparse.ArgumentParser(description="Dedicated DocuMind Supabase phase 3 integration")
    p.add_argument("--db",type=Path,default=Path("data/documind.sqlite"))
    p.add_argument("--variant",choices=["int8","fp32"],default=DEFAULT_VARIANT)
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("create-workspace").add_argument("name")
    for action in ("publish","delete","match"):
        cmd=sub.add_parser(action)
        cmd.add_argument("workspace_id")
        cmd.add_argument("query" if action=="match" else "document_id")
    a=p.parse_args()
    url=os.environ["SUPABASE_URL"]
    key=os.environ["SUPABASE_PUBLISHABLE_KEY"]
    token=os.environ.get("SUPABASE_ACCESS_TOKEN") or getpass.getpass("User access token (not service role): ")
    with SupabaseVectors(url,key,token) as remote:
        if a.cmd=="create-workspace":
            result=remote.create_workspace(a.name)
        elif a.cmd=="delete":
            remote.delete_document(a.workspace_id,a.document_id)
            result={"deleted":a.document_id}
        else:
            model=MiniLM(a.variant)
            if a.cmd=="match":
                result=remote.similarity(a.workspace_id,model.model_key,model.encode([a.query])[0])
            else:
                s=VectorStore(DocumentStore(a.db),model)
                s.index(a.document_id)
                result=remote.publish_document(a.workspace_id,s,a.document_id)
        print(json.dumps(result,ensure_ascii=True,indent=2))

if __name__=="__main__":main()
