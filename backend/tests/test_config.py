"""Unit tests for application configuration settings."""

from app.config import Settings, get_settings


def test_default_settings() -> None:
    """Verify that default settings load with expected values."""
    settings = get_settings()
    assert settings.PROJECT_NAME == "HEVIKA AI"
    assert settings.APP_NAME == "HEVIKA Desktop"
    assert settings.TAGLINE == "Your Intelligence. Your Control."
    assert settings.VERSION == "0.1.0"
    assert settings.HOST == "127.0.0.1"
    assert settings.PORT == 8000
    assert "http://localhost:5173" in settings.ALLOWED_ORIGINS
    assert "http://127.0.0.1:5173" in settings.ALLOWED_ORIGINS
