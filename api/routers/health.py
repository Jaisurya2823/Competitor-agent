"""api/routers/health.py — Health and readiness endpoints."""
from fastapi import APIRouter
from core.config import settings

router = APIRouter()


@router.get("/health")
async def health():
    return {
        "status": "ok",
        "version": "1.0.0",
        "environment": settings.environment,
        "llm_provider": settings.effective_llm_provider,
        "has_llm": settings.has_llm,
        "has_vector_store": settings.has_vector_store,
        "vector_store": "pinecone" if settings.has_vector_store else "in-memory",
        "database": "sqlite" if settings.use_sqlite else "postgresql",
    }
