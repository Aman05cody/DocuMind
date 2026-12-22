"""Bounded extraction, no OCR, network, external XML relations or executable content."""
import io
import re
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath

from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException
from pypdf import PdfReader

from .config import IngestionError, Limits

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
SUPPORTED = {".pdf": "application/pdf", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
             ".txt": "text/plain", ".md": "text/markdown"}


@dataclass
class Block:
    text: str
    page: int | None = None
    section: tuple[str, ...] = ()


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))
    text = "".join(c for c in text if c in "\n\t" or unicodedata.category(c) not in {"Cc", "Cs"})
    return "\n".join(line.rstrip() for line in text.split("\n")).strip()


def validate_bytes(ext: str, data: bytes, lim: Limits):
    if ext not in SUPPORTED:
        raise IngestionError("unsupported_type", "Supported types: PDF, DOCX, TXT, MD")
    if not data:
        raise IngestionError("empty_file", "Empty file")
    if len(data) > lim.upload_bytes:
        raise IngestionError("file_too_large", "File exceeds byte limit")
    if ext == ".pdf" and not data.startswith(b"%PDF-"):
        raise IngestionError("invalid_signature", "PDF signature missing")
    if ext == ".docx" and not data.startswith(b"PK\x03\x04"):
        raise IngestionError("invalid_signature", "DOCX ZIP signature missing")
    if ext in {".txt", ".md"} and (b"\x00" in data or data.startswith((b"%PDF-", b"PK\x03\x04"))):
        raise IngestionError("invalid_text", "Not supported UTF-8 text")


def text_blocks(data: bytes, markdown: bool):
    try:
        text = data.decode("utf-8-sig", errors="strict")
    except UnicodeError as exc:
        raise IngestionError("invalid_text", "Only UTF-8 text is supported") from exc
    if not markdown:
        return [Block(text)]
    blocks, lines, headings = [], [], []
    fence = None
    def flush():
        if lines:
            blocks.append(Block("\n".join(lines), section=tuple(v for _, v in headings)))
            lines.clear()
    for line in text.splitlines():
        mark = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if mark:
            seq, tail = mark.groups()
            if fence is None:
                fence = seq
            elif seq[0] == fence[0] and len(seq) >= len(fence) and not tail.strip():
                fence = None
            lines.append(line)
            continue
        h = re.match(r"^ {0,3}(#{1,6})[ \t]+(.+?)\s*$", line) if fence is None else None
        if h:
            flush()
            level, title = len(h[1]), re.sub(r"[ \t]+#+[ \t]*$", "", h[2]).strip()
            headings = [(n, t) for n, t in headings if n < level]
            headings.append((level, title[:300]))
        lines.append(line)
    flush()
    return blocks


def pdf_blocks(data, lim):
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted:
            raise IngestionError("encrypted_document", "Encrypted PDFs are not supported")
        if len(reader.pages) > lim.max_pages:
            raise IngestionError("page_limit", "PDF exceeds page limit")
        blocks = []
        total = 0
        empty = []
        for i, page in enumerate(reader.pages, 1):
            text = normalize(page.extract_text() or "")
            total += len(text)
            if total > lim.max_chars:
                raise IngestionError("text_limit", "Extracted text exceeds limit")
            if text:
                blocks.append(Block(text, i))
            else:
                empty.append(i)
        if not blocks:
            raise IngestionError("no_extractable_text", "No extractable PDF text; OCR is not implemented")
        return blocks, ([f"No extractable text on PDF pages: {', '.join(map(str, empty))}"] if empty else [])
    except (IngestionError, MemoryError):
        raise
    except Exception as exc:
        raise IngestionError("corrupt_document", "PDF could not be parsed") from exc


