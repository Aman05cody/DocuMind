"""Local-only ingestion: python -m app.ingestion.cli --help."""
import argparse
import json
from pathlib import Path
import sys

from .config import IngestionError, Limits
from .service import DocumentStore


def main():
    p = argparse.ArgumentParser(description="DocuMind local document processing")
    p.add_argument("--db", type=Path, default=Path("data/documind.sqlite"))
    p.add_argument("--chunk-tokens", type=int, default=200)
    p.add_argument("--overlap-tokens", type=int, default=32)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("add").add_argument("file", type=Path)
    sub.add_parser("list")
    for cmd in ("get", "chunks", "reprocess", "delete"):
        sub.add_parser(cmd).add_argument("id")
    a = p.parse_args()
    try:
        store = DocumentStore(a.db, Limits(chunk_tokens=a.chunk_tokens, overlap_tokens=a.overlap_tokens))
        if a.command == "add":
            result = store.add_file(a.file)
        elif a.command == "list":
            result = store.list()
        elif a.command == "delete":
            store.delete(a.id)
            result = {"deleted": a.id}
        else:
            result = getattr(store,a.command)(a.id)
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 1 if isinstance(result, dict) and result.get("status") == "failed" else 0
    except (IngestionError, OSError, ValueError) as exc:
        print(json.dumps({"error": getattr(exc, "code", "local_error"), "message": str(exc)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
