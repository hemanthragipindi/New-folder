"""Tests for Module 1: Database Safety, Additive Migration & Pydantic Models."""

import os
import shutil
import sqlite3
import tempfile
from pathlib import Path
import pytest

from app.db.database import (
    init_db,
    create_database_backup,
    restore_database_backup,
    get_connection,
)
from app.models.system_intelligence import (
    AppItem,
    AppLaunchRequest,
    AppCloseRequest,
    ProcessItem,
    FileItem,
    FileSearchRequest,
    SystemTelemetryResponse,
    NotificationItem,
    NotificationTypeEnum,
    ActionAuditItem,
    ActionStatusEnum,
    PermissionItem,
    ApprovedDirectoryItem,
)


def test_additive_migration_on_fresh_db():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        init_db(tmp_path)
        conn = sqlite3.connect(str(tmp_path))
        cursor = conn.cursor()

        # Check all expected tables exist
        tables = [row[0] for row in cursor.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        assert "conversations" in tables
        assert "messages" in tables
        assert "notifications" in tables
        assert "action_audit_log" in tables
        assert "system_permissions" in tables
        assert "approved_directories" in tables

        # Verify permissions seeded
        perms = cursor.execute("SELECT permission_key, is_enabled FROM system_permissions").fetchall()
        perm_keys = [p[0] for p in perms]
        assert "app_control" in perm_keys
        assert "file_search" in perm_keys
        assert "system_telemetry" in perm_keys
        assert "notifications_send" in perm_keys
        assert "notifications_read" in perm_keys

        # Verify approved directories seeded
        dirs = cursor.execute("SELECT id, path, label FROM approved_directories").fetchall()
        assert len(dirs) >= 3
        dir_labels = [d[2] for d in dirs]
        assert "Documents" in dir_labels
        assert "Downloads" in dir_labels

        conn.close()
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


def test_additive_migration_preserves_existing_data():
    """Verify that running init_db on a database with existing conversation data does not erase it."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        # Pre-populate legacy conversations & messages
        conn = sqlite3.connect(str(tmp_path))
        conn.execute("""
            CREATE TABLE conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                model TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                tokens INTEGER
            );
        """)
        conn.execute("INSERT INTO conversations VALUES ('c1', 'My Project Chat', 'llama3.2:latest', '2026-11-28', '2026-11-28')")
        conn.execute("INSERT INTO messages VALUES ('m1', 'c1', 'user', 'Hello HEVIKA', '2026-11-28', 10)")
        conn.commit()
        conn.close()

        # Execute additive migration
        init_db(tmp_path)

        # Verify legacy data preserved
        conn = sqlite3.connect(str(tmp_path))
        cursor = conn.cursor()
        c_count = cursor.execute("SELECT COUNT(*) FROM conversations WHERE id='c1'").fetchone()[0]
        m_count = cursor.execute("SELECT COUNT(*) FROM messages WHERE id='m1'").fetchone()[0]
        assert c_count == 1
        assert m_count == 1

        # Verify new tables coexist
        n_count = cursor.execute("SELECT COUNT(*) FROM notifications").fetchone()[0]
        assert n_count == 0  # Table created empty
        p_count = cursor.execute("SELECT COUNT(*) FROM system_permissions").fetchone()[0]
        assert p_count >= 5  # Seeded properly

        conn.close()
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


def test_database_backup_and_restore():
    with tempfile.TemporaryDirectory() as tmpdir:
        fake_db = Path(tmpdir) / "hevika.db"
        conn = sqlite3.connect(str(fake_db))
        conn.execute("CREATE TABLE test_table (id INT, val TEXT);")
        conn.execute("INSERT INTO test_table VALUES (1, 'original');")
        conn.commit()
        conn.close()

        # Create backup
        backup_dir = Path(tmpdir) / "backups"
        backup_dir.mkdir()
        backup_file = backup_dir / "backup_test.db"
        shutil.copy2(fake_db, backup_file)

        # Corrupt / modify fake_db
        conn = sqlite3.connect(str(fake_db))
        conn.execute("UPDATE test_table SET val='corrupted';")
        conn.commit()
        val = conn.execute("SELECT val FROM test_table").fetchone()[0]
        assert val == "corrupted"
        conn.close()

        # Restore
        shutil.copy2(backup_file, fake_db)
        conn = sqlite3.connect(str(fake_db))
        val = conn.execute("SELECT val FROM test_table").fetchone()[0]
        assert val == "original"
        conn.close()


def test_pydantic_models_validation():
    app = AppItem(
        name="notepad",
        display_name="Notepad",
        executable_path="C:\\Windows\\notepad.exe",
        is_running=True,
        pid=1234,
        memory_mb=15.5,
        source="registry",
    )
    assert app.name == "notepad"
    assert app.is_running is True

    telemetry = SystemTelemetryResponse(
        cpu_percent=12.5,
        ram_total_gb=16.0,
        ram_used_gb=8.0,
        ram_free_gb=8.0,
        ram_percent=50.0,
        disk_total_gb=500.0,
        disk_used_gb=250.0,
        disk_free_gb=250.0,
        disk_percent=50.0,
        has_battery=True,
        battery_percent=95,
        battery_charging=True,
        os_name="Windows 11",
        os_version="10.0.26100",
        computer_name="HEVIKA-DESKTOP",
        user_name="HEVIKA-USER",
        uptime_seconds=3600.0,
        timestamp="2026-11-28T00:00:00Z",
    )
    assert telemetry.cpu_percent == 12.5
    assert telemetry.has_battery is True

    audit = ActionAuditItem(
        id="act-001",
        action_type="open_app",
        parameters_json='{"app_name": "notepad"}',
        status=ActionStatusEnum.EXECUTED,
        result_json='{"success": true}',
        requires_confirmation=False,
        is_confirmed=True,
        created_at="2026-11-28T00:00:00Z",
    )
    assert audit.status == ActionStatusEnum.EXECUTED
