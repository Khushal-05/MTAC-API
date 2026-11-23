from pydantic import BaseModel
from typing import Literal

class HealthResponse(BaseModel):
    # for Liveness Check endpoint
    status: Literal["healthy"]
    app_name: str
    environment: str