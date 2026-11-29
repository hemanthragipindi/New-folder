import sys
sys.path.insert(0, 'A:/New folder/backend')
from app.db.database import init_db, get_connection

init_db()
conn = get_connection()
tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
phase9_tables = [t for t in tables if t in ('paired_devices', 'pairing_sessions', 'sync_change_log')]
print("Phase 9 Tables Found:", phase9_tables)
perm_count = conn.execute("SELECT COUNT(*) FROM system_permissions").fetchone()[0]
print("Total Permissions:", perm_count)
assert len(phase9_tables) == 3, f"Expected 3 tables, got {len(phase9_tables)}"
assert perm_count >= 15, f"Expected at least 15 permissions, got {perm_count}"
print("Phase 9 DB Schema Verification Passed successfully!")
