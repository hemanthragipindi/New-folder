"""AI Intelligence endpoints for Ollama chat, streaming, and conversation memory."""

import json
from typing import AsyncGenerator, Optional
from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import StreamingResponse

from app.config import get_settings
from app.core.errors import ResourceNotFoundError
from app.core.logging import get_logger
from app.models.ai import (
    AIStatusResponse,
    ChatRequest,
    ChatResponse,
    Conversation,
    ConversationWithMessages,
    CreateConversationRequest,
    MessageRole,
    ModelsListResponse,
)
from app.models.assistant import AssistantStateEnum, AssistantStateUpdateRequest
from app.services.assistant_service import AssistantService
from app.services.conversation_service import ConversationService
from app.services.ollama_service import OllamaService

logger = get_logger("hevika.api.ai")
router = APIRouter()


@router.get(
    "/ai/status",
    response_model=AIStatusResponse,
    summary="Get Local Ollama AI Status & Diagnostic Info",
)
async def get_ai_status(
    model: Optional[str] = Query(None, description="Model to check readiness for")
) -> AIStatusResponse:
    """Check whether Ollama is running and whether the selected model is ready."""
    return await OllamaService.get_status(preferred_model=model)


@router.get(
    "/ai/models",
    response_model=ModelsListResponse,
    summary="List Locally Installed Ollama Models",
)
async def list_ai_models() -> ModelsListResponse:
    """Retrieve all models installed in the local Ollama instance."""
    models = await OllamaService.get_installed_models()
    return ModelsListResponse(models=models, count=len(models))


@router.post(
    "/ai/conversations",
    response_model=Conversation,
    status_code=status.HTTP_201_CREATED,
    summary="Create a New Conversation Thread",
)
async def create_conversation(req: CreateConversationRequest) -> Conversation:
    """Initialize a new conversation thread."""
    return ConversationService.create_conversation(title=req.title, model=req.model)


@router.get(
    "/ai/conversations",
    response_model=list[Conversation],
    summary="List All Conversations",
)
async def list_conversations() -> list[Conversation]:
    """Retrieve all conversations ordered by recent activity."""
    return ConversationService.list_conversations()


@router.get(
    "/ai/conversations/{conversation_id}",
    response_model=ConversationWithMessages,
    summary="Get Conversation History",
)
async def get_conversation(conversation_id: str) -> ConversationWithMessages:
    """Retrieve a conversation along with its full message history."""
    conv = ConversationService.get_conversation(conversation_id)
    if not conv:
        raise ResourceNotFoundError(f"Conversation '{conversation_id}' was not found.")
    return conv


@router.delete(
    "/ai/conversations/{conversation_id}",
    summary="Delete a Conversation",
)
async def delete_conversation(conversation_id: str) -> dict:
    """Delete a conversation thread and its associated message history."""
    deleted = ConversationService.delete_conversation(conversation_id)
    if not deleted:
        raise ResourceNotFoundError(f"Conversation '{conversation_id}' was not found.")
    return {"success": True, "message": f"Conversation '{conversation_id}' deleted successfully."}


def _build_context_payload(conversation_id: str, current_user_message: str) -> list[dict]:
    """Assemble system prompt + recent conversation context + current user message."""
    settings = get_settings()
    messages_payload = [{"role": "system", "content": settings.HEVIKA_SYSTEM_PROMPT}]

    # Fetch last N messages from conversation
    history = ConversationService.get_context_messages(
        conversation_id, limit=settings.MAX_CONTEXT_MESSAGES
    )
    for msg in history:
        messages_payload.append({"role": msg.role.value, "content": msg.content})

    # Add the current message
    messages_payload.append({"role": "user", "content": current_user_message})
    return messages_payload


