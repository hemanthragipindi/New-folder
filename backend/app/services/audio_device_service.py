"""Audio device discovery and management service for HEVIKA AI."""

from typing import List, Optional, Tuple
import logging
from app.models.voice import AudioDevice, AudioDevicesResponse

logger = logging.getLogger("hevika.voice.device")

try:
    import sounddevice as sd
    SOUNDDEVICE_AVAILABLE = True
except Exception as e:
    logger.warning(f"sounddevice library could not be loaded: {e}. Falling back to virtual device stubs.")
    sd = None
    SOUNDDEVICE_AVAILABLE = False


class AudioDeviceService:
    """Service to discover and query system microphones and playback devices."""

    @classmethod
    def list_devices(cls) -> AudioDevicesResponse:
        """Query available system audio devices safely."""
        devices: List[AudioDevice] = []
        default_input_id: Optional[int] = None
        default_output_id: Optional[int] = None

        if SOUNDDEVICE_AVAILABLE and sd is not None:
            try:
                device_list = sd.query_devices()
                default_tuple = sd.default.device  # (input_idx, output_idx)
                default_input_id = int(default_tuple[0]) if default_tuple[0] is not None and default_tuple[0] >= 0 else None
                default_output_id = int(default_tuple[1]) if default_tuple[1] is not None and default_tuple[1] >= 0 else None

                for idx, dev in enumerate(device_list):
                    max_in = dev.get("max_input_channels", 0)
                    max_out = dev.get("max_output_channels", 0)
                    is_in = max_in > 0
                    is_out = max_out > 0
                    is_def = (idx == default_input_id) or (idx == default_output_id)

                    devices.append(
                        AudioDevice(
                            id=idx,
                            name=str(dev.get("name", f"Audio Device {idx}")),
                            channels=max_in if is_in else max_out,
                            is_input=is_in,
                            is_output=is_out,
                            is_default=is_def,
                            default_sample_rate=float(dev.get("default_samplerate", 16000.0)),
                        )
                    )
            except Exception as err:
                logger.error(f"Error querying physical audio devices: {err}")

        # If no physical devices or headless environment, provide safe virtual fallback stubs
        if not devices:
            devices = [
                AudioDevice(
                    id=0,
                    name="Default System Microphone (Virtual)",
                    channels=1,
                    is_input=True,
                    is_output=False,
                    is_default=True,
                    default_sample_rate=16000.0,
                ),
                AudioDevice(
                    id=1,
                    name="Default System Speakers (Virtual)",
                    channels=2,
                    is_input=False,
                    is_output=True,
                    is_default=True,
                    default_sample_rate=48000.0,
                ),
            ]
            default_input_id = 0
            default_output_id = 1

        return AudioDevicesResponse(
            devices=devices,
            default_input_device_id=default_input_id,
            default_output_device_id=default_output_id,
            device_count=len(devices),
        )

    @classmethod
    def get_input_device(cls, device_id: Optional[int] = None) -> Tuple[Optional[int], str]:
        """Validate or return default microphone device id and name."""
        all_devs = cls.list_devices()
        if device_id is not None:
            for dev in all_devs.devices:
                if dev.id == device_id and dev.is_input:
                    return dev.id, dev.name
        return all_devs.default_input_device_id, "Default Microphone"
