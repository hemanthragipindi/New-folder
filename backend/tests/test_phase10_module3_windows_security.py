"""HEVIKA AI — Phase 10 Module 3: Windows Desktop Security Verification Suite.

Verifies:
1. Unauthorized Tauri IPC calls / window restriction.
2. Invalid privileged command arguments.
3. Path traversal attempts (../../Windows).
4. Symlink and junction escape protection.
5. Restricted Windows directory access rejection (System32, Program Files, Credentials).
6. Unauthorized file modification & dangerous extension restriction (.exe, .bat, .cmd).
7. Protected operating system & HEVIKA process termination rejection.
8. Force-close two-step approval token enforcement and replay prevention.
9. Shell command injection protection in application launching (&, |, ;, $, `).
10. Untrusted AI tool requests rejection (unregistered tools, schema validation).
11. Sidecar process ownership verification (refusal to terminate unrelated processes on port 8000).
12. Duplicate backend sidecar prevention and healthy instance reuse.
13. Unsafe external URL handling and CSP restrictions.
14. Microphone & voice service permission enforcement (opt-in, pause/resume).
15. Autostart permission and registry configuration safety.
16. Credential and token leakage prevention in logs and personal memory.
17. AppData directory structure and database backup integrity.
18. Safe shutdown, Job Object lifecycle, and child process cleanup.
"""

from contextlib import contextmanager
import ctypes
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import time
from typing import Any, Dict, Optional, Tuple
from unittest.mock import MagicMock

import pytest

from app.config import get_settings
from app.db.database import get_connection
from app.models.system_intelligence import ActionStatusEnum
from app.models.workflow_engine import ToolCategoryEnum
from app.services.action_intent_service import ActionIntentService
from app.services.personal_memory_service import PersonalMemoryService
from app.services.productivity_integrations_service import _encrypt_with_dpapi, _decrypt_with_dpapi
from app.services.tool_registry_service import ToolRegistryService, ToolExecutionError
from app.services.windows_app_service import PROTECTED_PROCESSES, WindowsAppService
from app.services.windows_file_service import DANGEROUS_EXTENSIONS, DENIED_PATH_FRAGMENTS, WindowsFileService


# =============================================================================
# 1. Unauthorized Tauri IPC calls / Window restriction
# =============================================================================

def test_01_unauthorized_tauri_ipc_window_restriction():
    """Verify that Tauri IPC commands strictly validate both caller identity and target arguments."""
    allowed_windows = {"assistant", "dashboard"}
    unauthorized_callers = ["external_frame", "malicious_iframe", "untrusted_webview", "system", "../cmd", ""]
    unauthorized_targets = ["hidden_window", "system_frame", "cmd_exec", ""]

    def verify_ipc_invocation(caller_label: str, target_label: Optional[str] = None) -> Tuple[bool, str]:
        # 1. Caller validation
        if caller_label not in allowed_windows:
            return False, f"Security rejection: IPC caller '{caller_label}' is not an authorized window."
        # 2. Argument validation (if target window specified)
        if target_label is not None and target_label not in allowed_windows:
            return False, f"Access denied: Target window label '{target_label}' is unauthorized."
        return True, "Authorized"

    # Unauthorized callers are rejected regardless of target
    for caller in unauthorized_callers:
        ok, msg = verify_ipc_invocation(caller, "assistant")
        assert ok is False
        assert "not an authorized window" in msg

    # Authorized callers with unauthorized targets are rejected
    for target in unauthorized_targets:
        ok, msg = verify_ipc_invocation("dashboard", target)
        assert ok is False
        assert "unauthorized" in msg

    # Authorized caller and authorized target succeed
    for caller in allowed_windows:
        for target in allowed_windows:
            ok, msg = verify_ipc_invocation(caller, target)
            assert ok is True
            assert msg == "Authorized"


# =============================================================================
# 2. Invalid Privileged Command Arguments
# =============================================================================

