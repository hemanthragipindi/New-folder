"""Application configuration using Pydantic Settings."""

from functools import lru_cache
from typing import Any, List, Optional
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for HEVIKA AI Desktop Assistant."""

    # Product Metadata
    PROJECT_NAME: str = "HEVIKA AI"
    APP_NAME: str = "HEVIKA Desktop"
    TAGLINE: str = "Your Intelligence. Your Control."
    VERSION: str = "0.4.0"
    API_V1_STR: str = "/api/v1"
    PLATFORM: str = "Windows 10/11 Desktop (Tauri 2)"

    # Server Configuration
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    @field_validator("DEBUG", mode="before")
    @classmethod
    def parse_debug(cls, v: Any) -> bool:
        if isinstance(v, bool):
            return v
        if isinstance(v, str):
            val = v.strip().lower()
            if val in ("true", "1", "yes", "on", "debug", "dev", "development"):
                return True
            return False
        return bool(v)
    HOST: str = "127.0.0.1"
    PORT: int = 8000

    # LAN & Transport Security (Phase 10 Module 2)
    LAN_ACCESS_ENABLED: bool = False  # Strict default: localhost-only
    MAX_REQUEST_BODY_SIZE_BYTES: int = 10 * 1024 * 1024  # 10 MB limit against DoS
    SSL_KEYFILE: Optional[str] = None
    SSL_CERTFILE: Optional[str] = None

    # Desktop Shell & Integration (Phase 4)
    NATIVE_DESKTOP_MODE: bool = True
    GLOBAL_SHORTCUT: str = "Alt+Space"
    AUTOSTART_ENABLED: bool = False

    # CORS Policy (supporting local development, Tauri native desktop, and production domains)
    ALLOWED_ORIGINS: List[str] = Field(
        default=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
            "http://tauri.localhost",
            "https://tauri.localhost",
            "tauri://localhost",
            "http://localhost",
            "http://127.0.0.1",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
            "https://ai.hevikafunds.in",
            "https://hevika-frontend.onrender.com",
            "https://hevika-ai.onrender.com",
        ]
    )

    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FILE_PATH: str = "logs/hevika.log"

    # Cloud & Database Configuration (Neon PostgreSQL & Local SQLite)
    DATABASE_URL: Optional[str] = None
    SQLITE_DB_PATH: str = "data/hevika.db"
    CLOUD_MODE: bool = False

    # Update Administration Controls (Set strictly in server environment variables)
    UPDATE_ADMIN_SECRET: Optional[str] = None
    UPDATE_ADMIN_EMAILS: List[str] = Field(default=[])

    # AI Provider & Routing (Groq Cloud & Local Ollama)
    AI_PROVIDER: str = "groq"
    GROQ_API_KEY: Optional[str] = None
    GROQ_MODEL: str = "openai/gpt-oss-120b"
    GROQ_BACKUP_MODEL: str = "openai/gpt-oss-20b"
    GROQ_TIMEOUT_SECONDS: float = 30.0

    # Ollama Local AI Configuration (Phase 2 Fallback)
    OLLAMA_HOST: str = "http://127.0.0.1:11434"
    DEFAULT_OLLAMA_MODEL: str = "llama3.2:latest"
    OLLAMA_TIMEOUT_SECONDS: float = 60.0
    OLLAMA_CONNECT_TIMEOUT: float = 3.0
    MAX_CONTEXT_MESSAGES: int = 10
    MAX_PROMPT_LENGTH: int = 4000

    # Voice Intelligence Configuration (Phase 3)
    # Speech-to-Text (faster-whisper)
    WHISPER_MODEL_SIZE: str = "base"
    WHISPER_DEVICE: str = "cpu"
    WHISPER_COMPUTE_TYPE: str = "int8"
    AUDIO_SAMPLE_RATE: int = 16000
    AUDIO_CHANNELS: int = 1
    AUDIO_INPUT_DEVICE_INDEX: Optional[int] = None

    # Text-to-Speech (Modular Piper / pyttsx3 fallback)
    TTS_ENGINE: str = "pyttsx3"
    TTS_VOICE_ID: Optional[str] = None
    TTS_RATE: float = 1.0
    TTS_VOLUME: float = 1.0
    PIPER_MODELS_DIR: str = "data/tts_models"

    # Wake-word detection (openWakeWord)
    WAKE_WORD_ENABLED: bool = False  # Privacy first: strict opt-in
    WAKE_WORD_PHRASE: str = "Hey HEVIKA"
    WAKE_WORD_MODEL: str = "hey_jarvis"
    WAKE_WORD_THRESHOLD: float = 0.5
    WAKE_WORD_DEBOUNCE_SECONDS: float = 3.0

    # Speaker Verification (Opt-in Biometric Fingerprint)
    SPEAKER_VERIFICATION_ENABLED: bool = False
    SPEAKER_SIMILARITY_THRESHOLD: float = 0.75
    SPEAKER_PROFILES_DIR: str = "data/voice_profiles"

    # HEVIKA Persona & System Prompt
    HEVIKA_SYSTEM_PROMPT: str = (
        "You are HEVIKA, a premium personal AI desktop assistant for Windows. "
        "You are intelligent, concise, articulate, and dedicated to empowering the user "
        "with complete control over their computing experience. Communicate naturally and clearly. "
        "When answering questions, be direct and accurate. If you do not know an answer or lack access, "
        "admit it honestly. Never pretend to have performed system actions, modified local files, "
        "or opened applications unless explicitly equipped with confirmed tools. "
        "Your operational motto is: Your Intelligence. Your Control."
    )

    model_config = SettingsConfigDict(
        env_file=[".env", "backend/.env"],
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


@lru_cache()
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
