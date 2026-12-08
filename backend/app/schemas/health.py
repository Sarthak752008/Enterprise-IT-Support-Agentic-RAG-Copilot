"""Pydantic schemas for health check responses."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Response model for the /health endpoint."""

    status: str
    service: str
    version: str
    environment: str
    milestone: str
    timestamp: str
