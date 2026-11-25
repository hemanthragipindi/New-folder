"""API v1 Router aggregation."""

from fastapi import APIRouter
from app.api.v1.endpoints import ai, assistant, info

api_router = APIRouter()
api_router.include_router(info.router, tags=["System Info"])
api_router.include_router(assistant.router, tags=["Floating Assistant"])
api_router.include_router(ai.router, tags=["AI Intelligence"])
