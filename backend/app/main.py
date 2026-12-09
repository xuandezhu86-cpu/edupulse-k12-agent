"""FastAPI application entry point."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.diagnosis import router as diagnosis_router
from app.core.config import settings
from app.db.database import init_db
from app.services.rag_service import get_rag_service

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Initialize SQLite schema and ChromaDB knowledge base on startup."""
    init_db()
    ingest_summary = get_rag_service().ingest_knowledge()
    logger.info("Knowledge base startup check: %s", ingest_summary)
    yield


app = FastAPI(
    title="EduPulse API",
    description="K12 错题智能诊断与变式训练工作台后端服务",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(diagnosis_router)


@app.get("/health", tags=["system"])
async def health_check() -> dict[str, str]:
    """Return service health status."""
    return {"status": "ok", "service": "edupulse-backend"}