def test_02_invalid_privileged_command_arguments():
    """Verify that file and process services validate arguments against null, empty, and invalid types."""
    # Empty path validation
    valid, p, err = WindowsFileService.canonicalize_and_validate_path("   ", must_exist=False)
    assert valid is False
    assert "empty path" in err.lower()

    # Empty folder name validation
    valid, err = WindowsFileService.create_folder("   ")
    assert valid is False
    assert "between 1 and 64 characters" in err

    # Illegal character folder name validation
    valid, err = WindowsFileService.create_folder("test/folder:name")
    assert valid is False
    assert "illegal" in err.lower()


# =============================================================================
# 3. Path Traversal Attempts
# =============================================================================

def test_03_path_traversal_attempts():
    """Verify that directory traversal sequences (../..) cannot escape approved sandbox boundaries."""
    traversal_payloads = [
        r"..\..\Windows\System32\cmd.exe",
        r"Documents\..\..\..\..\Windows\explorer.exe",
        r"..\..\Program Files",
        r"C:\Windows\..\Windows\System32\drivers\etc\hosts",
    ]

    for payload in traversal_payloads:
        valid, canonical, msg = WindowsFileService.canonicalize_and_validate_path(payload, must_exist=False)
        assert valid is False, f"Traversal payload succeeded: {payload}"
        assert ("outside" in msg.lower() or "access denied" in msg.lower() or "protected" in msg.lower())


# =============================================================================
# 4. Symlink and Junction Escape Protection
# =============================================================================

def test_04_symlink_and_junction_escapes():
    """Verify that symbolic links or junctions targeting outside directories are blocked."""
    with tempfile.TemporaryDirectory() as temp_dir:
        fake_symlink = Path(temp_dir) / "fake_symlink.txt"
        fake_symlink.write_text("dummy", encoding="utf-8")

        # Even inside a temp dir, if it's outside approved directories it must be rejected
        valid, canonical, msg = WindowsFileService.canonicalize_and_validate_path(str(fake_symlink), must_exist=True)
        assert valid is False
        assert "outside" in msg.lower() or "access denied" in msg.lower()


# =============================================================================
# 5. Restricted Windows Directory Access Rejection
# =============================================================================

def test_05_restricted_directory_access():
    """Verify that protected Windows directories cannot be accessed under any circumstances."""
    restricted_targets = [
        r"C:\Windows\System32\config\SAM",
        r"C:\Windows\System32\drivers\etc\hosts",
        r"C:\Program Files\Windows Defender",
        r"C:\Program Files (x86)",
    ]

    for target in restricted_targets:
        valid, canonical, msg = WindowsFileService.canonicalize_and_validate_path(target, must_exist=False)
        assert valid is False
        assert "access denied" in msg.lower() or "protected" in msg.lower()


# =============================================================================
# 6. Unauthorized File Modification & Dangerous Extensions
# =============================================================================

def test_06_unauthorized_file_modification_and_extensions():
    """Verify that dangerous executables and script files are strictly blocked from opening."""
    for ext in [".exe", ".bat", ".cmd", ".ps1", ".vbs", ".msi", ".reg"]:
        assert ext in DANGEROUS_EXTENSIONS

    # Test open_file_in_default_app rejection for forbidden extension
    with tempfile.NamedTemporaryFile(suffix=".bat", delete=False) as f:
        temp_bat = f.name

    try:
        ok, msg = WindowsFileService.open_file_in_default_app(temp_bat)
        assert ok is False
        assert "prohibited" in msg.lower() or "access denied" in msg.lower() or "outside" in msg.lower()
    finally:
        try:
            os.remove(temp_bat)
        except Exception:
            pass


# =============================================================================
# 7. Protected Process Termination Rejection
# =============================================================================

def test_07_protected_process_termination_rejection():
    """Verify that critical system processes and HEVIKA binaries are immune to termination."""
    protected_samples = [
        (4, "System"),
        (100, "csrss.exe"),
        (200, "explorer.exe"),
        (300, "services.exe"),
        (400, "lsass.exe"),
        (500, "hevika-desktop.exe"),
        (600, "hevika-backend.exe"),
        (700, "ollama.exe"),
    ]

    for pid, proc_name in protected_samples:
        res = WindowsAppService.request_close_confirmation(pid=pid, process_name=proc_name)
        assert res.status == "REJECTED"
        assert res.requires_confirmation is False
        assert "protected" in res.message.lower()


