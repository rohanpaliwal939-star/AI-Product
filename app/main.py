"""
FastAPI application entry point.

Run locally:   uvicorn app.main:app --reload --port 8000
On Render:     see render.yaml (it uses the same uvicorn command).
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.webhook import router as webhook_router
from app.core.logging import get_logger
from app.services.db import init_db

log = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Create SQLite tables on boot (idempotent), then run the app."""
    init_db()
    log.info("Application started")
    yield


app = FastAPI(
    title="Farmer Cattle-Feed Voice Agent",
    description="Free-tier WhatsApp AI agent giving Hindi cattle-feed advice.",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(webhook_router)


@app.get("/")
def health() -> dict:
    """Simple health check — also keeps Render's free instance awake."""
    return {"status": "ok", "service": "farmer-cattle-feed-agent"}
