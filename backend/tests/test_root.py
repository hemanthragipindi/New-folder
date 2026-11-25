"""Unit tests for GET / root endpoint."""

import pytest
import httpx


@pytest.mark.asyncio
async def test_root_endpoint(async_client: httpx.AsyncClient) -> None:
    """Verify that GET / returns 200 and expected metadata."""
    response = await async_client.get("/")
    assert response.status_code == 200
    data = response.json()

    assert data["success"] is True
    assert data["product"] == "HEVIKA AI"
    assert data["application"] == "HEVIKA Desktop"
    assert data["tagline"] == "Your Intelligence. Your Control."
    assert "version" in data
    assert data["docs_url"] == "/docs"
    assert data["health_url"] == "/health"
    assert data["api_info_url"] == "/api/v1/info"
