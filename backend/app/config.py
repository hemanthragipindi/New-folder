"""Application configuration using Pydantic Settings."""

from functools import lru_cache
import os
from pathlib import Path
from typing import Any, List, Optional, Tuple
from urllib.parse import urlparse
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_ENV_PATH = str(Path(__file__).resolve().parent.parent.parent / ".env")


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

    # CORS Policy: Local defaults are strictly loopback/Tauri only; cloud origins load only in Cloud Mode.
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
        ]
    )
    CLOUD_ALLOWED_ORIGINS: List[str] = Field(
        default=[
            "https://ai.hevikafunds.in",
            "https://hevika-frontend.onrender.com",
            "https://hevika-ai.onrender.com",
        ]
    )

    @property
    def is_cloud_deployment(self) -> bool:
        """Return True when running as Cloud/Render/production backend rather than local desktop sidecar."""
        return bool(
            self.CLOUD_MODE
            or self.ENVIRONMENT.strip().lower() == "production"
            or os.environ.get("RENDER")
        )

    @staticmethod
    def is_local_origin(origin: str) -> bool:
        """Check whether an origin URL strictly targets local loopback or Tauri desktop."""
        try:
            parsed = urlparse(origin.strip())
            scheme = parsed.scheme.lower()
            host = (parsed.hostname or "").lower()
            if scheme == "tauri" and host == "localhost":
                return True
            if scheme in ("http", "https") and host in ("localhost", "127.0.0.1", "::1", "tauri.localhost"):
                return True
            return False
        except Exception:
            return False

    def effective_cors_origins(self) -> List[str]:
        """Return environment-appropriate CORS allowlist separating local sidecar and cloud portal."""
        if not self.is_cloud_deployment:
            return [o for o in self.ALLOWED_ORIGINS if self.is_local_origin(o)]

        tauri_desktop_origins = (
            "http://tauri.localhost",
            "https://tauri.localhost",
            "tauri://localhost",
        )
        combined: List[str] = []
        for origin in [*self.CLOUD_ALLOWED_ORIGINS, *tauri_desktop_origins, *self.ALLOWED_ORIGINS]:
            cleaned = origin.strip().rstrip("/")
            if cleaned and cleaned != "*" and cleaned.lower() != "null" and cleaned not in combined:
                combined.append(cleaned)
        return combined

    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FILE_PATH: str = "logs/hevika.log"

    # Cloud & Database Configuration (Neon PostgreSQL & Local SQLite)
    DATABASE_URL: Optional[str] = None
    SQLITE_DB_PATH: str = "data/hevika.db"
    CLOUD_MODE: bool = False

    # Update & Admin Portal Controls (Set strictly in server environment variables)
    UPDATE_ADMIN_SECRET: Optional[str] = None
    UPDATE_ADMIN_EMAILS: List[str] = Field(default=[])
    ADMIN_EMAIL: Optional[str] = None
    ADMIN_PASSWORD: Optional[str] = None
    ADMIN_DISPLAY_NAME: str = "HEVIKA Super Admin"
    ADMIN_BOOTSTRAP_EMAIL: Optional[str] = None
    ADMIN_BOOTSTRAP_TOKEN: Optional[str] = None
    ADMIN_SESSION_TTL_HOURS: int = 8
    ACCESS_CODE_PEPPER: Optional[str] = None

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
        env_file=[".env", "backend/.env", _BACKEND_ENV_PATH],
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


@lru_cache()
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