def docx_blocks(data, lim):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            if len(infos) > lim.max_zip_entries or sum(i.file_size for i in infos) > lim.max_zip_bytes:
                raise IngestionError("archive_limit", "DOCX archive expands beyond limits")
            names = set()
            for i in infos:
                path = PurePosixPath(i.filename)
                if path.is_absolute() or ".." in path.parts or "\\" in i.filename or ":" in i.filename or i.filename in names:
                    raise IngestionError("unsafe_archive", "Unsafe or duplicate archive entry")
                names.add(i.filename)
                if i.flag_bits & 1:
                    raise IngestionError("encrypted_document", "Encrypted DOCX is not supported")
                if "vbaproject" in i.filename.lower():
                    raise IngestionError("unsafe_archive", "Macro content is not supported")
            if not {"[Content_Types].xml", "word/document.xml"} <= names:
                raise IngestionError("corrupt_document", "DOCX required entries missing")
            def xml(name):
                with z.open(name) as f:
                    raw = f.read(lim.max_zip_bytes + 1)
                    if len(raw) > lim.max_zip_bytes:
                        raise IngestionError("archive_limit", "XML exceeds archive limit")
                    return ET.fromstring(raw, forbid_dtd=True, forbid_entities=True, forbid_external=True)
            types = xml("[Content_Types].xml")
            if not any(n.attrib.get("PartName") == "/word/document.xml" and n.attrib.get("ContentType") ==
                       "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml" for n in types):
                raise IngestionError("invalid_signature", "Not a standard DOCX document")
            root = xml("word/document.xml")
            body = root.find(W + "body")
            if body is None:
                raise IngestionError("corrupt_document", "DOCX body missing")
            headings, blocks, lines = [], [], []
            def flush():
                if lines:
                    blocks.append(Block("\n".join(lines), section=tuple(t for _, t in headings)))
                    lines.clear()
            def paragraph(p):
                out = []
                for n in p.iter():
                    if n.tag == W + "t":
                        out.append(n.text or "")
                    elif n.tag == W + "tab":
                        out.append("\t")
                    elif n.tag == W + "br":
                        out.append("\n")
                return "".join(out)
            for node in body:
                if node.tag == W + "p":
                    p = node
                    value = paragraph(p)
                    style = p.find(f"{W}pPr/{W}pStyle")
                    outline = p.find(f"{W}pPr/{W}outlineLvl")
                    match = re.fullmatch(r"heading\s*([1-9])", style.attrib.get(W+"val", ""), re.I) if style is not None else None
                    level = int(match[1]) if match else None
                    if level is None and outline is not None and outline.attrib.get(W+"val", "") in tuple(str(i) for i in range(9)):
                        level = int(outline.attrib[W+"val"]) + 1
                    if level and value.strip():
                        flush()
                        headings = [(n,t) for n,t in headings if n < level]
                        headings.append((level, value.strip()[:300]))
                    if value:
                        lines.append(value)
                elif node.tag == W + "tbl":
                    for row in node.findall(W+"tr"):
                        lines.append(" | ".join(" / ".join(paragraph(p) for p in cell.findall(W+"p"))
                                                for cell in row.findall(W+"tc")))
            flush()
            return blocks, []
    except (IngestionError, MemoryError):
        raise
    except DefusedXmlException as exc:
        raise IngestionError("unsafe_xml", "DOCX XML contains forbidden declarations") from exc
    except Exception as exc:
        raise IngestionError("corrupt_document", "DOCX could not be parsed") from exc


def extract(ext: str, data: bytes, lim: Limits):
    validate_bytes(ext, data, lim)
    if ext == ".pdf":
        blocks, warnings = pdf_blocks(data, lim)
    elif ext == ".docx":
        blocks, warnings = docx_blocks(data, lim)
    else:
        blocks, warnings = text_blocks(data, ext == ".md"), []
    cleaned = [Block(normalize(b.text), b.page, tuple(normalize(s) for s in b.section)) for b in blocks]
    cleaned = [b for b in cleaned if b.text]
    if not cleaned:
        raise IngestionError("no_extractable_text", "Document contains no extractable text")
    if sum(len(b.text) for b in cleaned) > lim.max_chars:
        raise IngestionError("text_limit", "Extracted text exceeds limit")
    return cleaned, warnings
