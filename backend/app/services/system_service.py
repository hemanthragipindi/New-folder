"""System service providing uptime, health, and metadata."""

import time
from datetime import datetime, timezone
from app.config import get_settings
from app.models.responses import HealthResponse, RootResponse, SystemInfoResponse

# Record module load / start time
_START_TIME: float = time.time()


class SystemService:
    """Service for system status, health checks, and metadata."""

    @staticmethod
    def get_start_time() -> float:
        return _START_TIME

    @staticmethod
    def get_uptime_seconds() -> float:
        return round(time.time() - _START_TIME, 2)

    @classmethod
    def get_root_response(cls) -> RootResponse:
        settings = get_settings()
        return RootResponse(
            success=True,
            message="Welcome to HEVIKA AI API",
            product=settings.PROJECT_NAME,
            application=settings.APP_NAME,
            tagline=settings.TAGLINE,
            version=settings.VERSION,
            environment=settings.ENVIRONMENT,
            docs_url="/docs",
            health_url="/health",
            api_info_url=f"{settings.API_V1_STR}/info",
        )

    @classmethod
    def get_health_response(cls) -> HealthResponse:
        settings = get_settings()
        return HealthResponse(
            status="healthy",
            uptime_seconds=cls.get_uptime_seconds(),
            timestamp=datetime.now(timezone.utc).isoformat(),
            version=settings.VERSION,
            environment=settings.ENVIRONMENT,
            platform=settings.PLATFORM,
        )

    @classmethod
    def get_system_info(cls) -> SystemInfoResponse:
        settings = get_settings()
        return SystemInfoResponse(
            product=settings.PROJECT_NAME,
            application=settings.APP_NAME,
            tagline=settings.TAGLINE,
            version=settings.VERSION,
            api_version="v1",
            platform=settings.PLATFORM,
            environment=settings.ENVIRONMENT,
            host=settings.HOST,
            port=settings.PORT,
            features_enabled=[
                "FastAPI Modular Backend",
                "Siri-Style Floating Voice Assistant",
                "Local AI Intelligence Engine (Ollama)",
                "Persistent Conversation Memory (SQLite)",
                "Real-Time Token Streaming (Server-Sent Events)",
                "Multi-Conversation Thread Isolation",
                "Environment-based Configuration",
                "Structured Logging & Diagnostics",
                "Restricted CORS Policy",
            ],
            capabilities_preview=[
                "Natural voice conversations",
                "Local AI intelligence through Ollama",
                "Siri-style floating voice interface",
                "Hey HEVIKA wake-word activation",
                "Strict speaker verification",
                "Windows application automation",
                "File and folder management",
                "Browser automation",
                "Email and calendar integrations",
                "System monitoring",
                "Long-term memory",
                "Multi-step task execution",
                "User-controlled permissions",
                "Background operation and automatic startup",
            ],
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
