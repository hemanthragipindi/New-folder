"""Speaker verification service evaluating acoustic biometric authentication."""

import os
import json
from pathlib import Path
import re
import time
import base64
import hashlib
import logging
from typing import List, Optional, Tuple, Dict, Any
import numpy as np

from app.config import get_settings
from app.models.voice import (
    SpeakerProfile,
    SpeakerStatusResponse,
    SpeakerEnrollRequest,
    SpeakerVerifyResponse,
)

logger = logging.getLogger("hevika.voice.speaker")


class SpeakerVerificationService:
    """Manages opt-in biometric speaker enrollment, profile storage, and verification."""

    @classmethod
    def _get_profiles_dir(cls) -> str:
        settings = get_settings()
        os.makedirs(settings.SPEAKER_PROFILES_DIR, exist_ok=True)
        return settings.SPEAKER_PROFILES_DIR

    @classmethod
    def get_status(cls) -> SpeakerStatusResponse:
        """Return the current speaker verification status and research evaluation."""
        settings = get_settings()
        profiles = cls.list_profiles()
        active = profiles[0] if profiles else None

        evaluation_text = (
            "Speaker verification evaluated via local acoustic feature embeddings. "
            "IMPORTANT LIMITATION: Biometric voice matching is subject to False Acceptance "
            "(e.g., impersonators, family members with similar acoustic timbre) and False "
            "Rejection (e.g., laryngitis, background noise, microphone distance). "
            "Under HEVIKA's security model, speaker verification is strictly OPT-IN and used "
            "for personal convenience only. It MUST NEVER be used as sufficient authorization "
            "for irreversible, administrative, or system-altering actions."
        )

        return SpeakerStatusResponse(
            enabled=settings.SPEAKER_VERIFICATION_ENABLED,
            enrolled_profiles_count=len(profiles),
            active_profile=active,
            technology="Local Acoustic Spectrogram Cosine Embedding",
            research_evaluation=evaluation_text,
            profiles=profiles,
        )

    @classmethod
    def list_profiles(cls) -> List[SpeakerProfile]:
        """List all enrolled speaker biometric profiles."""
        pdir = cls._get_profiles_dir()
        profiles: List[SpeakerProfile] = []
        try:
            for fname in os.listdir(pdir):
                if fname.endswith(".json"):
                    fpath = os.path.join(pdir, fname)
                    with open(fpath, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        profiles.append(
                            SpeakerProfile(
                                profile_id=data["profile_id"],
                                speaker_name=data["speaker_name"],
                                enrolled_at=data["enrolled_at"],
                                samples_count=data.get("samples_count", 1),
                                is_active=data.get("is_active", True),
                            )
                        )
        except Exception as err:
            logger.error(f"Error listing speaker profiles: {err}")
        return profiles

    @classmethod
    def _extract_acoustic_fingerprint(
        cls,
        audio_bytes: bytes,
        filename: Optional[str] = None,
        content_type: Optional[str] = None,
    ) -> np.ndarray:
        """Extract a normalized acoustic fingerprint vector (spectral centroid, energy bands) from audio."""
        from app.services.stt_service import SpeechToTextService

        data, _ = SpeechToTextService.decode_audio_bytes(
            audio_bytes, filename=filename, content_type=content_type
        )

        if len(data) < 512:
            data = np.pad(data, (0, 512 - len(data)))

        # Compute FFT frequency spectrum across initial speech window (max 2 seconds)
        window = data[:32000] if len(data) > 32000 else data
        fft_vals = np.abs(np.fft.rfft(window))
        # Group into 32 frequency bins
        bin_size = max(1, len(fft_vals) // 32)
        fingerprint = np.array([np.mean(fft_vals[i*bin_size : (i+1)*bin_size]) for i in range(32)])
        norm = np.linalg.norm(fingerprint)
        if norm > 0:
            fingerprint = fingerprint / norm
        return fingerprint

    @classmethod
    def enroll_speaker(
        cls,
        speaker_name: str,
        audio_bytes: bytes,
        content_type: Optional[str] = None,
    ) -> SpeakerProfile:
        """Enroll an authorized user with explicit consent."""
        if not audio_bytes or len(audio_bytes) < 500:
            raise ValueError("Audio sample too short for reliable acoustic enrollment.")

        pdir = cls._get_profiles_dir()
        profile_id = f"spk_{hashlib.sha256(speaker_name.encode()).hexdigest()[:10]}"
        fingerprint = cls._extract_acoustic_fingerprint(audio_bytes, content_type=content_type)

        profile_data = {
            "profile_id": profile_id,
            "speaker_name": speaker_name,
            "enrolled_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "samples_count": 1,
            "is_active": True,
            "embedding": fingerprint.tolist(),
        }

        fpath = os.path.join(pdir, f"{profile_id}.json")
        with open(fpath, "w", encoding="utf-8") as f:
            json.dump(profile_data, f, indent=2)

        logger.info(f"Enrolled speaker profile '{profile_id}' for '{speaker_name}'.")

        return SpeakerProfile(
            profile_id=profile_id,
            speaker_name=speaker_name,
            enrolled_at=profile_data["enrolled_at"],
            samples_count=1,
            is_active=True,
        )

    @classmethod
    def verify_speaker(
        cls,
        profile_id: str,
        audio_bytes: bytes,
        content_type: Optional[str] = None,
    ) -> SpeakerVerifyResponse:
        """Verify an audio utterance against an enrolled voice profile."""
        clean_id = (profile_id or "").strip()
        if not re.match(r"^[a-zA-Z0-9_-]{1,64}$", clean_id):
            raise ValueError("Invalid speaker profile identifier.")

        pdir = Path(cls._get_profiles_dir()).resolve()
        fpath = (pdir / f"{clean_id}.json").resolve()
        if not fpath.is_relative_to(pdir) or not fpath.exists():
            raise ValueError(f"Speaker profile '{clean_id}' not found.")

        with open(fpath, "r", encoding="utf-8") as f:
            profile_data = json.load(f)

        enrolled_embedding = np.array(profile_data["embedding"])
        sample_embedding = cls._extract_acoustic_fingerprint(audio_bytes, content_type=content_type)

        # Compute cosine similarity
        dot_product = np.dot(enrolled_embedding, sample_embedding)
        norm_a = np.linalg.norm(enrolled_embedding)
        norm_b = np.linalg.norm(sample_embedding)
        similarity = float(dot_product / (norm_a * norm_b)) if (norm_a > 0 and norm_b > 0) else 0.0

        settings = get_settings()
        threshold = settings.SPEAKER_SIMILARITY_THRESHOLD
        matched = bool(similarity >= threshold)

        return SpeakerVerifyResponse(
            matched=matched,
            similarity_score=round(similarity, 3),
            threshold=threshold,
            speaker_name=profile_data["speaker_name"] if matched else None,
            verification_method="Acoustic Spectral Cosine Similarity",
            notice="Biometric voice verification is advisory only. Sensitive actions require explicit UI confirmation.",
        )
