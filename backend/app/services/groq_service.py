"""Groq Cloud AI Service implementing resilient primary and backup model routing."""

import json
import logging
from typing import AsyncGenerator, Dict, List, Optional, Any
import httpx

from app.config import get_settings

logger = logging.getLogger("hevika.ai.groq")


class GroqProviderError(RuntimeError):
    """Structured error raised on Groq API failures so callers return accurate HTTP/SSE codes."""

    def __init__(
        self,
        message: str,
        status_code: int = 503,
        error_code: str = "provider_unavailable",
        retry_after_seconds: Optional[float] = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.retry_after_seconds = retry_after_seconds


class GroqService:
    """Manages asynchronous LLM chat and streaming via Groq Cloud API with automatic model failover."""

    BASE_URL: str = "https://api.groq.com/openai/v1"

    @staticmethod
    def _classify_http_failure(
        status_code: int,
        body_text: str,
        model_name: str,
        retry_after_header: Optional[str] = None,
    ) -> GroqProviderError:
        """Classify upstream Groq HTTP status into deterministic status & error codes."""
        retry_after: Optional[float] = None
        if retry_after_header:
            try:
                retry_after = float(retry_after_header)
            except ValueError:
                retry_after = None

        snippet = (body_text or "").strip()[:300]
        if status_code == 401:
            return GroqProviderError(
                "Groq authentication failed (invalid or revoked GROQ_API_KEY).",
                status_code=401,
                error_code="auth_failed",
            )
        if status_code == 429:
            return GroqProviderError(
                f"Groq AI rate limit reached on model '{model_name}'. Please wait briefly and try again.",
                status_code=429,
                error_code="rate_limited",
                retry_after_seconds=retry_after,
            )
        if status_code in (500, 502, 503, 504):
            return GroqProviderError(
                f"Groq Cloud AI provider is temporarily unavailable (HTTP {status_code}).",
                status_code=503 if status_code != 504 else 504,
                error_code="provider_unavailable",
                retry_after_seconds=retry_after,
            )
        return GroqProviderError(
            f"Groq API error ({status_code}) for '{model_name}': {snippet}",
            status_code=502,
            error_code="provider_error",
        )

    @classmethod
    def get_api_key(cls) -> Optional[str]:
        """Retrieve Groq API key from application settings or environment."""
        settings = get_settings()
        return settings.GROQ_API_KEY

    @classmethod
    async def get_status(cls, model: Optional[str] = None) -> Dict[str, Any]:
        """Check Groq API connectivity and verify model availability."""
        settings = get_settings()
        key = cls.get_api_key()
        target_model = model or settings.GROQ_MODEL

        if not key:
            return {
                "available": False,
                "provider": "groq",
                "status": "GROQ_API_KEY not configured",
                "model": target_model,
                "model_ready": False,
                "error_code": "not_configured",
            }

        headers = {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(f"{cls.BASE_URL}/models", headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    available_models = [m["id"] for m in data.get("data", [])]
                    is_ready = target_model in available_models
                    return {
                        "available": True,
                        "provider": "groq",
                        "status": "online",
                        "model": target_model,
                        "model_ready": is_ready,
                        "available_models_count": len(available_models),
                        "error_code": None if is_ready else "model_unavailable",
                    }
                classified = cls._classify_http_failure(
                    resp.status_code,
                    resp.text,
                    target_model,
                    resp.headers.get("Retry-After"),
                )
                return {
                    "available": False,
                    "provider": "groq",
                    "status": str(classified),
                    "model": target_model,
                    "model_ready": False,
                    "error_code": classified.error_code,
                }
        except httpx.TimeoutException as te:
            logger.warning(f"Groq API health check timed out: {te}")
            return {
                "available": False,
                "provider": "groq",
                "status": "Groq API status check timed out",
                "model": target_model,
                "model_ready": False,
                "error_code": "timeout",
            }
        except Exception as e:
            logger.warning(f"Groq API health check failed: {e}")
            return {
                "available": False,
                "provider": "groq",
                "status": f"Connection error: {str(e)}",
                "model": target_model,
                "model_ready": False,
                "error_code": "network_error",
            }

    @classmethod
    async def chat(
        cls,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> str:
        """Send chat completion request with automatic fallback from primary to backup model."""
        settings = get_settings()
        key = cls.get_api_key()

        if not key:
            raise GroqProviderError(
                "GROQ_API_KEY is not configured on the server.",
                status_code=503,
                error_code="not_configured",
            )

        primary_model = model or settings.GROQ_MODEL
        backup_model = settings.GROQ_BACKUP_MODEL

        models_to_try = [primary_model]
        if backup_model and backup_model != primary_model:
            models_to_try.append(backup_model)

        headers = {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        }

        last_error: Optional[GroqProviderError] = None
        for current_model in models_to_try:
            payload = {
                "model": current_model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }

            try:
                logger.info(f"Dispatching Groq chat request using model: '{current_model}'")
                async with httpx.AsyncClient(timeout=settings.GROQ_TIMEOUT_SECONDS) as client:
                    resp = await client.post(
                        f"{cls.BASE_URL}/chat/completions",
                        headers=headers,
                        json=payload,
                    )

                if resp.status_code == 200:
                    result = resp.json()
                    choices = result.get("choices", [])
                    if choices:
                        return choices[0].get("message", {}).get("content", "").strip()
                    return ""

                classified = cls._classify_http_failure(
                    resp.status_code,
                    resp.text,
                    current_model,
                    resp.headers.get("Retry-After"),
                )
                if resp.status_code in (429, 500, 502, 503, 504):
                    logger.warning(f"{classified} Attempting failover model...")
                    last_error = classified
                    continue

                logger.error(f"Groq API non-retryable error: {classified}")
                raise classified

            except GroqProviderError:
                raise
            except httpx.TimeoutException as te:
                logger.warning(f"Groq model '{current_model}' timed out after {settings.GROQ_TIMEOUT_SECONDS}s.")
                last_error = GroqProviderError(
                    f"Groq request timed out after {settings.GROQ_TIMEOUT_SECONDS}s ({te}).",
                    status_code=504,
                    error_code="timeout",
                )
                continue
            except httpx.RequestError as re:
                logger.warning(f"Groq connection error for '{current_model}': {re}.")
                last_error = GroqProviderError(
                    f"Unable to connect to Groq AI service ({re}).",
                    status_code=503,
                    error_code="network_error",
                )
                continue

        if last_error is not None:
            raise last_error
        raise GroqProviderError("All Groq AI models failed.", status_code=503, error_code="provider_unavailable")

    @classmethod
    async def chat_stream(
        cls,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> AsyncGenerator[str, None]:
        """Stream chat tokens in real time from Groq API with failover and structured errors."""
        settings = get_settings()
        key = cls.get_api_key()

        if not key:
            raise GroqProviderError(
                "GROQ_API_KEY is not configured on the server.",
                status_code=503,
                error_code="not_configured",
            )

        primary_model = model or settings.GROQ_MODEL
        backup_model = settings.GROQ_BACKUP_MODEL

        models_to_try = [primary_model]
        if backup_model and backup_model != primary_model:
            models_to_try.append(backup_model)

        headers = {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        }

        last_error: Optional[GroqProviderError] = None
        for current_model in models_to_try:
            payload = {
                "model": current_model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "stream": True,
            }

            try:
                async with httpx.AsyncClient(timeout=settings.GROQ_TIMEOUT_SECONDS) as client:
                    async with client.stream(
                        "POST",
                        f"{cls.BASE_URL}/chat/completions",
                        headers=headers,
                        json=payload,
                    ) as resp:
                        if resp.status_code != 200:
                            body = await resp.aread()
                            classified = cls._classify_http_failure(
                                resp.status_code,
                                body.decode(errors="replace"),
                                current_model,
                                resp.headers.get("Retry-After"),
                            )
                            if resp.status_code in (429, 500, 502, 503, 504):
                                logger.warning(f"{classified} Attempting failover model...")
                                last_error = classified
                                continue
                            raise classified

                        async for line in resp.aiter_lines():
                            line = line.strip()
                            if not line or line == "data: [DONE]":
                                continue
                            if line.startswith("data: "):
                                try:
                                    chunk = json.loads(line[6:])
                                    choices = chunk.get("choices", [])
                                    if choices:
                                        delta = choices[0].get("delta", {})
                                        content = delta.get("content")
                                        if content:
                                            yield content
                                except Exception:
                                    continue
                        return
            except GroqProviderError:
                raise
            except httpx.TimeoutException as te:
                logger.warning(f"Groq stream timed out on {current_model}: {te}")
                last_error = GroqProviderError(
                    f"Groq streaming timed out after {settings.GROQ_TIMEOUT_SECONDS}s.",
                    status_code=504,
                    error_code="timeout",
                )
                continue
            except httpx.RequestError as re:
                logger.warning(f"Groq stream network error on {current_model}: {re}")
                last_error = GroqProviderError(
                    f"Unable to reach Groq AI streaming endpoint ({re}).",
                    status_code=503,
                    error_code="network_error",
                )
                continue

        if last_error is not None:
            raise last_error
        raise GroqProviderError(
            "Groq AI streaming provider is currently unavailable.",
            status_code=503,
            error_code="provider_unavailable",
        )
