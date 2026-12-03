"""Database connection and table initialization for SQLite and Neon PostgreSQL."""

import os
import re
import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Union
from app.config import get_settings
from app.core.logging import get_logger

logger = get_logger("hevika.db")
_init_lock = threading.Lock()
_initialized = False
_initialized_target: Optional[str] = None

# PostgreSQL Connection Pool Globals
_pg_pool: Optional[Any] = None
_pg_pool_lock = threading.Lock()

try:
    import psycopg2
    import psycopg2.pool
    import psycopg2.extras
    PSYCOPG2_AVAILABLE = True
except Exception as _e:
    PSYCOPG2_AVAILABLE = False
    logger.debug(f"psycopg2 not available in current environment: {_e}")


def _translate_sql_for_postgres(sql: str) -> str:
    """Translate SQLite SQL constructs and placeholders to PostgreSQL."""
    # Convert '?' placeholders to '%s'
    translated = sql.replace("?", "%s")

    # If PRAGMA statement, return empty string to skip on PostgreSQL
    if translated.strip().upper().startswith("PRAGMA"):
        return ""

    # Convert INSERT OR IGNORE INTO to INSERT INTO ... ON CONFLICT DO NOTHING
    if "INSERT OR IGNORE INTO" in translated.upper():
        translated = re.sub(r'INSERT\s+OR\s+IGNORE\s+INTO', 'INSERT INTO', translated, flags=re.IGNORECASE)
        if "ON CONFLICT" not in translated.upper():
            translated = translated.rstrip('; \t\r\n') + " ON CONFLICT DO NOTHING;"

    # Convert INSERT OR REPLACE INTO to INSERT INTO ... ON CONFLICT DO NOTHING (or existing conflict)
    if "INSERT OR REPLACE INTO" in translated.upper():
        translated = re.sub(r'INSERT\s+OR\s+REPLACE\s+INTO', 'INSERT INTO', translated, flags=re.IGNORECASE)
        if "ON CONFLICT" not in translated.upper():
            if "PRIMARY KEY" in translated.upper() or "ID" in translated.upper():
                translated = translated.rstrip('; \t\r\n') + " ON CONFLICT (id) DO NOTHING;"
            else:
                translated = translated.rstrip('; \t\r\n') + " ON CONFLICT DO NOTHING;"

    return translated


class PostgresCursorAdapter:
    """Cursor adapter wrapping psycopg2 DictCursor with a SQLite-compatible API."""

    def __init__(self, cursor):
        self._cursor = cursor

    def execute(self, sql: str, params: Optional[Union[Sequence[Any], Dict[str, Any]]] = None):
        translated = _translate_sql_for_postgres(sql)
        if not translated.strip():
            return self
        if params is not None:
            if isinstance(params, (list, tuple)):
                self._cursor.execute(translated, tuple(params))
            else:
                self._cursor.execute(translated, (params,))
        else:
            self._cursor.execute(translated)
        return self

    def executemany(self, sql: str, seq_of_params: Sequence[Any]):
        translated = _translate_sql_for_postgres(sql)
        if not translated.strip():
            return self
        self._cursor.executemany(translated, seq_of_params)
        return self

    def fetchone(self):
        return self._cursor.fetchone()

    def fetchall(self):
        return self._cursor.fetchall()

    def fetchmany(self, size: int = 1):
        return self._cursor.fetchmany(size)

    @property
    def rowcount(self):
        return self._cursor.rowcount

    @property
    def lastrowid(self):
        return getattr(self._cursor, "lastrowid", None)

    def close(self):
        self._cursor.close()

    def __iter__(self):
        return iter(self._cursor)


class PostgresConnectionAdapter:
    """Thread-safe Connection adapter using psycopg2 connection pool with SQLite API compatibility."""

    def __init__(self, raw_conn, pool):
        self._conn = raw_conn
        self._pool = pool
        self._closed = False

    def cursor(self):
        raw_cur = self._conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
        return PostgresCursorAdapter(raw_cur)

    def execute(self, sql: str, params: Optional[Any] = None):
        cur = self.cursor()
        cur.execute(sql, params)
        return cur

    def executemany(self, sql: str, seq_of_params: Any):
        cur = self.cursor()
        cur.executemany(sql, seq_of_params)
        return cur

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        if not self._closed:
            self._closed = True
            try:
                self._pool.putconn(self._conn)
            except Exception as e:
                logger.warning(f"Error returning connection to pool: {e}")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type:
            self.rollback()
        else:
            self.commit()
        self.close()


def get_postgres_pool(database_url: str):
    """Retrieve or initialize psycopg2 ThreadedConnectionPool with mandatory SSL for Neon."""
    global _pg_pool
    if not PSYCOPG2_AVAILABLE:
        raise RuntimeError("psycopg2 is required for PostgreSQL connection. Please install psycopg2-binary.")

    if _pg_pool is None:
        with _pg_pool_lock:
            if _pg_pool is None:
                dsn = database_url
                if "sslmode=" not in dsn.lower():
                    separator = "&" if "?" in dsn else "?"
                    dsn = f"{dsn}{separator}sslmode=require"
                _pg_pool = psycopg2.pool.ThreadedConnectionPool(
                    minconn=1,
                    maxconn=10,
                    dsn=dsn,
                )
                logger.info("Initialized Neon PostgreSQL ThreadedConnectionPool (min=1, max=10, sslmode=require)")
    return _pg_pool


def get_postgres_connection(database_url: str) -> PostgresConnectionAdapter:
    """Lease a pooled PostgreSQL connection wrapped in SQLite-compatible adapter."""
    pool = get_postgres_pool(database_url)
    raw_conn = pool.getconn()
    return PostgresConnectionAdapter(raw_conn, pool)


def close_postgres_pool() -> None:
    """Close all pooled PostgreSQL connections cleanly on shutdown."""
    global _pg_pool
    with _pg_pool_lock:
        if _pg_pool is not None:
            try:
                _pg_pool.closeall()
            except Exception as exc:
                logger.warning(f"Error closing PostgreSQL pool: {exc}")
            finally:
                _pg_pool = None


