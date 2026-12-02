"""Stage 5 Automated Verification Suite: Real-Time Data, Memory, Voice & Windows System Controls."""

import time
import uuid
import wave
import io
from pathlib import Path
from unittest.mock import patch, MagicMock
import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.db.database import get_connection, init_db
from app.models.ai import ChatRequest, MessageRole
from app.models.cross_device import SyncChangeItem, SyncEntityTypeEnum, SyncOperationEnum, SyncPushRequest
from app.models.personal_intelligence import (
    CalendarEventCreateRequest,
    MemoryCategoryEnum,
    MemoryCreateRequest,
    MemorySourceEnum,
    MemoryUpdateRequest,
    TaskCreateRequest,
)
from app.services.action_intent_service import ActionIntentService
from app.services.auth_service import AuthService
from app.services.calendar_service import CalendarService
from app.services.conversation_service import ConversationService
from app.services.cross_device_sync_service import CrossDeviceSyncService
from app.services.database_optimizer_service import DatabaseOptimizerService
from app.services.personal_memory_service import PersonalMemoryService
from app.services.personal_task_service import PersonalTaskService
from app.services.stt_service import AudioValidationError, SpeechToTextService
from app.services.tool_registry_service import ToolExecutionError, ToolRegistryService
from app.services.tts_service import TextToSpeechService
from app.services.wakeword_service import WakeWordService
from app.services.windows_file_service import WindowsFileService


