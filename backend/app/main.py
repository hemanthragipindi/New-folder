"""Main FastAPI Application for HEVIKA AI Desktop."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import get_logger, setup_logging
from app.core.security import LANSecurityManager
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


import os

# Create FastAPI application instance
enable_docs = settings.DEBUG or settings.CLOUD_MODE or bool(os.environ.get("RENDER"))
app = FastAPI(
    title=settings.PROJECT_NAME,
    description="HEVIKA AI - Premium Personal AI Desktop Assistant for Windows 10/11",
    version=settings.VERSION,
    lifespan=lifespan,
    docs_url="/docs" if enable_docs else None,
    redoc_url="/redoc" if enable_docs else None,
)

# Configure CORS for local development, native desktop, and production web origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_origin_regex=r"^(https?://(localhost|127\.0\.0\.1|tauri\.localhost)(:\d+)?|tauri://.*|https://([a-zA-Z0-9-]+\.)*hevikafunds\.in|https://([a-zA-Z0-9-]+\.)*onrender\.com|null)$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Enforce Request Body Size Limits to prevent DoS via payload flooding
@app.middleware("http")
async def request_size_limit_middleware(request: Request, call_next):
    """Reject requests with Content-Length exceeding configured threshold."""
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > settings.MAX_REQUEST_BODY_SIZE_BYTES:
                max_mb = settings.MAX_REQUEST_BODY_SIZE_BYTES // (1024 * 1024)
                logger.warning(
                    f"Security Block: Request to {request.url.path} rejected (Payload {content_length} bytes > {max_mb}MB limit)"
                )
                return JSONResponse(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    content={
                        "success": False,
                        "error": f"Request body too large. Maximum allowed size is {max_mb} MB.",
                        "error_code": "PAYLOAD_TOO_LARGE",
                    },
                )
        except ValueError:
            pass
    return await call_next(request)


# Enforce Strict LAN Opt-In and Route Isolation for Remote Callers
@app.middleware("http")
async def lan_security_middleware(request: Request, call_next):
    """Enforce opt-in LAN access and route allowlisting for remote callers.
    
    1. Local loopback callers (127.0.0.1, ::1, localhost, testclient) are always allowed.
    2. Remote callers are blocked unless LAN companion access is explicitly enabled in settings.
    3. If enabled, remote callers may ONLY access designated mobile companion endpoints.
       All administrative desktop APIs (file system, processes, workflows) remain strictly blocked.
    """
    client_ip = request.client.host if request.client else "unknown"

    # Allow local desktop processes without restriction
    if LANSecurityManager.is_loopback(client_ip):
        return await call_next(request)

    # Remote caller: verify host LAN access permission
    if not LANSecurityManager.is_lan_access_enabled():
        logger.warning(
            f"LAN Security Block: Remote request from {client_ip} to {request.url.path} rejected (LAN access disabled)"
        )
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={
                "success": False,
                "error": "LAN access is disabled on HEVIKA host. Enable Local Network Companion Access in Settings to connect.",
                "error_code": "LAN_ACCESS_DISABLED",
            },
        )

    # Remote caller with LAN enabled: verify path is in allowed companion allowlist
    path = request.url.path
    if not LANSecurityManager.is_path_allowed_on_lan(path):
        logger.warning(
            f"LAN Security Block: Remote client {client_ip} attempted restricted desktop endpoint {path}"
        )
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={
                "success": False,
                "error": "Access denied: Administrative desktop endpoints are strictly restricted to localhost.",
                "error_code": "ENDPOINT_NOT_EXPOSED_ON_LAN",
            },
        )

    return await call_next(request)

# Register centralized exception handlers
register_exception_handlers(app)

# Include v1 API router
app.include_router(api_router, prefix=settings.API_V1_STR)


@app.api_route(
    "/",
    methods=["GET", "HEAD"],
    response_model=RootResponse,
    status_code=status.HTTP_200_OK,
    tags=["Root"],
    summary="HEVIKA AI Root Welcome Endpoint",
)
async def read_root() -> RootResponse:
    """Root endpoint welcoming clients and directing to health and API info."""
    return SystemService.get_root_response()


@app.api_route(
    "/health",
    methods=["GET", "HEAD"],
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    tags=["Health"],
    summary="Health Check Probe",
)
@app.api_route(
    "/api/v1/health",
    methods=["GET", "HEAD"],
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    tags=["Health"],
    summary="Versioned Health Check Probe",
)
async def health_check() -> HealthResponse:
    """Health check endpoint indicating server uptime and status."""
    return SystemService.get_health_response()


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    """Return empty 204 for browser favicon requests."""
    from fastapi.responses import Response
    return Response(status_code=status.HTTP_204_NO_CONTENT)


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    import uvicorn

    uvicorn.run(
        app,
        host=settings.HOST,
        port=settings.PORT,
        log_level=settings.LOG_LEVEL.lower(),
    )

