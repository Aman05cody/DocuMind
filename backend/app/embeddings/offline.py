"""Pinned MiniLM-L6-v2 CPU inference: NumPy only, no model/runtime network access.

Weights are a read-only, SHA-256 verified safetensors file (not pickle).
BERT encoder: six post-LayerNorm layers, 12 attention heads, exact-GELU
to float32 precision (erf approximation), masked mean pool and unit norm.
Do not enable in production until the offline and hosted release gates pass.
"""
import hashlib
import json
from pathlib import Path
import struct
import threading

import numpy as np

from app.ingestion.chunking import tokenizer, TOKENIZER_REVISION

MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_SHA256 = "53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db"
MODEL_BYTES = 90868376
DIMENSION = 384
HEADS = 12
LAYERS = 6
MAX_TOKENS = 256
EPS = np.float32(1e-12)
DEFAULT_PATH = Path(__file__).resolve().parents[2] / "models" / "model.safetensors"


def gelu(x):
    # Abramowitz & Stegun 7.1.26: erf absolute approximation error <= 1.5e-7.
    z = np.abs(x) * np.float32(0.7071067811865475)
    t = 1 / (1 + np.float32(0.3275911) * z)
    p = (((((np.float32(1.061405429)*t - np.float32(1.453152027))*t
            + np.float32(1.421413741))*t - np.float32(0.284496736))*t
            + np.float32(0.254829592))*t)
    erf = np.copysign(1 - p * np.exp(-z*z), x)
    return x * np.float32(0.5) * (1 + erf)


def expected_weights():
    shapes = {
        "embeddings.position_ids": ("I64", (1, 512)),
        "embeddings.word_embeddings.weight": ("F32", (30522, 384)),
        "embeddings.position_embeddings.weight": ("F32", (512, 384)),
        "embeddings.token_type_embeddings.weight": ("F32", (2, 384)),
        "embeddings.LayerNorm.weight": ("F32", (384,)),
        "embeddings.LayerNorm.bias": ("F32", (384,)),
        "pooler.dense.weight": ("F32", (384, 384)),
        "pooler.dense.bias": ("F32", (384,)),
    }
    for i in range(LAYERS):
        prefix = f"encoder.layer.{i}."
        for name, out, inp in [
            ("attention.self.query", 384, 384), ("attention.self.key", 384, 384),
            ("attention.self.value", 384, 384), ("attention.output.dense", 384, 384),
            ("intermediate.dense", 1536, 384), ("output.dense", 384, 1536),
        ]:
            shapes[prefix + name + ".weight"] = ("F32", (out, inp))
            shapes[prefix + name + ".bias"] = ("F32", (out,))
        for name in ("attention.output.LayerNorm", "output.LayerNorm"):
            for suffix in (".weight", ".bias"):
                shapes[prefix + name + suffix] = ("F32", (384,))
    return shapes


