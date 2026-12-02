# HEVIKA AI — Stage 6 Workstream C: Entitlement System Report

**Date:** 2026-12-03  
**Milestone:** V2 Stabilization & Production Completion (`Stage 6 of 12`)

---

## 1. Entitlement Data Model & Tenant Isolation

- Stored in `user_entitlements` referencing `users(id)` (`ON DELETE CASCADE`) and optionally `access_codes(id)` (`ON DELETE SET NULL`).
- Fields tracked: `id`, `user_id`, `tier`, `features_json`, `source_type` (`'access_code'`), `source_code_id`, `status`, `granted_at`, `expires_at`, `revoked_at`, `updated_at`.
- User retrieval (`GET /api/v1/entitlements/me`) enforces `require_authenticated_user` and filters strictly `WHERE user_id = ?`, computing real-time active vs expired vs revoked state against current UTC time.

---

## 2. Client UI Integration

- [`CloudAccountPanel.tsx`](file:///A:/New%20folder/frontend/src/components/CloudAccountPanel.tsx) displays active tiers and enables authenticated users (both Desktop Settings and Web Portal [`PortalPage.tsx`](file:///A:/New%20folder/frontend/src/pages/PortalPage.tsx)) to redeem access codes cleanly.
- Admin Portal provides global entitlement inspection (`GET /api/v1/admin/entitlements`) and per-user entitlement visibility (`GET /api/v1/admin/users/{user_id}`).

---

## 3. Verification Classification

- **Implemented & Tested:** `test_access_codes_lifecycle_concurrency_and_isolation` proved User A redeeming a `pro` code sees `pro` in `/api/v1/entitlements/me` while User B sees `[]` (`active_tiers`), and [`test_stage6_admin_and_access_codes.py`](file:///A:/New%20folder/backend/tests/test_stage6_admin_and_access_codes.py) passed cleanly.
- **Scope Note:** Tier-based feature quota enforcement on `/ai/chat` or Groq model selection was not expanded beyond entitlement issuance/inspection in Stage 6 (documented as future gating hook).
