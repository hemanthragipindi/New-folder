# HEVIKA AI — Stage 6 Workstream A & F: Web Admin Portal Report (`H-031`)

**Date:** 2026-12-03  
**Milestone:** V2 Stabilization & Production Completion (`Stage 6 of 12`)  
**Target Portal Route:** `https://ai.hevikafunds.in/admin` (plus `#/admin` fallback)

---

## 1. Architecture & Routing Integration

- Kept existing React 18 + Vite + TypeScript frontend without framework migration.
- [`tauri.ts`](file:///A:/New%20folder/frontend/src/services/tauri.ts) and [`App.tsx`](file:///A:/New%20folder/frontend/src/App.tsx) resolve `/admin` and `#/admin` routes strictly inside web browser mode (`!tauriService.isTauri()`), preventing `/admin` URL resolution from interfering with the native Windows Tauri orb or desktop Dashboard windows.
- Lazy-loaded [`AdminPortalPage.tsx`](file:///A:/New%20folder/frontend/src/pages/AdminPortalPage.tsx) (`47.66 kB` / `10.19 kB` gzip) keeps public portal and desktop startup bundles minimal.
- [`PortalPage.tsx`](file:///A:/New%20folder/frontend/src/pages/PortalPage.tsx) integrates a footer `Admin Portal` navigation link (`href="/admin"`) and exposes user account sign-in + access code redemption via [`CloudAccountPanel.tsx`](file:///A:/New%20folder/frontend/src/components/CloudAccountPanel.tsx).
- `render.yaml` static site SPA rewrite (`/* -> /index.html`) already supports browser refreshes on `https://ai.hevikafunds.in/admin`.

---

## 2. Implemented Portal Capabilities

- **Admin Auth & Bootstrap View:** Checks `GET /api/v1/admin/bootstrap/status`. Displays standard Administrator Sign-In (`POST /api/v1/admin/auth/login`), and only exposes the First-Time Setup form (`POST /api/v1/admin/bootstrap`) while `initialized === false` (requiring server-side `ADMIN_BOOTSTRAP_TOKEN`).
- **Session Hygiene ([`adminApi.ts`](file:///A:/New%20folder/frontend/src/services/adminApi.ts)):** Stores privileged `hvk_adm_...` tokens strictly in `sessionStorage` (never `localStorage`), auto-clears on HTTP `401`, logout, or tab close, and performs zero `console.log` token output.
- **9 Functional Tabs (Server RBAC Gated via `filterVisibleAdminTabs`):**
  1. **Overview:** Live user counts (total/active/suspended), device counts, code lifecycle KPIs (total/redeemed/unused/expired/revoked), recent audit events, and backend service health (`database_ready`, `cloud_mode`, `ai_provider`, `groq_configured`, `primary_model`).
  2. **Users:** Real-time search (`email`, `usr_*`, display name), active device count & active tier tags, user detail inspection, confirmation-gated Suspend / Reactivate actions with optional audit reason.
  3. **Devices:** Unified view of Cloud `registered_devices` and LAN `paired_devices` with search, last-seen timestamps, and confirmation-gated Revoke actions.
  4. **Access Codes:** Single & batch (`1–100`) CSPRNG code generator (`tier`, `max_uses`, `expires_in_hours`, `entitlements`, `description`), **One-Time Plaintext Reveal Banner** with Copy / CSV export / Clear controls, status filter, masked prefixes (`HVK-XXXX-****-****`), per-code redemption history, Revoke, and Regenerate.
  5. **Redemptions:** Global access code redemption ledger (`code_prefix`, `user_email`, `tier`, `status`, `redeemed_at`).
  6. **Entitlements:** Active and historical user entitlement assignments and granted feature scopes.
  7. **Audit Logs:** Filterable administrative & security event feed showing actor, role, action, target, success/denied state, and sanitized metadata.
  8. **System Health:** Database health, Groq provider status, and live Server-Side RBAC Permission Matrix table.
  9. **Settings:** Super-admin Administrator Role Management (`super_admin` / `admin` / `support` / `viewer`) and Client Mandatory Update Policy threshold controls.

---

## 3. Verification Classification

- **Implemented & Automated Tested:** `/admin` route resolution isolation, RBAC navigation filtering, `401` expiry `sessionStorage` wipe, static security scan (`zero dangerouslySetInnerHTML`/`eval`/token logs), and strict `tsc -b && vite build` (`1,625` modules).
- **Implemented, Pending Live Hosted Browser Smoke (Post-Approval Deploy):** Interactive login & click-through on hosted `https://ai.hevikafunds.in/admin` (deployment intentionally deferred per Stage 6 rules).
