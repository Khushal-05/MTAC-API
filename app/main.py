from fastapi import FastAPI
from app.core.config import settings
from app.schemas.health import HealthResponse

app = FastAPI(title=settings.app_name)

@app.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    return HealthResponse(
        status="healthy",
        app_name=settings.app_name,
        environment=settings.environment
    )
