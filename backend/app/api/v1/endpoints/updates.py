"""Release manifest and secure update verification endpoints for HEVIKA AI clients."""

import json
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from fastapi import APIRouter, Query

router = APIRouter(prefix="/updates", tags=["Updates & Releases"])

MANIFEST_PATH = Path(__file__).resolve().parent.parent.parent / "core" / "release_manifest.json"


def _parse_version(version_str: str) -> Tuple[int, ...]:
    cleaned = version_str.strip().lstrip("vV").split("-")[0]
    parts = []
    for seg in cleaned.split("."):
        try:
            parts.append(int(seg))
        except ValueError:
            parts.append(0)
    return tuple(parts)


def _load_manifest() -> Dict[str, Any]:
    if MANIFEST_PATH.exists():
        try:
            return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "product": "HEVIKA AI",
        "portal_url": "https://ai.hevikafunds.in",
        "api_url": "https://hevika-ai.onrender.com",
        "windows": {
            "version": "0.4.0",
            "filename": "HEVIKA AI_0.4.0_x64-setup.exe",
            "size_bytes": 0,
            "sha256": None,
            "download_url": None,
            "verified": False,
            "signed": False,
            "release_notes": [
                "Cloud-powered Groq AI (openai/gpt-oss-120b + backup 20b) via Render",
                "Bundled local Windows agent with invisible lifecycle management",
                "Siri-style floating voice orb and configurable openWakeWord listener",
            ],
        },
        "android": {
            "version": "0.5.0",
            "filename": "hevika-ai-companion-v0.5.0-release.apk",
            "size_bytes": 0,
            "sha256": None,
            "download_url": None,
            "verified": False,
            "signed": True,
            "release_notes": [
                "Direct HTTPS connectivity to hevika-ai.onrender.com",
                "Android Keystore-backed SecureStore credential protection",
                "Cloud chat, workflow approvals, and device pairing",
            ],
        },
    }


@router.get("/manifest", summary="Get Official Release Manifest & Verified Checksums")
async def get_release_manifest() -> Dict[str, Any]:
    return {"success": True, "manifest": _load_manifest()}


@router.get("/check", summary="Check for Application Updates")
async def check_for_updates(
    platform: str = Query("windows", pattern="^(windows|android)$"),
    current_version: Optional[str] = Query(None),
) -> Dict[str, Any]:
    manifest = _load_manifest()
    target = manifest.get(platform, {})
    latest_version = target.get("version", "0.0.0")

    update_available = False
    if current_version and latest_version:
        update_available = _parse_version(latest_version) > _parse_version(current_version)

    return {
        "success": True,
        "platform": platform,
        "current_version": current_version,
        "latest_version": latest_version,
        "update_available": update_available,
        "verified": bool(target.get("verified", False)),
        "signed": bool(target.get("signed", False)),
        "filename": target.get("filename"),
        "size_bytes": target.get("size_bytes", 0),
        "sha256": target.get("sha256"),
        "download_url": target.get("download_url") if target.get("verified") else None,
        "portal_url": manifest.get("portal_url", "https://ai.hevikafunds.in"),
        "release_notes": target.get("release_notes", []),
        "requires_user_confirmation": True,
        "preserves_app_data": True,
    }
