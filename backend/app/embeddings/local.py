"""Single-user SQLite vector fallback; exact cosine similarity, no ANN claim."""
from contextlib import closing
import numpy as np

from app.ingestion.service import DocumentStore
from app.ingestion.config import IngestionError
from app.embeddings.model import DIMENSION


class VectorStore:
    def __init__(self, document_store: DocumentStore, embedder):
        self.docs=document_store
        self.embedder=embedder
        with closing(self.docs._connect()) as c:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS embeddings (
                 chunk_id TEXT NOT NULL REFERENCES chunks(id) ON DELETE CASCADE,
                 model_key TEXT NOT NULL, dimension INTEGER NOT NULL CHECK(dimension=384),
                 vector BLOB NOT NULL CHECK(length(vector)=1536),
                 PRIMARY KEY(chunk_id,model_key)
                );
                CREATE INDEX IF NOT EXISTS embeddings_model_idx ON embeddings(model_key);
            """)

    def index(self, doc):
        before=self.docs.get(doc)
        chunks=self.docs.chunks(doc)
        if not chunks:
            raise IngestionError("no_chunks","No ready chunks")
        # Infer outside write lock, check version again before committing.
        vectors=self.embedder.encode([c["text"] for c in chunks])
        if vectors.shape!=(len(chunks),DIMENSION) or not np.isfinite(vectors).all() or not np.allclose(np.linalg.norm(vectors,axis=1),1,atol=1e-4):
            raise ValueError("Invalid vector batch")
        with closing(self.docs._connect()) as c,c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT status,version FROM documents WHERE id=?",(doc,)).fetchone()
            if row is None or row["status"]!="ready" or row["version"]!=before["version"]:
                raise IngestionError("stale_version","Document changed while encoding")
            current=[r[0] for r in c.execute("SELECT id FROM chunks WHERE document_id=? AND version=? ORDER BY ordinal",(doc,before["version"]))]
            if current!=[ch["id"] for ch in chunks]:
                raise IngestionError("stale_version","Chunk set changed")
            c.executemany("INSERT INTO embeddings VALUES(?,?,384,?) ON CONFLICT(chunk_id,model_key) DO UPDATE SET vector=excluded.vector",
                          [(ch["id"],self.embedder.model_key,vec.astype("<f4").tobytes()) for ch,vec in zip(chunks,vectors)])
        return {"document_id":doc,"version":before["version"],"vectors":len(chunks),"model_key":self.embedder.model_key}

    def similarity(self, query, top_k=5, document_id=None):
        if not 1<=top_k<=20:
            raise ValueError("top_k must be 1..20")
        q=self.embedder.encode([query])[0]
        sql="""SELECT e.vector,c.id AS chunk_id,c.text,c.page_start,c.page_end,c.section_path,c.document_id,c.version,c.ordinal
            FROM embeddings e JOIN chunks c ON c.id=e.chunk_id JOIN documents d ON d.id=c.document_id
            WHERE e.model_key=? AND d.status='ready' AND c.version=d.version"""
        args=[self.embedder.model_key]
        if document_id is not None:
            sql+=" AND d.id=?"
            args.append(document_id)
        sql+=" ORDER BY c.document_id,c.ordinal"
        import json
        with closing(self.docs._connect()) as c:
            rows=c.execute(sql,args).fetchall()
        if not rows:
            return []
        matrix=np.stack([np.frombuffer(r["vector"],dtype="<f4") for r in rows])
        scores=np.clip(matrix @ q,-1,1)
        order=np.argsort(-scores,kind="stable")[:top_k]
        out=[]
        for i in order:
            d=dict(rows[int(i)])
            del d["vector"]
            d["section_path"]=json.loads(d["section_path"])
            d["score"]=float(scores[i])
            out.append(d)
        return out
