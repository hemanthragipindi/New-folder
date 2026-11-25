"""Unit tests for conversation creation, listing, retrieval, and deletion."""

import pytest
import httpx


@pytest.mark.asyncio
async def test_conversation_crud_flow(async_client: httpx.AsyncClient) -> None:
    """Verify full CRUD lifecycle for conversation threads."""
    # 1. Create Conversation
    create_res = await async_client.post(
        "/api/v1/ai/conversations",
        json={"title": "Test Architecture Thread", "model": "llama3.2:latest"},
    )
    assert create_res.status_code == 201
    created_conv = create_res.json()
    conv_id = created_conv["id"]
    assert created_conv["title"] == "Test Architecture Thread"
    assert created_conv["model"] == "llama3.2:latest"

    # 2. List Conversations
    list_res = await async_client.get("/api/v1/ai/conversations")
    assert list_res.status_code == 200
    conv_list = list_res.json()
    assert any(c["id"] == conv_id for c in conv_list)

    # 3. Get Conversation by ID
    get_res = await async_client.get(f"/api/v1/ai/conversations/{conv_id}")
    assert get_res.status_code == 200
    conv_detail = get_res.json()
    assert conv_detail["id"] == conv_id
    assert isinstance(conv_detail["messages"], list)

    # 4. Delete Conversation
    del_res = await async_client.delete(f"/api/v1/ai/conversations/{conv_id}")
    assert del_res.status_code == 200
    assert del_res.json()["success"] is True

    # 5. Confirm Deleted (404)
    not_found_res = await async_client.get(f"/api/v1/ai/conversations/{conv_id}")
    assert not_found_res.status_code == 404


@pytest.mark.asyncio
async def test_conversation_isolation(async_client: httpx.AsyncClient) -> None:
    """Verify that distinct conversations do not bleed context."""
    from app.models.ai import MessageRole
    from app.services.conversation_service import ConversationService

    conv1 = ConversationService.create_conversation(title="Thread 1")
    conv2 = ConversationService.create_conversation(title="Thread 2")

    ConversationService.add_message(conv1.id, MessageRole.USER, "Secret password is 1234")
    ConversationService.add_message(conv2.id, MessageRole.USER, "Public message in thread 2")

    # Check context messages for thread 2
    ctx2 = ConversationService.get_context_messages(conv2.id)
    assert len(ctx2) == 1
    assert "1234" not in ctx2[0].content
    assert ctx2[0].content == "Public message in thread 2"

    # Clean up
    ConversationService.delete_conversation(conv1.id)
    ConversationService.delete_conversation(conv2.id)
