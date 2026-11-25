"""Main FastAPI Application for HEVIKA AI Desktop."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator
from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import get_logger, setup_logging
from app.db.database import init_db
from app.models.responses import HealthResponse, RootResponse
from app.services.system_service import SystemService

# Initialize settings
settings = get_settings()

# Setup logging
setup_logging(log_level=settings.LOG_LEVEL, log_file=settings.LOG_FILE_PATH)
logger = get_logger("hevika.main")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Handle application startup and shutdown lifecycle events."""
    logger.info(
        f"Starting {settings.PROJECT_NAME} ({settings.APP_NAME} v{settings.VERSION}) on {settings.HOST}:{settings.PORT}"
    )
    logger.info(f"Environment: {settings.ENVIRONMENT} | Platform: {settings.PLATFORM}")
    logger.info(f"Allowed CORS Origins: {settings.ALLOWED_ORIGINS}")
    
    # Initialize SQLite database schema
    init_db()
    
    yield
    logger.info(f"Shutting down {settings.PROJECT_NAME} backend gracefully.")


# Create FastAPI application instance
app = FastAPI(
    title=settings.PROJECT_NAME,
    description="HEVIKA AI - Premium Personal AI Desktop Assistant for Windows 10/11",
    version=settings.VERSION,
    lifespan=lifespan,
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
)

# Configure CORS restricted strictly to development origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# Register centralized exception handlers
register_exception_handlers(app)

# Include v1 API router
app.include_router(api_router, prefix=settings.API_V1_STR)


@app.get(
    "/",
    response_model=RootResponse,
    status_code=status.HTTP_200_OK,
    tags=["Root"],
    summary="HEVIKA AI Root Welcome Endpoint",
)
async def read_root() -> RootResponse:
    """Root endpoint welcoming clients and directing to health and API info."""
    return SystemService.get_root_response()


@app.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    tags=["Health"],
    summary="Health Check Probe",
)
async def health_check() -> HealthResponse:
    """Health check endpoint indicating server uptime and status."""
    return SystemService.get_health_response()
