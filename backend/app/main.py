from fastapi import FastAPI

app = FastAPI(title="DocuMind API", version="0.5.0", description="Phase 5 local grounded generation foundation; private HTTP routes pending live authentication.")


@app.get("/health", tags=["system"])
def health() -> dict[str, str | int]:
    """Liveness only: does not assert readiness of external services."""
    return {"status": "ok", "service": "documind", "phase": 5}
