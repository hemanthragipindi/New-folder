"""Comprehensive verification probe for all HEVIKA AI endpoints across Phase 1 and Phase 2."""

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
        print("=== HEVIKA AI ENDPOINT VERIFICATION ===\n")

        # 1. GET /
        r_root = await client.get("/")
        assert r_root.status_code == 200
        print(f"[OK] GET / -> Status {r_root.status_code} | Product: {r_root.json().get('product')}")

        # 2. GET /health
        r_health = await client.get("/health")
        assert r_health.status_code == 200
        print(f"[OK] GET /health -> Status {r_health.status_code} | Server: {r_health.json().get('status')}")

        # 3. GET /api/v1/info
        r_info = await client.get("/api/v1/info")
        assert r_info.status_code == 200
        print(f"[OK] GET /api/v1/info -> Status {r_info.status_code} | Version: {r_info.json().get('version')}")

        # 4. GET /api/v1/assistant/state
        r_ast = await client.get("/api/v1/assistant/state")
        assert r_ast.status_code == 200
        print(f"[OK] GET /api/v1/assistant/state -> Status {r_ast.status_code} | State: {r_ast.json().get('state')}")

        # 5. POST /api/v1/assistant/wake
        r_wake = await client.post("/api/v1/assistant/wake")
        assert r_wake.status_code == 200
        print(f"[OK] POST /api/v1/assistant/wake -> Status {r_wake.status_code} | State: {r_wake.json().get('state')}")

        # 6. POST /api/v1/assistant/dismiss
        r_dismiss = await client.post("/api/v1/assistant/dismiss")
        assert r_dismiss.status_code == 200
        print(f"[OK] POST /api/v1/assistant/dismiss -> Status {r_dismiss.status_code} | State: {r_dismiss.json().get('state')}")

        # === Phase 2: Local AI Endpoints ===
        # 7. GET /api/v1/ai/status
        r_aistat = await client.get("/api/v1/ai/status")
        assert r_aistat.status_code == 200
        stat_data = r_aistat.json()
        print(f"[OK] GET /api/v1/ai/status -> Status 200 | Ollama Connected: {stat_data.get('is_connected')} | Model: {stat_data.get('selected_model')}")

        # 8. GET /api/v1/ai/models
        r_models = await client.get("/api/v1/ai/models")
        assert r_models.status_code == 200
        print(f"[OK] GET /api/v1/ai/models -> Status 200 | Locally Discovered Models: {r_models.json().get('count')}")

        # 9. POST /api/v1/ai/conversations
        r_conv_create = await client.post(
            "/api/v1/ai/conversations",
            json={"title": "Verification Probe Conversation", "model": "llama3.2:latest"},
        )
        assert r_conv_create.status_code == 201
        conv_id = r_conv_create.json().get("id")
        print(f"[OK] POST /api/v1/ai/conversations -> Status 201 | Created Thread: {conv_id}")

        # 10. GET /api/v1/ai/conversations
        r_conv_list = await client.get("/api/v1/ai/conversations")
        assert r_conv_list.status_code == 200
        print(f"[OK] GET /api/v1/ai/conversations -> Status 200 | Total Threads: {len(r_conv_list.json())}")

        # 11. GET /api/v1/ai/conversations/{id}
        r_conv_get = await client.get(f"/api/v1/ai/conversations/{conv_id}")
        assert r_conv_get.status_code == 200
        print(f"[OK] GET /api/v1/ai/conversations/{conv_id} -> Status 200 | Messages: {len(r_conv_get.json().get('messages'))}")

        # 12. DELETE /api/v1/ai/conversations/{id}
        r_conv_del = await client.delete(f"/api/v1/ai/conversations/{conv_id}")
        assert r_conv_del.status_code == 200
        print(f"[OK] DELETE /api/v1/ai/conversations/{conv_id} -> Status 200 | Success: {r_conv_del.json().get('success')}")

    print("\nALL 12 API ENDPOINTS (Phase 1 Foundation + Phase 2 Local AI) VERIFIED SUCCESSFULLY!")


if __name__ == "__main__":
    asyncio.run(verify())
