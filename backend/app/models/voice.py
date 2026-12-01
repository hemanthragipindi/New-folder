"""Pydantic schemas and models for HEVIKA Voice Intelligence (Phase 3)."""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


# --- Audio Devices ---

class AudioDevice(BaseModel):
    """Audio input or output device description."""
    id: int
    name: str
    channels: int
    is_input: bool
    is_output: bool
    is_default: bool
    default_sample_rate: float


class AudioDevicesResponse(BaseModel):
    """Listing of detected system audio devices."""
    devices: List[AudioDevice]
    default_input_device_id: Optional[int] = None
    default_output_device_id: Optional[int] = None
    device_count: int


# --- Speech to Text (STT) ---

class STTStatusResponse(BaseModel):
    """Current status and configuration of Speech-to-Text engine."""
    engine: str = "faster-whisper"
    model_size: str
    device: str
    compute_type: str
    is_model_loaded: bool
    supported_models: List[str]
    sample_rate: int = 16000


class STTTranscribeRequest(BaseModel):
    """Request for audio transcription via raw base64 audio."""
    audio_base64: str = Field(..., description="Base64 encoded audio payload (WAV/PCM/MP3)")
    language: Optional[str] = Field("en", description="Spoken language code (e.g. 'en')")
    prompt: Optional[str] = Field(None, description="Optional prompt to guide transcription context")


class STTTranscriptionResponse(BaseModel):
    """Result of speech recognition."""
    text: str
    language: str
    confidence: float
    duration_seconds: float
    segments_count: int
    processing_time_seconds: float


# --- Text to Speech (TTS) ---

class TTSVoice(BaseModel):
    """Voice option description for Text-to-Speech synthesis."""
    id: str
    name: str
    engine: str
    language: str
    gender: Optional[str] = None


class TTSVoicesResponse(BaseModel):
    """Available voice models across active and fallback TTS engines."""
    voices: List[TTSVoice]
    selected_voice_id: str
    active_engine: str
    piper_available: bool
    pyttsx3_available: bool


class TTSRequest(BaseModel):
    """Request to synthesize spoken audio from text."""
    text: str = Field(..., min_length=1, max_length=5000, description="Text to synthesize")
    voice_id: Optional[str] = Field(None, description="Voice identifier or model name")
    rate: Optional[float] = Field(1.0, ge=0.5, le=2.0, description="Speech rate multiplier")
    volume: Optional[float] = Field(1.0, ge=0.0, le=1.0, description="Audio volume multiplier")


class TTSResponse(BaseModel):
    """Synthesized audio output payload."""
    audio_base64: str
    audio_format: str = "audio/wav"
    duration_seconds: float
    engine_used: str
    voice_used: str
    sample_rate: int


# --- Wake Word Detection ---

class WakeWordModelInfo(BaseModel):
    """Metadata describing a genuinely supported wake-word acoustic model."""
    id: str
    display_name: str
    phrase: str
    is_custom: bool = False
    is_available: bool = True
    file_path: Optional[str] = None
    description: str


class WakeWordStatus(BaseModel):
    """Status and configuration of openWakeWord / wake phrase detector."""
    is_active: bool
    wake_phrase: str
    active_model: str
    custom_model_path: Optional[str] = None
    threshold: float
    debounce_seconds: float
    engine: str
    microphone_active: bool
    microphone_status: str = "Standby"
    microphone_error: Optional[str] = None
    device_index: Optional[int] = None
    model_loaded: bool = False
    last_confidence: float = 0.0
    available_models: List[str]
    supported_models: List[WakeWordModelInfo] = []
    custom_phrase_limitation: str = (
        "openWakeWord requires a trained neural acoustic model (.onnx or .tflite) for any wake phrase. "
        "Arbitrary typed text alone cannot generate a working detector without importing a trained custom model."
    )


class WakeWordControlRequest(BaseModel):
    """Request to start, stop, or configure background wake-word listening."""
    enabled: bool
    wake_phrase: Optional[str] = None
    active_model: Optional[str] = None
    custom_model_path: Optional[str] = None
    threshold: Optional[float] = Field(None, ge=0.1, le=1.0)
    device_index: Optional[int] = None
    persist: bool = True


class WakeWordDetectRequest(BaseModel):
    """Single audio chunk payload for wake word scoring."""
    audio_pcm_base64: str = Field(..., description="16-bit 16kHz mono PCM base64 audio chunk")


class WakeWordDetectResponse(BaseModel):
    """Detection result for audio frame."""
    detected: bool
    wake_word: Optional[str] = None
    confidence: float
    is_debounced: bool


# --- Speaker Verification (Biometric Opt-in) ---

class SpeakerProfile(BaseModel):
    """Enrolled speaker biometric fingerprint record."""
    profile_id: str
    speaker_name: str
    enrolled_at: str
    samples_count: int
    is_active: bool
    security_notice: str = "Voice biometric verification is for convenience only, not critical authorization."


class SpeakerEnrollRequest(BaseModel):
    """Explicit opt-in enrollment for speaker identification."""
    speaker_name: str = Field(..., min_length=1, max_length=50)
    audio_base64: str = Field(..., description="High quality speech sample (WAV/PCM)")


class SpeakerVerifyRequest(BaseModel):
    """Request to verify an utterance against an enrolled voice profile."""
    profile_id: str
    audio_base64: str


class SpeakerVerifyResponse(BaseModel):
    """Result of acoustic embedding comparison."""
    matched: bool
    similarity_score: float
    threshold: float
    speaker_name: Optional[str] = None
    verification_method: str
    notice: str


class SpeakerStatusResponse(BaseModel):
    """Current state of speaker verification module."""
    enabled: bool
    enrolled_profiles_count: int
    active_profile: Optional[SpeakerProfile] = None
    technology: str
    research_evaluation: str
    profiles: List[SpeakerProfile]


# --- Combined Voice Pipeline Status ---

class VoiceSystemStatus(BaseModel):
    """Comprehensive status of all HEVIKA Voice Intelligence components."""
    is_ready: bool
    stt_status: STTStatusResponse
    tts_status: TTSVoicesResponse
    wake_word_status: WakeWordStatus
    speaker_status: SpeakerStatusResponse
    active_input_device: Optional[str] = None
    microphone_listening: bool
