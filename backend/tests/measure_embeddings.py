"""Small self-authored semantic sanity experiment, not an independent IR benchmark."""
import argparse
import json
import platform
import time
import resource
import numpy as np
from app.embeddings.model import MiniLM, WEIGHTS, DEFAULT_MODELS

PAIRS=[
 ("How often is water temperature measured?","A sensor logs water temperature every hour.","A chef prepares fresh pasta for lunch."),
 ("What protects users from seeing other workspaces?","Database row level security restricts access to each user's workspace.","Oranges and lemons contain citrus juice."),
 ("When does the committee meet?","The committee meets every Monday morning.","A solar panel turns daylight into electricity."),
 ("How can a duplicate file be identified?","Compute a SHA-256 fingerprint to detect byte-identical documents.","The marathon begins at the town stadium."),
 ("Where should private files be stored?","Uploaded originals live in a private storage bucket.","Saturn has a prominent ring system."),
 ("How are document excerpts split?","Token-aware chunking divides text into overlapping passages.","The bicycle has two wheels and a chain."),
]

def main():
 p=argparse.ArgumentParser();p.add_argument("--variant",choices=WEIGHTS,required=True);p.add_argument("--vectors",required=True);a=p.parse_args()
 t=time.perf_counter();m=MiniLM(a.variant);load=(time.perf_counter()-t)*1000
 texts=[s for pair in PAIRS for s in pair]
 t=time.perf_counter();v=m.encode(texts);infer=(time.perf_counter()-t)*1000
 norm=np.linalg.norm(v,axis=1)
 triples=v.reshape(len(PAIRS),3,384)
 positives=np.sum(triples[:,0]*triples[:,1],axis=1)
 negatives=np.sum(triples[:,0]*triples[:,2],axis=1)
 np.save(a.vectors,v)
 print(json.dumps({"variant":a.variant,"model_key":m.model_key,"platform":platform.platform(),"python":platform.python_version(),
   "weight_bytes":(DEFAULT_MODELS/WEIGHTS[a.variant][0]).stat().st_size,"shape":list(v.shape),
   "load_ms":round(load,2),"batch_inference_total_ms":round(infer,2),"mean_ms_per_text":round(infer/len(texts),2),
   "peak_rss_mib":round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,2),"unit_norm_max_error":float(np.max(abs(norm-1))),
   "positive_wins":int(np.sum(positives>negatives)),"pairs":len(PAIRS),"positive_cosines":positives.tolist(),"negative_cosines":negatives.tolist(),
   "method":"One fresh Linux process, CPU, threads=1, batch=4, 18 short self-authored English texts; process RSS includes imports/model/encoding; no hosted memory or real-world retrieval claim."},indent=2))
if __name__=="__main__":main()