def get_db_path() -> Path:
    """Resolve database path relative to project root or Windows %APPDATA% in desktop/frozen mode."""
    import sys
    settings = get_settings()
    path = Path(settings.SQLITE_DB_PATH)
    if not path.is_absolute():
        if getattr(sys, "frozen", False):
            appdata = os.environ.get("APPDATA")
            if appdata:
                root = Path(appdata) / "HEVIKA"
            else:
                root = Path.home() / ".hevika"
        else:
            root = Path(__file__).resolve().parent.parent.parent

        try:
            target = root / settings.SQLITE_DB_PATH
            target.parent.mkdir(parents=True, exist_ok=True)
            return target
        except Exception:
            fallback = Path.cwd() / "data" / "hevika.db"
            fallback.parent.mkdir(parents=True, exist_ok=True)
            return fallback

    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def get_connection(db_path: Optional[Path] = None):
    """Return a configured database connection (Neon PostgreSQL pool or local SQLite)."""
    global _initialized, _initialized_target
    settings = get_settings()

    if settings.DATABASE_URL:
        target_key = f"pg:{settings.DATABASE_URL}"
        if not _initialized or _initialized_target != target_key:
            with _init_lock:
                if not _initialized or _initialized_target != target_key:
                    init_db()
                    _initialized = True
                    _initialized_target = target_key
        return get_postgres_connection(settings.DATABASE_URL)

    target_path = db_path or get_db_path()
    target_key = f"sqlite:{target_path}"
    if not _initialized or _initialized_target != target_key:
        with _init_lock:
            if not _initialized or _initialized_target != target_key:
                init_db(target_path)
                _initialized = True
                _initialized_target = target_key

    conn = sqlite3.connect(str(target_path), timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 5000;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA cache_size = -64000;")
    conn.execute("PRAGMA temp_store = MEMORY;")
    return conn


def begin_immediate_transaction(conn: Any) -> None:
    """Start an immediate write-serialized transaction on SQLite or ensure active transaction on Postgres."""
    if isinstance(conn, PostgresConnectionAdapter):
        return
    if getattr(conn, "in_transaction", False):
        conn.commit()
    conn.execute("BEGIN IMMEDIATE;")


def check_database_health() -> bool:
    """Verify active SQLite or PostgreSQL database connectivity with a minimal SELECT 1 probe."""
    conn = None
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT 1;")
        row = cur.fetchone()
        return row is not None
    except Exception as err:
        logger.warning(f"Database health probe failed: {err}")
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def init_db(db_path: Optional[Path] = None) -> None:
    """Initialize database tables for either PostgreSQL (Neon) or local SQLite."""
    settings = get_settings()
    if settings.DATABASE_URL:
        _init_postgres_db(settings.DATABASE_URL)
        return

    _init_sqlite_db(db_path)


def _init_postgres_db(database_url: str) -> None:
    """Initialize PostgreSQL tables, indexes, and initial records for Neon deployment."""
    logger.info("Ensuring Neon PostgreSQL schema and indexes...")
    from datetime import datetime, timezone

    conn = get_postgres_connection(database_url)
    try:
        # Core Conversations & Messages
        conn.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                model TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                owner_id TEXT NOT NULL DEFAULT 'primary_user'
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS personal_data_audit_log (
                id TEXT PRIMARY KEY,
                entity_type TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                action TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                actor_type TEXT NOT NULL,
                details_json TEXT,
                created_at TEXT NOT NULL,
                owner_id TEXT NOT NULL DEFAULT 'primary_user'
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                tokens INTEGER,
                client_message_id TEXT
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'HEVIKA',
                type TEXT NOT NULL DEFAULT 'info',
                is_read INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                metadata_json TEXT,
                owner_id TEXT NOT NULL DEFAULT 'primary_user'
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS action_audit_log (
                id TEXT PRIMARY KEY,
                action_type TEXT NOT NULL,
                parameters_json TEXT NOT NULL DEFAULT '{}',
                status TEXT NOT NULL DEFAULT 'PENDING',
                result_json TEXT,
                error_details TEXT,
                requires_confirmation INTEGER NOT NULL DEFAULT 0,
                is_confirmed INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS system_permissions (
                permission_key TEXT PRIMARY KEY,
                display_name TEXT NOT NULL,
                description TEXT NOT NULL,
                is_enabled INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS approved_directories (
                id TEXT PRIMARY KEY,
                path TEXT NOT NULL UNIQUE,
                label TEXT NOT NULL,
                is_default INTEGER NOT NULL DEFAULT 0,
                added_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS personal_memories (
                id TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'user_explicit',
                approval_status TEXT NOT NULL DEFAULT 'approved',
                expires_at TEXT,
                status TEXT NOT NULL DEFAULT 'active',
                tags_json TEXT NOT NULL DEFAULT '[]',
                confidence REAL NOT NULL DEFAULT 1.0,
                owner_id TEXT NOT NULL DEFAULT 'primary_user'
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS personal_profile (
                id TEXT PRIMARY KEY DEFAULT 'primary',
                preferred_name TEXT NOT NULL DEFAULT 'User',
                language TEXT NOT NULL DEFAULT 'en',
                response_style TEXT NOT NULL DEFAULT 'concise',
                communication_format TEXT NOT NULL DEFAULT 'bullet_points',
                learning_preferences TEXT NOT NULL DEFAULT 'hands-on with practical examples',
                frequently_used_apps_json TEXT NOT NULL DEFAULT '["VS Code", "Notepad", "Chrome"]',
                work_study_preferences TEXT NOT NULL DEFAULT 'focus blocks with structured milestones',
                project_context TEXT NOT NULL DEFAULT 'Developing HEVIKA Windows Desktop Assistant',
                notification_preferences_json TEXT NOT NULL DEFAULT '{"task_reminders": true, "calendar_alerts": true, "daily_agenda": false, "quiet_hours_start": "22:00", "quiet_hours_end": "08:00"}',
                personalization_enabled INTEGER NOT NULL DEFAULT 1,
                memory_retrieval_enabled INTEGER NOT NULL DEFAULT 1,
                active_memory_categories_json TEXT NOT NULL DEFAULT '["personal_facts", "preferences", "projects", "education"]',
                updated_at TEXT NOT NULL,
                owner_id TEXT NOT NULL DEFAULT 'primary_user'
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS personal_tasks (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT,
                category TEXT NOT NULL DEFAULT 'general',
                priority TEXT NOT NULL DEFAULT 'medium',
                status TEXT NOT NULL DEFAULT 'todo',
                created_at TEXT NOT NULL,
                updated_at TEXT,
                due_date TEXT,
                reminder_date TEXT,
                completed_at TEXT,
                project_id TEXT,
                project_name TEXT,
                recurrence_rule TEXT,
                owner_id TEXT NOT NULL DEFAULT 'primary_user'
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS scheduled_reminders (
                id TEXT PRIMARY KEY,
                task_id TEXT,
                event_id TEXT,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                remind_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                recurrence_rule TEXT,
                dispatched_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                owner_id TEXT NOT NULL DEFAULT 'primary_user'
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS calendar_events (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                is_all_day INTEGER NOT NULL DEFAULT 0,
                location TEXT,
                category TEXT NOT NULL DEFAULT 'event',
                recurrence_rule TEXT,
                reminder_minutes_before INTEGER,
                task_id TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                owner_id TEXT NOT NULL DEFAULT 'primary_user'
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS connected_services (
                id TEXT PRIMARY KEY,
                provider TEXT NOT NULL,
                service_type TEXT NOT NULL,
                display_name TEXT NOT NULL,
                connection_status TEXT NOT NULL DEFAULT 'disconnected',
                account_email TEXT,
                scopes_json TEXT NOT NULL DEFAULT '[]',
                last_synced_at TEXT,
                error_details TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                owner_id TEXT NOT NULL DEFAULT 'primary_user'
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS workflows (
                id TEXT PRIMARY KEY,
                owner_id TEXT NOT NULL DEFAULT 'primary_user',
                title TEXT NOT NULL,
                goal TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Created',
                plan_json TEXT,
                context_json TEXT NOT NULL DEFAULT '{}',
                total_steps INTEGER NOT NULL DEFAULT 0,
                completed_steps INTEGER NOT NULL DEFAULT 0,
                failed_steps INTEGER NOT NULL DEFAULT 0,
                requires_approval INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                completed_at TEXT,
                error_message TEXT,
                final_report TEXT
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS workflow_steps (
                id TEXT PRIMARY KEY,
                workflow_id TEXT NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
                step_number INTEGER NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                tool_name TEXT NOT NULL,
                parameters_json TEXT NOT NULL DEFAULT '{}',
                dependencies_json TEXT NOT NULL DEFAULT '[]',
                is_sensitive INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'pending',
                retry_count INTEGER NOT NULL DEFAULT 0,
                max_retries INTEGER NOT NULL DEFAULT 2,
                result_json TEXT,
                verification_status TEXT NOT NULL DEFAULT 'unverified',
                verification_details TEXT,
                started_at TEXT,
                completed_at TEXT,
                error_message TEXT
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS workflow_executions (
                id TEXT PRIMARY KEY,
                workflow_id TEXT NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
                step_id TEXT,
                execution_type TEXT NOT NULL,
                status TEXT NOT NULL,
                input_json TEXT,
                output_json TEXT,
                error_message TEXT,
                execution_time_ms INTEGER,
                created_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS workflow_approvals (
                id TEXT PRIMARY KEY,
                workflow_id TEXT NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
                step_id TEXT NOT NULL REFERENCES workflow_steps(id) ON DELETE CASCADE,
                owner_id TEXT NOT NULL DEFAULT 'primary_user',
                action_type TEXT NOT NULL,
                action_summary TEXT NOT NULL,
                parameters_json TEXT NOT NULL DEFAULT '{}',
                risk_level TEXT NOT NULL DEFAULT 'medium',
                status TEXT NOT NULL DEFAULT 'pending',
                confirmation_token TEXT NOT NULL UNIQUE,
                token_hash TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                decision_by TEXT,
                decision_reason TEXT,
                created_at TEXT NOT NULL,
                decided_at TEXT
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS workflow_schedules (
                id TEXT PRIMARY KEY,
                workflow_id TEXT REFERENCES workflows(id) ON DELETE SET NULL,
                owner_id TEXT NOT NULL DEFAULT 'primary_user',
                title TEXT NOT NULL,
                goal TEXT NOT NULL,
                template_id TEXT,
                schedule_type TEXT NOT NULL DEFAULT 'once',
                cron_expression TEXT,
                next_run_at TEXT NOT NULL,
                last_run_at TEXT,
                is_active INTEGER NOT NULL DEFAULT 1,
                required_permissions_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS workflow_tool_results (
                id TEXT PRIMARY KEY,
                workflow_id TEXT NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
                step_id TEXT NOT NULL REFERENCES workflow_steps(id) ON DELETE CASCADE,
                tool_name TEXT NOT NULL,
                idempotency_key TEXT NOT NULL UNIQUE,
                output_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS workflow_templates (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'productivity',
                goal_template TEXT NOT NULL,
                default_params_json TEXT NOT NULL DEFAULT '{}',
                is_builtin INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS performance_settings (
                id TEXT PRIMARY KEY DEFAULT 'current',
                mode TEXT NOT NULL DEFAULT 'balanced',
                effective_mode TEXT NOT NULL DEFAULT 'balanced',
                automatic_adaptation INTEGER NOT NULL DEFAULT 1,
                battery_saver_aware INTEGER NOT NULL DEFAULT 1,
                max_background_cpu_percent REAL DEFAULT 15.0,
                max_background_ram_mb INTEGER DEFAULT 512,
                resource_protection_enabled INTEGER NOT NULL DEFAULT 1,
                adaptation_reason TEXT DEFAULT 'Normal balanced operation',
                updated_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS performance_benchmarks (
                id TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                metric_name TEXT NOT NULL,
                baseline_value REAL NOT NULL,
                optimized_value REAL NOT NULL,
                unit TEXT NOT NULL,
                improvement_percent REAL NOT NULL,
                status TEXT NOT NULL,
                details_json TEXT,
                created_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS paired_devices (
                id TEXT PRIMARY KEY,
                device_name TEXT NOT NULL,
                device_type TEXT NOT NULL DEFAULT 'android',
                public_key TEXT,
                auth_token_hash TEXT NOT NULL,
                paired_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                permissions_json TEXT NOT NULL DEFAULT '{"chat": true, "tasks": true, "memories": true, "workflows_approve": true, "workflows_view": true, "notifications": true}',
                ip_address TEXT,
                device_model TEXT,
                os_version TEXT
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS pairing_sessions (
                id TEXT PRIMARY KEY,
                session_code TEXT NOT NULL UNIQUE,
                qr_token TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL DEFAULT 'pending',
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                client_metadata_json TEXT DEFAULT '{}',
                owner_id TEXT NOT NULL DEFAULT 'primary_user'
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sync_change_log (
                id TEXT PRIMARY KEY,
                entity_type TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                operation TEXT NOT NULL,
                data_json TEXT,
                timestamp TEXT NOT NULL,
                source_device_id TEXT NOT NULL DEFAULT 'desktop',
                owner_id TEXT NOT NULL DEFAULT 'primary_user',
                idempotency_key TEXT
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                display_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS user_sessions (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                device_id TEXT,
                token_hash TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                last_used_at TEXT NOT NULL,
                revoked_at TEXT,
                user_agent TEXT
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS registered_devices (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                device_name TEXT NOT NULL,
                device_type TEXT NOT NULL DEFAULT 'windows',
                platform TEXT,
                app_version TEXT,
                created_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                revoked_at TEXT
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS wakeword_settings (
                id TEXT PRIMARY KEY,
                enabled INTEGER NOT NULL DEFAULT 0,
                active_model TEXT NOT NULL DEFAULT 'hey_jarvis',
                wake_phrase TEXT NOT NULL DEFAULT 'Hey HEVIKA',
                custom_model_path TEXT,
                threshold REAL NOT NULL DEFAULT 0.5,
                device_index INTEGER,
                updated_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS release_policies (
                platform TEXT PRIMARY KEY,
                latest_version TEXT NOT NULL,
                version_code INTEGER NOT NULL DEFAULT 1,
                minimum_supported_version TEXT NOT NULL,
                release_published_at TEXT NOT NULL,
                mandatory_after TEXT NOT NULL,
                critical_security_update INTEGER NOT NULL DEFAULT 0,
                withdrawn INTEGER NOT NULL DEFAULT 0,
                withdrawn_reason TEXT,
                filename TEXT,
                size_bytes INTEGER NOT NULL DEFAULT 0,
                sha256 TEXT,
                download_url TEXT,
                signature_thumbprint TEXT,
                play_store_url TEXT,
                distribution_channel TEXT NOT NULL DEFAULT 'direct',
                verified INTEGER NOT NULL DEFAULT 0,
                signed INTEGER NOT NULL DEFAULT 0,
                release_notes_json TEXT NOT NULL DEFAULT '[]',
                updated_at TEXT NOT NULL,
                updated_by TEXT
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS admin_users (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
                role TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                granted_by TEXT,
                notes TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS admin_sessions (
                id TEXT PRIMARY KEY,
                admin_id TEXT NOT NULL REFERENCES admin_users(id) ON DELETE CASCADE,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                token_hash TEXT NOT NULL UNIQUE,
                ip_address TEXT,
                user_agent TEXT,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                last_used_at TEXT NOT NULL,
                revoked_at TEXT
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS access_codes (
                id TEXT PRIMARY KEY,
                code_hash TEXT NOT NULL UNIQUE,
                code_prefix TEXT NOT NULL,
                batch_id TEXT,
                purpose TEXT NOT NULL DEFAULT 'subscription',
                tier TEXT NOT NULL DEFAULT 'pro',
                entitlements_json TEXT NOT NULL DEFAULT '[]',
                description TEXT,
                max_uses INTEGER NOT NULL DEFAULT 1,
                uses_count INTEGER NOT NULL DEFAULT 0,
                expires_at TEXT,
                revoked_at TEXT,
                revoked_by TEXT,
                revoked_reason TEXT,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS access_code_redemptions (
                id TEXT PRIMARY KEY,
                code_id TEXT NOT NULL REFERENCES access_codes(id) ON DELETE CASCADE,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                tier TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'redeemed',
                ip_address TEXT,
                redeemed_at TEXT NOT NULL,
                UNIQUE (code_id, user_id)
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS user_entitlements (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                tier TEXT NOT NULL,
                features_json TEXT NOT NULL DEFAULT '[]',
                source_type TEXT NOT NULL DEFAULT 'access_code',
                source_code_id TEXT REFERENCES access_codes(id) ON DELETE SET NULL,
                status TEXT NOT NULL DEFAULT 'active',
                granted_at TEXT NOT NULL,
                expires_at TEXT,
                revoked_at TEXT,
                updated_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS admin_audit_logs (
                id TEXT PRIMARY KEY,
                actor_admin_id TEXT,
                actor_user_id TEXT,
                actor_email TEXT,
                actor_role TEXT,
                action TEXT NOT NULL,
                target_type TEXT NOT NULL,
                target_id TEXT,
                success INTEGER NOT NULL DEFAULT 1,
                details_json TEXT NOT NULL DEFAULT '{}',
                ip_address TEXT,
                created_at TEXT NOT NULL
            );
        """)

        pg_migrations = [
            "ALTER TABLE paired_devices ADD COLUMN IF NOT EXISTS owner_id TEXT NOT NULL DEFAULT 'primary_user';",
            "ALTER TABLE pairing_sessions ADD COLUMN IF NOT EXISTS owner_id TEXT NOT NULL DEFAULT 'primary_user';",
            "ALTER TABLE personal_data_audit_log ADD COLUMN IF NOT EXISTS owner_id TEXT NOT NULL DEFAULT 'primary_user';",
            "ALTER TABLE messages ADD COLUMN IF NOT EXISTS client_message_id TEXT;",
            "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS owner_id TEXT NOT NULL DEFAULT 'primary_user';",
            "ALTER TABLE personal_profile ADD COLUMN IF NOT EXISTS owner_id TEXT NOT NULL DEFAULT 'primary_user';",
            "ALTER TABLE personal_tasks ADD COLUMN IF NOT EXISTS owner_id TEXT NOT NULL DEFAULT 'primary_user';",
            "ALTER TABLE personal_tasks ADD COLUMN IF NOT EXISTS updated_at TEXT;",
            "ALTER TABLE scheduled_reminders ADD COLUMN IF NOT EXISTS owner_id TEXT NOT NULL DEFAULT 'primary_user';",
            "ALTER TABLE scheduled_reminders ADD COLUMN IF NOT EXISTS updated_at TEXT;",
            "ALTER TABLE calendar_events ADD COLUMN IF NOT EXISTS owner_id TEXT NOT NULL DEFAULT 'primary_user';",
            "ALTER TABLE connected_services ADD COLUMN IF NOT EXISTS owner_id TEXT NOT NULL DEFAULT 'primary_user';",
            "ALTER TABLE sync_change_log ADD COLUMN IF NOT EXISTS owner_id TEXT NOT NULL DEFAULT 'primary_user';",
            "ALTER TABLE sync_change_log ADD COLUMN IF NOT EXISTS idempotency_key TEXT;",
            "ALTER TABLE access_codes ADD COLUMN IF NOT EXISTS purpose TEXT NOT NULL DEFAULT 'subscription';",
            "ALTER TABLE release_policies ADD COLUMN IF NOT EXISTS version_code INTEGER NOT NULL DEFAULT 1;",
        ]
        for mig in pg_migrations:
            try:
                conn.execute(mig)
            except Exception:
                pass

        # Performance Indexes
        indexes = [
            "CREATE INDEX IF NOT EXISTS idx_personal_audit_created ON personal_data_audit_log(created_at DESC);",
            "CREATE INDEX IF NOT EXISTS idx_messages_conversation_id ON messages(conversation_id, created_at);",
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_messages_conv_client_msg ON messages(conversation_id, client_message_id) WHERE client_message_id IS NOT NULL;",
            "CREATE INDEX IF NOT EXISTS idx_conversations_updated_at ON conversations(updated_at DESC);",
            "CREATE INDEX IF NOT EXISTS idx_conversations_owner_id ON conversations(owner_id, updated_at DESC);",
            "CREATE INDEX IF NOT EXISTS idx_notifications_created_at ON notifications(created_at DESC);",
            "CREATE INDEX IF NOT EXISTS idx_action_audit_created_at ON action_audit_log(created_at DESC);",
            "CREATE INDEX IF NOT EXISTS idx_memories_status_category ON personal_memories(status, category, approval_status);",
            "CREATE INDEX IF NOT EXISTS idx_memories_owner_id ON personal_memories(owner_id, status, category);",
            "CREATE INDEX IF NOT EXISTS idx_memories_created_at ON personal_memories(created_at DESC);",
            "CREATE INDEX IF NOT EXISTS idx_tasks_status ON personal_tasks(status, due_date);",
            "CREATE INDEX IF NOT EXISTS idx_tasks_owner_id ON personal_tasks(owner_id, status);",
            "CREATE INDEX IF NOT EXISTS idx_tasks_created_at ON personal_tasks(created_at DESC);",
            "CREATE INDEX IF NOT EXISTS idx_reminders_status_remind_at ON scheduled_reminders(status, remind_at);",
            "CREATE INDEX IF NOT EXISTS idx_reminders_owner_id ON scheduled_reminders(owner_id, status);",
            "CREATE INDEX IF NOT EXISTS idx_events_start_time ON calendar_events(start_time, end_time);",
            "CREATE INDEX IF NOT EXISTS idx_events_owner_id ON calendar_events(owner_id, start_time);",
            "CREATE INDEX IF NOT EXISTS idx_workflows_status ON workflows(status, updated_at DESC);",
            "CREATE INDEX IF NOT EXISTS idx_workflow_steps_wf_status ON workflow_steps(workflow_id, step_number, status);",
            "CREATE INDEX IF NOT EXISTS idx_workflow_executions_wf ON workflow_executions(workflow_id, created_at DESC);",
            "CREATE INDEX IF NOT EXISTS idx_workflow_approvals_token ON workflow_approvals(confirmation_token, status);",
            "CREATE INDEX IF NOT EXISTS idx_workflow_schedules_active_next ON workflow_schedules(is_active, next_run_at);",
            "CREATE INDEX IF NOT EXISTS idx_paired_devices_status ON paired_devices(status, last_seen_at DESC);",
            "CREATE INDEX IF NOT EXISTS idx_pairing_sessions_code ON pairing_sessions(session_code, status);",
            "CREATE INDEX IF NOT EXISTS idx_pairing_sessions_token ON pairing_sessions(qr_token, status);",
            "CREATE INDEX IF NOT EXISTS idx_sync_log_timestamp ON sync_change_log(timestamp DESC);",
            "CREATE INDEX IF NOT EXISTS idx_sync_log_owner_ts ON sync_change_log(owner_id, timestamp ASC);",
            "CREATE INDEX IF NOT EXISTS idx_sync_log_entity ON sync_change_log(entity_type, entity_id);",
            "CREATE INDEX IF NOT EXISTS idx_sync_log_idempotency ON sync_change_log(owner_id, idempotency_key) WHERE idempotency_key IS NOT NULL;",
            "CREATE INDEX IF NOT EXISTS idx_user_sessions_token ON user_sessions(token_hash);",
            "CREATE INDEX IF NOT EXISTS idx_user_sessions_user ON user_sessions(user_id);",
            "CREATE INDEX IF NOT EXISTS idx_registered_devices_user ON registered_devices(user_id);",
            "CREATE INDEX IF NOT EXISTS idx_admin_users_role ON admin_users(role, is_active);",
            "CREATE INDEX IF NOT EXISTS idx_admin_sessions_token ON admin_sessions(token_hash);",
            "CREATE INDEX IF NOT EXISTS idx_admin_sessions_admin ON admin_sessions(admin_id, revoked_at);",
            "CREATE INDEX IF NOT EXISTS idx_access_codes_status ON access_codes(tier, revoked_at, expires_at);",
            "CREATE INDEX IF NOT EXISTS idx_access_codes_batch ON access_codes(batch_id, created_at DESC);",
            "CREATE INDEX IF NOT EXISTS idx_redemptions_user ON access_code_redemptions(user_id, redeemed_at DESC);",
            "CREATE INDEX IF NOT EXISTS idx_redemptions_code ON access_code_redemptions(code_id, redeemed_at DESC);",
            "CREATE INDEX IF NOT EXISTS idx_user_entitlements_user ON user_entitlements(user_id, status, expires_at);",
            "CREATE INDEX IF NOT EXISTS idx_admin_audit_created ON admin_audit_logs(created_at DESC);",
            "CREATE INDEX IF NOT EXISTS idx_admin_audit_actor ON admin_audit_logs(actor_admin_id, action);",
        ]
        for idx in indexes:
            conn.execute(idx)

        conn.commit()
        _seed_default_permissions_and_directories(conn)
        _seed_phase6_defaults(conn)
        _seed_phase7_defaults(conn)
        _seed_phase8_defaults(conn)
        _seed_phase9_defaults(conn)

        conn.commit()
        logger.info("Neon PostgreSQL schema initialization and seeding complete.")
    finally:
        conn.close()


def _init_sqlite_db(db_path: Optional[Path] = None) -> None:
    """Initialize database tables and additive indexes for Phase 5."""
    target_path = db_path or get_db_path()
    logger.debug(f"Ensuring SQLite schema at: {target_path}")

    conn = sqlite3.connect(str(target_path), check_same_thread=False)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")

        # ----------------------------------------------------
        # 1. Existing Core Conversations & Messages (Preserved)
        # ----------------------------------------------------
        conn.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                model TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                owner_id TEXT NOT NULL DEFAULT 'primary_user'
            );
        """)

        # Additive migration for existing databases missing owner_id
        try:
            conn.execute("ALTER TABLE conversations ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'primary_user';")
        except Exception:
            pass

        conn.execute("""
            CREATE TABLE IF NOT EXISTS personal_data_audit_log (
                id TEXT PRIMARY KEY,
                entity_type TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                action TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                actor_type TEXT NOT NULL,
                details_json TEXT,
                created_at TEXT NOT NULL,
                owner_id TEXT NOT NULL DEFAULT 'primary_user'
            );
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_personal_audit_created
            ON personal_data_audit_log(created_at DESC);
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                tokens INTEGER,
                client_message_id TEXT,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
            );
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_messages_conversation_id 
            ON messages(conversation_id, created_at);
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_conversations_updated_at 
            ON conversations(updated_at DESC);
        """)

        # ----------------------------------------------------
        # 2. Phase 5: Notifications & History
        # ----------------------------------------------------
        conn.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'HEVIKA',
                type TEXT NOT NULL DEFAULT 'info',
                is_read INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                metadata_json TEXT,
                owner_id TEXT NOT NULL DEFAULT 'primary_user'
            );
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_notifications_created_at
            ON notifications(created_at DESC);
        """)

        # ----------------------------------------------------
        # 3. Phase 5: Controlled Action Audit Log
        # ----------------------------------------------------
        conn.execute("""
            CREATE TABLE IF NOT EXISTS action_audit_log (
                id TEXT PRIMARY KEY,
                action_type TEXT NOT NULL,
                parameters_json TEXT NOT NULL DEFAULT '{}',
                status TEXT NOT NULL DEFAULT 'PENDING',
                result_json TEXT,
                error_details TEXT,
                requires_confirmation INTEGER NOT NULL DEFAULT 0,
                is_confirmed INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_action_audit_created_at
            ON action_audit_log(created_at DESC);
        """)

        # ----------------------------------------------------
        # 4. Phase 5: Permissions & Governance
        # ----------------------------------------------------
        conn.execute("""
            CREATE TABLE IF NOT EXISTS system_permissions (
                permission_key TEXT PRIMARY KEY,
                display_name TEXT NOT NULL,
                description TEXT NOT NULL,
                is_enabled INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL
            );
        """)

        # ----------------------------------------------------
        # 5. Phase 5: Approved Sandboxed Directories
        # ----------------------------------------------------
        conn.execute("""
            CREATE TABLE IF NOT EXISTS approved_directories (
                id TEXT PRIMARY KEY,
                path TEXT NOT NULL UNIQUE,
                label TEXT NOT NULL,
                is_default INTEGER NOT NULL DEFAULT 0,
                added_at TEXT NOT NULL
            );
        """)

        # ----------------------------------------------------
        # 6. Phase 6: Personal Memory Engine
        # ----------------------------------------------------
        conn.execute("""
            CREATE TABLE IF NOT EXISTS personal_memories (
                id TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'user_explicit',
                approval_status TEXT NOT NULL DEFAULT 'approved',
                expires_at TEXT,
                status TEXT NOT NULL DEFAULT 'active',
                tags_json TEXT NOT NULL DEFAULT '[]',
                confidence REAL NOT NULL DEFAULT 1.0,
                owner_id TEXT NOT NULL DEFAULT 'primary_user'
            );
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_memories_status_category
            ON personal_memories(status, category, approval_status);
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_memories_created_at
            ON personal_memories(created_at DESC);
        """)

        # ----------------------------------------------------
        # 7. Phase 6: Personal Profile & Preferences
        # ----------------------------------------------------
        conn.execute("""
            CREATE TABLE IF NOT EXISTS personal_profile (
                id TEXT PRIMARY KEY DEFAULT 'primary',
                preferred_name TEXT NOT NULL DEFAULT 'User',
                language TEXT NOT NULL DEFAULT 'en',
                response_style TEXT NOT NULL DEFAULT 'concise',
                communication_format TEXT NOT NULL DEFAULT 'bullet_points',
                learning_preferences TEXT NOT NULL DEFAULT 'hands-on with practical examples',
                frequently_used_apps_json TEXT NOT NULL DEFAULT '["VS Code", "Notepad", "Chrome"]',
                work_study_preferences TEXT NOT NULL DEFAULT 'focus blocks with structured milestones',
                project_context TEXT NOT NULL DEFAULT 'Developing HEVIKA Windows Desktop Assistant',
                notification_preferences_json TEXT NOT NULL DEFAULT '{"task_reminders": true, "calendar_alerts": true, "daily_agenda": false, "quiet_hours_start": "22:00", "quiet_hours_end": "08:00"}',
                personalization_enabled INTEGER NOT NULL DEFAULT 1,
                memory_retrieval_enabled INTEGER NOT NULL DEFAULT 1,
                active_memory_categories_json TEXT NOT NULL DEFAULT '["personal_facts", "preferences", "projects", "education"]',
                updated_at TEXT NOT NULL,
                owner_id TEXT NOT NULL DEFAULT 'primary_user'
            );
        """)

        # ----------------------------------------------------
        # 8. Phase 6: Tasks & Reminders
        # ----------------------------------------------------
        conn.execute("""
            CREATE TABLE IF NOT EXISTS personal_tasks (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT,
                category TEXT NOT NULL DEFAULT 'general',
                priority TEXT NOT NULL DEFAULT 'medium',
                status TEXT NOT NULL DEFAULT 'todo',
                created_at TEXT NOT NULL,
                updated_at TEXT,
                due_date TEXT,
                reminder_date TEXT,
                completed_at TEXT,
                project_id TEXT,
                project_name TEXT,
                recurrence_rule TEXT,
                owner_id TEXT NOT NULL DEFAULT 'primary_user'
            );
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_tasks_status
            ON personal_tasks(status, due_date);
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_tasks_created_at
            ON personal_tasks(created_at DESC);
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS scheduled_reminders (
                id TEXT PRIMARY KEY,
                task_id TEXT,
                event_id TEXT,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                remind_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                recurrence_rule TEXT,
                dispatched_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                owner_id TEXT NOT NULL DEFAULT 'primary_user'
            );
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_reminders_status_remind_at
            ON scheduled_reminders(status, remind_at);
        """)

        # ----------------------------------------------------
        # 9. Phase 6: Calendar Events
        # ----------------------------------------------------
        conn.execute("""
            CREATE TABLE IF NOT EXISTS calendar_events (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                is_all_day INTEGER NOT NULL DEFAULT 0,
                location TEXT,
                category TEXT NOT NULL DEFAULT 'event',
                recurrence_rule TEXT,
                reminder_minutes_before INTEGER,
                task_id TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                owner_id TEXT NOT NULL DEFAULT 'primary_user'
            );
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_events_start_time
            ON calendar_events(start_time, end_time);
        """)

        # ----------------------------------------------------
        # 10. Phase 6: Connected Productivity Services
        # ----------------------------------------------------
        conn.execute("""
            CREATE TABLE IF NOT EXISTS connected_services (
                id TEXT PRIMARY KEY,
                provider TEXT NOT NULL,
                service_type TEXT NOT NULL,
                display_name TEXT NOT NULL,
                connection_status TEXT NOT NULL DEFAULT 'disconnected',
                account_email TEXT,
                scopes_json TEXT NOT NULL DEFAULT '[]',
                last_synced_at TEXT,
                error_details TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                owner_id TEXT NOT NULL DEFAULT 'primary_user'
            );
        """)

        # ----------------------------------------------------
        # 11. Phase 7: Autonomous Workflows Core
        # ----------------------------------------------------
        conn.execute("""
            CREATE TABLE IF NOT EXISTS workflows (
                id TEXT PRIMARY KEY,
                owner_id TEXT NOT NULL DEFAULT 'primary_user',
                title TEXT NOT NULL,
                goal TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Created',
                plan_json TEXT,
                context_json TEXT NOT NULL DEFAULT '{}',
                total_steps INTEGER NOT NULL DEFAULT 0,
                completed_steps INTEGER NOT NULL DEFAULT 0,
                failed_steps INTEGER NOT NULL DEFAULT 0,
                requires_approval INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                completed_at TEXT,
                error_message TEXT,
                final_report TEXT
            );
        """)

        # Additive migrations for workflows owner isolation
        try:
            conn.execute("ALTER TABLE workflows ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'primary_user';")
        except Exception:
            pass

        try:
            conn.execute("ALTER TABLE workflow_approvals ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'primary_user';")
        except Exception:
            pass

        try:
            conn.execute("ALTER TABLE workflow_schedules ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'primary_user';")
        except Exception:
            pass

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_workflows_status
            ON workflows(status, updated_at DESC);
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS workflow_steps (
                id TEXT PRIMARY KEY,
                workflow_id TEXT NOT NULL,
                step_number INTEGER NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                tool_name TEXT NOT NULL,
                parameters_json TEXT NOT NULL DEFAULT '{}',
                dependencies_json TEXT NOT NULL DEFAULT '[]',
                is_sensitive INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'pending',
                retry_count INTEGER NOT NULL DEFAULT 0,
                max_retries INTEGER NOT NULL DEFAULT 2,
                result_json TEXT,
                verification_status TEXT NOT NULL DEFAULT 'unverified',
                verification_details TEXT,
                started_at TEXT,
                completed_at TEXT,
                error_message TEXT,
                FOREIGN KEY (workflow_id) REFERENCES workflows(id) ON DELETE CASCADE
            );
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_workflow_steps_wf_status
            ON workflow_steps(workflow_id, step_number, status);
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS workflow_executions (
                id TEXT PRIMARY KEY,
                workflow_id TEXT NOT NULL,
                step_id TEXT,
                execution_type TEXT NOT NULL,
                status TEXT NOT NULL,
                input_json TEXT,
                output_json TEXT,
                error_message TEXT,
                execution_time_ms INTEGER,
                created_at TEXT NOT NULL,
                FOREIGN KEY (workflow_id) REFERENCES workflows(id) ON DELETE CASCADE
            );
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_workflow_executions_wf
            ON workflow_executions(workflow_id, created_at DESC);
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS workflow_approvals (
                id TEXT PRIMARY KEY,
                workflow_id TEXT NOT NULL,
                step_id TEXT NOT NULL,
                owner_id TEXT NOT NULL DEFAULT 'primary_user',
                action_type TEXT NOT NULL,
                action_summary TEXT NOT NULL,
                parameters_json TEXT NOT NULL DEFAULT '{}',
                risk_level TEXT NOT NULL DEFAULT 'medium',
                status TEXT NOT NULL DEFAULT 'pending',
                confirmation_token TEXT NOT NULL UNIQUE,
                token_hash TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                decision_by TEXT,
                decision_reason TEXT,
                created_at TEXT NOT NULL,
                decided_at TEXT,
                FOREIGN KEY (workflow_id) REFERENCES workflows(id) ON DELETE CASCADE,
                FOREIGN KEY (step_id) REFERENCES workflow_steps(id) ON DELETE CASCADE
            );
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_workflow_approvals_token
            ON workflow_approvals(confirmation_token, status);
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS workflow_schedules (
                id TEXT PRIMARY KEY,
                workflow_id TEXT,
                owner_id TEXT NOT NULL DEFAULT 'primary_user',
                title TEXT NOT NULL,
                goal TEXT NOT NULL,
                template_id TEXT,
                schedule_type TEXT NOT NULL DEFAULT 'once',
                cron_expression TEXT,
                next_run_at TEXT NOT NULL,
                last_run_at TEXT,
                is_active INTEGER NOT NULL DEFAULT 1,
                required_permissions_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (workflow_id) REFERENCES workflows(id) ON DELETE SET NULL
            );
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_workflow_schedules_active_next
            ON workflow_schedules(is_active, next_run_at);
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS workflow_tool_results (
                id TEXT PRIMARY KEY,
                workflow_id TEXT NOT NULL,
                step_id TEXT NOT NULL,
                tool_name TEXT NOT NULL,
                idempotency_key TEXT NOT NULL UNIQUE,
                output_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (workflow_id) REFERENCES workflows(id) ON DELETE CASCADE,
                FOREIGN KEY (step_id) REFERENCES workflow_steps(id) ON DELETE CASCADE
            );
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS workflow_templates (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'productivity',
                goal_template TEXT NOT NULL,
                default_params_json TEXT NOT NULL DEFAULT '{}',
                is_builtin INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );
        """)

        # ----------------------------------------------------
        # 10. Phase 8: Performance, Hardware & Optimization
        # ----------------------------------------------------
        conn.execute("""
            CREATE TABLE IF NOT EXISTS performance_settings (
                id TEXT PRIMARY KEY DEFAULT 'current',
                mode TEXT NOT NULL DEFAULT 'balanced',
                effective_mode TEXT NOT NULL DEFAULT 'balanced',
                automatic_adaptation INTEGER NOT NULL DEFAULT 1,
                battery_saver_aware INTEGER NOT NULL DEFAULT 1,
                max_background_cpu_percent REAL DEFAULT 15.0,
                max_background_ram_mb INTEGER DEFAULT 512,
                resource_protection_enabled INTEGER NOT NULL DEFAULT 1,
                adaptation_reason TEXT DEFAULT 'Normal balanced operation',
                updated_at TEXT NOT NULL
            );
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS performance_benchmarks (
                id TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                metric_name TEXT NOT NULL,
                baseline_value REAL NOT NULL,
                optimized_value REAL NOT NULL,
                unit TEXT NOT NULL,
                improvement_percent REAL NOT NULL,
                status TEXT NOT NULL,
                details_json TEXT,
                created_at TEXT NOT NULL
            );
        """)

        # ----------------------------------------------------
        # 11. Phase 9: Cross-Device Ecosystem & Mobile Pairing
        # ----------------------------------------------------
        conn.execute("""
            CREATE TABLE IF NOT EXISTS paired_devices (
                id TEXT PRIMARY KEY,
                device_name TEXT NOT NULL,
                device_type TEXT NOT NULL DEFAULT 'android',
                public_key TEXT,
                auth_token_hash TEXT NOT NULL,
                paired_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                permissions_json TEXT NOT NULL DEFAULT '{"chat": true, "tasks": true, "memories": true, "workflows_approve": true, "workflows_view": true, "notifications": true}',
                ip_address TEXT,
                device_model TEXT,
                os_version TEXT
            );
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_paired_devices_status
            ON paired_devices(status, last_seen_at DESC);
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS pairing_sessions (
                id TEXT PRIMARY KEY,
                session_code TEXT NOT NULL UNIQUE,
                qr_token TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL DEFAULT 'pending',
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                client_metadata_json TEXT DEFAULT '{}',
                owner_id TEXT NOT NULL DEFAULT 'primary_user'
            );
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_pairing_sessions_code
            ON pairing_sessions(session_code, status);
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_pairing_sessions_token
            ON pairing_sessions(qr_token, status);
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS sync_change_log (
                id TEXT PRIMARY KEY,
                entity_type TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                operation TEXT NOT NULL,
                data_json TEXT,
                timestamp TEXT NOT NULL,
                source_device_id TEXT NOT NULL DEFAULT 'desktop',
                owner_id TEXT NOT NULL DEFAULT 'primary_user',
                idempotency_key TEXT
            );
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_sync_log_timestamp
            ON sync_change_log(timestamp DESC);
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_sync_log_entity
            ON sync_change_log(entity_type, entity_id);
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                display_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS user_sessions (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                device_id TEXT,
                token_hash TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                last_used_at TEXT NOT NULL,
                revoked_at TEXT,
                user_agent TEXT
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS registered_devices (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                device_name TEXT NOT NULL,
                device_type TEXT NOT NULL DEFAULT 'windows',
                platform TEXT,
                app_version TEXT,
                created_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                revoked_at TEXT
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS wakeword_settings (
                id TEXT PRIMARY KEY,
                enabled INTEGER NOT NULL DEFAULT 0,
                active_model TEXT NOT NULL DEFAULT 'hey_jarvis',
                wake_phrase TEXT NOT NULL DEFAULT 'Hey HEVIKA',
                custom_model_path TEXT,
                threshold REAL NOT NULL DEFAULT 0.5,
                device_index INTEGER,
                updated_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS release_policies (
                platform TEXT PRIMARY KEY,
                latest_version TEXT NOT NULL,
                version_code INTEGER NOT NULL DEFAULT 1,
                minimum_supported_version TEXT NOT NULL,
                release_published_at TEXT NOT NULL,
                mandatory_after TEXT NOT NULL,
                critical_security_update INTEGER NOT NULL DEFAULT 0,
                withdrawn INTEGER NOT NULL DEFAULT 0,
                withdrawn_reason TEXT,
                filename TEXT,
                size_bytes INTEGER NOT NULL DEFAULT 0,
                sha256 TEXT,
                download_url TEXT,
                signature_thumbprint TEXT,
                play_store_url TEXT,
                distribution_channel TEXT NOT NULL DEFAULT 'direct',
                verified INTEGER NOT NULL DEFAULT 0,
                signed INTEGER NOT NULL DEFAULT 0,
                release_notes_json TEXT NOT NULL DEFAULT '[]',
                updated_at TEXT NOT NULL,
                updated_by TEXT
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS admin_users (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
                role TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                granted_by TEXT,
                notes TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS admin_sessions (
                id TEXT PRIMARY KEY,
                admin_id TEXT NOT NULL REFERENCES admin_users(id) ON DELETE CASCADE,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                token_hash TEXT NOT NULL UNIQUE,
                ip_address TEXT,
                user_agent TEXT,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                last_used_at TEXT NOT NULL,
                revoked_at TEXT
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS access_codes (
                id TEXT PRIMARY KEY,
                code_hash TEXT NOT NULL UNIQUE,
                code_prefix TEXT NOT NULL,
                batch_id TEXT,
                purpose TEXT NOT NULL DEFAULT 'subscription',
                tier TEXT NOT NULL DEFAULT 'pro',
                entitlements_json TEXT NOT NULL DEFAULT '[]',
                description TEXT,
                max_uses INTEGER NOT NULL DEFAULT 1,
                uses_count INTEGER NOT NULL DEFAULT 0,
                expires_at TEXT,
                revoked_at TEXT,
                revoked_by TEXT,
                revoked_reason TEXT,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS access_code_redemptions (
                id TEXT PRIMARY KEY,
                code_id TEXT NOT NULL REFERENCES access_codes(id) ON DELETE CASCADE,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                tier TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'redeemed',
                ip_address TEXT,
                redeemed_at TEXT NOT NULL,
                UNIQUE (code_id, user_id)
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS user_entitlements (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                tier TEXT NOT NULL,
                features_json TEXT NOT NULL DEFAULT '[]',
                source_type TEXT NOT NULL DEFAULT 'access_code',
                source_code_id TEXT REFERENCES access_codes(id) ON DELETE SET NULL,
                status TEXT NOT NULL DEFAULT 'active',
                granted_at TEXT NOT NULL,
                expires_at TEXT,
                revoked_at TEXT,
                updated_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS admin_audit_logs (
                id TEXT PRIMARY KEY,
                actor_admin_id TEXT,
                actor_user_id TEXT,
                actor_email TEXT,
                actor_role TEXT,
                action TEXT NOT NULL,
                target_type TEXT NOT NULL,
                target_id TEXT,
                success INTEGER NOT NULL DEFAULT 1,
                details_json TEXT NOT NULL DEFAULT '{}',
                ip_address TEXT,
                created_at TEXT NOT NULL
            );
        """)

        sqlite_migrations = [
            "ALTER TABLE personal_memories ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'primary_user';",
            "ALTER TABLE personal_data_audit_log ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'primary_user';",
            "ALTER TABLE messages ADD COLUMN client_message_id TEXT;",
            "ALTER TABLE notifications ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'primary_user';",
            "ALTER TABLE personal_profile ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'primary_user';",
            "ALTER TABLE personal_tasks ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'primary_user';",
            "ALTER TABLE personal_tasks ADD COLUMN updated_at TEXT;",
            "ALTER TABLE scheduled_reminders ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'primary_user';",
            "ALTER TABLE scheduled_reminders ADD COLUMN updated_at TEXT;",
            "ALTER TABLE calendar_events ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'primary_user';",
            "ALTER TABLE connected_services ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'primary_user';",
            "ALTER TABLE sync_change_log ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'primary_user';",
            "ALTER TABLE sync_change_log ADD COLUMN idempotency_key TEXT;",
            "ALTER TABLE paired_devices ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'primary_user';",
            "ALTER TABLE pairing_sessions ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'primary_user';",
            "ALTER TABLE access_codes ADD COLUMN purpose TEXT NOT NULL DEFAULT 'subscription';",
            "ALTER TABLE release_policies ADD COLUMN version_code INTEGER NOT NULL DEFAULT 1;",
        ]
        for mig in sqlite_migrations:
            try:
                conn.execute(mig)
            except Exception:
                pass
        conn.execute("CREATE INDEX IF NOT EXISTS idx_user_sessions_token ON user_sessions(token_hash);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_user_sessions_user ON user_sessions(user_id);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_registered_devices_user ON registered_devices(user_id);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_admin_users_role ON admin_users(role, is_active);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_admin_sessions_token ON admin_sessions(token_hash);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_admin_sessions_admin ON admin_sessions(admin_id, revoked_at);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_access_codes_status ON access_codes(tier, revoked_at, expires_at);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_access_codes_purpose ON access_codes(purpose, revoked_at, expires_at);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_access_codes_batch ON access_codes(batch_id, created_at DESC);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_redemptions_user ON access_code_redemptions(user_id, redeemed_at DESC);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_redemptions_code ON access_code_redemptions(code_id, redeemed_at DESC);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_user_entitlements_user ON user_entitlements(user_id, status, expires_at);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_admin_audit_created ON admin_audit_logs(created_at DESC);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_admin_audit_actor ON admin_audit_logs(actor_admin_id, action);")

        # Performance Indexes for sub-millisecond query execution
        conn.execute("CREATE INDEX IF NOT EXISTS idx_conversations_updated_at ON conversations(updated_at DESC);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_conversations_owner_id ON conversations(owner_id, updated_at DESC);")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_messages_conv_client_msg ON messages(conversation_id, client_message_id) WHERE client_message_id IS NOT NULL;")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_memories_cat_status ON personal_memories(category, status);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_memories_owner_id ON personal_memories(owner_id, status, category);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_status_due ON personal_tasks(status, due_date);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_owner_id ON personal_tasks(owner_id, status);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_reminders_owner_id ON scheduled_reminders(owner_id, status);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_events_owner_id ON calendar_events(owner_id, start_time);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sync_log_owner_ts ON sync_change_log(owner_id, timestamp ASC);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sync_log_idempotency ON sync_change_log(owner_id, idempotency_key) WHERE idempotency_key IS NOT NULL;")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_calendar_dates ON calendar_events(start_time, end_time);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_workflow_executions_wf ON workflow_executions(workflow_id, created_at DESC);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_action_audit_type_created ON action_audit_log(action_type, created_at DESC);")

        conn.commit()

        # Seed default permissions and directories safely (additive only)
        _seed_default_permissions_and_directories(conn)
        _seed_phase6_defaults(conn)
        _seed_phase7_defaults(conn)
        _seed_phase8_defaults(conn)
        _seed_phase9_defaults(conn)

    finally:
        conn.close()


def _seed_default_permissions_and_directories(conn: sqlite3.Connection) -> None:
    """Populate default security permissions and approved user directories if missing."""
    from datetime import datetime, timezone
    import os

    now = datetime.now(timezone.utc).isoformat()

    # 1. Default permissions
    default_permissions = [
        ("app_control", "Application Launch & Management", "Allows HEVIKA to discover installed software, view active processes, and launch applications with user consent.", 1),
        ("file_search", "File Search & Document Inspection", "Allows searching filenames and previewing supported documents within approved user folders.", 1),
        ("file_create", "Folder Creation", "Allows HEVIKA to create organized subfolders in approved user workspaces.", 1),
        ("system_telemetry", "System Resource Telemetry", "Allows reading CPU, RAM, disk, and battery levels for performance monitoring.", 1),
        ("notifications_send", "Desktop Toast Notifications", "Allows HEVIKA to display native Windows alert banners.", 1),
        ("notifications_read", "Windows Notification Listener", "Allows inspecting system notifications from other applications (requires explicit user opt-in).", 0),
    ]

    for p_key, p_name, p_desc, p_enabled in default_permissions:
        conn.execute("""
            INSERT OR IGNORE INTO system_permissions (permission_key, display_name, description, is_enabled, updated_at)
            VALUES (?, ?, ?, ?, ?)
        """, (p_key, p_name, p_desc, p_enabled, now))

    # 2. Default approved directories
    user_home = Path.home()
    default_dirs = [
        ("documents", user_home / "Documents", "Documents", 1),
        ("downloads", user_home / "Downloads", "Downloads", 1),
        ("desktop", user_home / "Desktop", "Desktop", 1),
        ("pictures", user_home / "Pictures", "Pictures", 1),
        ("music", user_home / "Music", "Music", 1),
        ("videos", user_home / "Videos", "Videos", 1),
    ]

    # Include workspace root directory if accessible
    workspace_root = Path("A:/New folder")
    if workspace_root.exists():
        default_dirs.append(("workspace_project", workspace_root, "HEVIKA Project Workspace", 1))

    for d_id, d_path, d_label, d_default in default_dirs:
        try:
            canonical_path = str(d_path.resolve())
            conn.execute("""
                INSERT OR IGNORE INTO approved_directories (id, path, label, is_default, added_at)
                VALUES (?, ?, ?, ?, ?)
            """, (d_id, canonical_path, d_label, d_default, now))
        except Exception:
            pass

    conn.commit()


def _seed_phase6_defaults(conn: sqlite3.Connection) -> None:
    """Populate default personal profile, permissions, and connected service stubs for Phase 6."""
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()

    # 1. Default personal profile
    conn.execute("""
        INSERT OR IGNORE INTO personal_profile (
            id, preferred_name, language, response_style, communication_format,
            learning_preferences, frequently_used_apps_json, work_study_preferences,
            project_context, notification_preferences_json, personalization_enabled,
            memory_retrieval_enabled, active_memory_categories_json, updated_at
        ) VALUES (
            'primary', 'User', 'en', 'concise', 'bullet_points',
            'hands-on with practical examples', '["VS Code", "Notepad", "Chrome"]',
            'focus blocks with structured milestones', 'Developing HEVIKA Windows Desktop Assistant',
            '{"task_reminders": true, "calendar_alerts": true, "daily_agenda": false, "quiet_hours_start": "22:00", "quiet_hours_end": "08:00"}',
            1, 1, '["personal_facts", "preferences", "projects", "education"]', ?
        )
    """, (now,))

    # 2. Phase 6 permissions
    phase6_permissions = [
        ("personal_memory", "Personal Memory Engine", "Allows storing, retrieving, and updating user preferences and personal facts locally.", 1),
        ("personal_tasks", "Task & Reminder Management", "Allows creating and managing tasks, deadlines, and Windows alert reminders.", 1),
        ("personal_calendar", "Calendar Intelligence", "Allows managing events, scheduling meetings, and detecting calendar conflicts.", 1),
        ("productivity_integrations", "Productivity Integrations", "Allows connecting external calendar and email accounts with explicit OAuth authorization.", 0),
    ]

    for p_key, p_name, p_desc, p_enabled in phase6_permissions:
        conn.execute("""
            INSERT OR IGNORE INTO system_permissions (permission_key, display_name, description, is_enabled, updated_at)
            VALUES (?, ?, ?, ?, ?)
        """, (p_key, p_name, p_desc, p_enabled, now))

    # 3. Default connected services
    default_services = [
        ("google_calendar", "google", "calendar", "Google Calendar", '["https://www.googleapis.com/auth/calendar.readonly"]'),
        ("microsoft_outlook_calendar", "microsoft", "calendar", "Microsoft Outlook Calendar", '["Calendars.Read"]'),
        ("google_gmail", "google", "email", "Gmail (Read & Summarize)", '["https://www.googleapis.com/auth/gmail.readonly"]'),
        ("microsoft_outlook_mail", "microsoft", "email", "Outlook Mail (Read & Summarize)", '["Mail.Read"]'),
    ]

    for s_id, s_prov, s_type, s_name, s_scopes in default_services:
        conn.execute("""
            INSERT OR IGNORE INTO connected_services (
                id, provider, service_type, display_name, connection_status,
                account_email, scopes_json, last_synced_at, error_details, created_at, updated_at
            ) VALUES (?, ?, ?, ?, 'disconnected', NULL, ?, NULL, NULL, ?, ?)
        """, (s_id, s_prov, s_type, s_name, s_scopes, now, now))

    conn.commit()


def _seed_phase7_defaults(conn: sqlite3.Connection) -> None:
    """Populate default templates and system permissions for Phase 7: Autonomous Workflows."""
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()

    # 1. Autonomous Workflow permissions
    phase7_permissions = [
        ("autonomous_workflows", "Autonomous Workflow Orchestration", "Allows HEVIKA to plan, coordinate, and execute multi-step workflows with user confirmation for sensitive actions.", 1),
        ("workflow_scheduling", "Scheduled & Recurring Workflows", "Allows scheduling recurring automated workflows on specific intervals or timers.", 1),
    ]

    for p_key, p_name, p_desc, p_enabled in phase7_permissions:
        conn.execute("""
            INSERT OR IGNORE INTO system_permissions (permission_key, display_name, description, is_enabled, updated_at)
            VALUES (?, ?, ?, ?, ?)
        """, (p_key, p_name, p_desc, p_enabled, now))

    # 2. Built-in workflow templates
    templates = [
        (
            "tmpl_workspace",
            "Development Workspace Preparation",
            "Launches your core development editor, verifies system memory, and prepares project folders.",
            "productivity",
            "Prepare my development workspace by opening Notepad and checking system health.",
            '{"app_name": "notepad", "check_health": true}'
        ),
        (
            "tmpl_health",
            "System Health Diagnostic & Alert",
            "Analyzes CPU, RAM, and primary disk utilization and delivers a Windows desktop toast notification.",
            "diagnostics",
            "Audit system resource health and deliver an alert summary of CPU and RAM utilization.",
            '{"notify_threshold": true}'
        ),
        (
            "tmpl_cleanup",
            "Large File Triage Assistant",
            "Discovers documents and downloads in approved folders and organizes large files for review.",
            "storage",
            "Find large files in Downloads and compile an organized summary.",
            '{"directory": "downloads", "max_files": 20}'
        ),
        (
            "tmpl_agenda",
            "Daily Briefing & Task Prioritization",
            "Retrieves today's calendar agenda and active tasks, prioritizing urgent milestones.",
            "planning",
            "Generate a report of today's calendar agenda and pending high-priority tasks.",
            '{"include_calendar": true, "include_tasks": true}'
        ),
        (
            "tmpl_study",
            "Study & Focus Session Planner",
            "Creates structured focus blocks and task items aligned with personal learning preferences.",
            "education",
            "Plan my study schedule for the next seven days based on my learning preferences.",
            '{"duration_days": 7}'
        ),
    ]

    for t_id, t_title, t_desc, t_cat, t_goal, t_params in templates:
        conn.execute("""
            INSERT OR IGNORE INTO workflow_templates (
                id, title, description, category, goal_template, default_params_json, is_builtin, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 1, ?)
        """, (t_id, t_title, t_desc, t_cat, t_goal, t_params, now))

    conn.commit()


def _seed_phase8_defaults(conn: sqlite3.Connection) -> None:
    """Populate default performance settings for Phase 8."""
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()

    conn.execute("""
        INSERT OR IGNORE INTO performance_settings (
            id, mode, effective_mode, automatic_adaptation, battery_saver_aware,
            max_background_cpu_percent, max_background_ram_mb, resource_protection_enabled,
            adaptation_reason, updated_at
        ) VALUES (
            'current', 'balanced', 'balanced', 1, 1,
            15.0, 512, 1,
            'Normal balanced operation', ?
        )
    """, (now,))
    conn.commit()


def _seed_phase9_defaults(conn: sqlite3.Connection) -> None:
    """Populate default system permissions for Phase 9: Cross-Device Ecosystem."""
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()

    phase9_permissions = [
        ("lan_companion_access", "Local Network (LAN) Companion Access", "Allow paired mobile companion devices on local Wi-Fi to synchronize data", 1),
        ("device_pairing", "Mobile Device Pairing & Security", "Allows pairing authorized companion Android devices via cryptographically signed tokens.", 1),
        ("cross_device_sync", "Cross-Device Data Synchronization", "Allows two-way delta synchronization of conversations, tasks, reminders, and memories with paired mobile devices.", 1),
        ("remote_workflow_approval", "Remote Workflow Approvals", "Allows authorized paired mobile devices to review and approve workflow execution steps remotely.", 1),
    ]

    for p_key, p_name, p_desc, p_enabled in phase9_permissions:
        conn.execute("""
            INSERT OR IGNORE INTO system_permissions (permission_key, display_name, description, is_enabled, updated_at)
            VALUES (?, ?, ?, ?, ?)
        """, (p_key, p_name, p_desc, p_enabled, now))

    conn.commit()


def create_database_backup() -> Path:
    """Create a timestamped backup of the active database before any schema change or migration."""
    import shutil
    from datetime import datetime
    
    current_db = get_db_path()
    backup_dir = current_db.parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = backup_dir / f"hevika_backup_{timestamp}.db"
    
    if current_db.exists():
        shutil.copy2(current_db, backup_path)
        logger.info(f"Database backed up successfully to: {backup_path}")
    return backup_path


def restore_database_backup(backup_path: Path) -> bool:
    """Restore database from a previous backup file (rollback mechanism)."""
    import shutil
    current_db = get_db_path()
    if not backup_path.exists():
        logger.error(f"Cannot restore: Backup file {backup_path} does not exist.")
        return False
    
    shutil.copy2(backup_path, current_db)
    logger.info(f"Database successfully rolled back to: {backup_path}")
    return True
