"""Hosted persistence adapter. Dedicated database only; no private local-file fallback."""
import hashlib
import hmac
import json
import logging
import secrets
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit,parse_qs

import psycopg
import certifi
import numpy as np
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout, TooManyRequests

from app.accounts import Accounts, AccountError, SESSION_SECONDS
from app.ingestion.service import _parse, LEASE_S
from app.ingestion.chunking import chunk_blocks, TOKENIZER_REVISION
from app.ingestion.parsers import validate_bytes, SUPPORTED
from app.ingestion.config import IngestionError, Limits

# Leave free-plan headroom for index, TOAST, history and MVCC growth.
MAX_ACCOUNTS=20
MAX_USER_BYTES=10*1024*1024
MAX_TOTAL_BYTES=150*1024*1024
NEURAL_INDEX_BATCH=2  # bounded CPU work on free hosting; resumable and idempotent
SCHEMA="""
CREATE TABLE IF NOT EXISTS dm_users (
 id text PRIMARY KEY, email text UNIQUE NOT NULL, salt bytea NOT NULL,
 password_hash bytea NOT NULL
);
CREATE TABLE IF NOT EXISTS dm_sessions (
 digest bytea PRIMARY KEY, user_id text NOT NULL REFERENCES dm_users(id) ON DELETE CASCADE,
 expires double precision NOT NULL
);
CREATE INDEX IF NOT EXISTS dm_sessions_owner ON dm_sessions(user_id);
CREATE TABLE IF NOT EXISTS dm_documents (
 owner text NOT NULL REFERENCES dm_users(id) ON DELETE CASCADE,
 id text NOT NULL, name text NOT NULL, mime text NOT NULL, ext text NOT NULL,
 sha256 text NOT NULL, original bytea NOT NULL, byte_size integer NOT NULL,
 status text NOT NULL CHECK(status IN ('processing','ready','failed')),
 version integer NOT NULL, updated_at double precision NOT NULL, job_token text NOT NULL,
 error_code text, warnings text NOT NULL DEFAULT '[]', tokenizer_revision text,
 chunk_tokens integer, overlap_tokens integer,
 PRIMARY KEY(owner,id), UNIQUE(owner,sha256)
);
CREATE TABLE IF NOT EXISTS dm_chunks (
 owner text NOT NULL, id text NOT NULL, document_id text NOT NULL,
 version integer NOT NULL, ordinal integer NOT NULL, block_index integer NOT NULL,
 text text NOT NULL, page_start integer, page_end integer, section_path text NOT NULL,
 char_start integer NOT NULL, char_end integer NOT NULL, token_count integer NOT NULL,
 text_sha256 text NOT NULL, PRIMARY KEY(owner,id),
 FOREIGN KEY(owner,document_id) REFERENCES dm_documents(owner,id) ON DELETE CASCADE,
 UNIQUE(owner,document_id,version,ordinal)
);
CREATE TABLE IF NOT EXISTS dm_history (
 owner text NOT NULL REFERENCES dm_users(id) ON DELETE CASCADE,
 id text NOT NULL, title text NOT NULL, payload text NOT NULL, created_at double precision NOT NULL,
 PRIMARY KEY(owner,id)
);
CREATE INDEX IF NOT EXISTS dm_history_owner ON dm_history(owner,created_at DESC);
"""
VECTOR_SCHEMA="""
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS dm_embeddings (
 owner text NOT NULL, chunk_id text NOT NULL, model_key text NOT NULL,
 embedding vector(384) NOT NULL, PRIMARY KEY(owner,chunk_id,model_key),
 FOREIGN KEY(owner,chunk_id) REFERENCES dm_chunks(owner,id) ON DELETE CASCADE
);
"""
LOG = logging.getLogger("uvicorn.error")


def retryable_db_error(exc):
    """Only retry transport/unavailable/serialization faults, never SQL/permission errors."""
    if isinstance(exc, PoolTimeout):
        return True
    state = getattr(exc, "sqlstate", None)
    if state:
        return state.startswith("08") or state in {"57P01", "57P02", "57P03", "40001", "40P01"}
    return isinstance(exc, (psycopg.OperationalError, psycopg.InterfaceError))


