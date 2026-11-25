"""Script to verify all three required HEVIKA AI API endpoints."""

import asyncio
import sys
from pathlib import Path

# Add backend directory to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import httpx
from app.main import app


async def verify() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
        # 1. GET /
        r_root = await client.get("/")
        assert r_root.status_code == 200, f"Expected 200, got {r_root.status_code}"
        print(f"[OK] GET / -> Status {r_root.status_code} | Product: {r_root.json().get('product')}")

        # 2. GET /health
        r_health = await client.get("/health")
        assert r_health.status_code == 200, f"Expected 200, got {r_health.status_code}"
        print(f"[OK] GET /health -> Status {r_health.status_code} | Server Status: {r_health.json().get('status')}")

        # 3. GET /api/v1/info
        r_info = await client.get("/api/v1/info")
        assert r_info.status_code == 200, f"Expected 200, got {r_info.status_code}"
        print(f"[OK] GET /api/v1/info -> Status {r_info.status_code} | Platform: {r_info.json().get('platform')}")

    print("\nAll 3 required endpoints successfully verified!")


if __name__ == "__main__":
    asyncio.run(verify())
