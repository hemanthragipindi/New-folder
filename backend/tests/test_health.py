"""Unit tests for GET /health endpoint."""

import pytest
import httpx


@pytest.mark.asyncio
async def test_health_endpoint(async_client: httpx.AsyncClient) -> None:
    """Verify that GET /health returns 200, status healthy, and uptime."""
    response = await async_client.get("/health")
    assert response.status_code == 200
    data = response.json()

    assert data["status"] == "healthy"
    assert "uptime_seconds" in data
    assert isinstance(data["uptime_seconds"], (int, float))
    assert data["uptime_seconds"] >= 0
    assert "version" in data
    assert "platform" in data
    assert "timestamp" in data
