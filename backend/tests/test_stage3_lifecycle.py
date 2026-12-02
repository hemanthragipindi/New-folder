"""Stage 3 Windows lifecycle & shutdown security regression tests."""

import os
from types import SimpleNamespace
import httpx
import pytest
from httpx import ASGITransport

from app.main import app
from app.services.stt_service import SpeechToTextService


@pytest.mark.asyncio
async def test_internal_sidecar_shutdown_token_and_loopback_enforcement() -> None:
    """H-023: /_internal/shutdown requires matching per-spawn secret token and loopback origin."""
    orig_token = os.environ.get("HEVIKA_SIDECAR_SHUTDOWN_TOKEN")
    os.environ["HEVIKA_SIDECAR_SHUTDOWN_TOKEN"] = "0123456789abcdef0123456789abcdef"
    fake_server = SimpleNamespace(should_exit=False)
    app.state.sidecar_server = fake_server

    try:
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app, client=("127.0.0.1", 50123)),
            base_url="http://127.0.0.1:8000",
        ) as loopback_client:
            # Missing token -> 403
            r_missing = await loopback_client.post("/_internal/shutdown")
            assert r_missing.status_code == 403
            assert fake_server.should_exit is False

            # Wrong token -> 403
            r_wrong = await loopback_client.post(
                "/_internal/shutdown",
                headers={"X-Hevika-Shutdown-Token": "wrongtoken"},
            )
            assert r_wrong.status_code == 403
            assert fake_server.should_exit is False

        # Valid token from non-loopback IP -> 403
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app, client=("192.168.1.44", 50123)),
            base_url="http://127.0.0.1:8000",
        ) as remote_client:
            r_remote = await remote_client.post(
                "/_internal/shutdown",
                headers={"X-Hevika-Shutdown-Token": "0123456789abcdef0123456789abcdef"},
            )
            assert r_remote.status_code == 403
            assert fake_server.should_exit is False

        # Valid token from loopback -> 200 and flags uvicorn server.should_exit
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app, client=("127.0.0.1", 50123)),
            base_url="http://127.0.0.1:8000",
        ) as loopback_client:
            r_ok = await loopback_client.post(
                "/_internal/shutdown",
                headers={"X-Hevika-Shutdown-Token": "0123456789abcdef0123456789abcdef"},
            )
            assert r_ok.status_code == 200
            assert r_ok.json()["status"] == "shutting_down"
            assert fake_server.should_exit is True
    finally:
        if orig_token is None:
            os.environ.pop("HEVIKA_SIDECAR_SHUTDOWN_TOKEN", None)
        else:
            os.environ["HEVIKA_SIDECAR_SHUTDOWN_TOKEN"] = orig_token
        if hasattr(app.state, "sidecar_server"):
            delattr(app.state, "sidecar_server")


def test_whisper_download_root_resolves_writable_path() -> None:
    """H-024: Whisper download root resolves deterministically without read-only crashes."""
    root = SpeechToTextService._resolve_whisper_download_root()
    assert isinstance(root, str)
    assert "whisper" in root.lower()
