"""Comprehensive Integration Tests for HEVIKA AI Production Deployment Ecosystem."""

import json
import pytest
import httpx
from unittest.mock import AsyncMock, patch

from app.config import get_settings
from app.core.security import LANSecurityManager
from app.db.database import get_connection, _translate_sql_for_postgres
from app.models.ai import MessageRole
from app.services.conversation_service import ConversationService
from app.services.groq_service import GroqService
from app.services.ollama_service import OllamaService


@pytest.mark.asyncio
async def test_health_check_endpoint(async_client: httpx.AsyncClient) -> None:
    """Verify backend health endpoint is online and returns valid status."""
    resp = await async_client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"
    assert "version" in data


@pytest.mark.asyncio
async def test_root_welcome_endpoint(async_client: httpx.AsyncClient) -> None:
    """Verify root endpoint returns welcome message."""
    resp = await async_client.get("/")
    assert resp.status_code == 200
    data = resp.json()
    assert "HEVIKA AI" in data["message"]


def test_database_dual_engine_query_translation() -> None:
    """Verify SQLite ? placeholders and INSERT OR IGNORE translate cleanly for PostgreSQL."""
    sql_q = "SELECT id, title FROM conversations WHERE id = ? AND owner_id = ?"
    translated = _translate_sql_for_postgres(sql_q)
    assert translated == "SELECT id, title FROM conversations WHERE id = %s AND owner_id = %s"

    sql_insert = "INSERT OR IGNORE INTO table_x (id, val) VALUES (?, ?);"
    trans_insert = _translate_sql_for_postgres(sql_insert)
    assert "ON CONFLICT DO NOTHING" in trans_insert
    assert "%s" in trans_insert

    pragma_sql = "PRAGMA foreign_keys = ON;"
    trans_pragma = _translate_sql_for_postgres(pragma_sql)
    assert trans_pragma == ""


def test_database_read_write_integrity() -> None:
    """Verify database connection pool reads and writes without error."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT count(*) as cnt FROM system_permissions")
        row = cur.fetchone()
        assert row is not None
        assert row["cnt"] > 0
    finally:
        conn.close()


@pytest.mark.asyncio
async def test_groq_ai_status_endpoint(async_client: httpx.AsyncClient) -> None:
    """Verify AI status endpoint reflects Groq provider configuration."""
    with patch.object(GroqService, "get_status", new_callable=AsyncMock) as mock_status:
        mock_status.return_value = {
            "available": True,
            "provider": "groq",
            "status": "online",
            "model": "openai/gpt-oss-120b",
            "model_ready": True,
        }
        resp = await async_client.get("/api/v1/ai/status")
        assert resp.status_code == 200
        data = resp.json()
        assert data["is_connected"] is True
        assert "groq" in data["ollama_host"].lower()


@pytest.mark.asyncio
async def test_ai_models_listing(async_client: httpx.AsyncClient) -> None:
    """Verify models listing surfaces both primary 120B and backup 20B models."""
    resp = await async_client.get("/api/v1/ai/models")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] >= 2
    model_names = [m["name"] for m in data["models"]]
    assert "openai/gpt-oss-120b" in model_names
    assert "openai/gpt-oss-20b" in model_names


@pytest.mark.asyncio
async def test_groq_chat_completion_with_fallback(async_client: httpx.AsyncClient) -> None:
    """Verify chat route calls Groq and preserves conversation history in database."""
    with patch.object(GroqService, "chat", new_callable=AsyncMock) as mock_groq:
        mock_groq.return_value = "Hello! I am HEVIKA AI powered by Groq Cloud."

        resp = await async_client.post(
            "/api/v1/ai/chat",
            json={"message": "Deploy test message"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["response"] == "Hello! I am HEVIKA AI powered by Groq Cloud."
        assert "conversation_id" in data
        conv_id = data["conversation_id"]

        # Verify database persistence
        conv = ConversationService.get_conversation(conv_id)
        assert conv is not None
        assert len(conv.messages) >= 2
        assert conv.messages[-1].content == "Hello! I am HEVIKA AI powered by Groq Cloud."

        # Clean up test conversation
        ConversationService.delete_conversation(conv_id)


def test_cloud_security_allowlist_boundaries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify that public/cloud endpoints are allowed while desktop-only admin endpoints remain restricted."""
    monkeypatch.setenv("RENDER", "true")
    # Cloud and health endpoints are permitted
    assert LANSecurityManager.is_path_allowed_on_lan("/") is True
    assert LANSecurityManager.is_path_allowed_on_lan("/health") is True
    assert LANSecurityManager.is_path_allowed_on_lan("/api/v1/health") is True
    assert LANSecurityManager.is_path_allowed_on_lan("/api/v1/ai/chat") is True
    assert LANSecurityManager.is_path_allowed_on_lan("/api/v1/pairing/request") is True
    assert LANSecurityManager.is_path_allowed_on_lan("/api/v1/sync/status") is True

    # Desktop administrative endpoints are strictly blocked from external callers
    assert LANSecurityManager.is_path_allowed_on_lan("/api/v1/system/process") is False
    assert LANSecurityManager.is_path_allowed_on_lan("/api/v1/files/delete") is False
    assert LANSecurityManager.is_path_allowed_on_lan("/api/v1/windows/cmd") is False
