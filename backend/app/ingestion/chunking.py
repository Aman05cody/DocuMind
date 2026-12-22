"""Exact WordPiece counts with stable normalized-block offsets."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import hashlib

from tokenizers import Tokenizer

from .config import IngestionError, Limits
from .parsers import Block

TOKENIZER_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
TOKENIZER_SHA256 = "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037"


@lru_cache(maxsize=1)
def tokenizer():
    path = Path(__file__).parent / "assets/tokenizer.json"
    if hashlib.sha256(path.read_bytes()).hexdigest() != TOKENIZER_SHA256:
        raise IngestionError("tokenizer_integrity", "Tokenizer integrity check failed")
    tok = Tokenizer.from_file(str(path))
    tok.no_truncation()
    tok.no_padding()
    return tok


@dataclass(frozen=True)
class Chunk:
    ordinal: int
    block_index: int
    text: str
    page_start: int | None
    page_end: int | None
    section_path: tuple[str, ...]
    char_start: int
    char_end: int
    token_count: int
    text_sha256: str


def chunk_blocks(blocks: list[Block], lim: Limits) -> list[Chunk]:
    tok = tokenizer()
    chunks = []
    for idx, block in enumerate(blocks):
        enc = tok.encode(block.text, add_special_tokens=False)
        spans = [(a, b) for a, b in enc.offsets if b > a]
        start = 0
        while start < len(spans):
            end = min(start + lim.chunk_tokens, len(spans))
            while end > start:
                a, b = spans[start][0], spans[end - 1][1]
                text = block.text[a:b]
                count = len(tok.encode(text, add_special_tokens=False).ids)
                if count and count <= lim.chunk_tokens and len(tok.encode(text).ids) <= 256:
                    break
                end -= 1
            if end <= start:
                raise IngestionError("chunk_boundary", "Unable to satisfy token budget")
            chunks.append(Chunk(len(chunks), idx, text, block.page, block.page, block.section,
                                a, b, count, hashlib.sha256(text.encode()).hexdigest()))
            if len(chunks) > lim.max_chunks:
                raise IngestionError("chunk_limit", "Document exceeds chunk limit")
            if end == len(spans):
                break
            start = max(start + 1, end - lim.overlap_tokens)
    if not chunks:
        raise IngestionError("no_extractable_text", "No indexable tokens found")
    return chunks
