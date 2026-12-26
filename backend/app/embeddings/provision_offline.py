"""Explicit BUILD-TIME model provisioning. Never invoked by web requests/startup.

Use a supplied official artifact, or download the pinned public data file only
where authorized build egress allows it. TLS verification stays enabled; no
tokens, telemetry suppression, arbitrary URLs, or executable model formats.
"""
import argparse
import hashlib
import os
from pathlib import Path
import tempfile
import urllib.request

from app.embeddings.offline import DEFAULT_PATH, MODEL_BYTES, MODEL_ID, MODEL_SHA256
from app.ingestion.chunking import TOKENIZER_REVISION

URL = f"https://huggingface.co/{MODEL_ID}/resolve/{TOKENIZER_REVISION}/model.safetensors"


def provision(target, source=None, download=False):
    target=Path(target)
    if target.is_file() and target.stat().st_size==MODEL_BYTES:
        with target.open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest()==MODEL_SHA256:
                return target
    if bool(source)==bool(download):
        raise ValueError("Choose a local source or explicit authorized build download")
    target.parent.mkdir(parents=True,exist_ok=True)
    fd, name=tempfile.mkstemp(dir=target.parent,prefix=".minilm-")
    tmp=Path(name)
    try:
        with os.fdopen(fd,"wb") as out, (urllib.request.urlopen(URL,timeout=90) if download else Path(source).open("rb")) as inp:
            digest=hashlib.sha256();count=0
            while block:=inp.read(1024*1024):
                count+=len(block)
                if count>MODEL_BYTES:raise ValueError("Pinned artifact size exceeded")
                digest.update(block);out.write(block)
            if count!=MODEL_BYTES or digest.hexdigest()!=MODEL_SHA256:
                raise ValueError("Pinned artifact integrity check failed")
        os.replace(tmp,target)
        return target
    finally:
        tmp.unlink(missing_ok=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    source=p.add_mutually_exclusive_group(required=True)
    source.add_argument("--source",type=Path)
    source.add_argument("--download",action="store_true")
    p.add_argument("--target",type=Path,default=DEFAULT_PATH)
    a=p.parse_args()
    print("Verified pinned artifact:",provision(a.target,a.source,a.download))
