"""Unit tests for AI chat and streaming responses with mocked Ollama."""

import json
import pytest
import httpx
from unittest.mock import AsyncMock, patch

from app.models.ai import MessageRole
from app.services.conversation_service import ConversationService


@pytest.mark.asyncio
async def test_chat_message_success(async_client: httpx.AsyncClient) -> None:
    """Verify synchronous chat response generation and persistence."""
    with patch("app.services.ollama_service.OllamaService.chat", new_callable=AsyncMock) as mock_ollama, \
         patch("app.services.groq_service.GroqService.chat", new_callable=AsyncMock) as mock_groq:
        mock_ollama.return_value = "Hello! I am HEVIKA, your local assistant."
        mock_groq.return_value = "Hello! I am HEVIKA, your local assistant."

        response = await async_client.post(
            "/api/v1/ai/chat",
            json={"message": "Hello HEVIKA!"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["response"] == "Hello! I am HEVIKA, your local assistant."
        assert "conversation_id" in data
        conv_id = data["conversation_id"]

        # Verify messages were saved in SQLite
        history = ConversationService.get_conversation(conv_id)
        assert history is not None
        assert len(history.messages) == 2
        assert history.messages[0].role == MessageRole.USER
        assert history.messages[0].content == "Hello HEVIKA!"
        assert history.messages[1].role == MessageRole.ASSISTANT
        assert history.messages[1].content == "Hello! I am HEVIKA, your local assistant."

        # Clean up
        ConversationService.delete_conversation(conv_id)


@pytest.mark.asyncio
async def test_chat_context_preservation(async_client: httpx.AsyncClient) -> None:
    """Verify that previous messages in the conversation are included in model prompt."""
    conv = ConversationService.create_conversation(title="Context Test")

    # First turn
    ConversationService.add_message(conv.id, MessageRole.USER, "My favorite color is cyan.")
    ConversationService.add_message(conv.id, MessageRole.ASSISTANT, "Noted! Cyan is vibrant.")

    captured_payloads = []

    async def fake_chat(messages, model=None):
        captured_payloads.append(messages)
        return "I recall your favorite color is cyan."

    with patch("app.services.ollama_service.OllamaService.chat", side_effect=fake_chat), \
         patch("app.services.groq_service.GroqService.chat", side_effect=fake_chat):
        res = await async_client.post(
            "/api/v1/ai/chat",
            json={"conversation_id": conv.id, "message": "What is my favorite color?"},
        )
        assert res.status_code == 200
        assert res.json()["response"] == "I recall your favorite color is cyan."

        # Verify the context passed to the model contained the history
        assert len(captured_payloads) == 1
        prompt_messages = captured_payloads[0]
        # System prompt + 2 historical messages + current message = 4
        assert any("My favorite color is cyan." in m["content"] for m in prompt_messages)
        assert any("What is my favorite color?" in m["content"] for m in prompt_messages)

    ConversationService.delete_conversation(conv.id)


@pytest.mark.asyncio
async def test_chat_stream_sse_output(async_client: httpx.AsyncClient) -> None:
    """Verify Server-Sent Events streaming response."""
    async def fake_stream(messages, model=None):
        for token in ["Hello", " ", "world", "!"]:
            yield token

    with patch("app.services.ollama_service.OllamaService.chat_stream", side_effect=fake_stream), \
         patch("app.services.groq_service.GroqService.chat_stream", side_effect=fake_stream):
        response = await async_client.post(
            "/api/v1/ai/chat/stream",
            json={"message": "Stream to me"},
        )

        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]

        # Parse SSE stream text
        content = response.text
        lines = [line.strip() for line in content.split("\n") if line.startswith("data:")]
        events = [json.loads(line[len("data:"):].strip()) for line in lines]

        # Check events sequence: start -> chunks -> done
        event_types = [e["type"] for e in events]
        assert "start" in event_types
        assert "chunk" in event_types
        assert "done" in event_types

        # Reconstructed content
        chunks = [e["content"] for e in events if e["type"] == "chunk"]
        assert "".join(chunks) == "Hello world!"

        done_event = next(e for e in events if e["type"] == "done")
        assert done_event["full_content"] == "Hello world!"
        conv_id = done_event["conversation_id"]

        # Confirm saved to database
        saved = ConversationService.get_conversation(conv_id)
        assert saved is not None
        assert any(m.content == "Hello world!" for m in saved.messages)

        ConversationService.delete_conversation(conv_id)


@pytest.mark.asyncio
async def test_chat_stream_groq_error_emits_structured_sse_error_without_polluting_history(
    async_client: httpx.AsyncClient,
) -> None:
    """H-019: Provider errors raise structured SSE error events and never store fake error prose in DB."""
    from app.services.groq_service import GroqProviderError
    from app.config import get_settings

    settings = get_settings()
    orig_provider, orig_key = settings.AI_PROVIDER, settings.GROQ_API_KEY
    settings.AI_PROVIDER = "groq"
    settings.GROQ_API_KEY = "gsk_test_dummy"

    async def failing_stream(*args, **kwargs):
        raise GroqProviderError(
            "Groq AI rate limit reached on model 'openai/gpt-oss-120b'.",
            status_code=429,
            error_code="rate_limited",
        )
        yield ""  # pragma: no cover

    try:
        conv = ConversationService.create_conversation(title="Stream Error Test")
        with patch("app.services.groq_service.GroqService.chat_stream", side_effect=failing_stream):
            res = await async_client.post(
                "/api/v1/ai/chat/stream",
                json={"conversation_id": conv.id, "message": "Trigger 429"},
            )
            assert res.status_code == 200
            lines = [line.strip() for line in res.text.split("\n") if line.startswith("data:")]
            events = [json.loads(line[len("data:"):].strip()) for line in lines]

            err_events = [e for e in events if e["type"] == "error"]
            assert len(err_events) == 1
            assert err_events[0]["code"] == "rate_limited"
            assert err_events[0]["status_code"] == 429
            assert "rate limit" in err_events[0]["message"].lower()
            assert not any(e["type"] == "done" for e in events)

            saved = ConversationService.get_conversation(conv.id)
            assert saved is not None
            assert all(m.role != MessageRole.ASSISTANT for m in saved.messages)
        ConversationService.delete_conversation(conv.id)
    finally:
        settings.AI_PROVIDER = orig_provider
        settings.GROQ_API_KEY = orig_key


@pytest.mark.asyncio
async def test_chat_propagates_429_and_rejects_invalid_bearer_token(
    async_client: httpx.AsyncClient,
) -> None:
    """H-019: Sync chat returns accurate 429 status and explicitly invalid Bearer tokens return 401."""
    from app.services.groq_service import GroqProviderError
    from app.config import get_settings

    # Invalid bearer token must return 401 instead of falling back to anonymous primary_user
    bad_auth_res = await async_client.post(
        "/api/v1/ai/chat",
        json={"message": "Hello"},
        headers={"Authorization": "Bearer invalid_expired_token"},
    )
    assert bad_auth_res.status_code == 401

    settings = get_settings()
    orig_provider, orig_key = settings.AI_PROVIDER, settings.GROQ_API_KEY
    settings.AI_PROVIDER = "groq"
    settings.GROQ_API_KEY = "gsk_test_dummy"

    try:
        with patch(
            "app.services.groq_service.GroqService.chat",
            new_callable=AsyncMock,
            side_effect=GroqProviderError("Rate limit reached", status_code=429, error_code="rate_limited"),
        ):
            rate_res = await async_client.post("/api/v1/ai/chat", json={"message": "Hi"})
            assert rate_res.status_code == 429
    finally:
        settings.AI_PROVIDER = orig_provider
        settings.GROQ_API_KEY = orig_key


@pytest.mark.asyncio
async def test_health_and_ai_status_report_granularity(async_client: httpx.AsyncClient) -> None:
    """H-019/H-020: /health reports database/ai flags; /ai/status reports provider, DB, and auth truth."""
    health_res = await async_client.get("/health")
    assert health_res.status_code == 200
    hdata = health_res.json()
    assert hdata["database_ready"] is True
    assert "ai_provider" in hdata
    assert "ai_configured" in hdata

    with patch("app.services.groq_service.GroqService.get_status", new_callable=AsyncMock) as mock_stat:
        mock_stat.return_value = {
            "available": False,
            "provider": "groq",
            "status": "Authentication failed (invalid GROQ_API_KEY).",
            "model": "openai/gpt-oss-120b",
            "model_ready": False,
            "error_code": "auth_failed",
        }
        from app.config import get_settings

        settings = get_settings()
        orig_provider, orig_key = settings.AI_PROVIDER, settings.GROQ_API_KEY
        settings.AI_PROVIDER = "groq"
        settings.GROQ_API_KEY = "gsk_invalid"
        try:
            st_res = await async_client.get(
                "/api/v1/ai/status",
                headers={"Authorization": "Bearer bad_token_here"},
            )
            assert st_res.status_code == 200
            sdata = st_res.json()
            assert sdata["is_connected"] is False
            assert sdata["provider_ready"] is False
            assert sdata["database_ready"] is True
            assert sdata["auth_valid"] is False
            assert sdata["auth_status"] == "invalid"
            assert sdata["error_code"] == "auth_failed"
        finally:
            settings.AI_PROVIDER = orig_provider
            settings.GROQ_API_KEY = orig_key
