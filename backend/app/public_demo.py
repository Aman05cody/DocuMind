"""Existing Render entry point: private account production only."""
import os
from app.workspace_api import create_app
from app.postgres_store import Database

# Missing or invalid configuration fails deployment; there is no public sample fallback.
if os.getenv("DOCUMIND_ENABLE_HOSTED")!="1" or not os.getenv("DOCUMIND_DATABASE_URL"):
    raise RuntimeError("Hosted PostgreSQL configuration is required")
# Only a verified, pre-provisioned offline model can enable neural retrieval.
# No model download or fallback pseudo-embedding in a running application.
embedder=None
if os.getenv("DOCUMIND_ENABLE_NEURAL")=="1":
    from app.embeddings.model import MiniLM
    embedder=MiniLM()
database=Database(os.environ["DOCUMIND_DATABASE_URL"],embedder=embedder)
app=create_app(hosted_db=database,production=True)
