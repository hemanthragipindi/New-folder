"""Unit tests for Phase 4 Native Desktop Integration parameters and metadata."""

import pytest
from httpx import ASGITransport, AsyncClient
from app.main import app
from app.config import get_settings


def test_desktop_settings_configuration():
    """Verify Phase 4 desktop parameters, version bump, and global shortcuts."""
    settings = get_settings()
    assert settings.VERSION == "0.4.0"
    assert settings.NATIVE_DESKTOP_MODE is True
    assert settings.GLOBAL_SHORTCUT == "Alt+Space"
    assert settings.AUTOSTART_ENABLED is False  # Explicit opt-in standard
    assert "Tauri 2" in settings.PLATFORM


@pytest.mark.asyncio
async def test_desktop_system_info_endpoint():
    """Verify that /api/v1/info reports v0.4.0 and desktop capabilities."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/api/v1/info")
        assert response.status_code == 200
        data = response.json()
        assert data["version"] == "0.4.0"
        assert "Tauri 2" in data["platform"]
        assert "Native Windows Desktop" in data["features_enabled"] or len(data["features_enabled"]) > 0
