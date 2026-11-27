"""Unit tests for application configuration settings."""

from app.config import get_settings


def test_default_settings() -> None:
    """Verify that default settings load with expected values."""
    settings = get_settings()
    assert settings.PROJECT_NAME == "HEVIKA AI"
    assert settings.APP_NAME == "HEVIKA Desktop"
    assert settings.TAGLINE == "Your Intelligence. Your Control."
    assert settings.VERSION == "0.4.0"
    assert settings.HOST == "127.0.0.1"
    assert settings.PORT == 8000
    assert settings.GLOBAL_SHORTCUT == "Alt+Space"
    assert settings.NATIVE_DESKTOP_MODE is True
    assert "http://localhost:5173" in settings.ALLOWED_ORIGINS
    assert "http://127.0.0.1:5173" in settings.ALLOWED_ORIGINS
    assert settings.OLLAMA_HOST == "http://127.0.0.1:11434"
    assert "llama3.2" in settings.DEFAULT_OLLAMA_MODEL
    assert settings.WHISPER_MODEL_SIZE in ["tiny", "base", "small"]
    assert settings.WAKE_WORD_PHRASE == "Hey HEVIKA"
    assert settings.WAKE_WORD_ENABLED is False  # Privacy default
