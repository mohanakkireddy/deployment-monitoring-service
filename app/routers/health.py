from fastapi import APIRouter
from app.config import get_settings

router = APIRouter()


@router.get("/health")
async def health_check():
    """Health check endpoint."""
    settings = get_settings()
    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": "1.0.0"
    }


@router.get("/health/ready")
async def readiness_check():
    """Readiness check - verifies all dependencies are configured."""
    settings = get_settings()
    
    checks = {
        "github_configured": bool(settings.github_token),
        "azure_openai_configured": bool(settings.azure_openai_api_key and settings.azure_openai_endpoint),
        "teams_configured": bool(settings.teams_webhook_url)
    }
    
    all_ready = all(checks.values())
    
    return {
        "ready": all_ready,
        "checks": checks
    }

