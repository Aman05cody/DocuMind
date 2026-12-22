"""User-token-only Supabase adapter; no service-role key.

No cloud project is automatically created or selected. All writes are scoped by
RLS and a separately confirmed workspace. Live integration requires a dedicated
DocuMind project with migration and user sign-in.
"""
from contextlib import closing
from pathlib import Path
from urllib.parse import urlparse
from uuid import UUID
import json

import httpx
import numpy as np

from app.embeddings.local import VectorStore
from app.ingestion.config import IngestionError

BUCKET = "documind-private"


def uuid_str(value):
    return str(UUID(str(value)))


class HostedError(RuntimeError):
    pass


class SupabaseVectors:
    def __init__(self, url, publishable_key, access_token, transport=None):
        u=urlparse(url)
        if u.scheme!="https" or not u.hostname or u.username or u.password or u.path not in ("","/") or u.query or u.fragment:
            raise ValueError("Use a dedicated HTTPS Supabase project URL")
        if not publishable_key or not access_token or publishable_key.startswith("sb_secret_"):
            raise ValueError("Publishable key and user access token required")
        # Legacy JWT public API key must be anon, never service_role.
        if not publishable_key.startswith("sb_publishable_"):
            import base64
            try:
                payload=publishable_key.split(".")[1]
                role=json.loads(base64.urlsafe_b64decode(payload+"="*(-len(payload)%4)))["role"]
            except Exception as exc:
                raise ValueError("Unsupported public API key") from exc
            if role!="anon":
                raise ValueError("Privileged API keys are prohibited")
        self.client=httpx.Client(base_url=url.rstrip("/"), headers={"apikey":publishable_key,"Authorization":f"Bearer {access_token}"},
                                 timeout=25,transport=transport,follow_redirects=False)
        try:
            self.owner=uuid_str(self._request("GET","/auth/v1/user")["id"])
        except Exception:
            self.client.close()
            raise

    def close(self):
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self,*exc):
        self.close()

    def _request(self, method,path,**kwargs):
        try:
            res=self.client.request(method,path,**kwargs)
        except httpx.HTTPError as exc:
            raise HostedError("Supabase request failed; inspect configuration and connection") from exc
        if not 200<=res.status_code<300:
            # Do not log potentially sensitive upstream body.
            raise HostedError(f"Supabase returned HTTP {res.status_code}")
        return res.json() if res.content else None

    def create_workspace(self,name):
        if not 1<=len(name)<=100:
            raise ValueError("Workspace name length invalid")
        rows=self._request("POST","/rest/v1/documind_workspaces",json={"name":name},
                           headers={"Prefer":"return=representation"})
        return rows[0]

    def _check_workspace(self,workspace):
        w=uuid_str(workspace)
        rows=self._request("GET","/rest/v1/documind_workspaces",params={"id":f"eq.{w}","select":"id,owner_id"})
        if len(rows)!=1 or rows[0]["owner_id"]!=self.owner:
            raise HostedError("Workspace unavailable")
        return w

    def publish_document(self,workspace,local:VectorStore,doc):
        """Upload and index one ready local document with its current model.
        Retries/reprocessing should first remove a failed record through delete_document.
        """
        w=self._check_workspace(workspace)
        doc=uuid_str(doc)
        meta=local.docs.get(doc)
        chunks=local.docs.chunks(doc)
        with closing(local.docs._connect()) as c,c:
            c.execute("BEGIN")
            row=c.execute("SELECT original,status,version FROM documents WHERE id=?",(doc,)).fetchone()
            if row is None or row["status"]!="ready" or row["version"]!=meta["version"]:
                raise IngestionError("stale_version","Local document changed")
            originals=row["original"]
            es=c.execute("""SELECT chunk_id,vector FROM embeddings WHERE model_key=? AND chunk_id IN
                (SELECT id FROM chunks WHERE document_id=? AND version=?)""",(local.embedder.model_key,doc,meta["version"])).fetchall()
        by_id={r["chunk_id"]:np.frombuffer(r["vector"],dtype="<f4") for r in es}
        if not chunks or set(by_id)!={ch["id"] for ch in chunks} or any(not np.isfinite(v).all() or not np.isclose(np.linalg.norm(v),1,atol=1e-4) for v in by_id.values()):
            raise HostedError("Index all chunks with selected model before publishing")
        path=f"{self.owner}/{w}/{doc}/original"
        d={k:meta[k] for k in ("id","name","mime","byte_size","sha256","version")}
        d.update(workspace_id=w,storage_path=path,status="processing")
        self._request("POST","/rest/v1/documind_documents",json=d)
        try:
            self._request("POST",f"/storage/v1/object/{BUCKET}/{path}",content=originals,
                          headers={"Content-Type":meta["mime"],"x-upsert":"false"})
            for pos in range(0,len(chunks),16):
                batch=chunks[pos:pos+16]
                self._request("POST","/rest/v1/documind_chunks",json=[dict(ch,workspace_id=w) for ch in batch])
                self._request("POST","/rest/v1/documind_embeddings",json=[
                    {"workspace_id":w,"document_id":doc,"version":meta["version"],"chunk_id":ch["id"],
                     "model_key":local.embedder.model_key,"embedding":json.dumps(by_id[ch["id"]].tolist())}
                    for ch in batch])
            updated=self._request("PATCH","/rest/v1/documind_documents",params={"id":f"eq.{doc}","workspace_id":f"eq.{w}"},
                          json={"status":"ready"},headers={"Prefer":"return=representation"})
            if not isinstance(updated,list) or len(updated)!=1 or updated[0].get("status")!="ready":
                raise HostedError("Ready transition was not confirmed")
        except HostedError:
            # Keep record for explicit cleanup; do not falsely mark ready.
            try:
                self._request("PATCH","/rest/v1/documind_documents",params={"id":f"eq.{doc}","workspace_id":f"eq.{w}"},
                              json={"status":"failed"})
            except HostedError:
                pass
            raise
        return {"document_id":doc,"workspace_id":w,"chunks":len(chunks),"status":"ready"}

    def similarity(self,workspace,model_key,query_vector,top_k=5):
        w=self._check_workspace(workspace)
        vec=np.asarray(query_vector,dtype=np.float32)
        if vec.shape!=(384,) or not np.isfinite(vec).all() or not np.isclose(np.linalg.norm(vec),1,atol=1e-4) or not 1<=top_k<=20:
            raise ValueError("Expected normalized 384-vector and top_k 1..20")
        return self._request("POST","/rest/v1/rpc/documind_match_vectors",json={
            "p_workspace":w,"p_model":model_key,"p_query":json.dumps(vec.tolist()),"p_k":top_k})

    def read_original(self,workspace,document):
        w=self._check_workspace(workspace); d=uuid_str(document)
        path=f"{self.owner}/{w}/{d}/original"
        # Authenticated private object read; never create a public link.
        with self.client.stream("GET",f"/storage/v1/object/authenticated/{BUCKET}/{path}") as res:
            if res.status_code!=200:
                raise HostedError(f"Original unavailable (HTTP {res.status_code})")
            data=bytearray()
            for block in res.iter_bytes():
                data.extend(block)
                if len(data)>5*1024**2:
                    raise HostedError("Original exceeds byte limit")
        return bytes(data)

    def delete_document(self,workspace,document):
        w=self._check_workspace(workspace); d=uuid_str(document)
        path=f"{self.owner}/{w}/{d}/original"
        # Remove the object while the RLS ownership record still exists; cascade DB rows second.
        self._request("DELETE",f"/storage/v1/object/{BUCKET}",json={"prefixes":[path]})
        self._request("DELETE","/rest/v1/documind_documents",params={"id":f"eq.{d}","workspace_id":f"eq.{w}"})