def log_db_error(operation, exc, attempt):
    # Class and SQLSTATE are safe diagnostics; libpq messages may contain private data.
    LOG.warning("postgres operation=%s attempt=%s exception=%s sqlstate=%s retryable=%s",
                operation, attempt, type(exc).__name__, getattr(exc, "sqlstate", None) or "-",
                retryable_db_error(exc))


class Database:
    def __init__(self, dsn, *, allow_local=False, embedder=None):
        self.embedder=embedder
        parsed=urlsplit(dsn)
        if parsed.scheme not in ('postgres','postgresql') or not parsed.hostname:
            raise ValueError("Configure a PostgreSQL URI")
        if not allow_local and parse_qs(parsed.query).get("sslmode",[""])[0] not in ("require","verify-ca","verify-full"):
            raise ValueError("Hosted database requires TLS sslmode")
        # Force verification for hosted TCP, existing local DSNs only for explicit tests.
        kwargs={"row_factory":dict_row,"connect_timeout":10,"prepare_threshold":None}
        if not allow_local: kwargs.update(sslmode="verify-full",sslrootcert=certifi.where(),
                                          keepalives=1,keepalives_idle=20,keepalives_interval=5,
                                          keepalives_count=3,tcp_user_timeout=15000)
        # Pooler connections can outlive Neon compute: validate every checkout.
        self.pool=ConnectionPool(dsn,kwargs=kwargs,min_size=0,max_size=3,timeout=12,
                                 max_idle=30,max_lifetime=300,max_waiting=16,
                                 reconnect_timeout=25,check=ConnectionPool.check_connection,open=False)
    def auth_transaction(self, operation, work):
        """Retry at most once, including failed COMMIT; callers must be idempotent."""
        for attempt in (1, 2):
            try:
                with self.pool.connection(timeout=12) as c:
                    c.execute("SET LOCAL statement_timeout = '8s'")
                    c.execute("SET LOCAL lock_timeout = '5s'")
                    result=work(c)
                return result
            except (psycopg.Error, PoolTimeout, TooManyRequests) as exc:
                log_db_error(operation, exc, attempt)
                if attempt==2 or not retryable_db_error(exc):
                    raise
                time.sleep(0.25)

    def start(self):
        self.pool.open()
        def migrate(c):
            c.execute("SELECT pg_advisory_xact_lock(881702)")
            for statement in (SCHEMA+(VECTOR_SCHEMA if self.embedder is not None else "")).split(";"):
                if statement.strip(): c.execute(statement)
        try:
            self.auth_transaction("startup_schema", migrate)
        except Exception:
            self.pool.close()
            raise
    def close(self): self.pool.close()

