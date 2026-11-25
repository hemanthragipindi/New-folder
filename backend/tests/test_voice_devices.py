"""Unit tests for audio device discovery and management."""

import pytest
from httpx import ASGITransport, AsyncClient
from app.main import app
from app.services.audio_device_service import AudioDeviceService


@pytest.mark.asyncio
async def test_list_audio_devices_endpoint():
    """Verify that the devices endpoint returns a valid AudioDevicesResponse."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/api/v1/voice/devices")
        assert response.status_code == 200
        data = response.json()
        assert "devices" in data
        assert "device_count" in data
        assert data["device_count"] >= 1
        assert isinstance(data["devices"], list)


def test_audio_device_fallback():
    """Verify that when physical devices are absent or mocked, safe defaults exist."""
    res = AudioDeviceService.list_devices()
    assert res.device_count > 0
    # At least one input device and one output device exist
    has_input = any(d.is_input for d in res.devices)
    has_output = any(d.is_output for d in res.devices)
    assert has_input is True
    assert has_output is True
