"""Pytest fixtures for HEVIKA AI backend tests."""

import atexit
import os
import shutil
import tempfile
from typing import AsyncGenerator
import pytest
import httpx

# Force isolated local SQLite and temp log path during test runs so tests never touch production Neon DB or tracked logs
if os.environ.get("HEVIKA_TEST_USE_CLOUD_DB") != "1":
    os.environ["DATABASE_URL"] = ""
    _test_db_dir = tempfile.mkdtemp(prefix="hevika_pytest_")
    os.environ["SQLITE_DB_PATH"] = os.path.join(_test_db_dir, "test_hevika.db")
    os.environ["LOG_FILE_PATH"] = os.path.join(_test_db_dir, "test_hevika.log")
    os.environ["CLOUD_MODE"] = "false"
    os.environ["ENVIRONMENT"] = "development"
    os.environ["ALLOWED_ORIGINS"] = '["http://localhost:5173","http://127.0.0.1:5173","http://tauri.localhost","https://tauri.localhost","tauri://localhost","http://localhost:8000","http://127.0.0.1:8000"]'
    atexit.register(lambda: shutil.rmtree(_test_db_dir, ignore_errors=True))

from app.config import get_settings

_settings = get_settings()
if os.environ.get("HEVIKA_TEST_USE_CLOUD_DB") != "1":
    _settings.DATABASE_URL = None
    _settings.SQLITE_DB_PATH = os.environ["SQLITE_DB_PATH"]
    _settings.LOG_FILE_PATH = os.environ["LOG_FILE_PATH"]
    _settings.CLOUD_MODE = False
    _settings.ENVIRONMENT = "development"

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
