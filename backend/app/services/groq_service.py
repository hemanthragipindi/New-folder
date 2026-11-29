"""Groq Cloud AI Service implementing resilient primary and backup model routing."""

import json
import logging
from typing import AsyncGenerator, Dict, List, Optional, Any
import httpx

from app.config import get_settings

logger = logging.getLogger("hevika.ai.groq")


class GroqService:
    """Manages asynchronous LLM chat and streaming via Groq Cloud API with automatic model failover."""

    BASE_URL: str = "https://api.groq.com/openai/v1"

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
                    }
                elif resp.status_code == 401:
                    return {
                        "available": False,
                        "provider": "groq",
                        "status": "Authentication failed (Invalid GROQ_API_KEY)",
                        "model": target_model,
                    }
                else:
                    return {
                        "available": False,
                        "provider": "groq",
                        "status": f"HTTP {resp.status_code}: {resp.text}",
                        "model": target_model,
                    }
        except Exception as e:
            logger.warning(f"Groq API health check failed: {e}")
            return {
                "available": False,
                "provider": "groq",
                "status": f"Connection error: {str(e)}",
                "model": target_model,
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
            raise ValueError("GROQ_API_KEY is not configured on the server.")

        primary_model = model or settings.GROQ_MODEL
        backup_model = settings.GROQ_BACKUP_MODEL

        models_to_try = [primary_model]
        if backup_model and backup_model != primary_model:
            models_to_try.append(backup_model)

        headers = {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        }

        last_error = None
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

                # Handle Rate Limits (HTTP 429) or Server Overload (HTTP 500, 503)
                if resp.status_code in (429, 500, 502, 503, 504):
                    logger.warning(
                        f"Groq model '{current_model}' returned HTTP {resp.status_code}: {resp.text}. Attempting fallback..."
                    )
                    last_error = f"HTTP {resp.status_code}: {resp.text}"
                    continue

                # Client error (e.g., 400 bad request)
                logger.error(f"Groq API error on model '{current_model}': HTTP {resp.status_code} - {resp.text}")
                raise RuntimeError(f"Groq API error ({resp.status_code}): {resp.text}")

            except httpx.TimeoutException as te:
                logger.warning(f"Groq model '{current_model}' timed out after {settings.GROQ_TIMEOUT_SECONDS}s. Attempting fallback...")
                last_error = f"Timeout ({te})"
                continue
            except httpx.RequestError as re:
                logger.warning(f"Groq connection error for '{current_model}': {re}. Attempting fallback...")
                last_error = f"Connection error ({re})"
                continue

        raise RuntimeError(f"All Groq AI models failed. Last error: {last_error}")

    @classmethod
    async def chat_stream(
        cls,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> AsyncGenerator[str, None]:
        """Stream chat tokens in real time from Groq API with failover support."""
        settings = get_settings()
        key = cls.get_api_key()

        if not key:
            yield "Error: GROQ_API_KEY is not configured on the server."
            return

        primary_model = model or settings.GROQ_MODEL
        backup_model = settings.GROQ_BACKUP_MODEL

        models_to_try = [primary_model]
        if backup_model and backup_model != primary_model:
            models_to_try.append(backup_model)

        headers = {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        }

        succeeded = False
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
                            logger.warning(f"Groq stream error ({resp.status_code}) on {current_model}: {body.decode()}")
                            continue

                        succeeded = True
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
                if succeeded:
                    return
            except Exception as e:
                logger.warning(f"Groq streaming exception on {current_model}: {e}")
                continue

        if not succeeded:
            yield "Error: AI provider is currently unreachable. Please check your connection or try again shortly."
