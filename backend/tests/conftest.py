"""Pytest fixtures for HEVIKA AI backend tests."""

from typing import AsyncGenerator
import pytest
import pytest_asyncio
import httpx

from app.main import app


@pytest_asyncio.fixture
async def async_client() -> AsyncGenerator[httpx.AsyncClient, None]:
    """Fixture providing an async httpx test client."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
        yield client
