# HEVIKA AI — Phase 9: Android Mobile Application & Windows Cross-Device Ecosystem
## Architecture & Technical Specification

**Version:** 1.0.0  
**Phase:** 9 of 10  
**System Architecture:** Hybrid Desktop Hub (Windows 11) + Companion Edge Node (Android React Native)  
**Core Motto:** *Your Intelligence. Your Devices. Your Control.*

---

## 1. Executive Summary

Phase 9 integrates HEVIKA AI into a seamless multi-device intelligence ecosystem. The Windows desktop installation remains the primary local inference host, running heavy neural models via Ollama and maintaining the master SQLite database. The Android mobile companion (`mobile/`) connects to this host over authenticated local network sessions, enabling:
- Real-time AI chat with conversation history synchronization.
- Voice-driven mobile interactions with a 6-state dynamic assistant orb.
- Secure zero-trust device pairing with single-use cryptographic QR tokens and 6-digit PIN challenges.
- Incremental, delta-based two-way synchronization of personal memories, tasks, reminders, and calendar events.
- Remote monitoring of Phase 7 autonomous workflows with cryptographic single-use approvals.
- High-efficiency, battery-conserving mobile design with offline queuing and automatic network recovery.

---

## 2. Cross-Device Network & Security Topology

```
+-----------------------------------------------------------+
|                      WINDOWS DESKTOP                      |
|                                                           |
|  +------------------+             +--------------------+  |
|  |   Tauri 2 GUI    | <---------> |  FastAPI Backend   |  |
|  | (Devices Page /  |             |  (Port 8000)       |  |
|  |  QR Generator)   |             |  - Pairing Service |  |
|  +------------------+             |  - Sync Engine     |  |
|                                   |  - SQLite (WAL)    |  |
|                                   +---------^----------+  |
|                                             |             |
|                                             | Local LAN   |
|                                             | TLS / HMAC  |
+---------------------------------------------|-------------+
                                              |
                                              | Encrypted Bearer Token
                                              v
+-----------------------------------------------------------+
|                      ANDROID MOBILE                       |
|                                                           |
|  +-----------------------------------------------------+  |
|  |         React Native + Expo App (mobile/)           |  |
|  |  - Dynamic 6-State AI Orb (Idle/Listen/Think/etc)   |  |
|  |  - Real-time Chat Streaming                         |  |
|  |  - Two-Way Delta Sync Engine & Offline Queue        |  |
|  |  - Remote Workflow Approval Card                    |  |
|  |  - Encrypted Token Storage                          |  |
|  +-----------------------------------------------------+  |
+-----------------------------------------------------------+
```

### 2.1 Zero-Trust Device Pairing Lifecycle
1. **Challenge Generation**: The desktop app requests `POST /api/v1/pairing/start`. The backend creates a 5-minute single-use session with a cryptographic `qr_token` and a 6-digit numeric `session_code`.
2. **Scan / Code Entry**: The Android user scans the QR code or manually inputs the PIN. Android generates an identifier and submits `POST /api/v1/pairing/request`.
3. **Desktop Authorization**: The desktop UI detects the incoming pairing request, displaying the device name, model, IP address, and requested permissions.
4. **Mutual Approval**: Upon desktop user approval (`POST /api/v1/pairing/approve`), a high-entropy device bearer token is generated and hashed with SHA-256 for persistent database storage. The raw bearer token is securely returned to Android and saved in persistent local storage.
5. **Revocation**: The desktop user can instantly revoke any device at any time, invalidating the bearer token immediately.

---

## 3. Database Schema Extensions (Additive)

### 3.1 `paired_devices`
Stores authorized mobile devices, their cryptographic token hashes, and granted capability permissions.
- `id` (TEXT PRIMARY KEY)
- `device_name` (TEXT NOT NULL)
- `device_type` (TEXT NOT NULL DEFAULT 'android')
- `public_key` (TEXT)
- `auth_token_hash` (TEXT NOT NULL)
- `paired_at` (TEXT NOT NULL)
- `last_seen_at` (TEXT NOT NULL)
- `status` (TEXT NOT NULL DEFAULT 'active')
- `permissions_json` (TEXT NOT NULL)
- `ip_address` (TEXT)
- `device_model` (TEXT)
- `os_version` (TEXT)

### 3.2 `pairing_sessions`
Ephemeral sessions for active pairing ceremonies with 5-minute time-to-live.
- `id` (TEXT PRIMARY KEY)
- `session_code` (TEXT NOT NULL UNIQUE)
- `qr_token` (TEXT NOT NULL UNIQUE)
- `status` (TEXT NOT NULL DEFAULT 'pending')
- `expires_at` (TEXT NOT NULL)
- `created_at` (TEXT NOT NULL)
- `client_metadata_json` (TEXT)

### 3.3 `sync_change_log`
High-speed append-only ledger for delta synchronization across entities (conversations, messages, tasks, calendar events, personal memories).
- `id` (TEXT PRIMARY KEY)
- `entity_type` (TEXT NOT NULL)
- `entity_id` (TEXT NOT NULL)
- `operation` (TEXT NOT NULL - INSERT / UPDATE / DELETE)
- `data_json` (TEXT)
- `timestamp` (TEXT NOT NULL)
- `source_device_id` (TEXT NOT NULL)

---

## 4. Two-Way Delta Sync Engine

1. **Pull (Mobile -> Windows)**:
   Mobile queries `GET /api/v1/sync/pull?since={timestamp}&device_id={id}`.
   Desktop returns all changes recorded in `sync_change_log` since the provided timestamp cursor.
2. **Push (Mobile -> Windows)**:
   Mobile sends batched local offline mutations `POST /api/v1/sync/push`.
   Desktop applies changes transactionally with conflict resolution:
   - *Last-Write-Wins* based on UTC timestamp.
   - Preserves desktop integrity if conflict detected.
3. **Offline Queueing**:
   When mobile is disconnected from desktop (e.g. laptop closed or sleep mode), mutations are stored locally in mobile SQLite / secure storage. Once reconnection is established, the queue is automatically flushed and synchronized.

---

## 5. Remote Workflow Monitoring & Approval Protocol

- Mobile fetches active workflows from `GET /api/v1/sync/workflows`.
- Sensitive operations requiring Phase 7 human-in-the-loop confirmation present a dedicated **Approval Card** on Android.
- Mobile responds with `POST /api/v1/sync/workflows/{id}/approve` or `reject`.
- The single-use confirmation token is verified against `workflow_approvals`. The approval event is logged with the mobile device ID and IP address into `action_audit_log`.

---

## 6. Mobile UI/UX Design System

- **Palette**: Dark cosmic canvas (`#07090e`), Cyan cyber accents (`#00f0ff`), Royal violet glows (`#8a2be2`), Crisp slate typography (`#e2e8f0`).
- **HP Monogram**: Signature clean geometric monogram on headers and loading screens.
- **6-State Animated AI Orb**:
  1. *Idle*: Gentle breathing glow (cyan/violet).
  2. *Listening*: Pulsing radial rings matching user speech volume.
  3. *Thinking*: Rapid orbiting particle arcs.
  4. *Speaking*: Dynamic undulating wave frequencies.
  5. *Offline*: Dim amber halo indicating disconnection.
  6. *Error*: Soft crimson flicker with diagnostic tooltip.

---
*HEVIKA AI Architecture Specification — Phase 9*
