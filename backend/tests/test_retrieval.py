import os
import pytest
from app.embeddings.model import MiniLM,DEFAULT_MODELS,WEIGHTS
from app.embeddings.local import VectorStore
from app.ingestion.service import DocumentStore
from app.ingestion.chunking import tokenizer
from app.retrieval.search import SearchEngine,Filters,reciprocal_rank_fusion,deduplicate,pack_context
from app.retrieval.hosted import HostedSearch

@pytest.fixture(scope="module")
def model():
    if path:=os.getenv("DOCUMIND_TEST_OFFLINE_MODEL"):
        from app.embeddings.offline import OfflineMiniLM
        return OfflineMiniLM(path)
    if not (DEFAULT_MODELS/WEIGHTS["int8"][0]).exists():pytest.skip("Download embedding weights")
    return MiniLM()

@pytest.fixture
def engine(tmp_path,model):
    store=DocumentStore(tmp_path/"retrieval.db")
    ids=[]
    for name,body in [("lake.md",b"# Temperature\nWater temperature is measured every hour.\n# Schedule\nSamples collected Mondays."),
                      ("food.md",b"# Cooking\nA chef prepares pasta every evening."),
                      ("unindexed.md",b"# Codes\nSpecial identifier ZQR991 is recorded.")]:
        d=store.add(name,body);ids.append(d["id"])
    v=VectorStore(store,model)
    for id in ids[:2]:v.index(id)
    return SearchEngine(v),ids

def test_dense_keyword_hybrid(engine):
    e,ids=engine
    assert e.search("How often is water temperature measured?",strategy="dense")[0]["document_id"]==ids[0]
    assert e.search("ZQR991",strategy="keyword")[0]["document_id"]==ids[2]
    assert e.search("ZQR991",strategy="dense") and all(x["document_id"]!=ids[2] for x in e.search("ZQR991",strategy="dense"))
    assert e.search("water temperature",strategy="hybrid")[0]["document_id"]==ids[0]

def test_filters_and_context(engine):
    e,ids=engine
    assert all(r["document_id"]==ids[0] for r in e.search("water",filters=Filters((ids[0],))))
    assert e.search("water",filters=Filters(mime="application/pdf"))==[]
    assert e.search("water",filters=Filters(page=1))==[]
    result=e.search("water",filters=Filters(section="temperature"))
    assert len(result)==1 and result[0]["section_path"]==["Temperature"]
    ctx=pack_context(result,100)
    assert ctx["sources"][0]["source_id"]=="S1"
    assert ctx["token_count"]==len(tokenizer().encode(ctx["text"],add_special_tokens=False).ids)
    assert pack_context(result,1)["sources"]==[]

def test_literal_query_and_boundaries(engine):
    e,_=engine
    assert e.search('ZQR991 " OR * - ( )',strategy="keyword")
    assert e.search("nonsensexxyyz",strategy="keyword")==[]
    for args in ({"top_k":21},{"top_k":5,"candidates":1},{"strategy":"invalid"}):
        with pytest.raises(ValueError):e.search("water",**args)
    with pytest.raises(ValueError):e.search(" ")
    with pytest.raises(ValueError):e.search("water",strategy="rerank")

def test_reprocess_delete_stale_rows(engine):
    e,ids=engine
    e.store.docs.reprocess(ids[0])
    assert all(r["document_id"]!=ids[0] for r in e.search("water",strategy="dense"))
    assert e.search("water",strategy="keyword")[0]["version"]==2
    e.store.docs.delete(ids[0])
    assert e.search("water",strategy="keyword")==[]

def test_fusion_dedup():
    def row(id,text,ordinal):
        return {"chunk_id":id,"document_id":"d","version":1,"ordinal":ordinal,"text":text,"score":1,
                "block_index":ordinal,"char_start":0,"char_end":len(text)}
    a,b,c=row("a","same",0),row("b","other",1),row("c","same",2)
    merged=reciprocal_rank_fusion({"dense":[a,b],"keyword":[b,c]})
    assert merged[0]["chunk_id"]=="b"
    assert merged[0]["score"]==1/62+1/61
    assert len(deduplicate([a,b,c]))==2

def test_real_cross_encoder(engine):
    if os.getenv("DOCUMIND_TEST_OFFLINE_MODEL"):pytest.skip("ONNX reranker excluded from offline runtime")
    pytest.importorskip("onnxruntime")
    from app.retrieval.reranker import CrossEncoder,ASSETS
    if not all((DEFAULT_MODELS/name).exists() for name in ASSETS):pytest.skip("Download reranker assets")
    e,_=engine;e.reranker=CrossEncoder()
    result=e.search("water temperature",strategy="rerank")
    assert result and all("rerank" in x["retrieval_scores"] for x in result)
    scores=e.reranker.score("What measures water heat?",["Water temperature probe logs measurements.","A chef cooks pasta."])
    assert scores[0]>scores[1]

def test_hosted_rpc_contract(engine):
    e,ids=engine
    w="11111111-1111-4111-8111-111111111111"
    class Remote:
        def _check_workspace(self,x):assert x==w;return x
        def _request(self,method,path,json):
            assert path.endswith("documind_candidates") and method=="POST"
            assert json["p_workspace"]==w and json["p_documents"]==[ids[0]]
            assert json["p_mime"]=="text/markdown"
            assert (json["p_embedding"] is not None)==(json["p_strategy"]=="dense")
            return [{"chunk_id":"1","document_id":ids[0],"ordinal":0,"text":"water", "score":0.5}]
    result=HostedSearch(Remote(),e.model).search(w,"water",strategy="hybrid",filters=Filters((ids[0],),"text/markdown"))
    assert len(result)==1 and set(result[0]["ranks"])=={"dense","keyword"}
