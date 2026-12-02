"""Pydantic response models for HEVIKA AI API."""

from datetime import datetime
from typing import Any, Dict, List
from pydantic import BaseModel, Field


class RootResponse(BaseModel):
    """Response schema for GET /."""

    success: bool = True
    message: str = "Welcome to HEVIKA AI API"
    product: str
    application: str
    tagline: str
    version: str
    environment: str
    docs_url: str
    health_url: str
    api_info_url: str


class HealthResponse(BaseModel):
    """Response schema for GET /health."""

    status: str = "healthy"
    uptime_seconds: float
    timestamp: str
    version: str
    environment: str
    platform: str
    database_ready: bool = True
    ai_provider: str = "groq"
    ai_configured: bool = False


class SystemInfoResponse(BaseModel):
    """Response schema for GET /api/v1/info."""

    product: str
    application: str
    tagline: str
    version: str
    api_version: str
    platform: str
    environment: str
    host: str
    port: int
    features_enabled: List[str]
    capabilities_preview: List[str]
    timestamp: str
