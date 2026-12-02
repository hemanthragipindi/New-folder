"""API v1 Router aggregation."""

from fastapi import APIRouter
from app.api.v1.endpoints import (
    access_codes,
    admin,
    ai,
    assistant,
    auth,
    info,
    performance,
    personal_intelligence,
    system_intelligence,
    updates,
    voice,
    workflows,
    cross_device,
)

api_router = APIRouter()
api_router.include_router(info.router, tags=["System Info"])
api_router.include_router(auth.router, tags=["Account & Devices"])
api_router.include_router(admin.router, tags=["Admin Portal"])
api_router.include_router(access_codes.router, tags=["Access Codes & Entitlements"])
api_router.include_router(updates.router, tags=["Updates & Releases"])
api_router.include_router(assistant.router, tags=["Floating Assistant"])
api_router.include_router(ai.router, tags=["AI Intelligence"])
api_router.include_router(voice.router, tags=["Voice Intelligence"])
api_router.include_router(system_intelligence.router, tags=["System Intelligence"])
api_router.include_router(personal_intelligence.router, tags=["Personal Intelligence"])
api_router.include_router(workflows.router, tags=["Autonomous Workflows"])
api_router.include_router(performance.router, tags=["Performance & Hardware"])
api_router.include_router(cross_device.router, tags=["Cross-Device Ecosystem"])