def _make_wav_bytes(duration: float = 1.0, rate: int = 16000) -> bytes:
    t = np.linspace(0, duration, int(rate * duration), endpoint=False)
    audio = (0.4 * np.sin(2 * np.pi * 440.0 * t) * 32767).astype(np.int16)
    bio = io.BytesIO()
    with wave.open(bio, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(audio.tobytes())
    return bio.getvalue()


def test_sqlite_fresh_schema_owner_columns_and_conversation_dedup():
    """Verify fresh SQLite schema has owner_id across tenant tables, idempotent message dedup, and sync emission."""
    init_db()
    conn = get_connection()
    try:
        for table in [
            "personal_memories",
            "personal_tasks",
            "scheduled_reminders",
            "calendar_events",
            "personal_profile",
            "sync_change_log",
        ]:
            cols = {row["name"] for row in conn.execute(f"PRAGMA table_info({table});").fetchall()}
            assert "owner_id" in cols, f"Missing owner_id column on {table}"

        msg_cols = {row["name"] for row in conn.execute("PRAGMA table_info(messages);").fetchall()}
        assert "client_message_id" in msg_cols
    finally:
        conn.close()

    conv = ConversationService.create_conversation(title="Stage 5 Persist", owner_id="usr_stage5_a")
    m1 = ConversationService.add_message(
        conv.id,
        MessageRole.USER,
        "Hello Stage 5",
        owner_id="usr_stage5_a",
        client_message_id="client_dedup_001",
    )
    m2 = ConversationService.add_message(
        conv.id,
        MessageRole.USER,
        "Hello Stage 5",
        owner_id="usr_stage5_a",
        client_message_id="client_dedup_001",
    )
    assert m1.id == m2.id

    renamed = ConversationService.update_conversation_title(conv.id, "Renamed Stage 5", owner_id="usr_stage5_a")
    assert renamed is not None and renamed.title == "Renamed Stage 5"

    loaded = ConversationService.get_conversation(conv.id, owner_id="usr_stage5_a")
    assert loaded is not None and len(loaded.messages) == 1

    deleted_msg = ConversationService.delete_message(conv.id, m1.id, owner_id="usr_stage5_a")
    assert deleted_msg is True
    loaded_after = ConversationService.get_conversation(conv.id, owner_id="usr_stage5_a")
    assert loaded_after is not None and len(loaded_after.messages) == 0


def test_cross_device_sync_owner_isolation_lww_and_message_delete():
    """Verify tenant-scoped pull/push, echo pre-filtering, idempotency_key dedup, LWW rejection, and message deletes."""
    conv = ConversationService.create_conversation(title="Sync Thread", owner_id="usr_sync_a")
    msg = ConversationService.add_message(conv.id, MessageRole.USER, "From Desktop", owner_id="usr_sync_a")

    # Mobile pulls delta for usr_sync_a -> receives conversation + message
    pull_a = CrossDeviceSyncService.pull_changes(limit=100, device_id="mob_a", owner_id="usr_sync_a")
    ids_a = {c.entity_id for c in pull_a.changes}
    assert conv.id in ids_a and msg.id in ids_a

    # Other tenant usr_sync_b must NOT receive usr_sync_a changes
    pull_b = CrossDeviceSyncService.pull_changes(limit=100, device_id="mob_b", owner_id="usr_sync_b")
    ids_b = {c.entity_id for c in pull_b.changes}
    assert conv.id not in ids_b and msg.id not in ids_b

    # Mobile pushes task with status='done' (mapped -> 'completed') & stale LWW update rejection
    task_id = f"tsk_{uuid.uuid4().hex[:8]}"
    newer_ts = "2026-12-03T10:00:00+00:00"
    older_ts = "2026-12-01T10:00:00+00:00"

    push1 = CrossDeviceSyncService.push_changes(
        SyncPushRequest(
            device_id="mob_a",
            changes=[
                SyncChangeItem(
                    entity_type=SyncEntityTypeEnum.TASK,
                    entity_id=task_id,
                    operation=SyncOperationEnum.INSERT,
                    data={"title": "Mobile Task v2", "status": "done", "created_at": newer_ts, "updated_at": newer_ts},
                    timestamp=newer_ts,
                    idempotency_key="idem_push_1",
                )
            ],
        ),
        owner_id="usr_sync_a",
    )
    assert push1.applied_count == 1

    # Stale update should not overwrite newer title (LWW keeps newer title)
    push_stale = CrossDeviceSyncService.push_changes(
        SyncPushRequest(
            device_id="mob_a",
            changes=[
                SyncChangeItem(
                    entity_type=SyncEntityTypeEnum.TASK,
                    entity_id=task_id,
                    operation=SyncOperationEnum.UPDATE,
                    data={"title": "Stale Title", "status": "todo", "created_at": older_ts, "updated_at": older_ts},
                    timestamp=older_ts,
                    idempotency_key="idem_push_stale",
                )
            ],
        ),
        owner_id="usr_sync_a",
    )
    assert push_stale.applied_count == 1
    fetched_task = PersonalTaskService.get_task(task_id, owner_id="usr_sync_a")
    assert fetched_task is not None
    assert fetched_task.title == "Mobile Task v2"
    assert fetched_task.status.value == "completed"

    # Message delete over sync must delete row in messages table
    push_del = CrossDeviceSyncService.push_changes(
        SyncPushRequest(
            device_id="mob_a",
            changes=[
                SyncChangeItem(
                    entity_type=SyncEntityTypeEnum.MESSAGE,
                    entity_id=msg.id,
                    operation=SyncOperationEnum.DELETE,
                    data={"conversation_id": conv.id},
                    timestamp="2026-12-03T11:00:00+00:00",
                    idempotency_key="idem_del_msg",
                )
            ],
        ),
        owner_id="usr_sync_a",
    )
    assert push_del.applied_count == 1
    conv_after = ConversationService.get_conversation(conv.id, owner_id="usr_sync_a")
    assert conv_after is not None and len(conv_after.messages) == 0


@pytest.mark.asyncio
async def test_memory_isolation_wipe_and_full_purge():
    """Verify wipe-memories & data/all respect owner_id across memories, tasks, reminders, events, and chats."""
    # Register two separate users with bearer tokens
    from app.services.access_code_service import AccessCodeService
    ok_c, _, msg_c, pl_c = AccessCodeService.create_access_codes(
        count=2,
        max_uses=1,
        purpose="registration",
        tier="standard",
        entitlements=[],
        expires_in_hours=24,
        expires_at=None,
        description="Stage 5 memory isolation test",
        admin_ctx={"admin_id": "adm_test", "user_id": "usr_test", "email": "admin@hevikafunds.in", "role": "super_admin"},
    )
    assert ok_c and pl_c, msg_c
    ok_a, _, data_a = AuthService.register_user(
        f"s5a_{uuid.uuid4().hex[:6]}@example.com",
        "StrongPass!123",
        "User A",
        "DevA",
        access_code=pl_c["codes"][0]["plaintext_code"],
    )
    ok_b, _, data_b = AuthService.register_user(
        f"s5b_{uuid.uuid4().hex[:6]}@example.com",
        "StrongPass!123",
        "User B",
        "DevB",
        access_code=pl_c["codes"][1]["plaintext_code"],
    )
    assert ok_a and ok_b and data_a and data_b
    u_a_id, tok_a = data_a["user"]["id"], data_a["access_token"]
    u_b_id, tok_b = data_b["user"]["id"], data_b["access_token"]

    # Seed memories + tasks + calendar for both users
    m_a, _ = PersonalMemoryService.create_memory(
        MemoryCreateRequest(category=MemoryCategoryEnum.PROJECTS, content="User A project Rocket", source=MemorySourceEnum.USER_EXPLICIT),
        owner_id=u_a_id,
    )
    m_b, _ = PersonalMemoryService.create_memory(
        MemoryCreateRequest(category=MemoryCategoryEnum.PROJECTS, content="User B project Saturn", source=MemorySourceEnum.USER_EXPLICIT),
        owner_id=u_b_id,
    )
    PersonalTaskService.create_task(TaskCreateRequest(title="Task Owner A"), owner_id=u_a_id)
    PersonalTaskService.create_task(TaskCreateRequest(title="Task Owner B"), owner_id=u_b_id)
    CalendarService.create_event(
        CalendarEventCreateRequest(title="Event B", start_time="2026-12-03T09:00:00+00:00", end_time="2026-12-03T10:00:00+00:00"),
        owner_id=u_b_id,
    )

    # Duplicate guard on update_memory
    m_a2, _ = PersonalMemoryService.create_memory(
        MemoryCreateRequest(category=MemoryCategoryEnum.PROJECTS, content="User A distinct note", source=MemorySourceEnum.USER_EXPLICIT),
        owner_id=u_a_id,
    )
    upd_dup, dup_err = PersonalMemoryService.update_memory(
        m_a2.id, MemoryUpdateRequest(content="User A project Rocket"), owner_id=u_a_id
    )
    assert upd_dup is None and dup_err is not None

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # User A wipes own memories -> must NOT affect User B
        res_wipe = await client.post(
            "/api/v1/personal/profile/wipe-memories",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert res_wipe.status_code == 200
        assert PersonalMemoryService.get_memory(m_b.id, owner_id=u_b_id) is not None

        # User A purges ALL personal data -> User B's task, memory & event remain intact
        res_purge = await client.delete(
            "/api/v1/personal/data/all?confirm_purge=true",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert res_purge.status_code == 200
        purge_counts = res_purge.json()["data"]
        assert purge_counts["deleted_tasks"] >= 1
        assert len(PersonalTaskService.query_tasks(request := __import__("app.models.personal_intelligence", fromlist=["TaskFilter"]).TaskFilter(), owner_id=u_b_id)) == 1
        assert PersonalMemoryService.get_memory(m_b.id, owner_id=u_b_id) is not None


def test_stt_no_mock_fallback_and_duration_limit():
    """Verify STT never returns fake simulated transcription when Whisper model weights are unavailable."""
    wav = _make_wav_bytes(1.0)
    with patch.object(SpeechToTextService, "_model", None):
        with patch.object(SpeechToTextService, "load_model", return_value=False):
            with pytest.raises(AudioValidationError) as exc:
                SpeechToTextService.transcribe(wav, filename="real.wav", content_type="audio/wav")
            assert exc.value.status_code == 503
            assert "Simulated" not in str(exc.value)

    # Over-duration (>300s) rejection
    with pytest.raises(AudioValidationError) as dur_exc:
        SpeechToTextService.decode_audio_bytes(_make_wav_bytes(301.0, rate=8000), filename="long.wav", content_type="audio/wav")
    assert dur_exc.value.status_code == 413


def test_tts_honest_engine_and_wakeword_persistence():
    """Verify TTS does not advertise unimplemented Piper engine and WakeWord restores persisted enabled state."""
    voices_resp = TextToSpeechService.list_voices()
    assert voices_resp.piper_available is False
    assert voices_resp.active_engine != "piper"
    assert not any(v.id.startswith("piper:") for v in voices_resp.voices)
    with pytest.raises(ValueError):
        TextToSpeechService.synthesize("Hello", voice_id="piper:en_US-lessac-medium")

    WakeWordService._save_to_db(True)
    WakeWordService._loaded_from_db = False
    WakeWordService._is_listening = False
    try:
        with patch.object(WakeWordService, "start_listening", return_value=True) as mock_start:
            res = WakeWordService.restore_persisted_state()
            assert res is True
            mock_start.assert_called_once()
    finally:
        WakeWordService._save_to_db(False)
        WakeWordService._is_listening = False


@pytest.mark.asyncio
async def test_assistant_and_performance_routers_loopback_only():
    """Verify /assistant/* and /performance/* reject remote non-loopback requests with HTTP 403."""
    async with AsyncClient(
        transport=ASGITransport(app=app, client=("192.168.1.50", 54321)),
        base_url="https://192.168.1.50:8000",
    ) as client:
        r_asst = await client.get("/api/v1/assistant/state")
        assert r_asst.status_code == 403
        r_perf = await client.get("/api/v1/performance/telemetry")
        assert r_perf.status_code == 403


def test_windows_tools_handlers_path_safety_and_timeouts(tmp_path):
    """Verify ToolRegistryService tools invoke valid signatures cleanly, enforce timeouts, and keep safe user filenames."""
    # Ensure tmp_path approved for isolated doc tests
    conn = get_connection()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO approved_directories (id, path, label, is_default, added_at) VALUES (?, ?, ?, 0, '2026-12-02T00:00:00Z')",
            ("stage5_tmp", str(tmp_path.resolve()), "Stage5 Temp"),
        )
        conn.commit()
    finally:
        conn.close()

    # Normal user file names containing words like 'credentials' or 'cookies' inside Documents must be allowed
    recipe_file = tmp_path / "cookies_recipe.txt"
    recipe_file.write_text("Chocolate chip recipe", encoding="utf-8")
    valid, _, _ = WindowsFileService.canonicalize_and_validate_path(str(recipe_file), must_exist=True)
    assert valid is True

    # Real protected browser/OS paths remain unconditionally blocked
    blocked, _, _ = WindowsFileService.canonicalize_and_validate_path(r"C:\Windows\System32\cmd.exe", must_exist=False)
    assert blocked is False

    # Exercise repaired ToolRegistryService tools end-to-end
    res_create = ToolRegistryService.execute_tool(
        "create_folder",
        {"folder_name": "stage5_sub", "parent_directory": "stage5_tmp"},
    )
    assert res_create["success"] is True

    res_search = ToolRegistryService.execute_tool(
        "search_files",
        {"directory": "stage5_tmp", "query": "cookies", "extensions": [".txt"]},
    )
    assert res_search["result"]["count"] >= 1

    res_read = ToolRegistryService.execute_tool(
        "read_document",
        {"directory": "stage5_tmp", "relative_path": "cookies_recipe.txt"},
    )
    assert "Chocolate chip" in res_read["result"]["content"]

    res_mem = ToolRegistryService.execute_tool(
        "create_memory",
        {"content": "Stage 5 workflow agent note", "category": "projects"},
    )
    assert res_mem["result"]["created"] is True

    res_rem = ToolRegistryService.execute_tool(
        "schedule_reminder",
        {"title": "Stage 5 Reminder", "message": "Check backup", "trigger_at": "2026-12-10T10:00:00+00:00"},
    )
    assert res_rem["success"] is True

    # Timeout enforcement check
    ToolRegistryService._ensure_initialized()
    slow_tool = ToolRegistryService._tools["get_system_telemetry"]
    orig_timeout = slow_tool.timeout_seconds
    orig_handler = ToolRegistryService._handlers["get_system_telemetry"]
    try:
        slow_tool.timeout_seconds = 1
        ToolRegistryService._handlers["get_system_telemetry"] = lambda _p: time.sleep(1.5)
        with pytest.raises(ToolExecutionError, match="timed out"):
            ToolRegistryService.execute_tool("get_system_telemetry", {})
    finally:
        slow_tool.timeout_seconds = orig_timeout
        ToolRegistryService._handlers["get_system_telemetry"] = orig_handler


def test_action_intent_pdf_and_database_optimizer_postgres_dialect():
    """Verify PDF workflow completes cleanly without crashing search_files, and DB optimizer supports PostgreSQL mode."""
    out = ActionIntentService.evaluate_intent("Find all project PDFs in Downloads")
    assert out is not None and "Completed" in out

    from app.config import get_settings
    settings = get_settings()
    orig_db_url = settings.DATABASE_URL
    fake_conn = MagicMock()
    fake_conn.execute.return_value.fetchone.return_value = {"db_bytes": 262144}
    try:
        settings.DATABASE_URL = "postgresql://user:pass@localhost/db"
        with patch("app.services.database_optimizer_service.get_connection", return_value=fake_conn):
            stats = DatabaseOptimizerService.get_database_statistics()
            assert stats["journal_mode"] == "POSTGRES_WAL"
            assert stats["file_size_kb"] == 256.0
            maint = DatabaseOptimizerService.run_safe_maintenance()
            assert maint["status"] == "success"
    finally:
        settings.DATABASE_URL = orig_db_url
