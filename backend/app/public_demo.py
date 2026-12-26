"""Existing Render entry point: private account production only."""
import os
import logging
import uuid
import time
# Bound native CPU pools before importing NumPy or tokenizers.
for name in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS","RAYON_NUM_THREADS"):
    os.environ[name]="1"
os.environ["TOKENIZERS_PARALLELISM"]="false"
from app.workspace_api import create_app
from app.postgres_store import Database

# Missing or invalid configuration fails deployment; there is no public sample fallback.
if os.getenv("DOCUMIND_ENABLE_HOSTED")!="1" or not os.getenv("DOCUMIND_DATABASE_URL"):
    raise RuntimeError("Hosted PostgreSQL configuration is required")
# Only a verified, pre-provisioned offline model can enable neural retrieval.
# No model download or fallback pseudo-embedding in a running application.
embedder=None
if os.getenv("DOCUMIND_ENABLE_NEURAL")=="1":
    try:
        from app.embeddings.offline import OfflineMiniLM, DEFAULT_PATH
        import numpy as np
        started=time.perf_counter()
        candidate=OfflineMiniLM(os.getenv("DOCUMIND_MODEL_PATH",str(DEFAULT_PATH)))
        probe=candidate.encode(["A sensor records water temperature.","The device measures water temperature.","Fresh pasta is cooked for dinner."])
        if probe.shape!=(3,384) or not np.isfinite(probe).all() or not np.allclose(np.linalg.norm(probe,axis=1),1,atol=1e-6) or probe[0]@probe[1] <= probe[0]@probe[2]:
            raise ValueError("Neural startup validation failed")
        embedder=candidate
        logging.getLogger("uvicorn.error").info("Verified offline MiniLM runtime initialized in %.3f s",time.perf_counter()-started)
    except Exception as exc:
        logging.getLogger("uvicorn.error").warning("Neural runtime unavailable; retaining keyword search (%s)",type(exc).__name__)
database=Database(os.environ["DOCUMIND_DATABASE_URL"],embedder=embedder)
# Separate explicit public activation from loading the model. A canary
# deployment advertises keyword only and permits only exact synthetic owners.
neural_owners=set()
if os.getenv("DOCUMIND_NEURAL_PUBLIC")=="1":
    neural_owners=None
else:
    try:
        neural_owners={str(uuid.UUID(v.strip())) for v in os.getenv("DOCUMIND_NEURAL_CANARY_OWNERS","").split(",") if v.strip()}
    except ValueError:
        logging.getLogger("uvicorn.error").warning("Invalid neural canary owner configuration; keyword only")
app=create_app(hosted_db=database,production=True,neural_owners=neural_owners)
