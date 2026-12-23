"""Local, single-user document store. No unauthenticated HTTP document routes."""
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
import hashlib
import json
import os
import sqlite3
import stat
import subprocess
import sys
import time
import uuid

from .chunking import TOKENIZER_REVISION, chunk_blocks
from .config import IngestionError, Limits
from .parsers import Block, SUPPORTED, validate_bytes

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, mime TEXT NOT NULL,
    ext TEXT NOT NULL, sha256 TEXT NOT NULL UNIQUE, original BLOB NOT NULL,
    byte_size INTEGER NOT NULL, status TEXT NOT NULL CHECK(status IN ('processing','ready','failed')),
    version INTEGER NOT NULL, updated_at REAL NOT NULL,
    job_token TEXT NOT NULL, error_code TEXT, warnings TEXT NOT NULL DEFAULT '[]',
    tokenizer_revision TEXT, chunk_tokens INTEGER, overlap_tokens INTEGER
);
CREATE TABLE IF NOT EXISTS chunks (
    id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    version INTEGER NOT NULL, ordinal INTEGER NOT NULL, block_index INTEGER NOT NULL,
    text TEXT NOT NULL, page_start INTEGER, page_end INTEGER, section_path TEXT NOT NULL,
    char_start INTEGER NOT NULL, char_end INTEGER NOT NULL, token_count INTEGER NOT NULL,
    text_sha256 TEXT NOT NULL, UNIQUE(document_id,version,ordinal)
);
"""
LEASE_S = 120


def _parse(ext, data, limits):
    try:
        result = subprocess.run(
            [sys.executable, "-m", "app.ingestion.worker", ext, json.dumps(asdict(limits))],
            input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            cwd=Path(__file__).resolve().parents[2], timeout=limits.timeout_s,
            env={k:os.environ[k] for k in ("PATH","SystemRoot","WINDIR","TEMP","TMP","TMPDIR","LANG","LC_ALL") if k in os.environ},
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise IngestionError("processing_timeout", "Document processing exceeded time limit") from exc
    if result.returncode or len(result.stdout) > 8 * 1024 * 1024:
        raise IngestionError("parser_resource_limit", "Parser terminated or output exceeded limit")
    try:
        out = json.loads(result.stdout)
    except (ValueError, UnicodeError) as exc:
        raise IngestionError("parser_failure", "Invalid parser result") from exc
    if "error" in out:
        raise IngestionError(out["error"], out["message"])
    return [Block(b["text"], b["page"], tuple(b["section"])) for b in out["blocks"]], out["warnings"]


class DocumentStore:
    def __init__(self, path: Path, limits: Limits | None = None):
        self.path = Path(path)
        self.limits = limits or Limits()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Best-effort private DB on POSIX; local OS access remains user's responsibility.
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
        os.close(fd)
        with closing(self._connect()) as conn:
            conn.executescript(SCHEMA)

    def _connect(self):
        c = sqlite3.connect(self.path, timeout=5)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA secure_delete=ON")
        return c

    def add_file(self, path: Path):
        path = Path(path)
        if not stat.S_ISREG(path.stat().st_mode):
            raise IngestionError("invalid_file", "Select a regular file")
        with path.open("rb") as f:
            data = f.read(self.limits.upload_bytes + 1)
        return self.add(path.name, data)

    def add(self, name: str, data: bytes):
        # Never use submitted name as a path.
        name = Path(name.replace("\\", "/")).name
        if not name or len(name) > 255 or any(ord(c) < 32 for c in name):
            raise IngestionError("invalid_filename", "Invalid document name")
        ext = Path(name).suffix.lower()
        validate_bytes(ext, data, self.limits)
        digest = hashlib.sha256(data).hexdigest()
        doc, token = str(uuid.uuid4()), str(uuid.uuid4())
        with closing(self._connect()) as c, c:
            c.execute("BEGIN IMMEDIATE")
            if c.execute("SELECT id FROM documents WHERE sha256=?", (digest,)).fetchone():
                raise IngestionError("duplicate_document", "Identical file already exists")
            if c.execute("SELECT count(*) FROM documents").fetchone()[0] >= self.limits.max_documents:
                raise IngestionError("document_quota", "Local document quota reached")
            c.execute("""INSERT INTO documents(id,name,mime,ext,sha256,original,byte_size,status,version,updated_at,job_token)
                         VALUES(?,?,?,?,?,?,?,'processing',1,?,?)""",
                      (doc,name,SUPPORTED[ext],ext,digest,data,len(data),time.time(),token))
        return self._process(doc, token, 1, ext, data)

    def _process(self, doc, token, version, ext, data):
        try:
            blocks, warnings = _parse(ext, data, self.limits)
            chunks = chunk_blocks(blocks, self.limits)
            with closing(self._connect()) as c, c:
                c.execute("BEGIN IMMEDIATE")
                row = c.execute("SELECT job_token FROM documents WHERE id=?", (doc,)).fetchone()
                if row is None or row[0] != token:
                    raise IngestionError("stale_job", "Processing job is superseded")
                if c.execute("SELECT count(*) FROM chunks WHERE document_id != ?", (doc,)).fetchone()[0] + len(chunks) > self.limits.max_total_chunks:
                    raise IngestionError("chunk_quota", "Local chunk quota reached")
                c.execute("DELETE FROM chunks WHERE document_id=?", (doc,))
                for ch in chunks:
                    c.execute("""INSERT INTO chunks VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                              (str(uuid.uuid4()),doc,version,ch.ordinal,ch.block_index,ch.text,
                               ch.page_start,ch.page_end,json.dumps(ch.section_path),ch.char_start,ch.char_end,
                               ch.token_count,ch.text_sha256))
                c.execute("""UPDATE documents SET status='ready',error_code=NULL,warnings=?,updated_at=?,
                             tokenizer_revision=?,chunk_tokens=?,overlap_tokens=? WHERE id=? AND job_token=?""",
                          (json.dumps(warnings),time.time(),TOKENIZER_REVISION,self.limits.chunk_tokens,self.limits.overlap_tokens,doc,token))
        except Exception as exc:
            code = exc.code if isinstance(exc, IngestionError) else "processing_failure"
            with closing(self._connect()) as c, c:
                c.execute("BEGIN IMMEDIATE")
                if c.execute("UPDATE documents SET status='failed',error_code=?,updated_at=?,warnings='[]' WHERE id=? AND job_token=?",
                             (code,time.time(),doc,token)).rowcount:
                    c.execute("DELETE FROM chunks WHERE document_id=?", (doc,))
            if not isinstance(exc, IngestionError):
                raise
        return self.get(doc)

    @staticmethod
    def _metadata(row):
        if row is None:
            raise IngestionError("not_found", "Document not found")
        d = dict(row)
        d["warnings"] = json.loads(d["warnings"])
        return d

    def list(self):
        with closing(self._connect()) as c:
            return [self._metadata(r) for r in c.execute(self._select() + " ORDER BY updated_at DESC")]

    @staticmethod
    def _select():
        return """SELECT d.id,d.name,d.mime,d.sha256,d.byte_size,d.status,d.version,d.updated_at,d.error_code,d.warnings,
                  d.tokenizer_revision,d.chunk_tokens,d.overlap_tokens,
                  (SELECT count(*) FROM chunks c WHERE c.document_id=d.id) AS chunk_count FROM documents d"""

    def get(self, doc):
        with closing(self._connect()) as c:
            return self._metadata(c.execute(self._select() + " WHERE d.id=?", (doc,)).fetchone())

    def chunks(self, doc):
        with closing(self._connect()) as c, c:
            c.execute("BEGIN")
            row = c.execute("SELECT status,version FROM documents WHERE id=?", (doc,)).fetchone()
            if row is None:
                raise IngestionError("not_found", "Document not found")
            if row["status"] != "ready":
                raise IngestionError("not_ready", "Document is not ready")
            out = []
            for row in c.execute("SELECT * FROM chunks WHERE document_id=? AND version=? ORDER BY ordinal", (doc,row["version"])):
                d = dict(row)
                d["section_path"] = json.loads(d["section_path"])
                out.append(d)
            return out

    @staticmethod
    def _available(row):
        if row is None:
            raise IngestionError("not_found", "Document not found")
        if row["status"] == "processing" and time.time() - row["updated_at"] < LEASE_S:
            raise IngestionError("processing", "Document is being processed")

    def reprocess(self, doc):
        token = str(uuid.uuid4())
        with closing(self._connect()) as c, c:
            c.execute("BEGIN IMMEDIATE")
            r = c.execute("SELECT * FROM documents WHERE id=?", (doc,)).fetchone()
            self._available(r)
            version = r["version"] + 1
            c.execute("DELETE FROM chunks WHERE document_id=?", (doc,))
            c.execute("""UPDATE documents SET status='processing',version=?,updated_at=?,job_token=?,
                         error_code=NULL,warnings='[]',tokenizer_revision=NULL,chunk_tokens=NULL,overlap_tokens=NULL WHERE id=?""",
                      (version,time.time(),token,doc))
            data, ext = r["original"], r["ext"]
        return self._process(doc,token,version,ext,data)

    def delete(self, doc):
        with closing(self._connect()) as c, c:
            c.execute("BEGIN IMMEDIATE")
            r = c.execute("SELECT status,updated_at FROM documents WHERE id=?", (doc,)).fetchone()
            self._available(r)
            c.execute("DELETE FROM documents WHERE id=?", (doc,))
