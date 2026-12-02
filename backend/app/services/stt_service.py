"""Speech-to-Text service utilizing faster-whisper for local, private speech recognition."""

import io
import os
import time
import base64
import logging
from typing import Optional, List, Tuple, Any
import numpy as np

from app.config import get_settings
from app.models.voice import STTStatusResponse, STTTranscriptionResponse

logger = logging.getLogger("hevika.voice.stt")

# Check availability of faster-whisper, PyAV (FFmpeg), and soundfile
try:
    from faster_whisper import WhisperModel
    FASTER_WHISPER_AVAILABLE = True
except Exception as e:
    logger.warning(f"faster-whisper is not available: {e}. STT will operate in fallback mode.")
    WhisperModel = None
    FASTER_WHISPER_AVAILABLE = False

try:
    import soundfile as sf
    SOUNDFILE_AVAILABLE = True
except Exception as e:
    logger.warning(f"soundfile is not available: {e}.")
    sf = None
    SOUNDFILE_AVAILABLE = False

try:
    import av
    PYAV_AVAILABLE = True
except Exception as e:
    logger.warning(f"PyAV (av) is not available: {e}. Compressed WebM/Opus decoding will be limited.")
    av = None
    PYAV_AVAILABLE = False


class AudioValidationError(ValueError):
    """Raised when uploaded or base64 audio fails format/validation checks."""

    def __init__(self, message: str, status_code: int = 422):
        super().__init__(message)
        self.status_code = status_code


