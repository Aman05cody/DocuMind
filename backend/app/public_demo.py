"""Public sample only; optional static Next.js export served on the same origin."""
from pathlib import Path
import os
from fastapi.staticfiles import StaticFiles
from app.workspace_api import create_app

# Explicit opt-in; missing configuration never opens private SQLite on Render.
database = None
if os.getenv("DOCUMIND_ENABLE_HOSTED")=="1" and os.getenv("DOCUMIND_DATABASE_URL"):
    try:
        from app.postgres_store import Database
        database=Database(os.environ["DOCUMIND_DATABASE_URL"])
    except (ValueError,ImportError): pass
app = create_app(public_only=database is None,hosted_db=database)
site=Path(__file__).resolve().parents[2]/"frontend"/"out"
if (site/"index.html").is_file():
    app.mount("/",StaticFiles(directory=site,html=True),name="public_ui")
