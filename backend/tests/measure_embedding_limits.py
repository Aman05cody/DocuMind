"""Measure local combined parent / child RSS high-water bounds on longer input (Linux)."""
import json
import resource
import tempfile
import time
from pathlib import Path
from app.embeddings.model import MiniLM
from app.embeddings.local import VectorStore
from app.ingestion.service import DocumentStore

def main():
    m=MiniLM("int8")
    with tempfile.TemporaryDirectory() as d:
        s=DocumentStore(Path(d)/"local.db")
        # Synthetic longer text yields several near-limit chunks; no external corpus.
        text=("The research technician measures water temperature every hour and records sensor observations for comparison. "*100).encode()
        start=time.perf_counter()
        doc=s.add("long.txt",text)
        assert doc["status"]=="ready",doc
        ch=s.chunks(doc["id"])
        v=VectorStore(s,m)
        index=v.index(doc["id"])
        results=v.similarity("How often is the water temperature measured?")
        parent=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
        child=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss/1024
        print(json.dumps({"variant":"int8","chunks":len(ch),"vectors":index["vectors"],"max_body_tokens":max(c["token_count"] for c in ch),
             "total_ms":round((time.perf_counter()-start)*1000,2),"returned_results":len(results),
             "parent_peak_rss_mib":round(parent,2),"largest_child_peak_rss_mib":round(child,2),
             "sum_of_separate_peaks_mib":round(parent+child,2),
             "method":"Local Linux single process sequential ingestion + indexing + one query. Sum of separate peaks is conservative for these two processes, not measured simultaneous RSS, not deployed Render."},indent=2))
if __name__=="__main__":main()
