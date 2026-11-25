"""Unit tests for GET /api/v1/info endpoint."""

import pytest
import httpx


@pytest.mark.asyncio
async def test_info_endpoint(async_client: httpx.AsyncClient) -> None:
    """Verify that GET /api/v1/info returns system metadata and capability roadmap."""
    response = await async_client.get("/api/v1/info")
    assert response.status_code == 200
    data = response.json()

    assert data["product"] == "HEVIKA AI"
    assert data["application"] == "HEVIKA Desktop"
    assert data["tagline"] == "Your Intelligence. Your Control."
    assert data["api_version"] == "v1"
    assert "features_enabled" in data
    assert len(data["features_enabled"]) > 0
    assert "capabilities_preview" in data
    assert len(data["capabilities_preview"]) > 0
    assert "Windows" in data["platform"]
