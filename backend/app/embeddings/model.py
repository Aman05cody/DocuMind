"""CPU inference of the pinned Sentence Transformers MiniLM graph.

Use attention-mask mean pooling and L2 normalization as required by the
model card. No network calls during inference. Download weights separately.
"""
from pathlib import Path
import hashlib
import urllib.request
import tempfile
import os

import numpy as np

from app.ingestion.chunking import tokenizer, TOKENIZER_REVISION

MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
DIMENSION = 384
MAX_TOKENS = 256
WEIGHTS = {
    "int8": ("model_quint8_avx2.onnx", "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21"),
    "fp32": ("model.onnx", "6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452"),
}
DEFAULT_VARIANT = "int8"
DEFAULT_MODELS = Path(__file__).resolve().parents[2] / "models"


def sha256_file(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def download(variant, directory=DEFAULT_MODELS):
    filename, digest = WEIGHTS[variant]
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / filename
    if target.exists() and sha256_file(target) == digest:
        return target
    url = f"https://huggingface.co/{MODEL_ID}/resolve/{TOKENIZER_REVISION}/onnx/{filename}"
    fd, tmpname = tempfile.mkstemp(dir=directory)
    try:
        with os.fdopen(fd,"wb") as f, urllib.request.urlopen(url, timeout=90) as source:
            n=0
            while data := source.read(1024*1024):
                n += len(data)
                if n > 110 * 1024**2:
                    raise ValueError("Unexpected model size")
                f.write(data)
        if sha256_file(tmpname) != digest:
            raise ValueError("Model digest mismatch")
        os.replace(tmpname,target)
        return target
    finally:
        Path(tmpname).unlink(missing_ok=True)


class MiniLM:
    def __init__(self, variant=DEFAULT_VARIANT, directory=DEFAULT_MODELS, batch_size=4):
        if variant not in WEIGHTS or not 1 <= batch_size <= 16:
            raise ValueError("Invalid model variant or batch size")
        filename,digest=WEIGHTS[variant]
        path=Path(directory)/filename
        if not path.is_file() or sha256_file(path)!=digest:
            raise FileNotFoundError("Pinned model missing or invalid; run embeddings CLI download")
        self.variant=variant
        self.batch_size=batch_size
        self.model_key=f"{MODEL_ID}@{TOKENIZER_REVISION}:{variant}:{digest}:mean-l2-v1"
        self.tok=tokenizer()
        import onnxruntime as ort
        ort.disable_telemetry_events()
        options=ort.SessionOptions()
        options.intra_op_num_threads=1
        options.inter_op_num_threads=1
        options.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL
        self.session=ort.InferenceSession(str(path),sess_options=options,providers=["CPUExecutionProvider"])

    def encode(self, texts):
        if isinstance(texts,str):
            raise ValueError("Pass a sequence of strings")
        if not texts:
            return np.empty((0,DIMENSION),dtype=np.float32)
        output=[]
        for pos in range(0,len(texts),self.batch_size):
            batch=list(texts[pos:pos+self.batch_size])
            if any(not isinstance(s,str) or not s.strip() or len(s)>20_000 for s in batch):
                raise ValueError("Empty or oversized embedding input")
            enc=self.tok.encode_batch(batch,add_special_tokens=True)
            if any(len(e.ids)>MAX_TOKENS for e in enc):
                raise ValueError("Input exceeds 256 model tokens; rechunk, do not silently truncate")
            length=max(len(e.ids) for e in enc)
            ids=np.zeros((len(enc),length),dtype=np.int64)
            mask=np.zeros_like(ids)
            types=np.zeros_like(ids)
            for i,e in enumerate(enc):
                ids[i,:len(e.ids)]=e.ids
                mask[i,:len(e.ids)]=e.attention_mask
                types[i,:len(e.ids)]=e.type_ids
            hidden=self.session.run(["last_hidden_state"],{"input_ids":ids,"attention_mask":mask,"token_type_ids":types})[0]
            weights=mask[:,:,None].astype(np.float32)
            pooled=(hidden*weights).sum(axis=1)/weights.sum(axis=1).clip(min=1)
            norm=np.linalg.norm(pooled,axis=1,keepdims=True)
            if not np.isfinite(pooled).all() or np.any(norm<=0):
                raise ValueError("Invalid embedding output")
            output.append((pooled/norm).astype(np.float32))
        return np.concatenate(output,axis=0)
