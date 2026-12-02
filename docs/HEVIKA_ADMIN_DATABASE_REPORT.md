# HEVIKA AI — Stage 6 Workstream D: Admin & Access Code Database Architecture Report

**Date:** 2026-12-03  
**Milestone:** V2 Stabilization & Production Completion (`Stage 6 of 12`)  
**Modified File:** [`backend/app/db/database.py`](file:///A:/New%20folder/backend/app/db/database.py)

---

## 1. Dual-Dialect Tables & Constraints (SQLite + Neon PostgreSQL)

All 6 new tables were added idempotently via `CREATE TABLE IF NOT EXISTS` in both `_init_postgres_db` and `_init_sqlite_db`, preserving all existing user, device, conversation, memory, and workflow data:

1. `admin_users`: `id` PK, `user_id` `UNIQUE REFERENCES users(id) ON DELETE CASCADE`, `role`, `is_active`, `granted_by`, `notes`, timestamps. Index: `idx_admin_users_role(role, is_active)`.
2. `admin_sessions`: `id` PK, `admin_id` FK -> `admin_users(id)`, `user_id` FK -> `users(id)`, `token_hash` `UNIQUE`, `ip_address`, `user_agent`, `created_at`, `expires_at`, `last_used_at`, `revoked_at`. Indexes: `idx_admin_sessions_token`, `idx_admin_sessions_admin`.
3. `access_codes`: `id` PK, `code_hash` `UNIQUE`, `code_prefix`, `batch_id`, `tier`, `entitlements_json`, `description`, `max_uses`, `uses_count`, `expires_at`, `revoked_at`, `revoked_by`, `revoked_reason`, `created_by`, timestamps. Indexes: `idx_access_codes_status`, `idx_access_codes_batch`.
4. `access_code_redemptions`: `id` PK, `code_id` FK -> `access_codes(id)`, `user_id` FK -> `users(id)`, `tier`, `status`, `ip_address`, `redeemed_at`, **`UNIQUE (code_id, user_id)`**. Indexes: `idx_redemptions_user`, `idx_redemptions_code`.
5. `user_entitlements`: `id` PK, `user_id` FK -> `users(id)`, `tier`, `features_json`, `source_type`, `source_code_id` FK -> `access_codes(id) ON DELETE SET NULL`, `status`, timestamps. Index: `idx_user_entitlements_user`.
6. `admin_audit_logs`: `id` PK, `actor_admin_id`, `actor_user_id`, `actor_email`, `actor_role`, `action`, `target_type`, `target_id`, `success`, `details_json`, `ip_address`, `created_at`. Indexes: `idx_admin_audit_created`, `idx_admin_audit_actor`.

---

## 2. Transactional Safety & Migration Testing

- Added `begin_immediate_transaction(conn)` in [`database.py`](file:///A:/New%20folder/backend/app/db/database.py) issuing `BEGIN IMMEDIATE;` on SQLite and relying on `psycopg2` row-locking transaction semantics on PostgreSQL.
- Verified additive non-destructive migration via isolated script (`verify_stage6_migration.py`) upgrading a legacy V1 SQLite DB containing `users` -> `STAGE6_MIGRATION_OK` with all existing user records intact.
- Production Neon PostgreSQL was intentionally untouched during Stage 6 (`HEVIKA_TEST_USE_CLOUD_DB` never set).
