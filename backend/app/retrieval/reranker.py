"""Optional CPU MS MARCO two-layer cross-encoder, explicit opt-in."""
from pathlib import Path
import argparse
import urllib.request
import tempfile
import os
import numpy as np
import onnxruntime as ort

# Local inference does not require runtime telemetry.
ort.disable_telemetry_events()
from tokenizers import Tokenizer
from app.embeddings.model import DEFAULT_MODELS,sha256_file

MODEL="cross-encoder/ms-marco-MiniLM-L2-v2"
REVISION="1b5cd67b15209f24824c50370e0397743aa9b787"
ASSETS={
 "reranker-int8.onnx":("onnx/model_quint8_avx2.onnx","2c7f4c682cf9320acb3748c619b2e21d24ef460e2f96b98b0ab6b190c5eb2ca9"),
 "reranker-tokenizer.json":("tokenizer.json","d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66")
}
def download(directory=DEFAULT_MODELS):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    for name,(remote,digest) in ASSETS.items():
        target=directory/name
        if target.exists() and sha256_file(target)==digest:continue
        fd,tmp=tempfile.mkstemp(dir=directory)
        try:
            with os.fdopen(fd,"wb") as dest,urllib.request.urlopen(f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{remote}",timeout=90) as src:
                total=0
                while block:=src.read(1024*1024):
                    total+=len(block)
                    if total>30*1024**2:raise ValueError("Unexpected reranker asset size")
                    dest.write(block)
            if sha256_file(tmp)!=digest:raise ValueError("Reranker hash mismatch")
            os.replace(tmp,target)
        finally:Path(tmp).unlink(missing_ok=True)


class CrossEncoder:
    def __init__(self,directory=DEFAULT_MODELS):
        directory=Path(directory)
        for name,(_,digest) in ASSETS.items():
            if not (directory/name).is_file() or sha256_file(directory/name)!=digest:
                raise FileNotFoundError("Reranker assets unavailable: python -m app.retrieval.reranker")
        self.tokenizer=Tokenizer.from_file(str(directory/"reranker-tokenizer.json"))
        self.tokenizer.no_padding();self.tokenizer.no_truncation()
        opts=ort.SessionOptions();opts.intra_op_num_threads=1;opts.inter_op_num_threads=1
        self.model=ort.InferenceSession(str(directory/"reranker-int8.onnx"),sess_options=opts,providers=["CPUExecutionProvider"])

    def score(self,query,passages):
        if len(passages)>60:raise ValueError("Reranker max 60 pairs")
        out=[]
        for pos in range(0,len(passages),4):
            pairs=[(query,p) for p in passages[pos:pos+4]]
            enc=self.tokenizer.encode_batch(pairs,add_special_tokens=True)
            size=max(len(e.ids) for e in enc)
            if size>512:raise ValueError("Cross-encoder input exceeds 512 tokens")
            ids=np.zeros((len(enc),size),dtype=np.int64);mask=np.zeros_like(ids);types=np.zeros_like(ids)
            for i,e in enumerate(enc):
                ids[i,:len(e.ids)]=e.ids;mask[i,:len(e.ids)]=e.attention_mask;types[i,:len(e.ids)]=e.type_ids
            values=self.model.run(["logits"],{"input_ids":ids,"attention_mask":mask,"token_type_ids":types})[0].reshape(-1)
            if len(values)!=len(enc) or not np.isfinite(values).all():raise ValueError("Invalid reranker output")
            out.extend(values.tolist())
        return out

if __name__=="__main__":
    argparse.ArgumentParser(description="Download pinned optional reranker assets").parse_args()
    download()
