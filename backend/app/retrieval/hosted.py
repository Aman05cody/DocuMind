"""Supabase retrieval path uses owner-scoped invoker RPC. Live host pending."""
import json
from app.embeddings.hosted import uuid_str
from app.retrieval.search import Filters,validate,terms,reciprocal_rank_fusion,deduplicate

class HostedSearch:
    def __init__(self,remote,model,reranker=None):
        self.remote=remote;self.model=model;self.reranker=reranker
    def search(self,workspace,query,*,strategy="dense",top_k=5,candidates=20,filters=None,rrf_constant=60):
        validate(query,top_k,candidates)
        if strategy not in {"dense","keyword","hybrid","rerank"}:raise ValueError("Unknown strategy")
        if strategy=="rerank" and self.reranker is None:raise ValueError("Reranker not loaded")
        w=self.remote._check_workspace(workspace);f=filters or Filters()
        def fetch(method):
            vec=json.dumps(self.model.encode([query])[0].tolist()) if method=="dense" else None
            rows=self.remote._request("POST","/rest/v1/rpc/documind_candidates",json={
                "p_workspace":w,"p_model":self.model.model_key,"p_embedding":vec,
                "p_terms":" OR ".join(terms(query)) if method=="keyword" else None,
                "p_strategy":method,"p_k":candidates,
                "p_documents":[uuid_str(x) for x in f.document_ids] or None,
                "p_mime":f.mime,"p_page":f.page,"p_section":f.section})
            return [dict(r,retrieval_scores={method:float(r["score"])}) for r in rows]
        if strategy in {"dense","keyword"}:ranked=fetch(strategy)
        else:ranked=reciprocal_rank_fusion({"dense":fetch("dense"),"keyword":fetch("keyword")},rrf_constant)
        ranked=deduplicate(ranked)
        if strategy=="rerank" and ranked:
            ranked=ranked[:candidates]
            for r,s in zip(ranked,self.reranker.score(query,[r["text"] for r in ranked])):
                r["retrieval_scores"].update(rrf=r["score"],rerank=float(s));r["score"]=float(s)
            ranked.sort(key=lambda r:-r["score"])
        return ranked[:top_k]