class HostedAccounts:
    def __init__(self, db): self.db=db
    def signup(self,email,password):
        email=Accounts.email(email)
        if not 12<=len(password)<=128: raise AccountError("Use a password of 12–128 characters")
        salt=secrets.token_bytes(16)
        digest=Accounts.password_hash(password,salt)
        owner=str(uuid.uuid4())
        def create(c):
            c.execute("SELECT pg_advisory_xact_lock(881703)")
            # A lost COMMIT acknowledgement may mean the insert already succeeded.
            # Only this request's stable, random owner may be treated as success.
            existing=c.execute("SELECT id FROM dm_users WHERE email=%s",(email,)).fetchone()
            if existing:
                if existing["id"]==owner: return owner
                raise AccountError("Unable to create account; try signing in")
            if c.execute("SELECT count(*) AS n FROM dm_users").fetchone()["n"]>=MAX_ACCOUNTS:
                raise AccountError("Account capacity reached")
            inserted=c.execute("INSERT INTO dm_users(id,email,salt,password_hash) VALUES(%s,%s,%s,%s) ON CONFLICT(email) DO NOTHING RETURNING id",(owner,email,salt,digest)).fetchone()
            if not inserted: raise AccountError("Unable to create account; try signing in")
            return owner
        return self.db.auth_transaction("signup",create)
    def login(self,email,password):
        email=Accounts.email(email)
        if not 1<=len(password)<=128: raise AccountError("Invalid credentials")
        row=self.db.auth_transaction("login_lookup",lambda c:c.execute("SELECT id,salt,password_hash FROM dm_users WHERE email=%s",(email,)).fetchone())
        digest=Accounts.password_hash(password,bytes(row["salt"]) if row else b"\0"*16)
        if not row or not hmac.compare_digest(digest,bytes(row["password_hash"])): raise AccountError("Invalid credentials")
        t=secrets.token_urlsafe(32); now=time.time()
        token_digest=Accounts.digest(t)
        def issue(c):
            if not c.execute("SELECT id FROM dm_users WHERE id=%s FOR UPDATE",(row["id"],)).fetchone():
                raise AccountError("Invalid credentials")
            # If COMMIT succeeded but its acknowledgement was lost, keep the same token.
            if c.execute("SELECT 1 FROM dm_sessions WHERE digest=%s AND user_id=%s",(token_digest,row["id"])).fetchone():
                return
            c.execute("DELETE FROM dm_sessions WHERE expires<=%s",(now,))
            c.execute("DELETE FROM dm_sessions WHERE user_id=%s AND digest NOT IN (SELECT digest FROM dm_sessions WHERE user_id=%s ORDER BY expires DESC LIMIT 4)",(row["id"],row["id"]))
            c.execute("INSERT INTO dm_sessions VALUES(%s,%s,%s)",(token_digest,row["id"],now+SESSION_SECONDS))
        self.db.auth_transaction("login_session",issue)
        return t
    def verify(self,t):
        r=self.db.auth_transaction("verify_session",lambda c:c.execute("SELECT user_id FROM dm_sessions WHERE digest=%s AND expires>%s",(Accounts.digest(t),time.time())).fetchone())
        if not r: raise AccountError("Invalid or expired session")
        return r["user_id"]
    def logout(self,t):
        self.db.auth_transaction("logout",lambda c:c.execute("DELETE FROM dm_sessions WHERE digest=%s",(Accounts.digest(t),)))
    def profile(self,owner):
        r=self.db.auth_transaction("profile",lambda c:c.execute("SELECT email FROM dm_users WHERE id=%s",(owner,)).fetchone())
        if not r: raise AccountError("Invalid account")
        return r

