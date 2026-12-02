"""Modular Text-to-Speech (TTS) service with Piper evaluation and native Windows SAPI5 fallback."""

import io
import os
import wave
import base64
import logging
import threading
import tempfile
from typing import List, Optional, Tuple
import numpy as np

from app.config import get_settings
from app.models.voice import TTSVoice, TTSVoicesResponse, TTSResponse

logger = logging.getLogger("hevika.voice.tts")

# Try to import pyttsx3
try:
    import pyttsx3
    PYTTSX3_AVAILABLE = True
except Exception as e:
    logger.warning(f"pyttsx3 could not be loaded: {e}.")
    pyttsx3 = None
    PYTTSX3_AVAILABLE = False


class TextToSpeechService:
    """Modular TTS synthesis service supporting Piper and native Windows SAPI5."""

    _pyttsx3_lock = threading.Lock()
    _piper_available: Optional[bool] = None

    @staticmethod
    def _co_init():
        """Initialize Windows COM apartment on worker threads for SAPI5 safety."""
        try:
            import pythoncom  # type: ignore
            pythoncom.CoInitialize()
            return pythoncom
        except Exception:
            return None

    @classmethod
    def is_piper_available(cls) -> bool:
        """Report whether Piper neural synthesis backend is implemented and configured."""
        cls._piper_available = False
        return False

    @classmethod
    def list_voices(cls) -> TTSVoicesResponse:
        """Enumerate available system and neural voice models."""
        voices: List[TTSVoice] = []
        selected_voice_id = "default"
        settings = get_settings()

        # Enumerate Windows SAPI5 voices if pyttsx3 is available
        if PYTTSX3_AVAILABLE and pyttsx3 is not None:
            com_mod = None
            try:
                with cls._pyttsx3_lock:
                    com_mod = cls._co_init()
                    engine = pyttsx3.init()
                    sapi_voices = engine.getProperty("voices")
                    for v in sapi_voices:
                        vid = str(getattr(v, "id", "voice"))
                        vname = str(getattr(v, "name", "Windows Voice"))
                        vlang = "en"
                        if hasattr(v, "languages") and v.languages:
                            vlang = str(v.languages[0])
                        voices.append(
                            TTSVoice(
                                id=vid,
                                name=vname,
                                engine="pyttsx3 (SAPI5)",
                                language=vlang,
                                gender="female" if "zira" in vname.lower() else "male",
                            )
                        )
                    if voices and not settings.TTS_VOICE_ID:
                        selected_voice_id = voices[0].id
                    elif settings.TTS_VOICE_ID:
                        selected_voice_id = settings.TTS_VOICE_ID
            except Exception as err:
                logger.warning(f"Could not enumerate SAPI5 voices: {err}")
            finally:
                if com_mod is not None:
                    try:
                        com_mod.CoUninitialize()
                    except Exception:
                        pass

        # Fallback virtual tone voice only if no SAPI5 voices exist
        if not voices:
            voices.append(
                TTSVoice(
                    id="virtual:hevi-voice-1",
                    name="HEVIKA Chime Fallback (Virtual)",
                    engine="virtual-synth",
                    language="en-US",
                    gender="neutral",
                )
            )
            selected_voice_id = "virtual:hevi-voice-1"

        return TTSVoicesResponse(
            voices=voices,
            selected_voice_id=selected_voice_id,
            active_engine="pyttsx3" if (PYTTSX3_AVAILABLE and voices and voices[0].engine != "virtual-synth") else "virtual",
            piper_available=False,
            pyttsx3_available=PYTTSX3_AVAILABLE,
        )

    @classmethod
    def _synthesize_pyttsx3(
        cls,
        text: str,
        voice_id: Optional[str] = None,
        rate: float = 1.0,
        volume: float = 1.0,
    ) -> Tuple[bytes, float, int]:
        """Synthesize text to WAV bytes using pyttsx3 in a COM-safe, thread-safe manner."""
        with cls._pyttsx3_lock:
            temp_path = None
            com_mod = None
            try:
                com_mod = cls._co_init()
                engine = pyttsx3.init()

                base_rate = engine.getProperty("rate") or 200
                engine.setProperty("rate", int(base_rate * rate))
                engine.setProperty("volume", max(0.0, min(1.0, volume)))

                if voice_id and voice_id != "default":
                    engine.setProperty("voice", voice_id)

                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                    temp_path = tmp.name

                engine.save_to_file(text, temp_path)
                engine.runAndWait()

                if os.path.exists(temp_path) and os.path.getsize(temp_path) > 44:
                    with open(temp_path, "rb") as f:
                        wav_bytes = f.read()

                    with wave.open(io.BytesIO(wav_bytes), "rb") as wav_file:
                        frames = wav_file.getnframes()
                        framerate = wav_file.getframerate() or 22050
                        duration = frames / float(framerate) if framerate > 0 else 1.0

                    return wav_bytes, float(duration), int(framerate)
                raise RuntimeError("pyttsx3 produced an empty audio file.")
            finally:
                if temp_path and os.path.exists(temp_path):
                    try:
                        os.unlink(temp_path)
                    except Exception:
                        pass
                if com_mod is not None:
                    try:
                        com_mod.CoUninitialize()
                    except Exception:
                        pass

    @classmethod
    def _synthesize_virtual_wav(cls, text: str, sample_rate: int = 16000) -> Tuple[bytes, float]:
        """Generate a soft synthetic acoustic chime/confirmation tone as a deterministic fallback."""
        word_count = len(text.split())
        duration = min(max(0.5, word_count * 0.25), 4.0)
        num_samples = int(sample_rate * duration)
        t = np.linspace(0, duration, num_samples, endpoint=False)
        
        # Soft two-tone chord with gentle exponential decay
        audio = 0.2 * np.sin(2 * np.pi * 523.25 * t) + 0.15 * np.sin(2 * np.pi * 659.25 * t)
        decay = np.exp(-1.5 * t)
        audio = (audio * decay * 32767).astype(np.int16)

        bio = io.BytesIO()
        with wave.open(bio, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(sample_rate)
            wav.writeframes(audio.tobytes())

        return bio.getvalue(), float(duration)

    @classmethod
    def synthesize(
        cls,
        text: str,
        voice_id: Optional[str] = None,
        rate: Optional[float] = 1.0,
        volume: Optional[float] = 1.0,
    ) -> TTSResponse:
        """Synthesize spoken audio from text with graceful engine fallback."""
        cleaned_text = text.strip()
        if not cleaned_text:
            raise ValueError("Text to synthesize must not be empty.")
        if voice_id and voice_id.startswith("piper:"):
            raise ValueError("Piper neural TTS is not installed on this runtime.")

        rate_val = rate if rate is not None else 1.0
        volume_val = volume if volume is not None else 1.0

        # Try pyttsx3 first on Windows
        if PYTTSX3_AVAILABLE and pyttsx3 is not None:
            try:
                wav_bytes, duration, actual_rate = cls._synthesize_pyttsx3(
                    cleaned_text, voice_id=voice_id, rate=rate_val, volume=volume_val
                )
                return TTSResponse(
                    audio_base64=base64.b64encode(wav_bytes).decode("ascii"),
                    audio_format="audio/wav",
                    duration_seconds=round(duration, 2),
                    engine_used="pyttsx3 (SAPI5)",
                    voice_used=voice_id or "default",
                    sample_rate=actual_rate,
                )
            except Exception as err:
                logger.warning(f"pyttsx3 synthesis failed: {err}. Falling back to virtual synth.")

        # Fallback to virtual audio generator
        wav_bytes, duration = cls._synthesize_virtual_wav(cleaned_text)
        return TTSResponse(
            audio_base64=base64.b64encode(wav_bytes).decode("ascii"),
            audio_format="audio/wav",
            duration_seconds=round(duration, 2),
            engine_used="virtual-synth",
            voice_used="virtual:hevi-voice-1",
            sample_rate=16000,
        )


def shutil_which(cmd: str) -> Optional[str]:
    import shutil
    return shutil.which(cmd)
