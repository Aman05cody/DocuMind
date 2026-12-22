"""Hosted demo entry point. No private auth, writes, provider, or model runtime."""
from app.workspace_api import create_app
app = create_app(public_only=True)
