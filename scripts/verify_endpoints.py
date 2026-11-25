"""Script to verify all required HEVIKA AI API endpoints including Floating Assistant."""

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

        # 4. GET /api/v1/assistant/state
        r_ast = await client.get("/api/v1/assistant/state")
        assert r_ast.status_code == 200, f"Expected 200, got {r_ast.status_code}"
        print(f"[OK] GET /api/v1/assistant/state -> Status {r_ast.status_code} | Assistant State: {r_ast.json().get('state')}")

        # 5. POST /api/v1/assistant/wake ("Hey HEVIKA")
        r_wake = await client.post("/api/v1/assistant/wake")
        assert r_wake.status_code == 200, f"Expected 200, got {r_wake.status_code}"
        assert r_wake.json().get("state") == "listening"
        print(f"[OK] POST /api/v1/assistant/wake -> Status {r_wake.status_code} | New State: {r_wake.json().get('state')}")

        # 6. POST /api/v1/assistant/dismiss
        r_dismiss = await client.post("/api/v1/assistant/dismiss")
        assert r_dismiss.status_code == 200, f"Expected 200, got {r_dismiss.status_code}"
        assert r_dismiss.json().get("state") == "idle"
        print(f"[OK] POST /api/v1/assistant/dismiss -> Status {r_dismiss.status_code} | New State: {r_dismiss.json().get('state')}")

    print("\nAll HEVIKA AI API endpoints (Core & Floating Assistant) successfully verified!")


if __name__ == "__main__":
    asyncio.run(verify())
