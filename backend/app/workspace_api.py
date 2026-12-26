"""Phase 6 development workspace. Demo and private databases never share a path."""
import json
import logging
import hashlib
import os
import secrets
import sqlite3
import threading
import time
import uuid
from collections import defaultdict, deque
from contextlib import closing, asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote, urlsplit, quote

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from app.ingestion.service import DocumentStore
from app.ingestion.config import IngestionError, Limits
from app.embeddings.local import VectorStore
from app.retrieval.search import SearchEngine, FrozenDemoSearch, Filters
from app.generation.pipeline import answer
from app.generation.provider import GroqProvider, ProviderError
from app.accounts import Accounts, AccountError

BASE = Path(__file__).resolve().parents[2]

class LexicalOnly:
    model_key = "keyword-only"

class Credentials(BaseModel):
    email: str = Field(min_length=3,max_length=254)
    password: str = Field(min_length=1,max_length=128)

class Question(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    document_ids: list[str] = Field(default_factory=list, max_length=20)
    top_k: int = Field(default=5, ge=1, le=10)
    mode: str = Field(default="qa", pattern="^(qa|summary|search)$")
    strategy: str = Field(default="keyword", pattern="^(keyword|dense|hybrid)$")
    follow_up: bool = False
    allow_provider: bool = False

def create_app(root=None, verify=None, demo_limit=30, public_only=False, provider_override=None, hosted_db=None, production=False, neural_owners=None):
    demo_engine = None
    hosted_ready = False
    @asynccontextmanager
    async def lifespan(app):
        nonlocal demo_engine, hosted_ready
        if hosted_db is not None:
            try:
                await run_in_threadpool(hosted_db.start)
                hosted_ready=True
            except Exception:
                # A failed production startup must not silently switch to a sample.
                hosted_ready=False
                if production: raise RuntimeError("Hosted PostgreSQL startup failed") from None
        if production and hosted_db is None: raise RuntimeError("Hosted PostgreSQL configuration is required")
        if not production and (public_only or hosted_db is not None): await run_in_threadpool(store,"demo")
        try: yield
        finally:
            if demo_engine is not None:
                demo_engine.close()
                demo_engine=None
            if hosted_db is not None and hosted_ready:
                hosted_db.close()
                hosted_ready=False
    app = FastAPI(title="DocuMind Workspace", version="1.0.0-rc.3", docs_url=None, redoc_url=None,lifespan=lifespan)
    root = Path(root or os.getenv("DOCUMIND_DATA", str(BASE / "backend/data/workspace")))
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock = threading.RLock()
    limits = defaultdict(deque)
    demo = None
    auth_mode = "accounts" if hosted_db is not None else "disabled" if public_only else os.getenv("DOCUMIND_AUTH_MODE", "local")
    token = os.getenv("DOCUMIND_LOCAL_TOKEN", "")
    url = os.getenv("SUPABASE_URL", "").rstrip("/")
    key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "")
    accounts = Accounts(root/"accounts.sqlite") if auth_mode=="accounts" and not public_only and hosted_db is None else None
    if hosted_db is not None:
        from app.postgres_store import HostedAccounts, HostedStore
        import psycopg
        from psycopg_pool import PoolTimeout, TooManyRequests
        accounts=HostedAccounts(hosted_db)
    embedder=getattr(hosted_db,"embedder",None)
    def neural_enabled(owner):
        return embedder is not None and owner!="demo" and (neural_owners is None or owner in neural_owners)
    def private_enabled():
        return not public_only and (hosted_db is None or hosted_ready)
    provider = None
    if not public_only and os.getenv("DOCUMIND_ENABLE_GROQ")=="1":
        try: provider = provider_override or GroqProvider()
        except ProviderError: pass

    @app.middleware("http")
    async def no_cache(request, call_next):
        if production and request.url.path.startswith("/api/demo/"):
            return JSONResponse({"detail":"Unknown workspace"},status_code=404,headers={"Cache-Control":"no-store"})
        if (public_only or hosted_db is not None) and request.url.path.startswith("/api/demo/") and request.method=="GET":
            try: await run_in_threadpool(rate,request,"demo-read",180)
            except HTTPException as exc:
                return JSONResponse({"detail":exc.detail},status_code=exc.status_code,headers={"Cache-Control":"no-store",**(exc.headers or {})})
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(IngestionError)
    async def ingestion_error(request, exc):
        return JSONResponse({"detail": str(exc), "code": exc.code}, status_code=404 if exc.code=="not_found" else 400)

    @app.exception_handler(sqlite3.Error)
    async def database_error(request, exc):
        # Log only safe error classification, never request body, SQL parameters or DSN.
        auth_request=request.url.path.startswith("/api/auth/")
        logging.getLogger("uvicorn.error").warning(
            "storage failure area=%s exception=%s sqlstate=%s",
            "auth" if auth_request else "workspace", type(exc).__name__,
            getattr(exc,"sqlstate",None) or "-")
        detail=("Account storage temporarily unavailable. Please retry shortly; if you just registered, try signing in."
                if auth_request else "Document storage temporarily unavailable")
        return JSONResponse({"detail":detail,"code":"storage_unavailable"},status_code=503,
                            headers={"Cache-Control":"no-store","Retry-After":"3"})

    if hosted_db is not None:
        app.add_exception_handler(psycopg.Error,database_error)
        app.add_exception_handler(PoolTimeout,database_error)
        app.add_exception_handler(TooManyRequests,database_error)

    def principal(request, scope):
        if scope == "demo":
            if production: raise HTTPException(404,"Unknown workspace")
            return "demo"
        if scope != "private":
            raise HTTPException(404, "Unknown workspace")
        if not private_enabled() or auth_mode=="disabled":
            raise HTTPException(403,"Private storage or authentication is unavailable")
        credential = request.headers.get("authorization", "")
        if not credential.startswith("Bearer ") or len(credential)>8192:
            raise HTTPException(401, "Sign in to access private documents")
        supplied = credential[7:]
        if verify:
            try:
                return str(uuid.UUID(str(verify(supplied))))
            except (ValueError, TypeError):
                raise HTTPException(401, "Invalid session")
        if accounts is not None:
            try: return accounts.verify(supplied)
            except AccountError: raise HTTPException(401,"Invalid or expired session") from None
        if auth_mode == "local":
            if len(token)<24:
                raise HTTPException(503, "Configure a local workspace token (24+ characters)")
            if not secrets.compare_digest(supplied.encode("utf-8"), token.encode("utf-8")):
                raise HTTPException(401, "Invalid session")
            return "local"
        if auth_mode == "supabase" and urlsplit(url).scheme == "https" and key:
            try:
                with httpx.Client(timeout=6, follow_redirects=False) as client:
                    response = client.get(url + "/auth/v1/user", headers={"apikey":key,"Authorization":"Bearer "+supplied})
                if response.status_code in (401,403):
                    raise HTTPException(401, "Invalid session")
                if response.status_code != 200:
                    raise HTTPException(503, "Authentication unavailable")
                return str(uuid.UUID(response.json()["id"]))
            except (httpx.HTTPError, ValueError, KeyError):
                raise HTTPException(503, "Authentication unavailable")
        raise HTTPException(503, "Authentication not configured")

    def rate(request, owner, cap):
        # Per process, global demo bucket; deliberately avoids trusting forwarded IP headers.
        bucket = "demo" if owner=="demo" else owner
        with lock:
            now = time.monotonic()
            if bucket not in limits and len(limits)>=1000:
                for k in list(limits):
                    if not limits[k] or limits[k][-1]<now-60: del limits[k]
                if len(limits)>=1000: raise HTTPException(429,"Workspace capacity reached",headers={"Retry-After":"60"})
            q = limits[bucket]
            while q and q[0]<now-60: q.popleft()
            if len(q)>=cap: raise HTTPException(429,"Please wait a minute before trying again",headers={"Retry-After":"60"})
            q.append(now)

    def store(owner):
        nonlocal demo
        if owner == "demo":
            with lock:
                if demo is None:
                    ds=DocumentStore(root/"demo-v1.sqlite")
                    corpus=json.loads((BASE/"backend/tests/retrieval_fixtures/corpus.json").read_text())
                    expected={name:"\n\n".join(f"## {h}\n{t}" for h,t in sections.items()).encode()
                              for name,sections in corpus.items()}
                    existing_rows=ds.list()
                    existing={d["name"]:d for d in existing_rows}
                    if len(existing)!=len(existing_rows) or set(existing)-set(expected):
                        raise HTTPException(503,"Sample workspace integrity check failed")
                    for name,data in expected.items():
                        d=existing.get(name)
                        if d is None: d=ds.add(name,data)
                        if d["sha256"]!=hashlib.sha256(data).hexdigest() or d["status"]!="ready":
                            raise HTTPException(503,"Sample workspace integrity check failed")
                    demo=ds
                return demo
        if hosted_db is not None:
            if not hosted_ready: raise HTTPException(503,"Private storage unavailable")
            return HostedStore(hosted_db,owner,neural=neural_enabled(owner))
        ds=DocumentStore(root/"private"/owner/"documents.sqlite")
        with closing(ds._connect()) as c:
            c.execute("CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
        return ds

    def access(request, scope, write=False, quota=False):
        owner=principal(request,scope)
        if write and owner=="demo": raise HTTPException(403,"Demo documents are read-only")
        if quota: rate(request,owner,demo_limit if owner=="demo" else 60)
        return owner,store(owner)

    def clear(ds):
        if hosted_db is not None: return ds.clear()
        with closing(ds._connect()) as c,c: c.execute("DELETE FROM history")

    async def credentials(request):
        if accounts is None or not private_enabled(): raise HTTPException(403,"Account authentication is unavailable")
        await run_in_threadpool(rate,request,"account-auth",12)
        data=bytearray()
        async for chunk in request.stream():
            if len(data)+len(chunk)>4096: raise HTTPException(413,"Credentials payload too large")
            data.extend(chunk)
        try: return Credentials.model_validate_json(data)
        except ValidationError: raise HTTPException(422,"Invalid credentials payload")

    @app.post("/api/auth/signup",status_code=201)
    async def signup(request:Request):
        c=await credentials(request)
        try:
            await run_in_threadpool(accounts.signup,c.email,c.password)
        except AccountError as exc: raise HTTPException(400,str(exc)) from None
        return {"created":True}

    @app.post("/api/auth/login")
    async def login(request:Request):
        c=await credentials(request)
        try: t=await run_in_threadpool(accounts.login,c.email,c.password)
        except AccountError: raise HTTPException(401,"Invalid credentials") from None
        return {"token":t,"expires_in":43200}

    @app.post("/api/auth/logout")
    def logout(request:Request):
        if accounts is None or not private_enabled(): raise HTTPException(403,"Account authentication is unavailable")
        principal(request,"private")
        accounts.logout(request.headers["authorization"][7:])
        return {"logged_out":True}

    @app.get("/api/auth/session")
    def session(request:Request):
        owner=principal(request,"private")
        return {"authenticated":True, **(accounts.profile(owner) if hosted_db is not None else {}), "strategies":["keyword","dense","hybrid"] if hosted_ready and neural_enabled(owner) else ["keyword"]}

    @app.get("/health")
    def health():
        return {"status":"ok","mode":"hosted_private" if hosted_ready else "public_demo" if public_only or hosted_db is not None else "local_development","generation":"opt_in_groq" if provider else "retrieval_only"}

    @app.get("/api/config")
    def config():
        return {"auth_mode":auth_mode if private_enabled() else "disabled","private_configured":bool(private_enabled() and (verify or accounts is not None or (auth_mode=="local" and len(token)>=24) or (auth_mode=="supabase" and url and key))), "strategy":"hybrid" if embedder is not None and hosted_ready and neural_owners is None else "keyword","strategies":["keyword","dense","hybrid"] if embedder is not None and hosted_ready and neural_owners is None else ["keyword"],"generation":"opt_in_groq" if provider else "retrieval_only","storage":"postgresql" if hosted_ready else "unavailable" if production else "read-only sample" if public_only or hosted_db is not None else "local development","sample_enabled":not production}

    @app.get("/api/{scope}/documents")
    def documents(scope:str, request:Request):
        _,ds=access(request,scope)
        return ds.list()

    @app.get("/api/{scope}/documents/{doc}")
    def detail(scope:str, doc:str, request:Request):
        _,ds=access(request,scope)
        with lock:
            metadata=ds.get(doc)
            return {"document":metadata,"chunks":ds.chunks(doc) if metadata["status"]=="ready" else []}

    @app.get("/api/{scope}/documents/{doc}/download")
    def download(scope:str,doc:str,request:Request):
        _,ds=access(request,scope,quota=True)
        with lock:
            if hosted_db is not None and scope=="private": name,original=ds.original(doc)
            else:
                with closing(ds._connect()) as c:
                    row=c.execute("SELECT name,original FROM documents WHERE id=?",(doc,)).fetchone()
                    if row is None: raise HTTPException(404,"Document not found")
                    name,original=row["name"],row["original"]
            return Response(original,media_type="application/octet-stream",headers={
                "Content-Disposition":"attachment; filename*=UTF-8''"+quote(name,safe=""),
                "X-Content-Type-Options":"nosniff"})

    @app.post("/api/{scope}/documents")
    async def upload(scope:str, request:Request):
        owner,ds=await run_in_threadpool(access,request,scope,True,True)
        name=unquote(request.headers.get("x-document-name",""))
        data=bytearray()
        async for chunk in request.stream():
            if len(data)+len(chunk)>ds.limits.upload_bytes:
                raise HTTPException(413,"File exceeds workspace upload limit")
            data.extend(chunk)
        def add():
            with lock: return ds.add(name, bytes(data))
        return await run_in_threadpool(add)

    @app.post("/api/{scope}/documents/{doc}/index")
    def index_document(scope:str,doc:str,request:Request):
        owner,ds=access(request,scope,True,True)
        if hosted_db is None or not neural_enabled(owner): raise HTTPException(503,"Neural indexing is not configured")
        # Inference occurs outside the global API lock or PostgreSQL transaction.
        # The encoder serializes activation memory; the DB verifies owner and version.
        return ds.index_missing(doc)

    @app.post("/api/{scope}/documents/{doc}/reprocess")
    def reprocess(scope:str, doc:str, request:Request):
        _,ds=access(request,scope,True,True)
        with lock:
            ds.get(doc)
            clear(ds)
            result=ds.reprocess(doc)
            return result

    @app.delete("/api/{scope}/documents/{doc}")
    def delete(scope:str, doc:str, request:Request):
        _,ds=access(request,scope,True,True)
        with lock:
            ds.get(doc)
            clear(ds)
            ds.delete(doc)
        return {"deleted":True}

    @app.post("/api/{scope}/ask")
    async def ask(scope:str, request:Request):
        owner=await run_in_threadpool(principal,request,scope)
        await run_in_threadpool(rate,request,owner,demo_limit if owner=="demo" else 60)
        data=bytearray()
        async for chunk in request.stream():
            if len(data)+len(chunk)>32768:
                raise HTTPException(413,"Question payload exceeds 32 KiB")
            data.extend(chunk)
        try: query=Question.model_validate_json(data)
        except ValidationError: raise HTTPException(422,"Invalid question or retrieval settings")
        return await run_in_threadpool(run_question,owner,query)

    def run_question(owner,query):
        nonlocal demo_engine
        ds=store(owner)
        with lock:
            if owner=="demo":
                if demo_engine is None: demo_engine=FrozenDemoSearch(VectorStore(ds,LexicalOnly()))
                engine=demo_engine
            else: engine=SearchEngine(SimpleNamespace(docs=ds,embedder=embedder if neural_enabled(owner) else LexicalOnly()) if hosted_db is not None else VectorStore(ds,LexicalOnly()))
            try:
                for doc in query.document_ids: ds.get(doc)
                f=Filters(tuple(query.document_ids))
                strategy=query.strategy
                if strategy!="keyword":
                    if not neural_enabled(owner): raise HTTPException(503,"Neural retrieval is not configured")
                    if any(row["vector"] is None for row in engine._snapshot(f)):
                        raise HTTPException(409,"Index all selected documents for neural retrieval; keyword search is available meanwhile")
                if query.mode=="search":
                    result={"status":"retrieval_only","sources":engine.search(query.question,strategy=strategy,top_k=query.top_k,filters=f),"notice":f"Ranked {strategy} matches; no LLM answer generated."}
                    for i,s in enumerate(result["sources"]): s["source_id"]=f"S{i+1}"
                else:
                    history=[]
                    if query.follow_up and owner!="demo" and query.mode=="qa":
                        if hosted_db is not None: previous=ds.history(3)
                        else:
                            with closing(ds._connect()) as c:
                                previous=[json.loads(row[0]) for row in c.execute("SELECT payload FROM history ORDER BY id DESC LIMIT 3")]
                        for prior in previous:
                            if prior.get("mode")=="qa" and prior.get("document_ids",[])==query.document_ids:
                                history.append(prior["question"][:350])
                        history.reverse()
                    if history and len(history[-1])+len(query.question)+1>2000: history=[]
                    chosen=provider if owner!="demo" and query.allow_provider else None
                    if chosen: rate(None,"provider-global",6)
                    result=answer(engine,query.question,filters=f,mode=query.mode,top_k=query.top_k,
                                  provider=chosen,history=history,strategy=strategy)
            except ValueError as exc: raise HTTPException(400,str(exc))
            entry={"question":query.question,"result":result,"mode":query.mode,"document_ids":query.document_ids,"time":time.time()}
            if owner!="demo":
                if hosted_db is not None: return ds.save_history(entry)
                with closing(ds._connect()) as c,c:
                    c.execute("INSERT INTO history(payload) VALUES(?)",(json.dumps(entry),))
                    c.execute("DELETE FROM history WHERE id NOT IN (SELECT id FROM history ORDER BY id DESC LIMIT 40)")
            return entry

    @app.get("/api/{scope}/history")
    def history(scope:str, request:Request):
        owner=principal(request,scope)
        if owner=="demo": return []
        ds=store(owner)
        if hosted_db is not None: return ds.history()
        with lock, closing(ds._connect()) as c:
            return [json.loads(r[0]) for r in c.execute("SELECT payload FROM history ORDER BY id DESC LIMIT 40")]

    @app.delete("/api/{scope}/history")
    def clear_history(scope:str, request:Request):
        _,ds=access(request,scope,True)
        with lock: clear(ds)
        return {"cleared":True}

    @app.delete("/api/private/history/{entry}")
    def delete_entry(entry:str,request:Request):
        _,ds=access(request,"private",True,True)
        if hosted_db is None: raise HTTPException(409,"Individual conversation actions require hosted storage")
        ds.change_history(entry)
        return {"deleted":True}

    @app.patch("/api/private/history/{entry}")
    async def rename_entry(entry:str,request:Request):
        _,ds=await run_in_threadpool(access,request,"private",True,True)
        if hosted_db is None: raise HTTPException(409,"Individual conversation actions require hosted storage")
        data=bytearray()
        async for chunk in request.stream():
            if len(data)+len(chunk)>2048: raise HTTPException(413,"Title too large")
            data.extend(chunk)
        try:
            title=json.loads(data)["title"]
            if not isinstance(title,str) or not 1<=len(title.strip())<=100: raise ValueError()
        except (ValueError,TypeError,KeyError): raise HTTPException(422,"Invalid title") from None
        await run_in_threadpool(ds.change_history,entry,title.strip())
        return {"renamed":True}

    @app.get("/api/evaluation")
    def evaluation():
        report=json.loads((BASE/"evals/phase4_retrieval.json").read_text())
        result={"dataset":report["dataset"],"documents":report["documents"],"chunks":report["chunks"],"test_queries":report["test_queries"],"metrics":{k:v["metrics"]["5"] for k,v in report["test"].items()}}
        current=BASE/"evals/phase7_workspace.json"
        if current.exists():
            r=json.loads(current.read_text());a=r["api"];ret=r["retrieval"]
            result["workspace_benchmark"]={"metrics":ret["metrics"]["5"],"reference_checks":a["exact_source_references"],
                "answerable":r["answerable_queries"],"evidence_coverage":a["answerable_all_gold_fragments_present"],
                "unanswerable":r["unanswerable_queries"],"no_matches":a["unanswerable_no_matches"],
                "cached_median_ms":ret["cached"]["median_ms"],"rebuild_median_ms":ret["rebuild"]["median_ms"],
                "api_median_ms":a["end_to_end_asgi"]["median_ms"],"api_p95_ms":a["end_to_end_asgi"]["p95_ms"]}
        return result
    return app

app=create_app()
