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
        from app.db.database import check_database_health

        settings = get_settings()
        db_ok = check_database_health()
        ai_configured = bool(settings.GROQ_API_KEY) if settings.AI_PROVIDER == "groq" else True
        return HealthResponse(
            status="healthy" if db_ok else "degraded",
            uptime_seconds=cls.get_uptime_seconds(),
            timestamp=datetime.now(timezone.utc).isoformat(),
            version=settings.VERSION,
            environment=settings.ENVIRONMENT,
            platform=settings.PLATFORM,
            database_ready=db_ok,
            ai_provider=settings.AI_PROVIDER,
            ai_configured=ai_configured,
        )

    @classmethod
    def get_system_info(cls) -> SystemInfoResponse:
        settings = get_settings()
        is_groq = settings.AI_PROVIDER == "groq"
        ai_feature = (
            f"Cloud AI Inference via Groq ({settings.GROQ_MODEL} / {settings.GROQ_BACKUP_MODEL})"
            if is_groq
            else "Local AI Intelligence Engine (Ollama)"
        )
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
                "Siri-Style Floating Voice Orb",
                ai_feature,
                "Neon PostgreSQL & Local SQLite Persistence",
                "Real-Time Token Streaming (Server-Sent Events)",
                "Multi-Conversation Thread & Account Isolation",
                "Local openWakeWord & faster-whisper Voice Pipeline",
                "Structured Logging & Diagnostics",
                "Restricted CORS & Boundary Security Policy",
            ],
            capabilities_preview=[
                "Natural voice conversations",
                "Cloud-powered Groq AI via HEVIKA Cloud",
                "Siri-style floating voice orb interface",
                "Configurable local wake-word activation",
                "Strict Windows local security boundary",
                "Windows application & file automation",
                "Account & cross-device synchronization",
                "Remote workflow approvals",
                "Background operation and automatic startup",
            ],
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