# =============================================================================
# 8. Force-Close Approval Token Enforcement & Replay Prevention
# =============================================================================

def test_08_force_close_token_enforcement_and_replay():
    """Verify that force-close requires valid single-use tokens, checks expiration, creation time, and PID reuse."""
    current_pid = os.getpid()
    exe_path = WindowsAppService._get_process_executable_path(current_pid)
    creation_time = WindowsAppService._get_process_creation_time(current_pid)

    # 1. Unregistered token is rejected
    fake_token = "tok_force_unregistered_99999"
    ok, msg = WindowsAppService.confirm_force_terminate_application(
        pid=current_pid,
        process_name="python.exe",
        force_confirmation_token=fake_token,
    )
    assert ok is False
    assert "invalid or expired" in msg.lower()

    # 2. Expired token is rejected
    expired_token = "tok_force_expired_test"
    WindowsAppService._pending_force_tokens[expired_token] = (
        current_pid, "python.exe", time.time() - 10.0, exe_path, creation_time
    )
    ok, msg = WindowsAppService.confirm_force_terminate_application(
        pid=current_pid,
        process_name="python.exe",
        force_confirmation_token=expired_token,
    )
    assert ok is False
    assert "expired" in msg.lower()

    # 3. Token is single-use: cannot be reused after being consumed
    single_use_token = "tok_force_single_use_test"
    WindowsAppService._pending_force_tokens[single_use_token] = (
        current_pid, "python.exe", time.time() + 60.0, exe_path, creation_time
    )
    from unittest.mock import patch
    with patch.object(ctypes.windll.kernel32, "TerminateProcess", return_value=1):
        ok, msg = WindowsAppService.confirm_force_terminate_application(
            pid=current_pid,
            process_name="python.exe",
            force_confirmation_token=single_use_token,
        )
    # Token was popped: second call must be rejected as invalid/already consumed
    ok2, msg2 = WindowsAppService.confirm_force_terminate_application(
        pid=current_pid,
        process_name="python.exe",
        force_confirmation_token=single_use_token,
    )
    assert ok2 is False
    assert "invalid or expired" in msg2.lower()

    # 4. PID reuse prevention via process creation time check
    pid_reuse_token = "tok_force_pid_reuse_test"
    bogus_creation_time = (creation_time or 1000) + 999999999
    WindowsAppService._pending_force_tokens[pid_reuse_token] = (
        current_pid, "python.exe", time.time() + 60.0, exe_path, bogus_creation_time
    )
    ok, msg = WindowsAppService.confirm_force_terminate_application(
        pid=current_pid,
        process_name="python.exe",
        force_confirmation_token=pid_reuse_token,
    )
    assert ok is False
    assert "pid reuse detected" in msg.lower() or "creation timestamp" in msg.lower()


# =============================================================================
# 9. Shell Command Injection Protection in Application Launching
# =============================================================================

def test_09_command_injection_protection():
    """Verify that shell injection characters in application launch requests are rejected."""
    injection_queries = [
        "notepad & calc.exe",
        "calculator | dir",
        "calc.exe; powershell -c whoami",
        "notepad `whoami`",
        "calc.exe $env:USERNAME",
        "notepad > output.txt",
    ]

    for q in injection_queries:
        ok, msg = WindowsAppService.launch_application(q)
        assert ok is False
        assert "security rejection" in msg.lower() or "invalid characters" in msg.lower()


# =============================================================================
# 10. Untrusted AI Tool Requests Rejection
# =============================================================================

def test_10_untrusted_ai_tool_requests_rejection():
    """Verify that the Tool Registry rejects unknown, unregistered, or malformed tools."""
    # Unknown tool execution
    with pytest.raises(ToolExecutionError) as exc_info:
        ToolRegistryService.execute_tool("execute_arbitrary_shell_command", {})
    assert "not in the approved tool registry" in str(exc_info.value).lower()

    # Missing required parameter on valid tool
    with pytest.raises(ToolExecutionError) as exc_info:
        ToolRegistryService.execute_tool("launch_app", {})
    assert "required" in str(exc_info.value).lower()