class SpeechToTextService:
    """Manages local Whisper model lifecycle and audio transcription."""

    _model: Optional[Any] = None  # type: ignore
    _current_model_size: Optional[str] = None
    _supported_models: List[str] = ["tiny", "tiny.en", "base", "base.en", "small", "small.en", "medium"]

    @classmethod
    def get_status(cls) -> STTStatusResponse:
        """Return the current STT configuration and model loading status."""
        settings = get_settings()
        return STTStatusResponse(
            engine="faster-whisper" if FASTER_WHISPER_AVAILABLE else "unavailable",
            model_size=settings.WHISPER_MODEL_SIZE,
            device=settings.WHISPER_DEVICE,
            compute_type=settings.WHISPER_COMPUTE_TYPE,
            is_model_loaded=cls._model is not None,
            supported_models=cls._supported_models,
            sample_rate=settings.AUDIO_SAMPLE_RATE,
        )

    @staticmethod
    def _resolve_whisper_download_root() -> str:
        """Resolve writable Whisper model cache directory across dev and frozen AppData environments."""
        import sys
        from pathlib import Path

        local_rel = Path("data/models/whisper")
        if local_rel.exists():
            return str(local_rel)

        if getattr(sys, "frozen", False):
            appdata = os.environ.get("APPDATA")
            target = (Path(appdata) / "HEVIKA" / "models" / "whisper") if appdata else (Path.home() / ".hevika" / "models" / "whisper")
            try:
                target.mkdir(parents=True, exist_ok=True)
                return str(target)
            except Exception:
                pass

        repo_models = Path(__file__).resolve().parent.parent.parent / "data" / "models" / "whisper"
        try:
            repo_models.mkdir(parents=True, exist_ok=True)
            return str(repo_models)
        except Exception:
            local_rel.mkdir(parents=True, exist_ok=True)
            return str(local_rel)

    @classmethod
    def load_model(cls, model_size: Optional[str] = None) -> bool:
        """Lazily load or switch the Whisper model."""
        if not FASTER_WHISPER_AVAILABLE or WhisperModel is None:
            logger.info("faster-whisper unavailable; skipping model load.")
            return False

        settings = get_settings()
        target_size = model_size or settings.WHISPER_MODEL_SIZE

        if cls._model is not None and cls._current_model_size == target_size:
            return True

        try:
            download_root = cls._resolve_whisper_download_root()
            logger.info(f"Loading faster-whisper model '{target_size}' on {settings.WHISPER_DEVICE} ({settings.WHISPER_COMPUTE_TYPE}) from {download_root}...")
            cls._model = WhisperModel(
                target_size,
                device=settings.WHISPER_DEVICE,
                compute_type=settings.WHISPER_COMPUTE_TYPE,
                download_root=download_root,
            )
            cls._current_model_size = target_size
            logger.info(f"faster-whisper model '{target_size}' loaded successfully.")
            return True
        except Exception as err:
            logger.error(f"Failed to load faster-whisper model '{target_size}': {err}")
            cls._model = None
            cls._current_model_size = None
            return False

    @classmethod
    def release_model(cls) -> None:
        """Unload Whisper model to free memory."""
        if cls._model is not None:
            cls._model = None
            cls._current_model_size = None
            logger.info("faster-whisper model unloaded.")

    @staticmethod
    def _detect_audio_container(
        audio_bytes: bytes,
        filename: Optional[str] = None,
        content_type: Optional[str] = None,
    ) -> Optional[str]:
        """Detect compressed/container audio format from magic bytes first, then filename/MIME hints."""
        head = audio_bytes[:16]
        if head.startswith(b"\x1a\x45\xdf\xa3"):
            return "webm"
        if head.startswith(b"OggS"):
            return "ogg"
        if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WAVE":
            return "wav"
        if head.startswith(b"fLaC"):
            return "flac"
        if head.startswith(b"ID3") or (len(head) >= 2 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0):
            return "mp3"
        if len(head) >= 8 and head[4:8] == b"ftyp":
            return "mp4"

        ctype = (content_type or "").split(";", 1)[0].strip().lower()
        if ctype in ("audio/pcm", "audio/l16", "audio/raw"):
            return None

        mime_map = {
            "audio/webm": "webm",
            "video/webm": "webm",
            "audio/ogg": "ogg",
            "audio/opus": "opus",
            "audio/wav": "wav",
            "audio/x-wav": "wav",
            "audio/wave": "wav",
            "audio/vnd.wave": "wav",
            "audio/flac": "flac",
            "audio/mpeg": "mp3",
            "audio/mp3": "mp3",
            "audio/mp4": "mp4",
            "audio/x-m4a": "mp4",
            "audio/m4a": "mp4",
            "audio/aac": "aac",
        }
        if ctype in mime_map:
            return mime_map[ctype]

        ext = os.path.splitext(filename or "")[1].lower().lstrip(".")
        if ext in ("webm", "ogg", "opus", "wav", "flac", "mp3", "mp4", "m4a", "aac"):
            return "mp4" if ext == "m4a" else ext

        return None

    @classmethod
    def _decode_with_pyav(
        cls,
        audio_bytes: bytes,
        container_hint: Optional[str] = None,
    ) -> Tuple[np.ndarray, float]:
        """Decode WebM/Opus, OGG, MP3, MP4, FLAC, or WAV audio into 16kHz mono float32 using PyAV."""
        if not PYAV_AVAILABLE or av is None:
            raise RuntimeError("PyAV decoder is unavailable.")

        target_rate = get_settings().AUDIO_SAMPLE_RATE
        open_kwargs = {}
        if container_hint in ("webm", "ogg", "wav", "flac", "mp3", "mp4"):
            format_name = "webm" if container_hint == "webm" else ("mp4" if container_hint in ("mp4", "aac") else container_hint)
        else:
            format_name = None

        container = None
        last_err: Optional[Exception] = None
        for fmt in ([None, format_name] if format_name else [None]):
            try:
                bio = io.BytesIO(audio_bytes)
                container = av.open(bio, format=fmt) if fmt else av.open(bio)
                break
            except Exception as err:
                last_err = err
                container = None

        if container is None:
            raise AudioValidationError(
                f"Unable to open compressed audio container: {last_err}",
                status_code=422,
            )

        try:
            audio_streams = [s for s in container.streams if s.type == "audio"]
            if not audio_streams:
                raise AudioValidationError(
                    "Uploaded media container does not contain an audio stream.",
                    status_code=422,
                )
            stream = audio_streams[0]
            resampler = av.AudioResampler(format="flt", layout="mono", rate=target_rate)
            chunks: List[np.ndarray] = []

            for packet in container.demux(stream):
                try:
                    decoded_frames = packet.decode()
                except av.EOFError:
                    break
                for frame in decoded_frames:
                    resampled = resampler.resample(frame)
                    if resampled is None:
                        continue
                    out_frames = resampled if isinstance(resampled, list) else [resampled]
                    for rf in out_frames:
                        arr = rf.to_ndarray().reshape(-1).astype(np.float32)
                        if arr.size > 0:
                            chunks.append(arr)

            # Flush decoder and resampler tails cleanly without truncating speech endings
            try:
                for frame in stream.decode(None):
                    resampled = resampler.resample(frame)
                    if resampled is None:
                        continue
                    out_frames = resampled if isinstance(resampled, list) else [resampled]
                    for rf in out_frames:
                        arr = rf.to_ndarray().reshape(-1).astype(np.float32)
                        if arr.size > 0:
                            chunks.append(arr)
            except av.EOFError:
                pass

            flushed = resampler.resample(None)
            if flushed is not None:
                out_frames = flushed if isinstance(flushed, list) else [flushed]
                for rf in out_frames:
                    arr = rf.to_ndarray().reshape(-1).astype(np.float32)
                    if arr.size > 0:
                        chunks.append(arr)
        finally:
            container.close()

        if not chunks:
            return np.zeros(0, dtype=np.float32), 0.0

        audio_array = np.concatenate(chunks).astype(np.float32)
        audio_array = np.nan_to_num(audio_array, nan=0.0, posinf=1.0, neginf=-1.0)
        audio_array = np.clip(audio_array, -1.0, 1.0)
        duration = float(len(audio_array) / float(target_rate))
        return audio_array, duration

    @classmethod
    def _decode_with_soundfile(cls, audio_bytes: bytes) -> Tuple[np.ndarray, float]:
        """Decode WAV/FLAC/OGG PCM container into 16kHz mono float32 using soundfile."""
        if not SOUNDFILE_AVAILABLE or sf is None:
            raise RuntimeError("soundfile decoder is unavailable.")

        target_rate = get_settings().AUDIO_SAMPLE_RATE
        with io.BytesIO(audio_bytes) as bio:
            data, sample_rate = sf.read(bio, dtype="float32")

        if data.ndim > 1:
            data = data.mean(axis=1)

        if sample_rate <= 0:
            raise AudioValidationError("Audio header specifies an invalid sample rate.", status_code=422)

        duration = float(len(data) / float(sample_rate))
        if duration > 300.0:
            raise AudioValidationError(
                f"Audio duration ({round(duration, 1)}s) exceeds the 300s single-turn limit.",
                status_code=413,
            )
        if sample_rate != target_rate and len(data) > 0:
            import scipy.signal

            num_samples = max(1, int(round(len(data) * target_rate / sample_rate)))
            data = scipy.signal.resample(data, num_samples)

        audio_array = np.nan_to_num(data.astype(np.float32), nan=0.0, posinf=1.0, neginf=-1.0)
        audio_array = np.clip(audio_array, -1.0, 1.0)
        return audio_array, duration

    @classmethod
    def decode_audio_bytes(
        cls,
        audio_bytes: bytes,
        filename: Optional[str] = None,
        content_type: Optional[str] = None,
    ) -> Tuple[np.ndarray, float]:
        """Decode WAV, WebM/Opus, OGG, MP3, M4A, FLAC, or raw 16kHz PCM into 16kHz mono float32 array.

        Returns:
            Tuple of (audio_array, duration_seconds)
        """
        if not audio_bytes or len(audio_bytes) < 32:
            raise AudioValidationError(
                "Audio buffer is empty or too short to contain audible speech.",
                status_code=400,
            )

        base_ctype = (content_type or "").split(";", 1)[0].strip().lower()
        if base_ctype and not (
            base_ctype.startswith("audio/")
            or base_ctype in ("video/webm", "application/octet-stream")
        ):
            raise AudioValidationError(
                f"Unsupported media type '{base_ctype}'. Upload a valid WAV, WebM, OGG, MP3, FLAC, or M4A recording.",
                status_code=415,
            )

        container = cls._detect_audio_container(
            audio_bytes, filename=filename, content_type=content_type
        )
        target_rate = get_settings().AUDIO_SAMPLE_RATE

        if container is not None:
            decode_order = (
                [cls._decode_with_soundfile, lambda b: cls._decode_with_pyav(b, container)]
                if container in ("wav", "flac")
                else [lambda b: cls._decode_with_pyav(b, container), cls._decode_with_soundfile]
            )
            errors: List[str] = []
            for decoder in decode_order:
                try:
                    audio_array, duration = decoder(audio_bytes)
                    if duration > 300.0:
                        raise AudioValidationError(
                            f"Audio duration ({round(duration, 1)}s) exceeds the 300s single-turn limit.",
                            status_code=413,
                        )
                    return audio_array, duration
                except AudioValidationError as err:
                    if err.status_code == 413:
                        raise
                    errors.append(str(err))
                except Exception as err:
                    errors.append(str(err))

            raise AudioValidationError(
                f"Unable to decode {container.upper()} audio recording: {errors[0]}",
                status_code=422,
            )

        # Reject obvious non-audio structured payloads before raw PCM interpretation
        stripped = audio_bytes.lstrip()
        if stripped.startswith((b"{", b"[", b"<", b"<!DOCTYPE", b"RIFF")):
            raise AudioValidationError(
                "Invalid or malformed audio payload: corrupted header or non-audio text uploaded.",
                status_code=422,
            )

        if len(audio_bytes) % 2 != 0:
            raise AudioValidationError(
                "Malformed raw PCM audio: byte length must be a multiple of 2 (16-bit samples).",
                status_code=422,
            )

        audio_array = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        duration = float(len(audio_array) / float(target_rate))
        if duration > 300.0:
            raise AudioValidationError(
                f"Audio duration ({round(duration, 1)}s) exceeds the 300s single-turn limit.",
                status_code=413,
            )
        return audio_array, duration

    @classmethod
    def transcribe(
        cls,
        audio_bytes: bytes,
        language: Optional[str] = "en",
        prompt: Optional[str] = None,
        filename: Optional[str] = None,
        content_type: Optional[str] = None,
    ) -> STTTranscriptionResponse:
        """Transcribe an audio buffer using faster-whisper without truncation."""
        start_time = time.time()

        if not audio_bytes or len(audio_bytes) < 32:
            raise AudioValidationError(
                "Audio buffer is empty or too short to contain audible speech.",
                status_code=400,
            )

        # Decode audio cleanly to 16kHz mono float32
        audio_data, duration = cls.decode_audio_bytes(
            audio_bytes, filename=filename, content_type=content_type
        )

        if duration < 0.1:
            return STTTranscriptionResponse(
                text="",
                language=language or "en",
                confidence=0.0,
                duration_seconds=duration,
                segments_count=0,
                processing_time_seconds=time.time() - start_time,
            )

        # Check for absolute silence
        max_amplitude = np.max(np.abs(audio_data)) if len(audio_data) > 0 else 0.0
        if max_amplitude < 0.005:
            logger.debug("Audio energy is below noise floor (silence detected).")
            return STTTranscriptionResponse(
                text="",
                language=language or "en",
                confidence=0.0,
                duration_seconds=duration,
                segments_count=0,
                processing_time_seconds=time.time() - start_time,
            )

        # Real faster-whisper inference (or injected test model on cls._model)
        if cls._model is None and FASTER_WHISPER_AVAILABLE and WhisperModel is not None:
            cls.load_model()

        if cls._model is None:
            raise AudioValidationError(
                "Local speech-to-text Whisper model is unavailable or incomplete (missing model weights).",
                status_code=503,
            )

        try:
            segments, info = cls._model.transcribe(
                audio_data,
                language=language,
                initial_prompt=prompt,
                beam_size=1,
                vad_filter=True,
            )

            collected_text: List[str] = []
            probs: List[float] = []
            seg_count = 0

            for seg in segments:
                txt = seg.text.strip()
                if txt:
                    collected_text.append(txt)
                    probs.append(getattr(seg, "avg_logprob", -0.2))
                    seg_count += 1

            full_text = " ".join(collected_text)
            avg_conf = float(np.exp(np.mean(probs))) if probs else 0.85

            return STTTranscriptionResponse(
                text=full_text,
                language=info.language if hasattr(info, "language") else (language or "en"),
                confidence=round(min(max(avg_conf, 0.0), 1.0), 3),
                duration_seconds=round(duration, 2),
                segments_count=seg_count,
                processing_time_seconds=round(time.time() - start_time, 3),
            )
        except AudioValidationError:
            raise
        except Exception as err:
            logger.error(f"Whisper inference error: {err}")
            raise AudioValidationError(
                "Speech recognition inference failed unexpectedly.",
                status_code=500,
            )

    @classmethod
    def transcribe_base64(
        cls,
        audio_base64: str,
        language: Optional[str] = "en",
        prompt: Optional[str] = None,
    ) -> STTTranscriptionResponse:
        """Decode base64 payload and transcribe speech."""
        if not audio_base64 or not audio_base64.strip():
            raise AudioValidationError(
                "Audio buffer is empty or too short to contain audible speech.",
                status_code=400,
            )

        detected_ctype: Optional[str] = None
        payload = audio_base64.strip()
        if payload.startswith("data:") and "," in payload:
            header, payload = payload.split(",", 1)
            if ":" in header:
                detected_ctype = header.split(":", 1)[1].split(";", 1)[0].strip()

        try:
            raw_bytes = base64.b64decode(payload, validate=True)
        except Exception as err:
            logger.error(f"Base64 audio decode failed: {err}")
            raise AudioValidationError(f"Invalid base64 audio data: {err}", status_code=400)

        return cls.transcribe(
            raw_bytes,
            language=language,
            prompt=prompt,
            content_type=detected_ctype,
        )
