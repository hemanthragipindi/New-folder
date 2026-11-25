"""Database connection and table initialization for SQLite."""

import sqlite3
import threading
from pathlib import Path
from typing import Optional
from app.config import get_settings
from app.core.logging import get_logger

logger = get_logger("hevika.db")
_init_lock = threading.Lock()
_initialized = False


def get_db_path() -> Path:
    """Resolve database path relative to project root."""
    settings = get_settings()
    path = Path(settings.SQLITE_DB_PATH)
    if not path.is_absolute():
        # Project root is two levels up from app/ (A:/New folder/)
        root = Path(__file__).resolve().parent.parent.parent.parent
        path = root / settings.SQLITE_DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Return a configured SQLite connection with foreign keys and Row factory enabled."""
    global _initialized
    target_path = db_path or get_db_path()

    if not _initialized:
        with _init_lock:
            if not _initialized:
                init_db(target_path)
                _initialized = True

    conn = sqlite3.connect(str(target_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def init_db(db_path: Optional[Path] = None) -> None:
    """Initialize database tables and indexes."""
    target_path = db_path or get_db_path()
    logger.debug(f"Ensuring SQLite schema at: {target_path}")

    conn = sqlite3.connect(str(target_path), check_same_thread=False)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                model TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                tokens INTEGER,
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

        conn.commit()
    finally:
        conn.close()