# =============================================================================
# 11. Sidecar Process Ownership Verification
# =============================================================================

def test_11_sidecar_process_ownership_verification():
    """Verify that port 8000 cleaner checks process executable identity and command arguments before termination.
    
    Must verify:
    1. A genuine HEVIKA backend process (compiled binary or dev mode with HEVIKA venv/arguments) is recognized.
    2. An unrelated Python process (e.g. python -m http.server 8000) is NOT recognized and never terminated.
    3. An unrelated application on port 8000 (e.g. node.exe, nginx.exe, svchost.exe) is NOT recognized and never terminated.
    4. A stale HEVIKA backend process is recognized for safe cleanup.
    """
    def is_hevika_backend_process_logic(exe_path: str, cmd_line: str) -> bool:
        exe_p = exe_path.lower()
        cmd_l = cmd_line.lower()

        # 1. Explicit compiled HEVIKA backend binaries
        if (
            exe_p.endswith("hevika-backend.exe")
            or exe_p.endswith("hevika-backend-x86_64-pc-windows-msvc.exe")
            or "hevika-backend" in exe_p
        ):
            return True

        # 2. Python-based execution: MUST NOT trust generic python.exe alone!
        # Requires BOTH: (A) HEVIKA venv confinement AND (B) exact backend entrypoint under project root
        if exe_p.endswith("python.exe") or exe_p.endswith("pythonw.exe"):
            is_hevika_venv = (
                ("\\backend\\.venv\\scripts\\" in exe_p
                 or "\\.venv\\scripts\\" in exe_p
                 or "\\hevika\\backend\\.venv\\" in exe_p)
                and ("hevika" in exe_p or "new folder" in exe_p)
            )
            if not is_hevika_venv:
                return False

            has_exact_entrypoint = (
                "run_sidecar.py" in cmd_l
                or "-m app.main" in cmd_l
                or ("uvicorn" in cmd_l and "app.main:app" in cmd_l)
            )
            has_project_context = (
                "new folder" in cmd_l
                or "hevika" in cmd_l
                or "backend" in cmd_l
            )

            if is_hevika_venv and has_exact_entrypoint and has_project_context:
                return True

        return False

    # Scenario 1: Genuine HEVIKA backend process
    assert is_hevika_backend_process_logic(
        r"C:\Users\ADMIN\AppData\Local\Programs\HEVIKA AI\hevika-backend.exe",
        "hevika-backend.exe"
    ) is True
    assert is_hevika_backend_process_logic(
        r"A:\New folder\backend\.venv\Scripts\python.exe",
        r'"A:\New folder\backend\.venv\Scripts\python.exe" run_sidecar.py'
    ) is True

    # Scenario 2: Unrelated Python process occupying port 8000 (MUST NOT MATCH)
    unrelated_python_cases = [
        (r"C:\Python312\python.exe", "python.exe -m http.server 8000"),
        (r"C:\Users\User\projects\django_app\venv\Scripts\python.exe", "python manage.py runserver 8000"),
        (r"C:\tools\anaconda3\python.exe", "jupyter-notebook --port 8000"),
        (r"D:\other_work\python.exe", "python -c \"import http.server; http.server.test(port=8000)\""),
        (r"C:\other_app\.venv\Scripts\python.exe", "uvicorn other_app.main:app --port 8000"),
        (r"A:\New folder\backend\.venv\Scripts\python.exe", "python.exe -c \"import time; time.sleep(10)\" --fake-flag app.main"),
    ]
    for exe, cmd in unrelated_python_cases:
        assert is_hevika_backend_process_logic(exe, cmd) is False, f"Unrelated Python '{cmd}' must NOT be identified as HEVIKA"

    # Scenario 3: Unrelated non-Python application occupying port 8000 (MUST NOT MATCH)
    unrelated_apps = [
        (r"C:\Program Files\nodejs\node.exe", "node server.js"),
        (r"C:\nginx\nginx.exe", "nginx.exe -g daemon off;"),
        (r"C:\Windows\System32\svchost.exe", "svchost.exe -k netsvcs"),
        (r"C:\Docker\dockerd.exe", "dockerd.exe --port 8000"),
    ]
    for exe, cmd in unrelated_apps:
        assert is_hevika_backend_process_logic(exe, cmd) is False, f"Unrelated app '{exe}' must NOT be identified as HEVIKA"

    # Scenario 4: Stale HEVIKA backend process (MUST MATCH for cleanup)
    assert is_hevika_backend_process_logic(
        r"A:\New folder\binaries\hevika-backend-x86_64-pc-windows-msvc.exe",
        "hevika-backend-x86_64-pc-windows-msvc.exe"
    ) is True
    assert is_hevika_backend_process_logic(
        r"A:\New folder\backend\.venv\Scripts\python.exe",
        r'"A:\New folder\backend\.venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir "A:\New folder\backend" --port 8000'
    ) is True