@router.post(
    "/ai/chat",
    response_model=ChatResponse,
    summary="Send Message & Receive Synchronous AI Response",
)
async def send_chat_message(req: ChatRequest) -> ChatResponse:
    """Generate a response using the local Ollama LLM and preserve context in SQLite."""
    settings = get_settings()

    # 1. Resolve or create conversation
    conv_id = req.conversation_id
    if not conv_id:
        conv = ConversationService.create_conversation(model=req.model)
        conv_id = conv.id
    else:
        existing = ConversationService.get_conversation(conv_id)
        if not existing:
            conv = ConversationService.create_conversation(title="Chat", model=req.model)
            conv_id = conv.id

    # 2. Update assistant state to thinking
    AssistantService.update_status(
        AssistantStateUpdateRequest(
            state=AssistantStateEnum.THINKING,
            current_transcript=req.message,
        )
    )

    # 3. Build context & save user message
    context_payload = _build_context_payload(conv_id, req.message)
    ConversationService.add_message(conv_id, MessageRole.USER, req.message)

    # 4. Generate response with Ollama
    target_model = req.model or settings.DEFAULT_OLLAMA_MODEL
    try:
        reply_content = await OllamaService.chat(context_payload, model=target_model)
    except Exception as e:
        AssistantService.update_status(AssistantStateUpdateRequest(state=AssistantStateEnum.IDLE))
        raise e

    # 5. Persist assistant response & update state
    ConversationService.add_message(conv_id, MessageRole.ASSISTANT, reply_content)
    AssistantService.update_status(
        AssistantStateUpdateRequest(
            state=AssistantStateEnum.SPEAKING,
            current_transcript=req.message,
            last_response=reply_content,
        )
    )

    return ChatResponse(
        response=reply_content,
        conversation_id=conv_id,
        model=target_model,
        done=True,
    )


@router.post(
    "/ai/chat/stream",
    summary="Send Message & Stream AI Response via Server-Sent Events",
)
async def stream_chat_message(req: ChatRequest) -> StreamingResponse:
    """Stream generated tokens in real-time as Server-Sent Events (SSE)."""
    settings = get_settings()

    # 1. Resolve or create conversation
    conv_id = req.conversation_id
    if not conv_id:
        conv = ConversationService.create_conversation(model=req.model)
        conv_id = conv.id
    else:
        existing = ConversationService.get_conversation(conv_id)
        if not existing:
            conv = ConversationService.create_conversation(title="Chat", model=req.model)
            conv_id = conv.id

    # 2. Build context and save user message
    context_payload = _build_context_payload(conv_id, req.message)
    ConversationService.add_message(conv_id, MessageRole.USER, req.message)

    target_model = req.model or settings.DEFAULT_OLLAMA_MODEL

    # 3. Generator for Server-Sent Events
    async def event_generator() -> AsyncGenerator[str, None]:
        full_response = []
        try:
            # Yield start event
            yield f"data: {json.dumps({'type': 'start', 'conversation_id': conv_id, 'model': target_model})}\n\n"

            AssistantService.update_status(
                AssistantStateUpdateRequest(
                    state=AssistantStateEnum.SPEAKING,
                    current_transcript=req.message,
                )
            )

            # Stream tokens from Ollama
            async for token in OllamaService.chat_stream(context_payload, model=target_model):
                full_response.append(token)
                yield f"data: {json.dumps({'type': 'chunk', 'content': token})}\n\n"

            # Persist assembled response into conversation history
            complete_reply = "".join(full_response)
            ConversationService.add_message(conv_id, MessageRole.ASSISTANT, complete_reply)

            AssistantService.update_status(
                AssistantStateUpdateRequest(
                    state=AssistantStateEnum.IDLE,
                    current_transcript=req.message,
                    last_response=complete_reply,
                )
            )

            yield f"data: {json.dumps({'type': 'done', 'full_content': complete_reply, 'conversation_id': conv_id})}\n\n"

        except Exception as err:
            logger.error(f"Error during streaming: {err}")
            AssistantService.update_status(AssistantStateUpdateRequest(state=AssistantStateEnum.IDLE))
            yield f"data: {json.dumps({'type': 'error', 'message': str(err)})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
