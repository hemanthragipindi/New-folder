"""Unit tests for AI status and model discovery endpoints."""

import pytest
import httpx
from unittest.mock import AsyncMock, patch

from app.config import get_settings
from app.models.ai import ModelInfo


@pytest.fixture
def ollama_mode():
    """Temporarily configure AI_PROVIDER='ollama' cleanly for Ollama-specific unit tests."""
    settings = get_settings()
    orig_provider, orig_key = settings.AI_PROVIDER, settings.GROQ_API_KEY
    settings.AI_PROVIDER = "ollama"
    settings.GROQ_API_KEY = None
    try:
        yield settings
    finally:
        settings.AI_PROVIDER = orig_provider
        settings.GROQ_API_KEY = orig_key


@pytest.mark.asyncio
async def test_ai_status_when_ollama_offline(async_client: httpx.AsyncClient, ollama_mode) -> None:
    """When Ollama is unreachable, return is_connected=False with guidance."""
    with patch("app.services.ollama_service.OllamaService.check_connection", new_callable=AsyncMock) as mock_conn:
        mock_conn.return_value = (False, None)

        response = await async_client.get("/api/v1/ai/status")
        assert response.status_code == 200
        data = response.json()

        assert data["is_connected"] is False
        assert data["model_available"] is False
        assert "not running" in data["guidance"]


@pytest.mark.asyncio
async def test_ai_status_when_ollama_online_and_model_ready(async_client: httpx.AsyncClient, ollama_mode) -> None:
    """When Ollama is online and default model is present, return model_available=True."""
    with patch("app.services.ollama_service.OllamaService.check_connection", new_callable=AsyncMock) as mock_conn, \
         patch("app.services.ollama_service.OllamaService.get_installed_models", new_callable=AsyncMock) as mock_models:
        mock_conn.return_value = (True, "0.5.1")
        mock_models.return_value = [
            ModelInfo(name="llama3.2:latest", size=2000000000, modified_at="2026-11-20")
        ]

        response = await async_client.get("/api/v1/ai/status")
        assert response.status_code == 200
        data = response.json()

        assert data["is_connected"] is True
        assert data["model_available"] is True
        assert data["ollama_version"] == "0.5.1"
        assert "ready for private" in data["guidance"]


@pytest.mark.asyncio
async def test_ai_status_when_model_is_missing(async_client: httpx.AsyncClient, ollama_mode) -> None:
    """When Ollama is online but target model is missing, return model_available=False + pull command."""
    with patch("app.services.ollama_service.OllamaService.check_connection", new_callable=AsyncMock) as mock_conn, \
         patch("app.services.ollama_service.OllamaService.get_installed_models", new_callable=AsyncMock) as mock_models:
        mock_conn.return_value = (True, "0.5.1")
        mock_models.return_value = [
            ModelInfo(name="mistral:latest", size=4000000000, modified_at="2026-11-20")
        ]

        response = await async_client.get("/api/v1/ai/status?model=deepseek-r1:latest")
        assert response.status_code == 200
        data = response.json()

        assert data["is_connected"] is True
        assert data["model_available"] is False
        assert "ollama pull deepseek-r1:latest" in data["guidance"]


@pytest.mark.asyncio
async def test_get_ai_models_list(async_client: httpx.AsyncClient, ollama_mode) -> None:
    """Verify listing locally installed models."""
    with patch("app.services.ollama_service.OllamaService.get_installed_models", new_callable=AsyncMock) as mock_models:
        mock_models.return_value = [
            ModelInfo(name="llama3.2:latest", size=2000000000, modified_at="2026-11-20"),
            ModelInfo(name="qwen2.5:latest", size=3000000000, modified_at="2026-11-21"),
        ]

        response = await async_client.get("/api/v1/ai/models")
        assert response.status_code == 200
        data = response.json()

        assert data["count"] == 2
        assert len(data["models"]) == 2
        assert data["models"][0]["name"] == "llama3.2:latest"