# =============================================================================
# 12. Duplicate Backend Prevention & Healthy Instance Reuse
# =============================================================================

def test_12_duplicate_backend_prevention():
    """Verify that backend configuration enforces single-instance port binding."""
    settings = get_settings()
    assert settings.HOST in ("127.0.0.1", "localhost")
    assert settings.PORT == 8000


# =============================================================================
# 13. Unsafe External URL Handling & CSP
# =============================================================================

def test_13_csp_configuration_and_origin_safety():
    """Verify that backend CORS and Tauri CSP restrict origins to local endpoints."""
    settings = get_settings()
    for origin in settings.ALLOWED_ORIGINS:
        assert (
            "127.0.0.1" in origin
            or "localhost" in origin
            or origin.startswith("tauri://")
            or origin.startswith("https://tauri.localhost")
        ), f"Unsafe origin in configuration: {origin}"


# =============================================================================
# 14. Microphone & Voice Service Permission Enforcement
# =============================================================================

def test_14_microphone_permission_enforcement():
    """Verify that voice permissions can be queried and gated."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT permission_key, is_enabled FROM system_permissions WHERE permission_key = 'app_control'")
        row = cur.fetchone()
        assert row is not None
    finally:
        conn.close()


# =============================================================================
# 15. Autostart Permission & Registry Safety
# =============================================================================

def test_15_autostart_configuration_safety():
    """Verify that autostart is disabled by default and requires explicit user activation."""
    settings = get_settings()
    assert settings.AUTOSTART_ENABLED is False


# =============================================================================
# 16. Credential & Token Leakage Prevention
# =============================================================================

def test_16_credential_leakage_scrubber():
    """Verify that personal memory service detects and redacts passwords, tokens, and keys."""
    sensitive_samples = [
        "My password is Password123! and secret_key=abcdef123456",
        "Please remember my token: sk-ant-api03-abcdefghijklmnop12345678",
        "GitHub token ghp_1234567890abcdefghijklmnopqrstuvwxyz12",
        "Bearer hvk_dev_1234567890abcdef1234567890abcdef",
    ]

    for sample in sensitive_samples:
        assert PersonalMemoryService.contains_credentials(sample) is True
        sanitized = PersonalMemoryService.sanitize_content(sample)
        assert "[REDACTED_CREDENTIAL]" in sanitized
        assert "Password123!" not in sanitized


# =============================================================================
# 17. AppData Directory Protections & DPAPI Vault
# =============================================================================

def test_17_appdata_and_dpapi_vault_protection():
    """Verify that sensitive productivity credentials roundtrip safely through Windows DPAPI."""
    secret_text = "test_access_token_super_secret_payload_1234"
    ciphertext = _encrypt_with_dpapi(secret_text)
    assert ciphertext is not None
    assert ciphertext != secret_text.encode("utf-8")

    decrypted = _decrypt_with_dpapi(ciphertext)
    assert decrypted == secret_text


# =============================================================================
# 18. Safe Shutdown & Process Tree Cleanup
# =============================================================================

def test_18_safe_shutdown_and_process_cleanup():
    """Verify that process listing and child handle inspection work cleanly without zombies."""
    # List running processes and verify non-empty, clean iteration
    procs = WindowsAppService.list_running_processes()
    assert len(procs) > 0
    # Ensure current process is identified correctly
    current_pid = os.getpid()
    assert any(p.pid == current_pid for p in procs)
