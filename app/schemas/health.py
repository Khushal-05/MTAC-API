from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    # for Liveness Check endpoint
    status: Literal["healthy"]
    app_name: str
    environment: str
