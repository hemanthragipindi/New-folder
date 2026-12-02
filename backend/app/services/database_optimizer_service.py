"""Database and Storage Optimization Service for HEVIKA AI.

Provides bounded in-memory LRU/TTL caching for frequent read operations,
tracks database size, WAL journaling performance, cache hit rates,
and executes PRAGMA optimize / ANALYZE operations safely without data modification.
"""

from pathlib import Path
import time
from typing import Any, Dict, Optional, Tuple

from app.core.logging import get_logger
from app.db.database import get_connection, get_db_path

logger = get_logger("hevika.db_optimizer")


class DatabaseOptimizerService:
    """Manages database performance monitoring and in-memory read caching."""

    # In-memory query cache: key -> (value, expires_at)
    _query_cache: Dict[str, Tuple[Any, float]] = {}
    _cache_hits: int = 0
    _cache_misses: int = 0
    _default_ttl_seconds: float = 3.0

    @classmethod
    def get_cached(cls, key: str) -> Optional[Any]:
        """Fetch item from memory cache if fresh."""
        now = time.time()
        entry = cls._query_cache.get(key)
        if entry:
            val, expires_at = entry
            if now < expires_at:
                cls._cache_hits += 1
                return val
            else:
                del cls._query_cache[key]
        cls._cache_misses += 1
        return None

    @classmethod
    def set_cached(cls, key: str, value: Any, ttl_seconds: Optional[float] = None) -> None:
        """Store item in bounded cache with expiration timestamp."""
        # Evict oldest entries if cache exceeds 1000 items
        if len(cls._query_cache) > 1000:
            # Drop 20% oldest items
            sorted_keys = sorted(cls._query_cache.keys(), key=lambda k: cls._query_cache[k][1])
            for k in sorted_keys[:200]:
                cls._query_cache.pop(k, None)

        ttl = ttl_seconds or cls._default_ttl_seconds
        cls._query_cache[key] = (value, time.time() + ttl)

    @classmethod
    def invalidate_cache_prefix(cls, prefix: str) -> None:
        """Evict cached entries matching a prefix (e.g. after database writes)."""
        keys_to_remove = [k for k in cls._query_cache if k.startswith(prefix)]
        for k in keys_to_remove:
            cls._query_cache.pop(k, None)

    @classmethod
    def get_database_statistics(cls) -> Dict[str, Any]:
        """Inspect active database size, page count, journal mode, and cache metrics."""
        from app.config import get_settings

        settings = get_settings()
        total_requests = cls._cache_hits + cls._cache_misses
        hit_rate_pct = round((cls._cache_hits / total_requests) * 100, 1) if total_requests > 0 else 100.0

        conn = get_connection()
        try:
            if settings.DATABASE_URL:
                row = conn.execute("SELECT pg_database_size(current_database()) AS db_bytes;").fetchone()
                db_bytes = int(row["db_bytes"]) if row and row["db_bytes"] is not None else 0
                file_size_kb = round(db_bytes / 1024, 1)
                return {
                    "db_file_path": "postgresql://neon-cloud",
                    "file_size_kb": file_size_kb,
                    "wal_size_kb": 0.0,
                    "total_size_kb": file_size_kb,
                    "page_size_bytes": 8192,
                    "page_count": db_bytes // 8192 if db_bytes else 0,
                    "journal_mode": "POSTGRES_WAL",
                    "synchronous_level": 1,
                    "cache_hits": cls._cache_hits,
                    "cache_misses": cls._cache_misses,
                    "cache_hit_rate_percent": hit_rate_pct,
                    "cached_items_count": len(cls._query_cache),
                }

            db_path = get_db_path()
            file_size_kb = round(db_path.stat().st_size / 1024, 1) if db_path.exists() else 0.0
            wal_path = Path(str(db_path) + "-wal")
            wal_size_kb = round(wal_path.stat().st_size / 1024, 1) if wal_path.exists() else 0.0

            page_size = conn.execute("PRAGMA page_size;").fetchone()[0]
            page_count = conn.execute("PRAGMA page_count;").fetchone()[0]
            journal_mode = conn.execute("PRAGMA journal_mode;").fetchone()[0].upper()
            synchronous = conn.execute("PRAGMA synchronous;").fetchone()[0]

            return {
                "db_file_path": str(db_path),
                "file_size_kb": file_size_kb,
                "wal_size_kb": wal_size_kb,
                "total_size_kb": round(file_size_kb + wal_size_kb, 1),
                "page_size_bytes": page_size,
                "page_count": page_count,
                "journal_mode": journal_mode,
                "synchronous_level": synchronous,
                "cache_hits": cls._cache_hits,
                "cache_misses": cls._cache_misses,
                "cache_hit_rate_percent": hit_rate_pct,
                "cached_items_count": len(cls._query_cache),
            }
        finally:
            conn.close()

    @classmethod
    def run_safe_maintenance(cls) -> Dict[str, Any]:
        """Runs dialect-safe optimize and ANALYZE to update query planner indexes."""
        from app.config import get_settings

        settings = get_settings()
        conn = get_connection()
        t0 = time.perf_counter()
        try:
            if not settings.DATABASE_URL:
                conn.execute("PRAGMA optimize;")
            conn.execute("ANALYZE;")
            conn.commit()
            duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            logger.info(f"Database safe maintenance completed in {duration_ms} ms")
            return {
                "status": "success",
                "duration_ms": duration_ms,
                "message": "Database optimizer statistics updated successfully.",
            }
        finally:
            conn.close()
