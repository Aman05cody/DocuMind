import hashlib
import json
import sqlite3
import subprocess
import time
from unittest.mock import patch

import pytest

from app.ingestion.chunking import chunk_blocks, tokenizer
from app.ingestion.config import IngestionError, Limits
from app.ingestion.parsers import Block, extract
from app.ingestion.service import DocumentStore, _parse
from tests.fixtures.sample_documents import docx, pdf, samples


@pytest.fixture
def store(tmp_path):
    return DocumentStore(tmp_path / "local.db")


@pytest.mark.parametrize("ext,expected", [(".pdf",2), (".docx",2), (".txt",1), (".md",2)])
def test_full_ingestion_all_formats(store,ext,expected):
    name, data = next((n,d) for n,d in samples().items() if n.endswith(ext))
    row = store.add(name,data)
    assert row["status"] == "ready", row
    chunks = store.chunks(row["id"])
    assert len(chunks) == expected
    assert row["sha256"] == hashlib.sha256(data).hexdigest()
    assert all(c["document_id"] == row["id"] for c in chunks)
    if ext == ".pdf":
        assert [c["page_start"] for c in chunks] == [1,2]
        assert "temperature" in chunks[1]["text"]
    else:
        assert all(c["page_start"] is None for c in chunks)
    if ext == ".docx":
        assert chunks[1]["section_path"] == ["Research Methods","Results"]
        assert "Sample A | 42 readings" in chunks[1]["text"]
    if ext == ".md":
        assert chunks[1]["section_path"] == ["Setup","Calibration"]


def test_token_budget_overlap_and_exact_offsets():
    text = " ".join(["temperature monitoring observation analysis data"] * 80)
    lim = Limits(chunk_tokens=40, overlap_tokens=8)
    chunks = chunk_blocks([Block(text, 3, ("Study",))], lim)
    assert len(chunks) > 1
    for ch in chunks:
        assert text[ch.char_start:ch.char_end] == ch.text
        assert len(tokenizer().encode(ch.text, add_special_tokens=False).ids) == ch.token_count <= 40
        assert len(tokenizer().encode(ch.text).ids) <= 256
        assert ch.page_start == ch.page_end == 3
    assert chunks[0].char_start == 0
    assert chunks[-1].char_end == len(text)
    assert all(a.char_start < b.char_start < a.char_end for a,b in zip(chunks,chunks[1:]))


def test_long_tokens_unicode_and_special_budget():
    text = ("uncharacteristically high temperatures café भारत 🌏 " * 60).strip()
    chunks = chunk_blocks([Block(text)], Limits(chunk_tokens=30, overlap_tokens=5))
    assert all(c.text == text[c.char_start:c.char_end] and c.token_count <= 30 for c in chunks)


def test_markdown_heading_fence():
    blocks,_ = extract(".md", b"# Outer\n```python\n# not a heading\n```\n## Inner\nText", Limits())
    assert [b.section for b in blocks] == [("Outer",),("Outer","Inner")]
    assert "# not a heading" in blocks[0].text


def test_partial_pdf_blank_page():
    blocks,warnings = _parse(".pdf",pdf(("","Second page text")),Limits())
    assert [b.page for b in blocks] == [2]
    assert "pages: 1" in warnings[0]


@pytest.mark.parametrize("name,data,code", [
    ("scan.pdf",pdf(("",)),"no_extractable_text"),
    ("locked.pdf",pdf(encrypted=True),"encrypted_document"),
    ("broken.pdf",b"%PDF-1.7\nnot a real pdf","corrupt_document"),
    ("corrupt.docx",b"PK\x03\x04bad","corrupt_document"),
    ("unsafe.docx",docx(extras={"../../evil.txt":b"no"}),"unsafe_archive"),
    ("macro.docx",docx(extras={"word/vbaProject.bin":b"no"}),"unsafe_archive"),
    ("xml.docx",docx(b'<!DOCTYPE x [<!ENTITY a "boom">]><x>&a;</x>'),"unsafe_xml"),
    ("bad.txt",b"\xff\xfe\x01","invalid_text"),
    ("empty.md",b" \n\t","no_extractable_text"),
])
def test_failed_parse_persistence(store,name,data,code):
    row = store.add(name,data)
    assert row["status"] == "failed" and row["error_code"] == code, row
    assert row["chunk_count"] == 0
    assert store.get(row["id"])["status"] == "failed"
    with pytest.raises(IngestionError,match="not ready"):
        store.chunks(row["id"])


@pytest.mark.parametrize("name,data,code", [
    ("unknown.exe",b"foo","unsupported_type"), ("fake.pdf",b"plain text","invalid_signature"),
    ("fake.docx",b"plain text","invalid_signature"), ("binary.txt",b"abc\x00def","invalid_text"),
    ("empty.txt",b"","empty_file"),
])
def test_admission_rejects_without_record(store,name,data,code):
    with pytest.raises(IngestionError) as err:
        store.add(name,data)
    assert err.value.code == code
    assert store.list() == []


