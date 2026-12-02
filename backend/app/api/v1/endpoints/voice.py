"""Voice Intelligence API endpoints for HEVIKA AI (Phase 3)."""

import base64
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, File, UploadFile, Form, HTTPException, status, Response
import anyio

from app.api.v1.endpoints.auth import resolve_local_or_authenticated_user
from app.core.logging import get_logger
from app.core.security import enforce_rate_limit, voice_limiter

from app.models.voice import (
    AudioDevicesResponse,
    VoiceSystemStatus,
    STTStatusResponse,
    STTTranscribeRequest,
    STTTranscriptionResponse,
    TTSVoice,
    TTSVoicesResponse,
    TTSRequest,
    TTSResponse,
    WakeWordStatus,
    WakeWordControlRequest,
    WakeWordDetectRequest,
    WakeWordDetectResponse,
    SpeakerStatusResponse,
    SpeakerProfile,
    SpeakerEnrollRequest,
    SpeakerVerifyRequest,
    SpeakerVerifyResponse,
)
from app.services.audio_device_service import AudioDeviceService
from app.services.stt_service import SpeechToTextService
from app.services.tts_service import TextToSpeechService
from app.services.wakeword_service import WakeWordService
from app.services.speaker_service import SpeakerVerificationService
from app.services.voice_pipeline_service import VoicePipelineService
from app.services.assistant_service import AssistantService

logger = get_logger("hevika.api.voice")
router = APIRouter(
    prefix="/voice",
    tags=["Voice Intelligence"],
    dependencies=[Depends(resolve_local_or_authenticated_user)],
)


# --- System Status & Device Discovery ---

@router.get(
    "/status",
    response_model=VoiceSystemStatus,
    summary="Get Complete Voice Intelligence Status",
    description="Returns aggregate status across STT, TTS, Wake-word, and Speaker verification subsystems.",
)
async def get_voice_status() -> VoiceSystemStatus:
    stt_stat = SpeechToTextService.get_status()
    tts_stat = TextToSpeechService.list_voices()
    ww_stat = WakeWordService.get_status()
    spk_stat = SpeakerVerificationService.get_status()
    _, mic_name = AudioDeviceService.get_input_device()

    return VoiceSystemStatus(
        is_ready=True,
        stt_status=stt_stat,
        tts_status=tts_stat,
        wake_word_status=ww_stat,
        speaker_status=spk_stat,
        active_input_device=mic_name,
        microphone_listening=ww_stat.microphone_active,
    )


@router.get(
    "/devices",
    response_model=AudioDevicesResponse,
    summary="List Audio Devices",
    description="Enumerates detected system microphone and playback devices.",
)
async def list_audio_devices() -> AudioDevicesResponse:
    return AudioDeviceService.list_devices()


# --- Speech-to-Text (STT) Endpoints ---

@router.get(
    "/stt/status",
    response_model=STTStatusResponse,
    summary="Get STT Configuration Status",
)
async def get_stt_status() -> STTStatusResponse:
    return SpeechToTextService.get_status()


@router.post(
    "/stt",
    response_model=STTTranscriptionResponse,
    dependencies=[Depends(enforce_rate_limit(voice_limiter, "voice_stt", max_requests=45, window_seconds=60))],
    summary="Transcribe Base64 Audio",
    description="Transcribe audio supplied as base64 payload using faster-whisper without cloud transmission.",
)
async def transcribe_audio_base64(req: STTTranscribeRequest) -> STTTranscriptionResponse:
    try:
        return await anyio.to_thread.run_sync(
            SpeechToTextService.transcribe_base64,
            req.audio_base64,
            req.language,
            req.prompt,
        )
    except ValueError as val_err:
        code = getattr(val_err, "status_code", status.HTTP_400_BAD_REQUEST)
        raise HTTPException(status_code=code, detail=str(val_err))
    except Exception as err:
        logger.error(f"Speech transcription error: {err}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Speech transcription failed due to an internal error.",
        )


@router.post(
    "/stt/upload",
    response_model=STTTranscriptionResponse,
    dependencies=[Depends(enforce_rate_limit(voice_limiter, "voice_stt_upload", max_requests=45, window_seconds=60))],
    summary="Transcribe Audio File Upload",
    description="Accepts standard audio file uploads (WAV, MP3, WebM, OGG, M4A, FLAC) for transcription.",
)
async def transcribe_audio_file(
    file: UploadFile = File(...),
    language: Optional[str] = Form("en"),
    prompt: Optional[str] = Form(None),
) -> STTTranscriptionResponse:
    try:
        content = await file.read()
        return await anyio.to_thread.run_sync(
            SpeechToTextService.transcribe,
            content,
            language,
            prompt,
            file.filename,
            file.content_type,
        )
    except ValueError as val_err:
        code = getattr(val_err, "status_code", status.HTTP_400_BAD_REQUEST)
        raise HTTPException(status_code=code, detail=str(val_err))
    except Exception as err:
        logger.error(f"Speech file transcription error: {err}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Speech transcription failed due to an internal error.",
        )


