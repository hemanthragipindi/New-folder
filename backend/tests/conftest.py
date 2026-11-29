"""Pytest fixtures for HEVIKA AI backend tests."""

from typing import AsyncGenerator
import pytest
import httpx

from app.db.database import init_db
from app.main import app


@pytest.fixture(scope="session", autouse=True)
def setup_test_db() -> None:
    """Initialize test database tables before running any tests."""
    init_db()


try:
    import pytest_asyncio

    @pytest_asyncio.fixture
    async def async_client() -> AsyncGenerator[httpx.AsyncClient, None]:
        """Fixture providing an async httpx test client."""
        transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 50000))
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            yield client
except ImportError:
    pass
