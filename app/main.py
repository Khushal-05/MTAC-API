from fastapi import FastAPI
from app.core.config import settings
from pydantic import BaseModel

class HealthResponse(BaseModel):
    healthy: bool

app = FastAPI(title = settings.app_name)

@app.get("/health")
def health_check() -> HealthResponse:
    return {
        "healthy": True
    }
