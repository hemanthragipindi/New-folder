"""Modular Ollama service managing local model inference and health diagnostics."""

import json
from typing import AsyncGenerator, Dict, List, Optional, Tuple
import httpx

from app.config import get_settings
from app.core.errors import OllamaConnectionError, OllamaModelNotFoundError
from app.core.logging import get_logger
from app.models.ai import AIStatusResponse, ModelInfo

logger = get_logger("hevika.ollama")


class OllamaService:
    """Client for local Ollama HTTP API (http://127.0.0.1:11434)."""

    @classmethod
    def _get_client(cls, timeout: Optional[float] = None) -> httpx.AsyncClient:
        settings = get_settings()
        actual_timeout = timeout or settings.OLLAMA_TIMEOUT_SECONDS
        return httpx.AsyncClient(
            base_url=settings.OLLAMA_HOST,
            timeout=httpx.Timeout(actual_timeout, connect=settings.OLLAMA_CONNECT_TIMEOUT),
        )

    @classmethod
    async def check_connection(cls) -> Tuple[bool, Optional[str]]:
        """Verify if Ollama service is reachable and return version."""
        settings = get_settings()
        try:
            async with cls._get_client(timeout=settings.OLLAMA_CONNECT_TIMEOUT) as client:
                res = await client.get("/api/version")
                if res.status_code == 200:
                    data = res.json()
                    version = data.get("version", "unknown")
                    return True, version
                return False, None
        except Exception as e:
            logger.debug(f"Ollama connection check failed: {e}")
            return False, None

    @classmethod
    async def get_installed_models(cls) -> List[ModelInfo]:
        """Fetch list of models locally available in Ollama."""
        is_connected, _ = await cls.check_connection()
        if not is_connected:
            return []

        try:
            async with cls._get_client() as client:
                res = await client.get("/api/tags")
                if res.status_code == 200:
                    data = res.json()
                    raw_models = data.get("models", [])
                    models = []
                    for m in raw_models:
                        details = m.get("details", {})
                        models.append(
                            ModelInfo(
                                name=m.get("name", "unknown"),
                                size=m.get("size", 0),
                                modified_at=m.get("modified_at", ""),
                                parameter_size=details.get("parameter_size"),
                                quantization_level=details.get("quantization_level"),
                            )
                        )
                    return models
        except Exception as e:
            logger.warning(f"Failed to fetch Ollama models list: {e}")

        return []

    @classmethod
    async def is_model_available(cls, model_name: str) -> bool:
        """Check if a specific model or tag is downloaded locally."""
        models = await cls.get_installed_models()
        installed_names = [m.name for m in models]

        # Exact match
        if model_name in installed_names:
            return True

        # Tag-agnostic fallback (e.g. "llama3.2" matches "llama3.2:latest")
        prefix = model_name.split(":")[0]
        for name in installed_names:
            if name == model_name or name.split(":")[0] == prefix:
                return True

        return False

    @classmethod
    async def pull_model_stream(cls, model_name: str) -> AsyncGenerator[Dict, None]:
        """Stream progress updates for downloading an Ollama model."""
        is_connected, _ = await cls.check_connection()
        if not is_connected:
            raise OllamaConnectionError("Ollama is not running. Cannot pull model.")

        payload = {"name": model_name, "stream": True}
        # Model pull can take several minutes depending on network bandwidth
        async with cls._get_client(timeout=1800.0) as client:
            async with client.stream("POST", "/api/pull", json=payload) as response:
                if response.status_code != 200:
                    err_msg = await response.aread()
                    raise OllamaConnectionError(
                        f"Ollama pull returned {response.status_code}: {err_msg.decode('utf-8', errors='ignore')}"
                    )

                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                        yield chunk
                    except json.JSONDecodeError:
                        continue

    @classmethod
    async def get_status(cls, preferred_model: Optional[str] = None) -> AIStatusResponse:
        """Provide comprehensive diagnostics for the local AI engine."""
        settings = get_settings()
        target_model = preferred_model or settings.DEFAULT_OLLAMA_MODEL

        is_connected, version = await cls.check_connection()

        if not is_connected:
            return AIStatusResponse(
                is_connected=False,
                ollama_host=settings.OLLAMA_HOST,
                selected_model=target_model,
                model_available=False,
                installed_models=[],
                ollama_version=None,
                guidance=(
                    f"Ollama is not running at {settings.OLLAMA_HOST}. "
                    "To activate local AI, install Ollama from https://ollama.com and run 'ollama serve' in your terminal."
                ),
            )

        models = await cls.get_installed_models()
        installed_names = [m.name for m in models]
        model_avail = await cls.is_model_available(target_model)

        if not model_avail:
            guidance = (
                f"Ollama is running, but target model '{target_model}' is not installed locally. "
                f"Run 'ollama pull {target_model}' in your terminal to download it. "
                f"(Installed models: {', '.join(installed_names) if installed_names else 'None'})"
            )
        else:
            guidance = (
                f"Ollama is active with model '{target_model}' ready for private on-device inference."
            )

        return AIStatusResponse(
            is_connected=True,
            ollama_host=settings.OLLAMA_HOST,
            selected_model=target_model,
            model_available=model_avail,
            installed_models=installed_names,
            ollama_version=version,
            guidance=guidance,
        )

    @classmethod
    async def chat(cls, messages: List[Dict[str, str]], model: Optional[str] = None) -> str:
        """Synchronously generate an AI response via Ollama /api/chat."""
        settings = get_settings()
        target_model = model or settings.DEFAULT_OLLAMA_MODEL

        is_connected, _ = await cls.check_connection()
        if not is_connected:
            raise OllamaConnectionError()

        model_avail = await cls.is_model_available(target_model)
        if not model_avail:
            raise OllamaModelNotFoundError(target_model)

        # Apply bounded context management according to current performance mode
        from app.services.ai_inference_optimizer import AIInferenceOptimizer
        from app.services.performance_mode_service import PerformanceModeService
        throttle = PerformanceModeService.get_runtime_throttle_parameters()
        bounded_messages = AIInferenceOptimizer.prune_context_history(
            messages, max_turns=throttle.get("max_context_history_turns", 10)
        )

        payload = {
            "model": target_model,
            "messages": bounded_messages,
            "stream": False,
            "options": {
                "temperature": 0.7,
            },
        }

        try:
            async with cls._get_client() as client:
                res = await client.post("/api/chat", json=payload)
                if res.status_code != 200:
                    raise OllamaConnectionError(f"Ollama responded with HTTP {res.status_code}: {res.text}")
                data = res.json()
                msg = data.get("message", {})
                return msg.get("content", "").strip()
        except httpx.RequestError as e:
            logger.error(f"Error during Ollama chat request: {e}")
            raise OllamaConnectionError(f"Connection error to Ollama: {str(e)}")

    @classmethod
    async def chat_stream(
        cls, messages: List[Dict[str, str]], model: Optional[str] = None
    ) -> AsyncGenerator[str, None]:
        """Stream response tokens as Server-Sent Events from Ollama /api/chat."""
        settings = get_settings()
        target_model = model or settings.DEFAULT_OLLAMA_MODEL

        is_connected, _ = await cls.check_connection()
        if not is_connected:
            raise OllamaConnectionError()

        model_avail = await cls.is_model_available(target_model)
        if not model_avail:
            raise OllamaModelNotFoundError(target_model)

        # Apply bounded context management
        import time
        from app.services.ai_inference_optimizer import AIInferenceOptimizer
        from app.services.performance_mode_service import PerformanceModeService
        throttle = PerformanceModeService.get_runtime_throttle_parameters()
        bounded_messages = AIInferenceOptimizer.prune_context_history(
            messages, max_turns=throttle.get("max_context_history_turns", 10)
        )

        payload = {
            "model": target_model,
            "messages": bounded_messages,
            "stream": True,
            "options": {
                "temperature": 0.7,
            },
        }

        t_start = time.perf_counter()
        first_token_time: Optional[float] = None

        async with cls._get_client() as client:
            async with client.stream("POST", "/api/chat", json=payload) as response:
                if response.status_code != 200:
                    error_text = await response.aread()
                    raise OllamaConnectionError(
                        f"Ollama stream responded with HTTP {response.status_code}: {error_text.decode('utf-8', errors='ignore')}"
                    )

                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                        content = chunk.get("message", {}).get("content", "")
                        if content:
                            if first_token_time is None:
                                first_token_time = time.perf_counter()
                            yield content
                        if chunk.get("done", False):
                            AIInferenceOptimizer.record_stream_chunk(
                                target_model, first_token_time, t_start, chunk
                            )
                            break
                    except json.JSONDecodeError:
                        continue