# --- Text-to-Speech (TTS) Endpoints ---

@router.get(
    "/tts/voices",
    response_model=TTSVoicesResponse,
    summary="List Available TTS Voices",
    description="Lists local neural Piper and Windows SAPI5 system voices.",
)
async def list_tts_voices() -> TTSVoicesResponse:
    return TextToSpeechService.list_voices()


@router.post(
    "/tts",
    response_model=TTSResponse,
    dependencies=[Depends(enforce_rate_limit(voice_limiter, "voice_tts", max_requests=45, window_seconds=60))],
    summary="Synthesize Text to Speech",
    description="Converts text to spoken WAV audio formatted as Base64 payload.",
)
async def synthesize_speech(req: TTSRequest) -> TTSResponse:
    try:
        return await anyio.to_thread.run_sync(
            TextToSpeechService.synthesize,
            req.text,
            req.voice_id,
            req.rate,
            req.volume,
        )
    except ValueError as val_err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(val_err))
    except Exception as err:
        logger.error(f"TTS synthesis error: {err}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="TTS synthesis failed due to an internal error.",
        )


@router.post(
    "/tts/stream",
    dependencies=[Depends(enforce_rate_limit(voice_limiter, "voice_tts_stream", max_requests=45, window_seconds=60))],
    summary="Stream Raw Audio WAV",
    description="Returns raw binary audio stream (audio/wav) for direct browser playback.",
)
async def stream_speech_wav(req: TTSRequest):
    try:
        tts_res = await anyio.to_thread.run_sync(
            TextToSpeechService.synthesize,
            req.text,
            req.voice_id,
            req.rate,
            req.volume,
        )
        raw_wav = base64.b64decode(tts_res.audio_base64)
        return Response(content=raw_wav, media_type="audio/wav")
    except ValueError as val_err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(val_err))
    except Exception as err:
        logger.error(f"TTS stream error: {err}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Audio stream generation failed due to an internal error.",
        )


# --- Wake-Word Detection Endpoints ---

@router.get(
    "/wakeword/status",
    response_model=WakeWordStatus,
    summary="Get Wake-Word Status",
)
async def get_wakeword_status() -> WakeWordStatus:
    return WakeWordService.get_status()


@router.post(
    "/wakeword/control",
    response_model=WakeWordStatus,
    summary="Control Background Wake-Word Listening",
    description="Atomically applies wake-word configuration, releases old stream cleanly, and rolls back on failure.",
)
async def control_wakeword(req: WakeWordControlRequest) -> WakeWordStatus:
    def _on_wake():
        AssistantService.trigger_wake_word(wake_phrase=WakeWordService._wake_phrase)

    ok, msg, status_obj = WakeWordService.apply_configuration(
        enabled=req.enabled,
        active_model=req.active_model,
        wake_phrase=req.wake_phrase,
        custom_model_path=req.custom_model_path,
        threshold=req.threshold,
        device_index=req.device_index,
        on_wake=_on_wake,
        persist=req.persist,
    )
    if not ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg)
    return status_obj


@router.post(
    "/wakeword/import",
    summary="Import & Validate Custom openWakeWord Model (.onnx / .tflite)",
)
async def import_custom_wakeword_model(
    file: UploadFile = File(...),
    wake_phrase: Optional[str] = Form(None),
):
    content = await file.read()
    safe_filename = Path(file.filename or "custom_wakeword.onnx").name
    ok, msg, model_info = WakeWordService.import_custom_model(
        filename=safe_filename,
        file_bytes=content,
        wake_phrase=wake_phrase,
    )
    if not ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg)
    return {"success": True, "message": msg, "model": model_info}


@router.post(
    "/wakeword/reset",
    response_model=WakeWordStatus,
    summary="Reset Wake-Word Settings to Default",
)
async def reset_wakeword_defaults() -> WakeWordStatus:
    return WakeWordService.reset_to_defaults(
        on_wake=lambda: AssistantService.trigger_wake_word(wake_phrase=WakeWordService._wake_phrase)
    )


@router.post(
    "/wakeword/test",
    summary="Verify & Test Active Wake-Word Detector",
)
async def test_wakeword_detector(req: Optional[WakeWordDetectRequest] = None):
    if req and req.audio_pcm_base64:
        return WakeWordService.detect_chunk_base64(req.audio_pcm_base64)
    loaded = WakeWordService.load_model()
    status_obj = WakeWordService.get_status()
    return {
        "success": True,
        "model_loaded": loaded,
        "engine": status_obj.engine,
        "active_model": status_obj.active_model,
        "wake_phrase": status_obj.wake_phrase,
        "microphone_status": status_obj.microphone_status,
        "message": (
            f"Model '{status_obj.active_model}' verified and ready."
            if loaded
            else f"openWakeWord model '{status_obj.active_model}' could not be loaded on this host."
        ),
    }