def test_limits(tmp_path):
    store = DocumentStore(tmp_path/"limits.db", Limits(upload_bytes=50))
    with pytest.raises(IngestionError) as err:
        store.add("x.txt", b"a"*51)
    assert err.value.code == "file_too_large"
    store = DocumentStore(tmp_path/"pages.db", Limits(max_pages=1))
    assert store.add("x.pdf",pdf())["error_code"] == "page_limit"
    store = DocumentStore(tmp_path/"archive.db", Limits(max_zip_bytes=500))
    assert store.add("x.docx",docx())["error_code"] == "archive_limit"
    store = DocumentStore(tmp_path/"chunks.db", Limits(chunk_tokens=5,overlap_tokens=1,max_chunks=1))
    assert store.add("x.txt",b"temperature data observation analysis "*30)["error_code"] == "chunk_limit"


def test_document_chunk_quotas(tmp_path):
    s=DocumentStore(tmp_path/"doc.db", Limits(max_documents=1))
    assert s.add("one.txt",b"First sample")["status"] == "ready"
    with pytest.raises(IngestionError) as err:
        s.add("two.txt",b"Second sample")
    assert err.value.code == "document_quota"
    s=DocumentStore(tmp_path/"chunk.db", Limits(max_total_chunks=1))
    assert s.add("one.txt",b"First sample")["status"]=="ready"
    assert s.add("two.txt",b"Second sample")["error_code"]=="chunk_quota"


def test_dedup_persistence_reprocess_delete(tmp_path):
    db = tmp_path/"local.db"
    s=DocumentStore(db)
    row=s.add("one.txt",b"Original content for persistent testing")
    with pytest.raises(IngestionError) as err:
        s.add("copy.md",b"Original content for persistent testing")
    assert err.value.code == "duplicate_document"
    doc=row["id"]
    old=s.chunks(doc)[0]["id"]
    fresh=DocumentStore(db, Limits(chunk_tokens=5,overlap_tokens=1))
    new=fresh.reprocess(doc)
    assert new["status"]=="ready" and new["version"]==2
    assert all(c["id"] != old and c["version"]==2 for c in fresh.chunks(doc))
    fresh.delete(doc)
    assert fresh.list()==[]
    with sqlite3.connect(db) as c:
        assert c.execute("SELECT count(*) FROM chunks").fetchone()[0]==0
        assert c.execute("SELECT count(*) FROM documents").fetchone()[0]==0
    assert fresh.add("new.txt",b"Original content for persistent testing")["status"]=="ready"


def test_timeout_and_stale_recovery(store):
    with patch("app.ingestion.service.subprocess.run", side_effect=subprocess.TimeoutExpired("worker",20)):
        row=store.add("retry.txt",b"Try again")
    assert row["error_code"]=="processing_timeout"
    assert store.reprocess(row["id"])["status"]=="ready"
    with sqlite3.connect(store.path) as c:
        c.execute("UPDATE documents SET status='processing',updated_at=?", (time.time(),))
    with pytest.raises(IngestionError) as err:
        store.reprocess(row["id"])
    assert err.value.code=="processing"
    with sqlite3.connect(store.path) as c:
        c.execute("UPDATE documents SET updated_at=?", (time.time()-121,))
    assert store.reprocess(row["id"])["status"]=="ready"


def test_image_only_pdf(store):
    # A synthetic image-only page, not a blank page and not a real-world scan.
    import io
    from pypdf import PdfWriter
    from pypdf.generic import NameObject, DecodedStreamObject
    w = PdfWriter()
    p = w.add_blank_page(width=100,height=100)
    content = DecodedStreamObject()
    content.set_data(b"q 100 0 0 100 0 0 cm BI /W 1 /H 1 /CS /RGB /BPC 8 ID \xff\x00\x00 EI Q")
    p[NameObject("/Contents")] = w._add_object(content)
    buf=io.BytesIO()
    w.write(buf)
    assert store.add("image_only.pdf",buf.getvalue())["error_code"]=="no_extractable_text"


def test_failed_reprocess_removes_old_chunks(tmp_path):
    path=tmp_path/"db.sqlite"
    a=DocumentStore(path)
    row=a.add("test.txt", b"Observation data for temperature monitoring "*40)
    assert row["status"]=="ready" and row["chunk_count"]>0
    b=DocumentStore(path, Limits(chunk_tokens=5,overlap_tokens=1,max_chunks=1))
    failed=b.reprocess(row["id"])
    assert failed["status"]=="failed" and failed["version"]==2 and failed["chunk_count"]==0
    assert a.reprocess(row["id"])["status"]=="ready"


def test_cli_smoke(tmp_path):
    import sys
    f=tmp_path/"note.txt"
    f.write_text("Local CLI sample", encoding="utf-8")
    base=[sys.executable,"-m","app.ingestion.cli","--db",str(tmp_path/"cli.db")]
    result=subprocess.run(base+["add",str(f)],capture_output=True,text=True,check=True)
    doc=json.loads(result.stdout)
    assert doc["status"]=="ready"
    result=subprocess.run(base+["chunks",doc["id"]],capture_output=True,text=True,check=True)
    assert json.loads(result.stdout)[0]["text"]=="Local CLI sample"


def test_normalization_and_heading_punctuation():
    from app.ingestion.parsers import normalize
    assert normalize("cafe\u0301\r\nक्\u200dष\x01") == "café\nक्\u200dष"
    blocks,_=extract(".md",b"# C#\nSyntax\n## Feature ###\nDetails",Limits())
    assert [b.section for b in blocks]==[("C#",),("C#","Feature")]
