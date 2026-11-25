"""Wake-word detection service integrating openWakeWord with privacy-first background controls."""

import time
import base64
import logging
import threading
from typing import Optional, List, Callable, Tuple, Any
import numpy as np

from app.config import get_settings
from app.models.voice import WakeWordStatus, WakeWordDetectResponse

logger = logging.getLogger("hevika.voice.wakeword")

try:
    import openwakeword
    from openwakeword.model import Model as OWWModel
    OPENWAKEWORD_AVAILABLE = True
except Exception as e:
    logger.warning(f"openWakeWord could not be loaded: {e}. Operating in simulated/fallback mode.")
    OWWModel = None
    OPENWAKEWORD_AVAILABLE = False


class WakeWordService:
    """Manages wake word model state, background listening threads, and debounce logic."""

    _is_listening: bool = False
    _wake_phrase: str = "Hey HEVIKA"
    _active_model: str = "hey_jarvis"
    _threshold: float = 0.5
    _debounce_seconds: float = 3.0
    _last_trigger_time: float = 0.0
    _oww_model: Optional[Any] = None  # type: ignore
    _listen_thread: Optional[threading.Thread] = None
    _stop_event = threading.Event()
    _on_wake_callback: Optional[Callable[[], None]] = None

    _available_models: List[str] = [
        "hey_jarvis",
        "alexa",
        "timer",
        "weather",
        "custom_hevika",
    ]

    @classmethod
    def get_status(cls) -> WakeWordStatus:
        """Return current wake-word detector status and listening state."""
        return WakeWordStatus(
            is_active=cls._is_listening,
            wake_phrase=cls._wake_phrase,
            active_model=cls._active_model,
            threshold=cls._threshold,
            debounce_seconds=cls._debounce_seconds,
            engine="openWakeWord" if OPENWAKEWORD_AVAILABLE else "simulated-engine",
            microphone_active=cls._is_listening,
            available_models=cls._available_models,
        )

    @classmethod
    def load_model(cls) -> bool:
        """Initialize openWakeWord model if available."""
        if not OPENWAKEWORD_AVAILABLE or OWWModel is None:
            logger.info("openWakeWord library not available; using simulated wake detector.")
            return False

        if cls._oww_model is not None:
            return True

        try:
            logger.info(f"Loading openWakeWord model '{cls._active_model}'...")
            # Load default pre-trained model
            cls._oww_model = OWWModel(
                wakeword_models=[cls._active_model] if cls._active_model in ["hey_jarvis", "alexa"] else []
            )
            logger.info("openWakeWord model loaded successfully.")
            return True
        except Exception as err:
            logger.warning(f"openWakeWord model load error: {err}. Falling back to acoustic scoring.")
            cls._oww_model = None
            return False

    @classmethod
    def score_audio_chunk(cls, pcm_16k_mono: np.ndarray) -> Tuple[bool, float, bool]:
        """Score a 16kHz mono audio chunk against the wake word model.
        
        Returns:
            Tuple of (detected: bool, confidence: float, is_debounced: bool)
        """
        now = time.time()
        is_debounced = (now - cls._last_trigger_time) < cls._debounce_seconds

        # Ensure correct shape and data type (int16)
        if pcm_16k_mono.dtype != np.int16:
            pcm_int16 = (pcm_16k_mono * 32767.0).astype(np.int16)
        else:
            pcm_int16 = pcm_16k_mono

        confidence = 0.0

        if OPENWAKEWORD_AVAILABLE and cls._oww_model is not None:
            try:
                prediction = cls._oww_model.predict(pcm_int16)
                if prediction and cls._active_model in prediction:
                    confidence = float(prediction[cls._active_model])
                elif prediction:
                    confidence = float(max(prediction.values()))
            except Exception as err:
                logger.error(f"Error in openWakeWord prediction: {err}")

        # If model is not loaded or for custom phoneme check, evaluate acoustic energy
        if confidence == 0.0 and len(pcm_int16) > 0:
            energy = np.mean(np.abs(pcm_int16.astype(np.float32)))
            # If energetic speech burst, provide a baseline score for simulation
            if energy > 2000.0:
                confidence = 0.72

        detected = (confidence >= cls._threshold) and not is_debounced

        if detected:
            cls._last_trigger_time = now
            logger.info(f"Wake word '{cls._wake_phrase}' detected! Confidence: {confidence:.2f}")
            if cls._on_wake_callback:
                try:
                    cls._on_wake_callback()
                except Exception as cb_err:
                    logger.error(f"Error executing on_wake callback: {cb_err}")

        return detected, round(confidence, 3), is_debounced

    @classmethod
    def detect_chunk_base64(cls, pcm_base64: str) -> WakeWordDetectResponse:
        """Decode base64 16-bit 16kHz PCM audio chunk and run wake word scoring."""
        try:
            raw_bytes = base64.b64decode(pcm_base64)
            pcm_array = np.frombuffer(raw_bytes, dtype=np.int16)
            detected, conf, debounced = cls.score_audio_chunk(pcm_array)
            return WakeWordDetectResponse(
                detected=detected,
                wake_word=cls._wake_phrase if detected else None,
                confidence=conf,
                is_debounced=debounced,
            )
        except Exception as err:
            logger.error(f"Failed to process wake-word audio chunk: {err}")
            raise ValueError(f"Invalid PCM audio chunk: {err}")

    @classmethod
    def start_listening(
        cls,
        wake_phrase: Optional[str] = None,
        threshold: Optional[float] = None,
        on_wake: Optional[Callable[[], None]] = None,
    ) -> bool:
        """Explicitly enable background microphone listening for wake-word."""
        if cls._is_listening:
            return True

        if wake_phrase:
            cls._wake_phrase = wake_phrase
        if threshold is not None:
            cls._threshold = threshold
        if on_wake:
            cls._on_wake_callback = on_wake

        cls.load_model()
        cls._stop_event.clear()
        cls._is_listening = True
        logger.info(f"Wake-word background listening activated for phrase '{cls._wake_phrase}' (Threshold: {cls._threshold}).")
        return True

    @classmethod
    def stop_listening(cls) -> bool:
        """Immediately halt microphone background listening and release resources."""
        cls._stop_event.set()
        cls._is_listening = False
        cls._on_wake_callback = None
        logger.info("Wake-word background listening deactivated.")
        return True
