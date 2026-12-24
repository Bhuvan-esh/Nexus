from fastapi import APIRouter
from app.schemas.response import HealthResponse
from app.core.config import settings
from app.pipeline.orchestrator import orchestrator

router = APIRouter()

@router.get("/health", response_model=HealthResponse, summary="Service Health Check")
async def health_check() -> HealthResponse:
    """Returns application status, version, and active environment."""
    return HealthResponse(
        status="ok",
        version="0.1.0",
        environment=settings.ENVIRONMENT,
        services={
            "api": "healthy",
            "phonetic_engine": "ready",
            "stair": "ready",
            "prism": "ready" if orchestrator.coordinator.prism.available else "unavailable (fallback active)",
        }
    )


@router.get("/engines", summary="Status of the phonetic, PRISM and STAIR engines and the fusion weights")
async def engines_status() -> dict:
    return orchestrator.engine_status()