@router.post(
    "/wakeword/detect",
    response_model=WakeWordDetectResponse,
    summary="Score PCM Audio Chunk for Wake Word",
    description="Receives a 16kHz mono 16-bit PCM chunk from frontend Web Audio API and checks for wake word.",
)
async def detect_wakeword_chunk(req: WakeWordDetectRequest) -> WakeWordDetectResponse:
    try:
        return await anyio.to_thread.run_sync(
            WakeWordService.detect_chunk_base64,
            req.audio_pcm_base64,
        )
    except ValueError as val_err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(val_err))
    except Exception as err:
        logger.error(f"Wake word detection error: {err}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Wake word detection failed due to an internal error.",
        )


# --- Speaker Verification Endpoints ---

@router.get(
    "/speaker/status",
    response_model=SpeakerStatusResponse,
    summary="Get Speaker Verification Status and Research Limitations",
)
async def get_speaker_status() -> SpeakerStatusResponse:
    return SpeakerVerificationService.get_status()


def _decode_base64_payload_with_mime(payload: str) -> tuple[bytes, Optional[str]]:
    """Decode base64 string (with optional data:<mime>;base64, prefix) into bytes and MIME type."""
    detected_ctype: Optional[str] = None
    raw_str = (payload or "").strip()
    if raw_str.startswith("data:") and "," in raw_str:
        header, raw_str = raw_str.split(",", 1)
        if ":" in header:
            detected_ctype = header.split(":", 1)[1].split(";", 1)[0].strip()
    return base64.b64decode(raw_str, validate=True), detected_ctype


@router.post(
    "/speaker/enroll",
    response_model=SpeakerProfile,
    summary="Enroll Voice Biometric Profile",
    description="Explicitly opt-in enrollment for speaker identification.",
)
async def enroll_speaker(req: SpeakerEnrollRequest) -> SpeakerProfile:
    try:
        raw_bytes, ctype = _decode_base64_payload_with_mime(req.audio_base64)
        return await anyio.to_thread.run_sync(
            SpeakerVerificationService.enroll_speaker,
            req.speaker_name,
            raw_bytes,
            ctype,
        )
    except ValueError as val_err:
        code = getattr(val_err, "status_code", status.HTTP_400_BAD_REQUEST)
        raise HTTPException(status_code=code, detail=str(val_err))
    except Exception as err:
        logger.error(f"Speaker enrollment error: {err}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Speaker enrollment failed due to an internal error.",
        )


@router.post(
    "/speaker/verify",
    response_model=SpeakerVerifyResponse,
    summary="Verify Voice Sample Against Enrolled Profile",
)
async def verify_speaker(req: SpeakerVerifyRequest) -> SpeakerVerifyResponse:
    try:
        raw_bytes, ctype = _decode_base64_payload_with_mime(req.audio_base64)
        return await anyio.to_thread.run_sync(
            SpeakerVerificationService.verify_speaker,
            req.profile_id,
            raw_bytes,
            ctype,
        )
    except ValueError as val_err:
        code = getattr(val_err, "status_code", status.HTTP_400_BAD_REQUEST)
        raise HTTPException(status_code=code, detail=str(val_err))
    except Exception as err:
        logger.error(f"Speaker verification error: {err}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Speaker verification failed due to an internal error.",
        )


# --- Full Voice Interaction Pipeline ---

@router.post(
    "/interact",
    dependencies=[Depends(enforce_rate_limit(voice_limiter, "voice_interact", max_requests=30, window_seconds=60))],
    summary="Full Voice Turn Pipeline",
    description="Executes Audio In -> STT -> Ollama AI -> TTS -> Audio Out.",
)
async def execute_voice_turn(
    file: UploadFile = File(...),
    conversation_id: Optional[str] = Form(None),
    model: Optional[str] = Form(None),
    voice_id: Optional[str] = Form(None),
    owner_id: str = Depends(resolve_local_or_authenticated_user),
):
    try:
        audio_content = await file.read()
        return await VoicePipelineService.process_voice_turn(
            audio_bytes=audio_content,
            conversation_id=conversation_id,
            model=model,
            voice_id=voice_id,
            filename=file.filename,
            content_type=file.content_type,
            owner_id=owner_id,
        )
    except ValueError as val_err:
        code = getattr(val_err, "status_code", status.HTTP_400_BAD_REQUEST)
        raise HTTPException(status_code=code, detail=str(val_err))
    except Exception as err:
        logger.error(f"Voice interaction pipeline error: {err}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Voice interaction failed due to an internal error.",
        )
