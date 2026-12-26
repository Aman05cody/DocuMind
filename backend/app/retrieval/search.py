"""Small-corpus exact retrieval from a consistent, filtered SQLite snapshot."""
from dataclasses import dataclass
from contextlib import closing
import json
import re
import sqlite3
import hashlib
import numpy as np
from app.ingestion.chunking import tokenizer


@dataclass(frozen=True)
class Filters:
    document_ids: tuple[str,...]=()
    mime: str|None=None
    page: int|None=None
    section: str|None=None

    def __post_init__(self):
        if len(self.document_ids)>20 or any(not isinstance(x,str) or len(x)>64 for x in self.document_ids):
            raise ValueError("Invalid document filters")
        if self.page is not None and not 1<=self.page<=100:
            raise ValueError("Invalid page filter")
        if self.section is not None and (not self.section.strip() or len(self.section)>200):
            raise ValueError("Invalid section filter")


def validate(query,k,candidates):
    if not isinstance(query,str) or not query.strip() or len(query)>2000:
        raise ValueError("Query required; max 2000 characters")
    if not 1<=k<=20 or not k<=candidates<=60:
        raise ValueError("Invalid top-k or candidate limit")


def terms(query):
    # Treat all query syntax literally; do not pass raw user FTS operators.
    words=re.findall(r"[^\W_]+",query.casefold(),flags=re.UNICODE)
    stop=set("a an the is are was were to of in on for with and or what how when where which who does do can be this that by from it".split())
    useful=[w for w in words if w not in stop] or words
    return list(dict.fromkeys(useful))[:32]


def reciprocal_rank_fusion(lists,constant=60):
    if not 1<=constant<=100:
        raise ValueError("Invalid RRF constant")
    merged={}
    for method, rows in lists.items():
        seen=set()
        for rank,row in enumerate(rows,1):
            id=row["chunk_id"]
            if id in seen:continue
            seen.add(id)
            if id not in merged:
                merged[id]={**row,"score":0.0,"retrieval_scores":{},"ranks":{}}
            merged[id]["score"]+=1/(constant+rank)
            merged[id]["retrieval_scores"][method]=float(row["score"])
            merged[id]["ranks"][method]=rank
    return sorted(merged.values(),key=lambda x:(-x["score"],x["document_id"],x["ordinal"],x["chunk_id"]))


def deduplicate(rows):
    hashes=set();kept=[]
    for r in rows:
        key=hashlib.sha256(" ".join(r["text"].casefold().split()).encode()).hexdigest()
        if key in hashes:continue
        same=False
        for old in kept:
            if any(r.get(f)!=old.get(f) for f in ("document_id","version","block_index")) or r.get("block_index") is None:continue
            lo=max(r["char_start"],old["char_start"]); hi=min(r["char_end"],old["char_end"])
            length=min(r["char_end"]-r["char_start"],old["char_end"]-old["char_start"])
            if length>0 and max(0,hi-lo)/length>=0.8:
                same=True;break
        if not same:
            hashes.add(key);kept.append(r)
    return kept


def pack_context(rows,budget=1000):
    """Model-token proxy includes labels and separators; Phase 5 must recount with LLM tokenizer."""
    if not 1<=budget<=4000:raise ValueError("Context budget must be 1..4000")
    tok=tokenizer(); parts=[];sources=[]; used=0
    for row in rows:
        label=f"S{len(sources)+1}"
        section=" > ".join(row.get("section_path") or [])
        header=f"[{label}] {row.get('name','document')}"
        if row.get("page_start") is not None:header+=f" | page {row['page_start']}"
        if section:header+=f" | section {section}"
        part=header+"\n"+row["text"]
        proposed="\n\n".join(parts+[part])
        n=len(tok.encode(proposed,add_special_tokens=False).ids)
        if n>budget:continue
        parts.append(part);used=n;sources.append({"source_id":label,**row})
    return {"text":"\n\n".join(parts),"sources":sources,"token_count":used,"token_budget":budget,"tokenizer":"MiniLM WordPiece proxy"}


