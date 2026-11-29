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
