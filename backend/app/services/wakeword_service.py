"""Wake-word detection service integrating openWakeWord (ONNX) with privacy-first local controls."""

import base64
import importlib.util
import logging
import os
from pathlib import Path
import re
import shutil
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple
import numpy as np

from app.config import get_settings
from app.db.database import get_connection
from app.models.voice import WakeWordDetectResponse, WakeWordModelInfo, WakeWordStatus

logger = logging.getLogger("hevika.voice.wakeword")

_OWW_SPEC = importlib.util.find_spec("openwakeword")
OPENWAKEWORD_AVAILABLE = _OWW_SPEC is not None
openwakeword = None
OWWModel = None


def _ensure_openwakeword_imported() -> Tuple[Any, Any]:
    """Lazily import openwakeword (avoids cold-boot sklearn/scipy import overhead)."""
    global openwakeword, OWWModel, OPENWAKEWORD_AVAILABLE
    if openwakeword is not None and OWWModel is not None:
        return openwakeword, OWWModel
    import openwakeword as _oww
    from openwakeword.model import Model as _OWWModel
    openwakeword = _oww
    OWWModel = _OWWModel
    OPENWAKEWORD_AVAILABLE = True
    return openwakeword, OWWModel

try:
    import sounddevice as sd
    SOUNDDEVICE_AVAILABLE = True
except Exception as e:
    logger.warning(f"sounddevice could not be loaded: {e}. Hardware microphone stream disabled.")
    sd = None
    SOUNDDEVICE_AVAILABLE = False


# Only expose genuinely backed openWakeWord pre-trained models
BUILTIN_WAKEWORD_MODELS: List[Dict[str, str]] = [
    {
        "id": "hey_jarvis",
        "display_name": "Hey Jarvis (Recommended Default Engine)",
        "phrase": "Hey Jarvis",
        "description": "Pre-trained openWakeWord ONNX neural detector. Supports default local activation out of the box.",
    },
    {
        "id": "alexa",
        "display_name": "Alexa (Pre-trained openWakeWord)",
        "phrase": "Alexa",
        "description": "Pre-trained openWakeWord ONNX detector for the 'Alexa' phrase.",
    },
    {
        "id": "hey_mycroft",
        "display_name": "Hey Mycroft (Pre-trained openWakeWord)",
        "phrase": "Hey Mycroft",
        "description": "Pre-trained openWakeWord ONNX detector for 'Hey Mycroft'.",
    },
    {
        "id": "hey_rhasspy",
        "display_name": "Hey Rhasspy (Pre-trained openWakeWord)",
        "phrase": "Hey Rhasspy",
        "description": "Pre-trained openWakeWord ONNX detector for 'Hey Rhasspy'.",
    },
    {
        "id": "timer",
        "display_name": "Timer (Pre-trained openWakeWord)",
        "phrase": "Timer",
        "description": "Pre-trained openWakeWord ONNX keyword detector.",
    },
    {
        "id": "weather",
        "display_name": "Weather (Pre-trained openWakeWord)",
        "phrase": "Weather",
        "description": "Pre-trained openWakeWord ONNX keyword detector.",
    },
]

CUSTOM_MODELS_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "wakeword_models" / "custom"