class SearchEngine:
    def __init__(self,vector_store,reranker=None):
        self.store=vector_store;self.model=vector_store.embedder;self.reranker=reranker

    def _snapshot(self, f, include_vectors=True):
        if hasattr(self.store.docs,"snapshot"): return self.store.docs.snapshot(f,include_vectors=include_vectors)
        sql="""SELECT c.id AS chunk_id,c.document_id,c.version,c.ordinal,c.block_index,c.char_start,c.char_end,
              c.text,c.page_start,c.page_end,c.section_path,d.name,d.mime,e.vector
              FROM chunks c JOIN documents d ON d.id=c.document_id
              LEFT JOIN embeddings e ON e.chunk_id=c.id AND e.model_key=?
              WHERE d.status='ready' AND d.version=c.version"""
        args=[self.model.model_key]
        if f.document_ids:
            sql+=" AND d.id IN ("+",".join("?"*len(f.document_ids))+")";args.extend(f.document_ids)
        if f.mime:sql+=" AND d.mime=?";args.append(f.mime)
        if f.page is not None:sql+=" AND c.page_start<=? AND c.page_end>=?";args.extend([f.page,f.page])
        sql+=" ORDER BY c.document_id,c.ordinal"
        with closing(self.store.docs._connect()) as c:
            result=[]
            for item in c.execute(sql,args):
                row=dict(item);row["section_path"]=json.loads(row["section_path"])
                if f.section and not any(f.section.casefold() in x.casefold() for x in row["section_path"]):continue
                result.append(row)
            return result

    @staticmethod
    def _public(row,score,method):
        out={k:v for k,v in row.items() if k!="vector"}
        out.update(score=float(score),retrieval_scores={method:float(score)})
        return out

    def _dense(self,query,rows,n):
        eligible=[r for r in rows if r["vector"] is not None]
        if not eligible:return []
        q=self.model.encode([query])[0]
        matrix=np.stack([np.frombuffer(r["vector"],dtype="<f4") for r in eligible])
        scores=np.clip(matrix@q,-1,1)
        order=np.argsort(-scores,kind="stable")[:n]
        return [self._public(eligible[int(i)],scores[i],"dense") for i in order]

    def _keyword(self,query,rows,n):
        words=terms(query)
        if not words or not rows:return []
        # Transient FTS5 index uses only the filtered snapshot, including unembedded chunks.
        with closing(sqlite3.connect(":memory:")) as c:
            c.execute("CREATE VIRTUAL TABLE idx USING fts5(body, tokenize='unicode61')")
            c.executemany("INSERT INTO idx(rowid,body) VALUES(?,?)",((i+1,r["text"]) for i,r in enumerate(rows)))
            expr=" OR ".join('"'+w+'"' for w in words)
            result=c.execute("SELECT rowid,bm25(idx) AS cost FROM idx WHERE idx MATCH ? ORDER BY cost,rowid LIMIT ?",(expr,n)).fetchall()
        return [self._public(rows[i-1],-cost,"keyword") for i,cost in result]

    def search(self,query,*,strategy="dense",top_k=5,candidates=20,filters=None,rrf_constant=60):
        validate(query,top_k,candidates)
        if strategy not in {"dense","keyword","hybrid","rerank"}:raise ValueError("Unknown retrieval strategy")
        if strategy=="rerank" and self.reranker is None:raise ValueError("Reranker not loaded; select hybrid explicitly")
        f=filters or Filters(); rows=self._snapshot(f,include_vectors=strategy!="keyword")
        dense=self._dense(query,rows,candidates) if strategy!="keyword" else []
        keyword=self._keyword(query,rows,candidates) if strategy!="dense" else []
        if strategy=="dense":ranked=dense
        elif strategy=="keyword":ranked=keyword
        else:ranked=reciprocal_rank_fusion({"dense":dense,"keyword":keyword},rrf_constant)
        ranked=deduplicate(ranked)
        if strategy=="rerank" and ranked:
            ranked=ranked[:candidates]
            logits=self.reranker.score(query,[r["text"] for r in ranked])
            for r,s in zip(ranked,logits):
                r["retrieval_scores"]["rrf"]=r["score"]
                r["retrieval_scores"]["rerank"]=float(s);r["score"]=float(s)
            ranked=sorted(ranked,key=lambda r:-r["score"])
        return ranked[:top_k]


class FrozenDemoSearch(SearchEngine):
    """Reuse a single immutable, public demo snapshot and FTS index.

    Never instantiate on mutable/private stores. Filtered requests use the
    original implementation, preserving filter-local BM25 statistics.
    """
    def __init__(self, vector_store):
        super().__init__(vector_store)
        import threading
        self._guard=threading.RLock()
        self._rows=super()._snapshot(Filters())
        self._index=sqlite3.connect(":memory:",check_same_thread=False)
        self._index.execute("CREATE VIRTUAL TABLE idx USING fts5(body, tokenize='unicode61')")
        self._index.executemany("INSERT INTO idx(rowid,body) VALUES(?,?)",
                                ((i+1,r["text"]) for i,r in enumerate(self._rows)))
        self._index.commit()

    def search(self, query, *, strategy="keyword", top_k=5, candidates=20, filters=None, rrf_constant=60):
        if strategy!="keyword" or (filters is not None and filters!=Filters()):
            return super().search(query,strategy=strategy,top_k=top_k,candidates=candidates,
                                  filters=filters,rrf_constant=rrf_constant)
        validate(query,top_k,candidates)
        words=terms(query)
        if not words or not self._rows:return []
        expr=" OR ".join('"'+w+'"' for w in words)
        with self._guard:
            hits=self._index.execute("SELECT rowid,bm25(idx) AS cost FROM idx WHERE idx MATCH ? ORDER BY cost,rowid LIMIT ?",
                                     (expr,candidates)).fetchall()
        return deduplicate([self._public(self._rows[i-1],-cost,"keyword") for i,cost in hits])[:top_k]

    def close(self):
        with self._guard:self._index.close()
