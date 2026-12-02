# HEVIKA AI — Stage 6 Workstream C: Access Code Lifecycle Report (`H-032`)

**Date:** 2026-12-03  
**Milestone:** V2 Stabilization & Production Completion (`Stage 6 of 12`)  
**Primary Files:** [`access_code_service.py`](file:///A:/New%20folder/backend/app/services/access_code_service.py), [`access_codes.py`](file:///A:/New%20folder/backend/app/api/v1/endpoints/access_codes.py), [`admin.py`](file:///A:/New%20folder/backend/app/api/v1/endpoints/admin.py)

---

## 1. Cryptographic Generation & One-Time Disclosure

- Generated via Python `secrets.choice` across a 32-symbol unambiguous uppercase alphabet (`23456789ABCDEFGHJKLMNPQRSTUVWXYZ`), formatted `HVK-XXXX-XXXX-XXXX` (**60 bits of entropy**).
- Hashed with keyed HMAC-SHA256 (`hash_access_code`, peppered with `ACCESS_CODE_PEPPER` environment variable).
- Only `code_prefix` (`HVK-XXXX`) and `code_hash` are stored in `access_codes`. Plaintext codes are returned **strictly once** inside the `POST /api/v1/admin/access-codes` and `POST /api/v1/admin/access-codes/{id}/regenerate` responses and never stored or logged.
- Batch creation (`count` 1..100), configurable `max_uses` (`1..10000`), expiration (`expires_in_hours` / `expires_at`), `tier`, `entitlements`, `description`, `revoke`, and `regenerate` are all supported and audited.

---

## 2. Atomic Race-Safe Redemption Flow

`AccessCodeService.redeem_access_code` runs inside an atomic serialized transaction (`begin_immediate_transaction(conn)`):
1. Normalize & HMAC-SHA256 hash submitted code.
2. Check existence (`404`), `revoked_at IS NULL` (`400`), `expires_at > now` (`400`), and duplicate `(code_id, user_id)` in `access_code_redemptions` (`409`).
3. Execute atomic conditional increment:
   ```sql
   UPDATE access_codes
   SET uses_count = uses_count + 1, updated_at = ?
   WHERE id = ? AND revoked_at IS NULL AND uses_count < max_uses AND (expires_at IS NULL OR expires_at > ?)
   ```
   Requires `rowcount == 1`, rolling back immediately if `0`.
4. Insert `access_code_redemptions` (`UNIQUE(code_id, user_id)` DB constraint) + `user_entitlements` + sanitized `admin_audit_logs` record inside the same commit.
5. Brute-force protected via dual IP + per-user `redeem_limiter` (`6 requests / 60s` -> `HTTP 429`).

---

## 3. Verification Classification

- **Implemented & Concurrency Tested:** `test_access_codes_lifecycle_concurrency_and_isolation` verified one-time plaintext disclosure, secret scrubbing in list/audit responses, single/multi-use redemption, expiry/revocation/duplicate rejections, regeneration, and a **6-thread concurrent race on `max_uses=2`** yielding strictly `2` successful redemptions and `4` `409` rejections.
- **Note:** Production `ACCESS_CODE_PEPPER` must be configured in Render environment variables prior to live code issuance.
