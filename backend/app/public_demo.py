"""Public sample only; optional static Next.js export served on the same origin."""
from pathlib import Path
from fastapi.staticfiles import StaticFiles
from app.workspace_api import create_app

app = create_app(public_only=True)
site=Path(__file__).resolve().parents[2]/"frontend"/"out"
if (site/"index.html").is_file():
    app.mount("/",StaticFiles(directory=site,html=True),name="public_ui")
