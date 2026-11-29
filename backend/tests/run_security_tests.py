"""Direct standalone test runner for Phase 10 Module 2 Security Tests."""

import sys
import time

sys.path.insert(0, r"A:\New folder\backend")

import tests.test_phase10_module2_security as t

test_functions = [
    ("Test 01: Missing Bearer Token", t.test_01_missing_bearer_token),
    ("Test 02: Invalid / Malformed Token", t.test_02_invalid_token),
    ("Test 03: Expired Pairing Session", t.test_03_expired_pairing_session),
    ("Test 04: Revoked Device Token", None),  # requires test_devices
    ("Test 05: Unauthorized Device Capability Gating", None),  # requires test_devices
    ("Test 06: Cross-Device Data Access Spoofing", None),  # requires test_devices
    ("Test 07: Workflow Approval Token Replay", t.test_07_workflow_approval_token_replay),
    ("Test 08: Loopback Isolation for Desktop Endpoints", t.test_08_loopback_isolation_for_desktop_endpoints),
    ("Test 09: Rate Limiting Excessive Requests", t.test_09_rate_limiting_excessive_requests),
    ("Test 10: LAN Access Disabled Rejection", t.test_10_lan_access_disabled_rejection),
    ("Test 11: LAN Access with Unpaired Device Rejection", t.test_11_lan_access_unpaired_device_rejection),
    ("Test 12: Valid Paired-Device Sync Roundtrip", None),  # requires test_devices
    ("Test 13: File Service Permission Error Handling", t.test_13_file_service_permission_error_handling),
]

passed = 0
failed = 0

print("=" * 70)
print("  HEVIKA AI — PHASE 10 MODULE 2: SECURITY VERIFICATION SUITE")
print("=" * 70)

# 1. Run tests with context
with t.setup_test_devices_context() as devices_fixture:
    for name, fn in test_functions:
        t0 = time.time()
        try:
            if fn is None:
                if "Test 04" in name:
                    t.test_04_revoked_token(devices_fixture)
                elif "Test 05" in name:
                    t.test_05_unauthorized_device_permissions(devices_fixture)
                elif "Test 06" in name:
                    t.test_06_cross_device_data_access_prevention(devices_fixture)
                elif "Test 12" in name:
                    t.test_12_valid_paired_device_synchronization(devices_fixture)
            else:
                fn()
            elapsed_ms = (time.time() - t0) * 1000
            print(f"  [PASS] {name:50} ({elapsed_ms:6.1f} ms)")
            passed += 1
        except Exception as e:
            elapsed_ms = (time.time() - t0) * 1000
            print(f"  [FAIL] {name:50} ({elapsed_ms:6.1f} ms) -> {e}")
            failed += 1

print("=" * 70)
print(f"RESULTS: {passed} PASSED, {failed} FAILED (Total: {passed + failed})")
print("=" * 70)

if failed > 0:
    sys.exit(1)
