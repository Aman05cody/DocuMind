"""Test-only pipe transport for a real WASM PostgreSQL engine; not psycopg/network validation."""
from contextlib import contextmanager
import json, subprocess, threading
from pathlib import Path

def pack(x):
    if isinstance(x,(bytes,bytearray,memoryview)):return {"__bytes__":bytes(x).hex()}
    if isinstance(x,(list,tuple)):return [pack(v) for v in x]
    return x

def unpack(x):
    if isinstance(x,dict):
        if "__bytes__" in x:return bytes.fromhex(x["__bytes__"])
        return {k:unpack(v) for k,v in x.items()}
    if isinstance(x,list):return [unpack(v) for v in x]
    return x

class Result:
    def __init__(self,r):self.rows=unpack(r["rows"]);self.rowcount=r["rowcount"]
    def fetchall(self):return self.rows
    def fetchone(self):return self.rows[0] if self.rows else None
    def __iter__(self):return iter(self.rows)

class PipePool:
    def __init__(self,bridge,pgdata):
        self.bridge=str(bridge);self.pgdata=str(pgdata)
        self.lock=threading.RLock();self.proc=None
    def open(self):
        if self.proc is not None:raise RuntimeError("Already started")
        self.proc=subprocess.Popen(["node",self.bridge,self.pgdata],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
        line=self.proc.stdout.readline()
        if not line or not json.loads(line).get("ready"):raise RuntimeError("PGlite could not start")
    def close(self):
        if self.proc:
            self.proc.stdin.write(json.dumps({"close":True})+"\n");self.proc.stdin.flush()
            self.proc.stdout.readline();self.proc.stdin.close();self.proc.wait(timeout=30);self.proc=None
    def execute(self,sql,args=()):
        parts=sql.split("%s")
        if len(parts)!=len(args)+1:raise ValueError("SQL parameter count mismatch")
        sql="".join(p+(f"${i+1}" if i<len(parts)-1 else "") for i,p in enumerate(parts))
        self.proc.stdin.write(json.dumps({"sql":sql,"args":pack(args)})+"\n");self.proc.stdin.flush()
        line=self.proc.stdout.readline()
        if not line:raise RuntimeError("PGlite process stopped")
        res=json.loads(line)
        if "error" in res:raise RuntimeError("PGlite SQL error: "+res["error"])
        return Result(res)
    def executemany(self,sql,rows):
        for args in rows:self.execute(sql,args)
    @contextmanager
    def cursor(self):yield self
    @contextmanager
    def connection(self,timeout=None):
        with self.lock:
            self.execute("BEGIN")
            try:
                yield self
                self.execute("COMMIT")
            except BaseException:
                self.execute("ROLLBACK")
                raise