class HostedStore:
    def __init__(self,db,owner,neural=True):
        self.embedder=db.embedder if neural else None
        self.db=db; self.owner=str(uuid.UUID(owner)); self.limits=Limits(upload_bytes=3*1024*1024,max_documents=12,max_total_chunks=1200)
    def _metadata(self,r):
        if r is None: raise IngestionError("not_found","Document not found")
        r=dict(r);r["warnings"]=json.loads(r["warnings"]);return r
    def _select(self):
        vector_count = ("(SELECT count(*) FROM dm_chunks c JOIN dm_embeddings e ON e.owner=c.owner AND e.chunk_id=c.id "
                        "WHERE c.owner=d.owner AND c.document_id=d.id AND c.version=d.version AND e.model_key=%s)"
                        if self.embedder is not None else "0")
        return f"""SELECT d.id,d.name,d.mime,d.sha256,d.byte_size,d.status,d.version,d.updated_at,d.error_code,d.warnings,
        d.tokenizer_revision,d.chunk_tokens,d.overlap_tokens,
        (SELECT count(*) FROM dm_chunks c WHERE c.owner=d.owner AND c.document_id=d.id AND c.version=d.version) AS chunk_count,
        {vector_count} AS embedded_count
        FROM dm_documents d WHERE d.owner=%s"""
    def _select_args(self):
        return (self.embedder.model_key,self.owner) if self.embedder is not None else (self.owner,)
    def list(self):
        with self.db.pool.connection() as c:
            return [self._metadata(r) for r in c.execute(self._select()+" ORDER BY d.updated_at DESC",self._select_args())]
    def get(self,doc):
        with self.db.pool.connection() as c:
            return self._metadata(c.execute(self._select()+" AND d.id=%s",(*self._select_args(),doc)).fetchone())
    def chunks(self,doc):
        with self.db.pool.connection() as c:
            r=c.execute("SELECT status,version FROM dm_documents WHERE owner=%s AND id=%s",(self.owner,doc)).fetchone()
            if not r: raise IngestionError("not_found","Document not found")
            if r["status"]!="ready": raise IngestionError("not_ready","Document is not ready")
            out=[]
            for row in c.execute("SELECT * FROM dm_chunks WHERE owner=%s AND document_id=%s AND version=%s ORDER BY ordinal",(self.owner,doc,r["version"])):
                row.pop("owner");row["section_path"]=json.loads(row["section_path"]);out.append(row)
            return out
    def original(self,doc):
        with self.db.pool.connection() as c:
            r=c.execute("SELECT name,original FROM dm_documents WHERE owner=%s AND id=%s",(self.owner,doc)).fetchone()
        if not r: raise IngestionError("not_found","Document not found")
        return r["name"],bytes(r["original"])
    def add(self,name,data):
        name=Path(name.replace("\\","/")).name
        if not name or len(name)>255 or any(ord(x)<32 for x in name): raise IngestionError("invalid_filename","Invalid document name")
        ext=Path(name).suffix.lower();validate_bytes(ext,data,self.limits)
        digest=hashlib.sha256(data).hexdigest();doc=str(uuid.uuid4());token=str(uuid.uuid4())
        with self.db.pool.connection() as c:
            c.execute("SELECT pg_advisory_xact_lock(881704)")
            if c.execute("SELECT id FROM dm_documents WHERE owner=%s AND sha256=%s",(self.owner,digest)).fetchone(): raise IngestionError("duplicate_document","Identical file already exists")
            r=c.execute("SELECT count(*) AS n,coalesce(sum(byte_size),0) AS size FROM dm_documents WHERE owner=%s",(self.owner,)).fetchone()
            total=c.execute("SELECT coalesce(sum(byte_size),0) AS size FROM dm_documents").fetchone()["size"]
            if r["n"]>=self.limits.max_documents or r["size"]+len(data)>MAX_USER_BYTES or total+len(data)>MAX_TOTAL_BYTES: raise IngestionError("document_quota","Workspace storage quota reached")
            c.execute("""INSERT INTO dm_documents(owner,id,name,mime,ext,sha256,original,byte_size,status,version,updated_at,job_token)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s,'processing',1,%s,%s)""",(self.owner,doc,name,SUPPORTED[ext],ext,digest,data,len(data),time.time(),token))
        return self._process(doc,token,1,ext,data)
    def _process(self,doc,token,version,ext,data):
        try:
            blocks,warnings=_parse(ext,data,self.limits)
            chunks=chunk_blocks(blocks,self.limits)
            ids=[str(uuid.uuid4()) for _ in chunks]
            # Keyword readiness is independent of neural inference. Long files must
            # not exceed proxy deadlines or become unreadable if the encoder fails.
            with self.db.pool.connection() as c:
                c.execute("SELECT id FROM dm_users WHERE id=%s FOR UPDATE",(self.owner,))
                r=c.execute("SELECT job_token FROM dm_documents WHERE owner=%s AND id=%s FOR UPDATE",(self.owner,doc)).fetchone()
                if not r or r["job_token"]!=token: raise IngestionError("stale_job","Processing job superseded")
                n=c.execute("SELECT count(*) AS n FROM dm_chunks WHERE owner=%s AND document_id<>%s",(self.owner,doc)).fetchone()["n"]
                if n+len(chunks)>self.limits.max_total_chunks: raise IngestionError("chunk_quota","Workspace passage quota reached")
                c.execute("DELETE FROM dm_chunks WHERE owner=%s AND document_id=%s",(self.owner,doc))
                with c.cursor() as cur:
                    cur.executemany("INSERT INTO dm_chunks VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",[
                        (self.owner,cid,doc,version,ch.ordinal,ch.block_index,ch.text,ch.page_start,ch.page_end,json.dumps(ch.section_path),ch.char_start,ch.char_end,ch.token_count,ch.text_sha256) for cid,ch in zip(ids,chunks)])
                c.execute("""UPDATE dm_documents SET status='ready',error_code=NULL,warnings=%s,updated_at=%s,
                tokenizer_revision=%s,chunk_tokens=%s,overlap_tokens=%s WHERE owner=%s AND id=%s AND job_token=%s""",
                (json.dumps(warnings),time.time(),TOKENIZER_REVISION,self.limits.chunk_tokens,self.limits.overlap_tokens,self.owner,doc,token))
        except IngestionError as exc:
            with self.db.pool.connection() as c:
                if c.execute("UPDATE dm_documents SET status='failed',error_code=%s,updated_at=%s WHERE owner=%s AND id=%s AND job_token=%s",(exc.code,time.time(),self.owner,doc,token)).rowcount:
                    c.execute("DELETE FROM dm_chunks WHERE owner=%s AND document_id=%s",(self.owner,doc))
        return self.get(doc)
    def index_missing(self,doc):
        """Add one bounded batch for this owner and current immutable document version.
        Never delete/rechunk/overwrite original data, history, or other model versions.
        """
        embedder=self.embedder
        if embedder is None: raise IngestionError("neural_unavailable","Neural indexing is not configured")
        model_key=embedder.model_key
        with self.db.pool.connection() as c:
            meta=c.execute("SELECT status,version FROM dm_documents WHERE owner=%s AND id=%s",(self.owner,doc)).fetchone()
            if not meta: raise IngestionError("not_found","Document not found")
            if meta["status"]!="ready": raise IngestionError("not_ready","Document is not ready")
            version=meta["version"]
            rows=c.execute("""SELECT ch.id,ch.text,ch.text_sha256 FROM dm_chunks ch
                WHERE ch.owner=%s AND ch.document_id=%s AND ch.version=%s
                AND NOT EXISTS (SELECT 1 FROM dm_embeddings e WHERE e.owner=ch.owner AND e.chunk_id=ch.id AND e.model_key=%s)
                ORDER BY ch.ordinal LIMIT %s""",(self.owner,doc,version,model_key,NEURAL_INDEX_BATCH)).fetchall()
        if not rows: return self.get(doc)
        try:
            vectors=embedder.encode([row["text"] for row in rows])
            if vectors.shape!=(len(rows),384) or not np.isfinite(vectors).all() or not np.allclose(np.linalg.norm(vectors,axis=1),1,atol=1e-4):
                raise ValueError("Invalid model output")
        except Exception:
            raise IngestionError("embedding_failed","Neural indexing paused. Keyword search remains available; retry indexing later.") from None
        with self.db.pool.connection() as c:
            current=c.execute("SELECT status,version FROM dm_documents WHERE owner=%s AND id=%s FOR UPDATE",(self.owner,doc)).fetchone()
            if not current or current["status"]!="ready" or current["version"]!=version:
                raise IngestionError("stale_version","Document changed while indexing; retry on current version")
            actual=c.execute("""SELECT id,text_sha256 FROM dm_chunks
                WHERE owner=%s AND document_id=%s AND version=%s AND id=ANY(%s)""",
                (self.owner,doc,version,[row["id"] for row in rows])).fetchall()
            if {r["id"]:r["text_sha256"] for r in actual}!={r["id"]:r["text_sha256"] for r in rows}:
                raise IngestionError("stale_version","Passages changed while indexing")
            with c.cursor() as cur:
                cur.executemany("""INSERT INTO dm_embeddings(owner,chunk_id,model_key,embedding)
                    VALUES(%s,%s,%s,%s::vector) ON CONFLICT(owner,chunk_id,model_key) DO NOTHING""",
                    [(self.owner,row["id"],model_key,json.dumps(v.tolist())) for row,v in zip(rows,vectors)])
        return self.get(doc)
    def _available(self,r):
        if not r: raise IngestionError("not_found","Document not found")
        if r["status"]=="processing" and time.time()-r["updated_at"]<LEASE_S: raise IngestionError("processing","Document is being processed")
    def reprocess(self,doc):
        token=str(uuid.uuid4())
        with self.db.pool.connection() as c:
            r=c.execute("SELECT * FROM dm_documents WHERE owner=%s AND id=%s FOR UPDATE",(self.owner,doc)).fetchone();self._available(r)
            c.execute("DELETE FROM dm_chunks WHERE owner=%s AND document_id=%s",(self.owner,doc))
            c.execute("DELETE FROM dm_history WHERE owner=%s",(self.owner,))
            c.execute("UPDATE dm_documents SET status='processing',version=version+1,updated_at=%s,job_token=%s,error_code=NULL,warnings='[]' WHERE owner=%s AND id=%s",(time.time(),token,self.owner,doc))
        return self._process(doc,token,r["version"]+1,r["ext"],bytes(r["original"]))
    def delete(self,doc):
        with self.db.pool.connection() as c:
            r=c.execute("SELECT status,updated_at FROM dm_documents WHERE owner=%s AND id=%s FOR UPDATE",(self.owner,doc)).fetchone();self._available(r)
            c.execute("DELETE FROM dm_documents WHERE owner=%s AND id=%s",(self.owner,doc))
            c.execute("DELETE FROM dm_history WHERE owner=%s",(self.owner,))
    def snapshot(self,f,include_vectors=True):
        sql="""SELECT c.id AS chunk_id,c.document_id,c.version,c.ordinal,c.block_index,c.char_start,c.char_end,
        c.text,c.page_start,c.page_end,c.section_path,d.name,d.mime,{vector} FROM dm_chunks c JOIN dm_documents d
        ON d.owner=c.owner AND d.id=c.document_id {join} WHERE c.owner=%s AND d.status='ready' AND d.version=c.version"""
        if include_vectors and self.embedder is not None:
            sql=sql.format(vector="e.embedding::text AS vector",join="LEFT JOIN dm_embeddings e ON e.owner=c.owner AND e.chunk_id=c.id AND e.model_key=%s")
            args=[self.embedder.model_key,self.owner]
        else:
            sql=sql.format(vector="NULL AS vector",join="")
            args=[self.owner]
        if f.document_ids: sql+=" AND d.id=ANY(%s)";args.append(list(f.document_ids))
        if f.mime: sql+=" AND d.mime=%s";args.append(f.mime)
        if f.page is not None:sql+=" AND c.page_start<=%s AND c.page_end>=%s";args.extend([f.page,f.page])
        with self.db.pool.connection() as c:
            out=[]
            for r in c.execute(sql+" ORDER BY c.document_id,c.ordinal",args):
                r["section_path"]=json.loads(r["section_path"])
                if r["vector"] is not None: r["vector"]=np.asarray(json.loads(r["vector"]),dtype="<f4").tobytes()
                if not f.section or any(f.section.casefold() in x.casefold() for x in r["section_path"]):out.append(r)
            return out
    def history(self,limit=40):
        with self.db.pool.connection() as c:
            return [{**json.loads(r["payload"]),"id":r["id"],"title":r["title"]} for r in c.execute("SELECT id,title,payload FROM dm_history WHERE owner=%s ORDER BY created_at DESC LIMIT %s",(self.owner,limit))]
    def save_history(self,entry):
        key=str(uuid.uuid4());title=entry["question"][:100]
        with self.db.pool.connection() as c:
            c.execute("SELECT id FROM dm_users WHERE id=%s FOR UPDATE",(self.owner,))
            c.execute("INSERT INTO dm_history VALUES(%s,%s,%s,%s,%s)",(self.owner,key,title,json.dumps(entry),time.time()))
            c.execute("DELETE FROM dm_history WHERE owner=%s AND id NOT IN (SELECT id FROM dm_history WHERE owner=%s ORDER BY created_at DESC LIMIT 40)",(self.owner,self.owner))
        return {**entry,"id":key,"title":title}
    def clear(self):
        with self.db.pool.connection() as c:c.execute("DELETE FROM dm_history WHERE owner=%s",(self.owner,))
    def change_history(self,key,title=None):
        with self.db.pool.connection() as c:
            r=c.execute("DELETE FROM dm_history WHERE owner=%s AND id=%s",(self.owner,key)) if title is None else c.execute("UPDATE dm_history SET title=%s WHERE owner=%s AND id=%s",(title,self.owner,key))
            if not r.rowcount: raise IngestionError("not_found","Conversation not found")