class OfflineMiniLM:
    def __init__(self, path=DEFAULT_PATH, batch_size=2):
        if not 1 <= batch_size <= 4:
            raise ValueError("Batch size must be 1..4")
        path = Path(path)
        if not path.is_file() or path.stat().st_size != MODEL_BYTES:
            raise ValueError("Pinned safetensors file missing or wrong size")
        with path.open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != MODEL_SHA256:
                raise ValueError("Pinned safetensors digest mismatch")
            file.seek(0)
            n = struct.unpack("<Q", file.read(8))[0]
            if not 0 < n <= 64 * 1024:
                raise ValueError("Invalid safetensors header")
            header = json.loads(file.read(n))
            base = 8 + n
            self._raw = np.memmap(file, mode="r", dtype=np.uint8)
        header.pop("__metadata__", None)
        expected = expected_weights()
        if set(header) != set(expected):
            raise ValueError("Unexpected MiniLM tensor names")
        self.w = {}
        offsets = []
        for name, (dtype, shape) in expected.items():
            row = header[name]
            start, end = row["data_offsets"]
            dt = np.dtype("<f4" if dtype == "F32" else "<i8")
            if (row["dtype"] != dtype or tuple(row["shape"]) != shape
                    or start < 0 or end > len(self._raw)-base
                    or end-start != int(np.prod(shape))*dt.itemsize):
                raise ValueError("Unexpected MiniLM tensor shape or range")
            offsets.append((start, end))
            self.w[name] = np.ndarray(shape, dtype=dt, buffer=self._raw, offset=base+start)
        cursor = 0
        for start, end in sorted(offsets):
            if start != cursor:
                raise ValueError("Invalid safetensors layout")
            cursor = end
        if cursor != len(self._raw)-base:
            raise ValueError("Invalid safetensors length")
        self.tok = tokenizer()
        self.batch_size = batch_size
        self.model_key = f"{MODEL_ID}@{TOKENIZER_REVISION}:numpy-fp32:{MODEL_SHA256}:mean-l2-v1"
        self._guard = threading.Lock()

    def _linear(self, x, name):
        return x @ self.w[name + ".weight"].T + self.w[name + ".bias"]

    def _norm(self, x, name):
        centered = x - x.mean(axis=-1, keepdims=True)
        normalized = centered / np.sqrt((centered * centered).mean(axis=-1, keepdims=True) + EPS)
        return normalized * self.w[name + ".weight"] + self.w[name + ".bias"]

    def _forward(self, ids, mask, types):
        b, n = ids.shape
        x = self.w["embeddings.word_embeddings.weight"][ids] + self.w["embeddings.position_embeddings.weight"][:n] + self.w["embeddings.token_type_embeddings.weight"][types]
        x = self._norm(x, "embeddings.LayerNorm")
        for i in range(LAYERS):
            p = f"encoder.layer.{i}."
            def heads(name):
                return self._linear(x, p + "attention.self." + name).reshape(b,n,HEADS,DIMENSION//HEADS).transpose(0,2,1,3)
            q, k, v = heads("query"), heads("key"), heads("value")
            score = (q @ k.swapaxes(-1,-2)) * np.float32((DIMENSION//HEADS)**-0.5)
            score = np.where(mask[:,None,None,:], score, np.float32(-1e9))
            score -= score.max(axis=-1, keepdims=True)
            np.exp(score, out=score)
            score /= score.sum(axis=-1, keepdims=True)
            context = (score @ v).transpose(0,2,1,3).reshape(b,n,DIMENSION)
            x = self._norm(x + self._linear(context, p + "attention.output.dense"), p + "attention.output.LayerNorm")
            x = self._norm(x + self._linear(gelu(self._linear(x,p+"intermediate.dense")),p+"output.dense"),p+"output.LayerNorm")
        pooled = (x * mask[:,:,None]).sum(axis=1) / mask.sum(axis=1, dtype=np.float32)[:,None]
        norm = np.linalg.norm(pooled, axis=1, keepdims=True)
        if not np.isfinite(pooled).all() or not np.isfinite(norm).all() or np.any(norm <= 0):
            raise ValueError("Invalid neural output")
        return (pooled / norm).astype(np.float32, copy=False)

    def encode(self, texts):
        if isinstance(texts, str):
            raise ValueError("Pass a sequence of strings")
        texts = list(texts)
        if not texts:
            return np.empty((0,DIMENSION),dtype=np.float32)
        if any(not isinstance(s,str) or not s.strip() or len(s)>20_000 for s in texts):
            raise ValueError("Empty or oversized embedding input")
        output = []
        # Bound simultaneous activation memory; no network, no third-party inference process.
        if not self._guard.acquire(timeout=0.5):
            raise ValueError("Neural inference busy; try again shortly or use keyword search")
        try:
            for pos in range(0,len(texts),self.batch_size):
                enc = self.tok.encode_batch(texts[pos:pos+self.batch_size], add_special_tokens=True)
                if any(len(e.ids)>MAX_TOKENS for e in enc):
                    raise ValueError("Input exceeds 256 model tokens; rechunk, do not silently truncate")
                length=max(len(e.ids) for e in enc)
                ids=np.zeros((len(enc),length),dtype=np.int64)
                mask=np.zeros_like(ids,dtype=bool)
                types=np.zeros_like(ids)
                for i,e in enumerate(enc):
                    ids[i,:len(e.ids)] = e.ids
                    mask[i,:len(e.ids)] = e.attention_mask
                    types[i,:len(e.ids)] = e.type_ids
                output.append(self._forward(ids,mask,types))
        finally:
            self._guard.release()
        return np.concatenate(output,axis=0)
