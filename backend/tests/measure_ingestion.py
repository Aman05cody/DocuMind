"""Reproduce a small self-authored fixture sanity check; no performance claims at scale."""
import json
import platform
import tempfile
import time
from pathlib import Path
from importlib.metadata import version

from app.ingestion.service import DocumentStore
from tests.fixtures.sample_documents import samples


def main():
    results=[]
    with tempfile.TemporaryDirectory() as directory:
        db=DocumentStore(Path(directory)/"fixture.db")
        for name, data in samples().items():
            start=time.perf_counter()
            doc=db.add(name,data)
            elapsed=(time.perf_counter()-start)*1000
            assert doc["status"]=="ready",doc
            chunks=db.chunks(doc["id"])
            results.append({"file":name,"bytes":len(data),"status":doc["status"],"chunks":len(chunks),
                            "chunk_body_tokens":sum(c["token_count"] for c in chunks),
                            "pdf_pages_referenced":sorted({c["page_start"] for c in chunks if c["page_start"] is not None}),
                            "elapsed_ms":round(elapsed,2)})
    print(json.dumps({"dataset":"4 small self-authored synthetic documents (no external or production data)",
                      "python":platform.python_version(),"platform":platform.platform(),
                      "pypdf":version("pypdf"),"tokenizers":version("tokenizers"),
                      "method":"One sequential invocation per fixture, includes startup, parsing, chunking, SQLite persistence; first run includes tokenizer initialization. Not a throughput/latency benchmark.",
                      "results":results},indent=2))

if __name__=="__main__":
    main()