class WakeWordService:
    """Manages local openWakeWord models, background mic stream, persistence, and atomic rollback."""

    _lock = threading.RLock()
    _is_listening: bool = False
    _microphone_active: bool = False
    _microphone_status: str = "Standby"
    _microphone_error: Optional[str] = None
    _wake_phrase: str = "Hey HEVIKA"
    _active_model: str = "hey_jarvis"
    _custom_model_path: Optional[str] = None
    _threshold: float = 0.5
    _debounce_seconds: float = 3.0
    _device_index: Optional[int] = None
    _last_trigger_time: float = 0.0
    _last_confidence: float = 0.0
    _oww_model: Optional[Any] = None
    _listen_thread: Optional[threading.Thread] = None
    _stop_event = threading.Event()
    _on_wake_callback: Optional[Callable[[], None]] = None
    _loaded_from_db: bool = False
    _persisted_enabled: bool = False

    _available_models: List[str] = [m["id"] for m in BUILTIN_WAKEWORD_MODELS]

    @classmethod
    def _ensure_loaded_from_db(cls) -> None:
        if cls._loaded_from_db:
            return
        cls._loaded_from_db = True
        try:
            conn = get_connection()
            try:
                row = conn.execute(
                    """
                    SELECT enabled, active_model, wake_phrase, custom_model_path, threshold, device_index
                    FROM wakeword_settings
                    WHERE id = 'primary'
                    """
                ).fetchone()
                if row:
                    cls._persisted_enabled = bool(row["enabled"])
                    cls._active_model = row["active_model"] or "hey_jarvis"
                    cls._wake_phrase = row["wake_phrase"] or "Hey HEVIKA"
                    cls._custom_model_path = row["custom_model_path"]
                    cls._threshold = float(row["threshold"] if row["threshold"] is not None else 0.5)
                    cls._device_index = row["device_index"]
            finally:
                conn.close()
        except Exception as e:
            logger.debug(f"WakeWord persisted config load skipped: {e}")

    @classmethod
    def restore_persisted_state(cls) -> bool:
        """Restore persisted wake-word listening state on desktop backend startup."""
        cls._ensure_loaded_from_db()
        if cls._persisted_enabled and not cls._is_listening:
            return cls.start_listening()
        return cls._is_listening

    @classmethod
    def _save_to_db(cls, enabled: bool) -> None:
        from datetime import datetime, timezone
        now_iso = datetime.now(timezone.utc).isoformat()
        try:
            conn = get_connection()
            try:
                conn.execute(
                    """
                    INSERT INTO wakeword_settings (
                        id, enabled, active_model, wake_phrase, custom_model_path, threshold, device_index, updated_at
                    ) VALUES ('primary', ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (id) DO UPDATE SET
                        enabled = excluded.enabled,
                        active_model = excluded.active_model,
                        wake_phrase = excluded.wake_phrase,
                        custom_model_path = excluded.custom_model_path,
                        threshold = excluded.threshold,
                        device_index = excluded.device_index,
                        updated_at = excluded.updated_at
                    """,
                    (
                        1 if enabled else 0,
                        cls._active_model,
                        cls._wake_phrase,
                        cls._custom_model_path,
                        cls._threshold,
                        cls._device_index,
                        now_iso,
                    ),
                )
                conn.commit()
            finally:
                conn.close()
        except Exception as e:
            logger.warning(f"Failed to persist wakeword settings: {e}")

    @classmethod
    def get_supported_models(cls) -> List[WakeWordModelInfo]:
        """Return only genuinely supported built-in and imported custom openWakeWord models."""
        models: List[WakeWordModelInfo] = []
        model_files: List[str] = []
        if openwakeword is not None:
            try:
                model_files = [os.path.basename(p) for p in openwakeword.get_pretrained_model_paths("onnx")]
            except Exception:
                model_files = []
        elif _OWW_SPEC and _OWW_SPEC.submodule_search_locations:
            models_dir = Path(list(_OWW_SPEC.submodule_search_locations)[0]) / "resources" / "models"
            if models_dir.exists():
                model_files = [f.name for f in models_dir.iterdir() if f.suffix.lower() == ".onnx"]

        for entry in BUILTIN_WAKEWORD_MODELS:
            is_avail = True
            if OPENWAKEWORD_AVAILABLE and model_files:
                is_avail = any(entry["id"] in fname for fname in model_files)
            models.append(
                WakeWordModelInfo(
                    id=entry["id"],
                    display_name=entry["display_name"],
                    phrase=entry["phrase"],
                    is_custom=False,
                    is_available=is_avail,
                    file_path=None,
                    description=entry["description"],
                )
            )

        # Include any imported custom .onnx / .tflite models
        if CUSTOM_MODELS_DIR.exists():
            for f in sorted(CUSTOM_MODELS_DIR.iterdir()):
                if f.suffix.lower() in (".onnx", ".tflite") and f.is_file():
                    stem = f.stem
                    models.append(
                        WakeWordModelInfo(
                            id=f"custom:{stem}",
                            display_name=f"Custom Model: {f.name}",
                            phrase=stem.replace("_", " ").title(),
                            is_custom=True,
                            is_available=True,
                            file_path=str(f),
                            description="User-imported trained openWakeWord neural model.",
                        )
                    )
        return models

    @classmethod
    def get_status(cls) -> WakeWordStatus:
        """Return current wake-word detector status, mic status, and supported models."""
        cls._ensure_loaded_from_db()
        supported = cls.get_supported_models()
        model_ids = [m.id for m in supported if m.is_available] or list(cls._available_models)

        return WakeWordStatus(
            is_active=cls._is_listening,
            wake_phrase=cls._wake_phrase,
            active_model=cls._active_model,
            custom_model_path=cls._custom_model_path,
            threshold=cls._threshold,
            debounce_seconds=cls._debounce_seconds,
            engine="openWakeWord (ONNX)" if OPENWAKEWORD_AVAILABLE else "unavailable-headless",
            microphone_active=cls._microphone_active,
            microphone_status=cls._microphone_status,
            microphone_error=cls._microphone_error,
            device_index=cls._device_index,
            model_loaded=(cls._oww_model is not None),
            last_confidence=round(cls._last_confidence, 3),
            available_models=model_ids,
            supported_models=supported,
        )

    @classmethod
    def _create_oww_model(cls, active_model: str, custom_model_path: Optional[str] = None) -> Any:
        """Instantiate an openWakeWord Model using genuine ONNX/TFLite files."""
        if not OPENWAKEWORD_AVAILABLE:
            raise RuntimeError("openWakeWord runtime is not installed in this environment.")
        _, oww_cls = _ensure_openwakeword_imported()

        target_arg: List[str] = []
        framework = "onnx"

        if active_model.startswith("custom:") or custom_model_path:
            allowed_dir = CUSTOM_MODELS_DIR.resolve()
            model_file: Optional[str] = None
            if custom_model_path:
                candidate_path = Path(custom_model_path).expanduser().resolve()
                if not candidate_path.is_relative_to(allowed_dir):
                    raise ValueError("Security rejection: custom_model_path must reside inside custom wake-word directory.")
                if candidate_path.suffix.lower() not in (".onnx", ".tflite"):
                    raise ValueError("Custom wake-word model must be .onnx or .tflite.")
                model_file = str(candidate_path)
            if not model_file and active_model.startswith("custom:"):
                stem = Path(active_model.split("custom:", 1)[1]).name
                for ext in (".onnx", ".tflite"):
                    candidate = (allowed_dir / f"{stem}{ext}").resolve()
                    if candidate.is_relative_to(allowed_dir) and candidate.exists():
                        model_file = str(candidate)
                        break
            if not model_file or not os.path.exists(model_file):
                raise FileNotFoundError("Custom wake-word model file not found.")
            framework = "tflite" if model_file.lower().endswith(".tflite") else "onnx"
            target_arg = [model_file]
        else:
            valid_builtins = {m["id"] for m in BUILTIN_WAKEWORD_MODELS}
            if active_model not in valid_builtins:
                raise ValueError(
                    f"Unsupported wake-word model '{active_model}'. "
                    f"Supported models: {sorted(valid_builtins)} or an imported custom .onnx/.tflite model."
                )
            target_arg = [active_model]
            framework = "onnx"

        model_instance = oww_cls(wakeword_models=target_arg, inference_framework=framework)
        # Warm-start zero frame test to verify graph execution
        model_instance.predict(np.zeros(1280, dtype=np.int16))
        return model_instance

    @classmethod
    def load_model(cls, force_reload: bool = False) -> bool:
        """Initialize openWakeWord model if available."""
        cls._ensure_loaded_from_db()
        if not OPENWAKEWORD_AVAILABLE:
            logger.info("openWakeWord library not available on this host.")
            cls._oww_model = None
            return False

        if cls._oww_model is not None and not force_reload:
            return True

        try:
            logger.info(f"Loading openWakeWord model '{cls._active_model}'...")
            cls._oww_model = cls._create_oww_model(cls._active_model, cls._custom_model_path)
            logger.info(f"openWakeWord model '{cls._active_model}' loaded and verified.")
            return True
        except Exception as err:
            logger.warning(f"openWakeWord model load error for '{cls._active_model}': {err}")
            cls._oww_model = None
            return False

    @classmethod
    def score_audio_chunk(cls, pcm_16k_mono: np.ndarray) -> Tuple[bool, float, bool]:
        """Score a 16kHz mono audio chunk against the active openWakeWord model."""
        now = time.time()
        is_debounced = (now - cls._last_trigger_time) < cls._debounce_seconds

        if pcm_16k_mono.dtype != np.int16:
            pcm_int16 = np.clip(pcm_16k_mono * 32767.0, -32768, 32767).astype(np.int16)
        else:
            pcm_int16 = pcm_16k_mono

        confidence = 0.0

        if OPENWAKEWORD_AVAILABLE and cls._oww_model is not None and len(pcm_int16) > 0:
            try:
                # Feed in 1280-sample (80ms) frames cleanly for accurate streaming detection
                step = 1280
                for start in range(0, len(pcm_int16), step):
                    frame = pcm_int16[start : start + step]
                    if len(frame) < step:
                        frame = np.pad(frame, (0, step - len(frame)), mode="constant")
                    prediction = cls._oww_model.predict(frame)
                    if prediction:
                        frame_score = float(max(prediction.values()))
                        if frame_score > confidence:
                            confidence = frame_score
            except Exception as err:
                logger.error(f"Error in openWakeWord prediction: {err}")

        cls._last_confidence = confidence
        detected = (confidence >= cls._threshold) and not is_debounced

        if detected:
            cls._last_trigger_time = now
            logger.info(
                f"Wake word triggered! Phrase='{cls._wake_phrase}', Model='{cls._active_model}', Confidence={confidence:.3f}"
            )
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
    def _listen_loop(cls) -> None:
        """Background 16kHz microphone capture loop feeding openWakeWord frames locally."""
        if not SOUNDDEVICE_AVAILABLE or sd is None:
            cls._microphone_active = False
            cls._microphone_status = "Audio driver unavailable"
            return

        stream = None
        try:
            kwargs: Dict[str, Any] = {
                "samplerate": 16000,
                "channels": 1,
                "dtype": "int16",
                "blocksize": 1280,
            }
            if cls._device_index is not None:
                kwargs["device"] = cls._device_index

            stream = sd.InputStream(**kwargs)
            stream.start()
            cls._microphone_active = True
            cls._microphone_error = None
            cls._microphone_status = "Listening (Local Microphone)"
            logger.info("Background wake-word microphone stream started (16kHz mono, 80ms frames).")

            while not cls._stop_event.is_set():
                try:
                    data, overflowed = stream.read(1280)
                    if cls._stop_event.is_set():
                        break
                    if data is not None and len(data) > 0:
                        mono = data[:, 0] if data.ndim > 1 else data
                        cls.score_audio_chunk(mono)
                except Exception as loop_err:
                    if not cls._stop_event.is_set():
                        cls._microphone_error = str(loop_err)
                        logger.warning(f"Wake-word audio read hiccup: {loop_err}")
                    time.sleep(0.1)
        except Exception as open_err:
            cls._microphone_active = False
            cls._microphone_error = str(open_err)
            cls._microphone_status = "Microphone unavailable"
            logger.warning(f"Could not open microphone stream for wake-word detection: {open_err}")
        finally:
            cls._microphone_active = False
            if stream is not None:
                try:
                    stream.stop()
                    stream.close()
                except Exception:
                    pass
            if not cls._is_listening:
                cls._microphone_status = "Standby"
            logger.info("Background wake-word microphone stream released.")

    @classmethod
    def start_listening(
        cls,
        wake_phrase: Optional[str] = None,
        threshold: Optional[float] = None,
        on_wake: Optional[Callable[[], None]] = None,
        active_model: Optional[str] = None,
        custom_model_path: Optional[str] = None,
        device_index: Optional[int] = None,
    ) -> bool:
        """Enable background microphone listening for wake-word."""
        with cls._lock:
            cls._ensure_loaded_from_db()
            if cls._is_listening and active_model is None and custom_model_path is None:
                if wake_phrase:
                    cls._wake_phrase = wake_phrase
                if threshold is not None:
                    cls._threshold = threshold
                if on_wake:
                    cls._on_wake_callback = on_wake
                return True

            if cls._is_listening:
                cls.stop_listening()

            if wake_phrase is not None:
                cls._wake_phrase = wake_phrase
            if active_model is not None:
                cls._active_model = active_model
            if custom_model_path is not None:
                cls._custom_model_path = custom_model_path
            if threshold is not None:
                cls._threshold = threshold
            if device_index is not None:
                cls._device_index = device_index
            if on_wake is not None:
                cls._on_wake_callback = on_wake

            loaded = cls.load_model(force_reload=True)
            if OPENWAKEWORD_AVAILABLE and not loaded:
                cls._is_listening = False
                cls._microphone_active = False
                cls._microphone_status = "Wake-word model load failed"
                return False
            cls._stop_event.clear()
            cls._is_listening = True

            # Launch background microphone listener thread when sounddevice is available
            if SOUNDDEVICE_AVAILABLE and sd is not None:
                try:
                    # Quick check whether any input device exists so headless CI doesn't fail
                    devices = sd.query_devices()
                    has_input = any(d.get("max_input_channels", 0) > 0 for d in devices) if devices else False
                    if has_input:
                        cls._listen_thread = threading.Thread(
                            target=cls._listen_loop,
                            name="hevika-wakeword-mic",
                            daemon=True,
                        )
                        cls._listen_thread.start()
                    else:
                        cls._microphone_active = False
                        cls._microphone_status = "No input microphone detected"
                except Exception as dev_err:
                    cls._microphone_active = False
                    cls._microphone_error = str(dev_err)
                    cls._microphone_status = "Microphone query failed"
            else:
                cls._microphone_status = "Standby (No audio driver)"

            logger.info(
                f"Wake-word listener activated (model='{cls._active_model}', phrase='{cls._wake_phrase}', threshold={cls._threshold})."
            )
            return True

    @classmethod
    def stop_listening(cls) -> bool:
        """Immediately halt microphone background listening and release stream resources."""
        with cls._lock:
            cls._stop_event.set()
            cls._is_listening = False
            cls._on_wake_callback = None
            thread = cls._listen_thread
            cls._listen_thread = None

        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)

        cls._microphone_active = False
        cls._microphone_status = "Standby"
        logger.info("Wake-word background listening deactivated.")
        return True

    @classmethod
    def apply_configuration(
        cls,
        enabled: bool,
        active_model: Optional[str] = None,
        wake_phrase: Optional[str] = None,
        custom_model_path: Optional[str] = None,
        threshold: Optional[float] = None,
        device_index: Optional[int] = None,
        on_wake: Optional[Callable[[], None]] = None,
        persist: bool = True,
    ) -> Tuple[bool, str, WakeWordStatus]:
        """Atomically apply wake-word configuration with full resource release and rollback on error."""
        with cls._lock:
            cls._ensure_loaded_from_db()

            # Snapshot previous working state for rollback
            prev_state = {
                "enabled": cls._is_listening,
                "active_model": cls._active_model,
                "wake_phrase": cls._wake_phrase,
                "custom_model_path": cls._custom_model_path,
                "threshold": cls._threshold,
                "device_index": cls._device_index,
                "on_wake": cls._on_wake_callback,
            }

            target_model = active_model or cls._active_model
            target_phrase = wake_phrase if wake_phrase is not None else cls._wake_phrase
            target_custom = custom_model_path if active_model is None or active_model.startswith("custom:") else None
            if custom_model_path is not None:
                target_custom = custom_model_path
            target_threshold = threshold if threshold is not None else cls._threshold
            target_device = device_index if device_index is not None else cls._device_index
            target_callback = on_wake or cls._on_wake_callback

            try:
                # 1. Validate requested model before touching live stream
                if OPENWAKEWORD_AVAILABLE:
                    cls._create_oww_model(target_model, target_custom)

                # 2 & 3. Stop current listener & release microphone resources
                cls.stop_listening()

                # 4. Update & load new model
                cls._active_model = target_model
                cls._wake_phrase = target_phrase
                cls._custom_model_path = target_custom
                cls._threshold = target_threshold
                cls._device_index = target_device
                cls._oww_model = None

                if enabled:
                    # 5 & 6. Restart listening & verify initialization
                    started = cls.start_listening(
                        wake_phrase=target_phrase,
                        threshold=target_threshold,
                        on_wake=target_callback,
                        active_model=target_model,
                        custom_model_path=target_custom,
                        device_index=target_device,
                    )
                    if not started:
                        raise RuntimeError("Failed to start wake-word listener after model switch.")
                else:
                    if OPENWAKEWORD_AVAILABLE:
                        cls.load_model(force_reload=True)

                if persist:
                    cls._persisted_enabled = enabled
                    cls._save_to_db(enabled)

                return True, f"Applied wake-word configuration ('{target_model}').", cls.get_status()

            except Exception as err:
                # 7. Rollback to previous configuration cleanly
                logger.error(f"Wake-word configuration failed ({err}). Rolling back to '{prev_state['active_model']}'.")
                cls.stop_listening()
                cls._active_model = prev_state["active_model"]
                cls._wake_phrase = prev_state["wake_phrase"]
                cls._custom_model_path = prev_state["custom_model_path"]
                cls._threshold = prev_state["threshold"]
                cls._device_index = prev_state["device_index"]
                cls._oww_model = None
                if prev_state["enabled"]:
                    cls.start_listening(on_wake=prev_state["on_wake"])
                return False, f"Failed to load model '{target_model}': {err}. Restored previous configuration.", cls.get_status()

    @classmethod
    def import_custom_model(
        cls,
        filename: str,
        file_bytes: bytes,
        wake_phrase: Optional[str] = None,
    ) -> Tuple[bool, str, Optional[WakeWordModelInfo]]:
        """Validate and import a user-supplied trained .onnx or .tflite wake-word model."""
        safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", os.path.basename(filename))
        ext = os.path.splitext(safe_name)[1].lower()
        if ext not in (".onnx", ".tflite"):
            return False, "Custom wake-word models must be trained .onnx or .tflite files.", None
        if len(file_bytes) < 1024 or len(file_bytes) > 50 * 1024 * 1024:
            return False, "Model file size must be between 1 KB and 50 MB.", None

        CUSTOM_MODELS_DIR.mkdir(parents=True, exist_ok=True)
        dest_path = CUSTOM_MODELS_DIR / safe_name
        temp_path = CUSTOM_MODELS_DIR / f".tmp_{safe_name}"

        try:
            temp_path.write_bytes(file_bytes)
            if OPENWAKEWORD_AVAILABLE:
                # Validate that openWakeWord actually loads and runs inference on this model file
                test_model = cls._create_oww_model(f"custom:{Path(safe_name).stem}", str(temp_path))
                del test_model

            shutil.move(str(temp_path), str(dest_path))
            stem = Path(safe_name).stem
            phrase = (wake_phrase or stem.replace("_", " ").title()).strip()
            info = WakeWordModelInfo(
                id=f"custom:{stem}",
                display_name=f"Custom Model: {safe_name}",
                phrase=phrase,
                is_custom=True,
                is_available=True,
                file_path=str(dest_path),
                description="User-imported trained openWakeWord neural model.",
            )
            logger.info(f"Imported and verified custom wake-word model: {dest_path}")
            return True, f"Custom model '{safe_name}' validated and imported.", info
        except Exception as err:
            if temp_path.exists():
                temp_path.unlink(missing_ok=True)
            return False, f"Custom model validation failed: {err}", None

    @classmethod
    def reset_to_defaults(cls, on_wake: Optional[Callable[[], None]] = None) -> WakeWordStatus:
        """Reset wake-word settings back to factory defaults."""
        _, _, status_obj = cls.apply_configuration(
            enabled=cls._is_listening,
            active_model="hey_jarvis",
            wake_phrase="Hey HEVIKA",
            custom_model_path=None,
            threshold=0.5,
            device_index=None,
            on_wake=on_wake,
            persist=True,
        )
        return status_obj
