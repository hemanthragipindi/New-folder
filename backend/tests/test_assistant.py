"""Unit tests for Floating Assistant state endpoints."""

import pytest
import httpx


@pytest.mark.asyncio
async def test_get_assistant_state(async_client: httpx.AsyncClient) -> None:
    """Verify assistant state endpoint returns valid model."""
    response = await async_client.get("/api/v1/assistant/state")
    assert response.status_code == 200
    data = response.json()
    assert "state" in data
    assert "overlay_visible" in data
    assert "wake_word_active" in data


@pytest.mark.asyncio
async def test_assistant_wake_and_dismiss_flow(async_client: httpx.AsyncClient) -> None:
    """Verify waking assistant transitions to listening and dismiss returns to idle."""
    # 1. Wake assistant ("Hey HEVIKA")
    wake_res = await async_client.post("/api/v1/assistant/wake")
    assert wake_res.status_code == 200
    wake_data = wake_res.json()
    assert wake_data["state"] == "listening"
    assert wake_data["overlay_visible"] is True

    # 2. Update to thinking
    update_res = await async_client.post(
        "/api/v1/assistant/state",
        json={"state": "thinking", "current_transcript": "What is the weather today?"},
    )
    assert update_res.status_code == 200
    update_data = update_res.json()
    assert update_data["state"] == "thinking"
    assert update_data["current_transcript"] == "What is the weather today?"

    # 3. Update to speaking
    speaking_res = await async_client.post(
        "/api/v1/assistant/state",
        json={"state": "speaking", "last_response": "It is currently 22 degrees and sunny."},
    )
    assert speaking_res.status_code == 200
    assert speaking_res.json()["state"] == "speaking"

    # 4. Dismiss back to idle
    dismiss_res = await async_client.post("/api/v1/assistant/dismiss")
    assert dismiss_res.status_code == 200
    assert dismiss_res.json()["state"] == "idle"
