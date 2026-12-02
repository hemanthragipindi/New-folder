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
    logger.info(f"Allowed CORS Origins: {settings.effective_cors_origins()}")
    
    # Initialize SQLite/PostgreSQL database schema & sync optional .env admin credentials
    init_db()
    try:
        from app.services.admin_service import AdminService
        AdminService.sync_env_admin_account()
    except Exception as admin_sync_err:
        logger.debug(f"Admin env sync skipped: {type(admin_sync_err).__name__}")
    if not settings.is_cloud_deployment and "PYTEST_CURRENT_TEST" not in os.environ:
        try:
            from app.services.wakeword_service import WakeWordService
            WakeWordService.restore_persisted_state()
        except Exception as ww_err:
            logger.debug(f"Wake-word startup restore skipped: {ww_err}")
    
    yield
    try:
        from app.services.wakeword_service import WakeWordService
        from app.services.stt_service import SpeechToTextService
        from app.db.database import close_postgres_pool

        WakeWordService.stop_listening()
        SpeechToTextService.release_model()
        close_postgres_pool()
    except Exception as cleanup_err:
        logger.debug(f"Graceful voice cleanup note: {cleanup_err}")
    logger.info(f"Shutting down {settings.PROJECT_NAME} backend gracefully.")


import os

# Create FastAPI application instance (disable interactive Swagger/ReDoc in Cloud/Production deployments)
enable_docs = bool(settings.DEBUG and not settings.is_cloud_deployment)
app = FastAPI(
    title=settings.PROJECT_NAME,
    description="HEVIKA AI - Premium Personal AI Desktop Assistant for Windows 10/11",
    version=settings.VERSION,
    lifespan=lifespan,
    docs_url="/docs" if enable_docs else None,
    redoc_url="/redoc" if enable_docs else None,
)

# Strict origin-validated CORS: no 'null' origins and no wildcard subdomains with credentials
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.effective_cors_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Accept",
        "X-Requested-With",
        "X-Admin-Secret",
        "X-Hevika-Shutdown-Token",
        "X-Device-Id",
    ],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    """Attach HTTP security headers to every API and system response."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(self), geolocation=()")
    response.headers.setdefault("X-XSS-Protection", "0")
    if request.url.path.startswith("/api/") and "text/event-stream" not in response.headers.get("content-type", ""):
        response.headers.setdefault("Cache-Control", "no-store")
    if settings.is_cloud_deployment or request.url.scheme == "https":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


# Enforce Request Body Size Limits (Content-Length + chunked streams) to prevent payload flooding DoS
@app.middleware("http")
async def request_size_limit_middleware(request: Request, call_next):
    """Reject requests exceeding MAX_REQUEST_BODY_SIZE_BYTES via Content-Length or chunked bodies."""
    max_bytes = settings.MAX_REQUEST_BODY_SIZE_BYTES
    max_mb = max_bytes // (1024 * 1024)
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > max_bytes or int(content_length) < 0:
                logger.warning(
                    f"Security Block: Request to {request.url.path} rejected (Content-Length {content_length} > {max_mb}MB limit)"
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
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={
                    "success": False,
                    "error": "Invalid Content-Length header.",
                    "error_code": "INVALID_CONTENT_LENGTH",
                },
            )
    elif request.method in ("POST", "PUT", "PATCH"):
        collected = bytearray()
        async for chunk in request.stream():
            collected.extend(chunk)
            if len(collected) > max_bytes:
                logger.warning(
                    f"Security Block: Chunked request to {request.url.path} exceeded {max_mb}MB limit"
                )
                return JSONResponse(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    content={
                        "success": False,
                        "error": f"Request body too large. Maximum allowed size is {max_mb} MB.",
                        "error_code": "PAYLOAD_TOO_LARGE",
                    },
                )
        body_bytes = bytes(collected)
        request._body = body_bytes  # Cache body cleanly for downstream Starlette/FastAPI handlers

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


@app.post("/_internal/shutdown", include_in_schema=False)
async def internal_sidecar_shutdown(request: Request):
    """Token-authenticated loopback-only graceful sidecar shutdown so PyInstaller cleans _MEI temp dirs."""
    import hmac
    import signal

    expected_token = os.environ.get("HEVIKA_SIDECAR_SHUTDOWN_TOKEN", "")
    client_ip = request.client.host if request.client else "unknown"
    supplied_token = request.headers.get("X-Hevika-Shutdown-Token", "")

    if (
        not expected_token
        or not LANSecurityManager.is_loopback(client_ip)
        or not hmac.compare_digest(supplied_token, expected_token)
    ):
        return JSONResponse(status_code=status.HTTP_403_FORBIDDEN, content={"detail": "Forbidden"})

    server = getattr(request.app.state, "sidecar_server", None)
    if server is not None:
        server.should_exit = True
    else:
        try:
            signal.raise_signal(signal.SIGINT)
        except Exception:
            pass
    return {"status": "shutting_down"}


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

