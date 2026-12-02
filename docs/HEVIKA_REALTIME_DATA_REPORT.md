# HEVIKA AI — Stage 5 Workstream A: Real-Time Data, Persistence & Cross-Device Sync Report

**Date:** 2026-12-03  
**Milestone:** V2 Stabilization & Production Completion (`Stage 5 of 12`)  
**Scope:** SQLite & PostgreSQL Schema Parity, Persistence Across Restarts, Idempotency, Offline Recovery, Multi-Tenant Isolation, and Two-Way Delta Synchronization.

---

## 1. Root Causes Identified & Fixed

1. **Multi-Tenant Schema & Dialect Drift ([`database.py`](file:///A:/New%20folder/backend/app/db/database.py)):**
   - SQLite ran legacy `ALTER TABLE personal_memories` migrations before creating `personal_memories`, risking startup failures on fresh databases, and omitted `owner_id`, `updated_at`, `client_message_id`, and `idempotency_key` columns across key tables.
   - PostgreSQL initialization (`_init_postgres_db`) skipped shared default seed helpers (`_seed_phase6_defaults`, `_seed_phase7_defaults`, `_seed_phase8_defaults`, `_seed_phase9_defaults`), and `"lan_companion_access"` was missing from `_seed_phase9_defaults`.
   - `DatabaseOptimizerService` ran SQLite-only `PRAGMA` statements unconditionally even when `settings.DATABASE_URL` pointed at PostgreSQL.
   - **Fixes:** Reordered SQLite `CREATE TABLE` vs `ALTER TABLE` migrations, added `owner_id`, `updated_at`, `client_message_id`, and `idempotency_key` columns/indexes across SQLite and PostgreSQL, set SQLite `timeout=15.0` and `PRAGMA busy_timeout = 5000`, added `_initialized_target` tracking + `close_postgres_pool()` wired into [`main.py`](file:///A:/New%20folder/backend/app/main.py) shutdown, added `pg_database_size(current_database())` handling to [`database_optimizer_service.py`](file:///A:/New%20folder/backend/app/services/database_optimizer_service.py), and unified all shared seed helpers.

2. **Conversation Durability, Ordering, and Client Idempotency ([`conversation_service.py`](file:///A:/New%20folder/backend/app/services/conversation_service.py), [`ai.py`](file:///A:/New%20folder/backend/app/api/v1/endpoints/ai.py)):**
   - `get_context_messages` and message queries lacked deterministic tie-breaking `(created_at ASC, id ASC)` / `(updated_at DESC, id DESC)`, lacked `client_message_id` deduplication across retries, omitted `PATCH /api/v1/ai/conversations/{id}` (`update_conversation_title`) and `DELETE /api/v1/ai/conversations/{id}/messages/{msg_id}` (`delete_message`), and did not emit sync deltas on mutations.
   - Streamed assistant completions could persist unsanitized replies on interrupted/edge paths.
   - **Fixes:** Enforced `owner_id` scoping + `client_message_id` deduplication, added title-rename & single-message delete routes + service methods, emitted `CrossDeviceSyncService.record_change` on mutations, escaped untrusted XML profile attributes (`_escape_untrusted_xml`), and sanitized streamed `complete_reply`.

3. **Two-Way Sync Isolation, Ordering & Conflict Resolution ([`cross_device_sync_service.py`](file:///A:/New%20folder/backend/app/services/cross_device_sync_service.py), [`cross_device.py`](file:///A:/New%20folder/backend/app/api/v1/endpoints/cross_device.py), [`security.py`](file:///A:/New%20folder/backend/app/core/security.py)):**
   - `get_authenticated_device` did not select `owner_id`; `record_change`, `pull_changes`, and `push_changes` were not scoped per `owner_id`.
   - `pull_changes` applied `source_device_id != ?` filtering after SQL `LIMIT`, risking empty/short pages on active devices, and did not tie-break `(timestamp ASC, id ASC)`.
   - `_apply_single_change` skipped `idempotency_key` deduplication, `MESSAGE` `DELETE` mutations, `'done'` -> `'completed'` task status mapping, content sanitization, server UTC log timestamps, and timestamp-based Last-Write-Wins (LWW) checks across tasks, reminders, events, memories, and conversations.
   - Remote workflow approval updated DB state without executing approved workflows; `LANSecurityManager.is_path_allowed_on_lan` raised `NameError` from a missing `import os`.
   - **Fixes:** Fixed all items above; [`cross_device_sync_service.py`](file:///A:/New%20folder/backend/app/services/cross_device_sync_service.py) now enforces LWW (`updated_at`), returns `True` on benign LWW stale skips, scopes `get_workflows_for_mobile(owner_id)`, and dispatches `AgentOrchestratorService.run_workflow` on remote approval.

---

## 2. Client-Side Persistence & Offline Sync Recovery

- **Desktop Frontend ([`api.ts`](file:///A:/New%20folder/frontend/src/services/api.ts), [`ChatPage.tsx`](file:///A:/New%20folder/frontend/src/pages/ChatPage.tsx), [`CloudAccountPanel.tsx`](file:///A:/New%20folder/frontend/src/components/CloudAccountPanel.tsx), [`SettingsPage.tsx`](file:///A:/New%20folder/frontend/src/pages/SettingsPage.tsx)):** Fixed cloud thread state persistence, client message retry deduplication via `client_message_id`, account switching event synchronization (`hevika-auth-changed`), and clean disconnect cleanup.
- **Android Companion ([`storage.ts`](file:///A:/New%20folder/mobile/src/services/storage.ts), [`sync_engine.ts`](file:///A:/New%20folder/mobile/src/services/sync_engine.ts), [`ChatScreen.tsx`](file:///A:/New%20folder/mobile/src/screens/ChatScreen.tsx)):** Added encrypted/persistent storage keys (`hevika_pairing_meta`, `hevika_offline_queue`, `hevika_cached_messages`, `hevika_cached_tasks`, `hevika_active_conversation_id`, `hevika_sync_cursor`), selective offline queue removal (retaining failed/retriable mutations and quarantining invalid ones instead of wiping the whole queue), `'done'` <-> `'completed'` task mapping, and `'message'` delta pull handling.

---

## 3. Verification Status & Honest Boundaries

| Aspect | Status | Evidence |
| :--- | :--- | :--- |
| Fresh SQLite schema, `owner_id`, `client_message_id` dedup | **Verified (Pytest + Live Runtime)** | `test_sqlite_fresh_schema_owner_columns_and_conversation_dedup` (`237/237` pytest); live Uvicorn restart benchmark confirmed conversation/memory/task persistence across process kill & reboot (`persisted_*_after_restart: true`). |
| Cross-device sync LWW, echo pre-filtering, message delete, tenant isolation | **Verified (Pytest + Live HTTP)** | `test_cross_device_sync_owner_isolation_lww_and_message_delete`; live paired-device `GET /api/v1/sync/pull` (`20.56 ms`, `3` delta changes). |
| Postgres SQL dialect & pool shutdown paths | **Unit-Tested Locally** | `test_action_intent_pdf_and_database_optimizer_postgres_dialect` (`pg_database_size`); live production Neon PostgreSQL was intentionally left untouched per Stage 5 boundary rules. |
