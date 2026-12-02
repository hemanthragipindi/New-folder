"""Custom exceptions and centralized error handlers for HEVIKA AI."""

from typing import Any, Dict
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import get_logger, redact_sensitive_text

logger = get_logger(__name__)


def _sanitize_validation_errors(errors: Any) -> list[Dict[str, Any]]:
    """Strip raw input values from Pydantic validation errors so secrets are never logged or reflected."""
    sanitized: list[Dict[str, Any]] = []
    for err in errors or []:
        if isinstance(err, dict):
            sanitized.append(
                {
                    "loc": err.get("loc"),
                    "msg": err.get("msg"),
                    "type": err.get("type"),
                }
            )
    return sanitized


class HevikaBaseException(Exception):
    """Base exception for all HEVIKA AI domain errors."""

    def __init__(self, message: str, status_code: int = status.HTTP_400_BAD_REQUEST):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class ResourceNotFoundError(HevikaBaseException):
    """Raised when a requested resource is not found."""

    def __init__(self, message: str = "Requested resource not found"):
        super().__init__(message, status_code=status.HTTP_404_NOT_FOUND)


class SecurityViolationError(HevikaBaseException):
    """Raised when an operation violates security constraints."""

    def __init__(self, message: str = "Access denied by security policy"):
        super().__init__(message, status_code=status.HTTP_403_FORBIDDEN)


class OllamaConnectionError(HevikaBaseException):
    """Raised when local Ollama daemon cannot be reached."""

    def __init__(
        self,
        message: str = "Ollama is not running locally. Please verify Ollama is started on port 11434.",
    ):
        super().__init__(message, status_code=status.HTTP_503_SERVICE_UNAVAILABLE)


class OllamaModelNotFoundError(HevikaBaseException):
    """Raised when the requested model is not installed in local Ollama."""

    def __init__(self, model_name: str):
        message = (
            f"Model '{model_name}' is not installed locally in Ollama. "
            f"Run 'ollama pull {model_name}' in your terminal to download it."
        )
        super().__init__(message, status_code=status.HTTP_404_NOT_FOUND)


def register_exception_handlers(app: FastAPI) -> None:
    """Register uniform JSON error handlers on the FastAPI application."""

    @app.exception_handler(HevikaBaseException)
    async def hevika_exception_handler(request: Request, exc: HevikaBaseException) -> JSONResponse:
        logger.warning(f"Domain exception on {request.url.path}: {redact_sensitive_text(exc.message)}")
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "error": {
                    "code": exc.__class__.__name__,
                    "message": exc.message,
                },
            },
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        logger.warning(f"HTTP exception on {request.url.path}: {redact_sensitive_text(str(exc.detail))}")
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "error": {
                    "code": "HTTPException",
                    "message": exc.detail,
                },
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        safe_details = _sanitize_validation_errors(exc.errors())
        logger.warning(f"Validation error on {request.url.path}: {safe_details}")
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "success": False,
                "error": {
                    "code": "ValidationError",
                    "message": "Input validation failed",
                    "details": safe_details,
                },
            },
        )

    @app.exception_handler(Exception)
    async def general_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(f"Unhandled exception on {request.url.path}: {redact_sensitive_text(str(exc))}")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "error": {
                    "code": "InternalServerError",
                    "message": "An unexpected internal server error occurred.",
                },
            },
        )
