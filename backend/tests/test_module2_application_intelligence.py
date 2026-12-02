"""Unit and integration tests for Module 2: Application Intelligence."""

import os
import pytest
import pytest_asyncio
import httpx

from app.db.database import get_connection, init_db
from app.main import app
from app.models.system_intelligence import AppItem, ProcessItem
from app.services.action_intent_service import ActionIntentService
from app.services.windows_app_service import PROTECTED_PROCESSES, WindowsAppService


@pytest.fixture(scope="module", autouse=True)
def setup_module_db():
    init_db()


# ==========================================
# 1. Discovery & Deduplication Tests
# ==========================================

def test_builtin_and_registry_discovery():
    """Verify built-in applications and registry scanning."""
    apps = WindowsAppService.discover_installed_applications(force_refresh=True)
    assert len(apps) > 0

    app_names = [a.name.lower() for a in apps]
    display_names = [a.display_name.lower() for a in apps]

    # Verify standard built-in accessories are discovered
    assert "notepad" in app_names
    assert "calculator" in app_names

    # Check deduplication: names must be unique
    assert len(app_names) == len(set(app_names))


def test_discovery_caching():
    """Verify discovery cache TTL avoids redundant registry scans."""
    apps_first = WindowsAppService.discover_installed_applications(force_refresh=True)
    t1 = WindowsAppService._last_cache_time

    apps_second = WindowsAppService.discover_installed_applications(force_refresh=False)
    t2 = WindowsAppService._last_cache_time

    assert t1 == t2
    assert len(apps_first) == len(apps_second)


# ==========================================
# 2. Process Enumeration & Protection Tests
# ==========================================

def test_process_enumeration():
    """Verify native process enumeration via ctypes/Toolhelp32."""
    processes = WindowsAppService.list_running_processes()
    assert len(processes) > 0

    current_pid = os.getpid()
    pids = [p.pid for p in processes]
    assert current_pid in pids

    # Find current test process
    current_proc = next(p for p in processes if p.pid == current_pid)
    assert current_proc.memory_mb > 0.0
    assert "python" in current_proc.name.lower()


def test_protected_process_flagging():
    """Verify protected Windows components and HEVIKA binaries are flagged as protected."""
    processes = WindowsAppService.list_running_processes()
    for p in processes:
        if p.name.lower() in PROTECTED_PROCESSES or p.pid <= 4:
            assert p.is_protected is True


# ==========================================
# 3. Application Launching & Validation Tests
# ==========================================

def test_launch_invalid_or_injection_target():
    """Verify that shell injection characters and uninstalled apps are rejected."""
    # Test shell injection
    ok, msg = WindowsAppService.launch_application("notepad & calc")
    assert ok is False
    assert "Security rejection" in msg or "Invalid characters" in msg

    ok2, msg2 = WindowsAppService.launch_application("calc; shutdown /s")
    assert ok2 is False
    assert "Security rejection" in msg or "Invalid characters" in msg

    # Test completely non-existent app
    ok3, msg3 = WindowsAppService.launch_application("completely_fake_nonexistent_binary_xyz_123")
    assert ok3 is False
    assert "not found" in msg3


def test_launch_builtin_app():
    """Verify launching a recognized built-in app target resolution."""
    # We test dry-run target resolution
    apps = WindowsAppService.discover_installed_applications()
    notepad = next((a for a in apps if a.name == "notepad"), None)
    assert notepad is not None
    assert notepad.executable_path == "notepad.exe"


# ==========================================
# 4. Confirmation-Gated Process Close Tests
# ==========================================

def test_close_protected_process_rejected():
    """Verify that attempting to close a protected process is unconditionally rejected."""
    for protected_name in ["csrss.exe", "lsass.exe", "services.exe", "hevika-backend.exe"]:
        resp = WindowsAppService.request_close_confirmation(pid=4, process_name=protected_name)
        assert resp.status == "REJECTED"
        assert resp.requires_confirmation is False
        assert resp.confirmation_token is None


def test_close_nonexistent_process():
    """Verify that attempting to close a nonexistent PID fails."""
    resp = WindowsAppService.request_close_confirmation(pid=99999999, process_name="fake.exe")
    assert resp.status == "FAILED"
    assert "no longer running" in resp.message


def test_close_process_identity_mismatch():
    """Verify that PID and process name must match."""
    current_pid = os.getpid()
    resp = WindowsAppService.request_close_confirmation(pid=current_pid, process_name="totally_wrong_name.exe")
    assert resp.status == "REJECTED"
    assert "mismatch" in resp.message


def test_close_confirmation_token_lifecycle():
    """Verify confirmation token generation and graceful close behavior."""
    current_pid = os.getpid()
    # Request close for python
    resp = WindowsAppService.request_close_confirmation(pid=current_pid, process_name="python.exe")
    if resp.status == "PENDING_CONFIRMATION":
        token = resp.confirmation_token
        assert token is not None
        assert len(token) >= 16

        # Attempt confirm with wrong token
        res_fail = WindowsAppService.confirm_and_close_application(
            pid=current_pid, process_name="python.exe", confirmation_token="invalid_token_123"
        )
        assert res_fail.status == "FAILED"
        assert "Invalid or expired" in res_fail.message

        # Attempt confirm with mismatched PID
        res_mismatch = WindowsAppService.confirm_and_close_application(
            pid=current_pid + 1, process_name="python.exe", confirmation_token=token
        )
        assert res_mismatch.status == "REJECTED"


def test_force_termination_security_rules():
    """Verify two-phase force termination token verification and protection rules."""
    current_pid = os.getpid()
    
    # 1. Attempt force close without token
    ok, msg = WindowsAppService.confirm_force_terminate_application(
        pid=current_pid, process_name="python.exe", force_confirmation_token="nonexistent_force_token"
    )
    assert ok is False
    assert "Invalid or expired" in msg

    # 2. Attempt force close of protected process
    for protected in ["csrss.exe", "lsass.exe", "services.exe", "hevika-backend.exe"]:
        # Artificially inject force token for protected PID
        WindowsAppService._pending_force_tokens["test_token"] = (4, protected, 9999999999.0, None)
        ok_prot, msg_prot = WindowsAppService.confirm_force_terminate_application(
            pid=4, process_name=protected, force_confirmation_token="test_token"
        )
        assert ok_prot is False
        assert "protected" in msg_prot

    # 3. PID reuse detection: Token generated for 'myapp.exe' but live PID is python
    WindowsAppService._pending_force_tokens["reuse_token"] = (current_pid, "some_other_app.exe", 9999999999.0, None)
    ok_reuse, msg_reuse = WindowsAppService.confirm_force_terminate_application(
        pid=current_pid, process_name="some_other_app.exe", force_confirmation_token="reuse_token"
    )
    assert ok_reuse is False
    assert "Security rejection" in msg_reuse or "PID reuse" in msg_reuse


# ==========================================
# 5. Permission Enforcement Tests
# ==========================================

def test_permission_enforcement():
    """Verify that disabling 'app_control' blocks launch and close operations."""
    conn = get_connection()
    try:
        # Disable permission
        conn.execute("UPDATE system_permissions SET is_enabled = 0 WHERE permission_key = 'app_control'")
        conn.commit()

        ok, msg = WindowsAppService.launch_application("notepad")
        assert ok is False
        assert "permission is currently disabled" in msg

        # Re-enable permission
        conn.execute("UPDATE system_permissions SET is_enabled = 1 WHERE permission_key = 'app_control'")
        conn.commit()

        assert WindowsAppService.get_permission_status("app_control") is True
    finally:
        conn.close()


# ==========================================
# 6. Natural Language Intent Integration Tests
# ==========================================

def test_natural_language_intent_dispatcher():
    """Verify natural language commands match structured action handlers."""
    # Installed apps query
    reply1 = ActionIntentService.evaluate_intent("HEVIKA, show installed applications")
    assert reply1 is not None
    assert "registered applications" in reply1

    # Running processes query
    reply2 = ActionIntentService.evaluate_intent("Which applications are running right now?")
    assert reply2 is not None
    assert "active running applications" in reply2 or "no major" in reply2

    # Launch intent
    reply3 = ActionIntentService.evaluate_intent("HEVIKA, open Calculator")
    assert reply3 is not None
    assert "Calculator" in reply3 or "launched" in reply3


# ==========================================
# 7. FastAPI Endpoint Integration Tests
# ==========================================

@pytest.mark.asyncio
async def test_api_list_apps(async_client: httpx.AsyncClient):
    res = await async_client.get("/api/v1/system/apps")
    assert res.status_code == 200
    data = res.json()
    assert isinstance(data, list)
    assert len(data) > 0
    assert any(a["name"] == "notepad" for a in data)


@pytest.mark.asyncio
async def test_api_list_processes(async_client: httpx.AsyncClient):
    res = await async_client.get("/api/v1/system/processes")
    assert res.status_code == 200
    data = res.json()
    assert isinstance(data, list)
    assert len(data) > 0
    assert "pid" in data[0]
    assert "memory_mb" in data[0]


@pytest.mark.asyncio
async def test_api_permissions(async_client: httpx.AsyncClient):
    res = await async_client.get("/api/v1/system/permissions")
    assert res.status_code == 200
    data = res.json()
    assert any(p["permission_key"] == "app_control" for p in data)

    # Toggle permission via API
    res_put = await async_client.put(
        "/api/v1/system/permissions/app_control",
        json={"permission_key": "app_control", "is_enabled": False},
    )
    assert res_put.status_code == 200
    assert res_put.json()["is_enabled"] is False

    # Restore permission
    res_restore = await async_client.put(
        "/api/v1/system/permissions/app_control",
        json={"permission_key": "app_control", "is_enabled": True},
    )
    assert res_restore.status_code == 200
    assert res_restore.json()["is_enabled"] is True


@pytest.mark.asyncio
async def test_api_force_close_endpoint_validation(async_client: httpx.AsyncClient):
    # Reject force close with invalid token
    res = await async_client.post(
        "/api/v1/system/apps/close/force",
        json={"pid": 1234, "process_name": "test.exe", "force_confirmation_token": "bad_token"},
    )
    assert res.status_code == 400
    data = res.json()
    err_msg = data.get("error", {}).get("message") or data.get("detail", "")
    assert "Invalid or expired" in err_msg


@pytest.mark.asyncio
async def test_h021_launch_status_codes_and_scenarios(async_client: httpx.AsyncClient, tmp_path):
    """H-021: Verify 400, 403, 404, 409, built-in, .lnk, Registry, UWP, and UAC elevation handling."""
    from unittest.mock import patch, MagicMock
    from app.api.v1.endpoints.system_intelligence import router  # noqa: F401

    assert WindowsAppService._clean_registry_path('"C:\\Program Files\\App\\app.exe",0') == "C:\\Program Files\\App\\app.exe"

    # 1. Malformed requests -> 400
    r_empty = await async_client.post("/api/v1/system/apps/launch", json={"app_name": "   "})
    assert r_empty.status_code == 400

    r_inj = await async_client.post("/api/v1/system/apps/launch", json={"app_name": "notepad & calc"})
    assert r_inj.status_code == 400

    r_bad_ext = await async_client.post(
        "/api/v1/system/apps/launch",
        json={"app_name": "script", "executable_path": "C:\\temp\\run.bat"},
    )
    assert r_bad_ext.status_code == 400

    # 2. Not found -> 404
    r_missing = await async_client.post(
        "/api/v1/system/apps/launch",
        json={"app_name": "nonexistent_app_xyz_999"},
    )
    assert r_missing.status_code == 404

    # 3. Built-in Notepad & Calculator launch cleanly (mock subprocess.Popen so GUI windows don't pop)
    with patch("subprocess.Popen", return_value=MagicMock()) as mock_popen:
        r_note = await async_client.post("/api/v1/system/apps/launch", json={"app_name": "notepad"})
        assert r_note.status_code == 200
        assert "Notepad" in r_note.json()["message"]

        r_calc = await async_client.post("/api/v1/system/apps/launch", json={"app_name": "calculator"})
        assert r_calc.status_code == 200
        assert "Calculator" in r_calc.json()["message"]
        assert mock_popen.call_count >= 2

    # 4. Discovered Start Menu .lnk, Registry app, Missing executable (404), and UWP identifier
    fake_lnk = tmp_path / "Sample Tool.lnk"
    fake_lnk.write_bytes(b"lnk")
    fake_reg_exe = tmp_path / "RegTool.exe"
    fake_reg_exe.write_bytes(b"MZ")
    missing_reg_exe = tmp_path / "Uninstalled.exe"

    mock_apps = [
        AppItem(name="sampletool", display_name="Sample Tool", executable_path=str(fake_lnk), source="start_menu"),
        AppItem(name="regtool", display_name="Reg Tool", executable_path=str(fake_reg_exe), source="registry"),
        AppItem(name="brokenreg", display_name="Broken Reg App", executable_path=str(missing_reg_exe), source="registry"),
        AppItem(
            name="windowsterminal",
            display_name="Terminal",
            executable_path="shell:AppsFolder\\Microsoft.WindowsTerminal_8wekyb3d8bbwe!App",
            source="uwp",
        ),
    ]

    with patch.object(WindowsAppService, "discover_installed_applications", return_value=mock_apps):
        with patch("os.startfile") as mock_startfile:
            r_lnk = await async_client.post("/api/v1/system/apps/launch", json={"app_name": "Sample Tool"})
            assert r_lnk.status_code == 200
            mock_startfile.assert_called_once_with(str(fake_lnk))

        with patch("subprocess.Popen", return_value=MagicMock()) as mock_popen:
            r_reg = await async_client.post("/api/v1/system/apps/launch", json={"app_name": "Reg Tool"})
            assert r_reg.status_code == 200
            mock_popen.assert_called_once_with([str(fake_reg_exe)], close_fds=True)

        # Uninstalled discovered app missing on disk -> 404
        r_broken = await async_client.post(
            "/api/v1/system/apps/launch",
            json={"app_name": "Broken Reg App", "executable_path": str(missing_reg_exe)},
        )
        assert r_broken.status_code == 404

        # UWP app launches via explorer.exe shell:AppsFolder\<AUMID>
        with patch("subprocess.Popen", return_value=MagicMock()) as mock_popen:
            r_uwp = await async_client.post(
                "/api/v1/system/apps/launch",
                json={"app_name": "Terminal", "executable_path": "shell:AppsFolder\\Microsoft.WindowsTerminal_8wekyb3d8bbwe!App"},
            )
            assert r_uwp.status_code == 200
            mock_popen.assert_called_once_with(
                ["explorer.exe", "shell:AppsFolder\\Microsoft.WindowsTerminal_8wekyb3d8bbwe!App"],
                close_fds=True,
            )

        # Un-allowlisted arbitrary path -> 403 Forbidden (must not bypass allowlist!)
        arbitrary_exe = tmp_path / "untrusted.exe"
        arbitrary_exe.write_bytes(b"MZ")
        r_unlisted = await async_client.post(
            "/api/v1/system/apps/launch",
            json={"app_name": "untrusted", "executable_path": str(arbitrary_exe)},
        )
        assert r_unlisted.status_code == 403

        # Un-allowlisted UWP AUMID -> 403 Forbidden
        r_bad_uwp = await async_client.post(
            "/api/v1/system/apps/launch",
            json={"app_name": "fake", "executable_path": "shell:AppsFolder\\Evil.App_123!App"},
        )
        assert r_bad_uwp.status_code == 403

        # 5. UAC elevation handling: WinError 740 -> os.startfile prompt or 409 when elevation fails
        err_740 = OSError(193, "Requires elevation")
        err_740.winerror = 740
        with patch("subprocess.Popen", side_effect=err_740), patch("os.startfile") as mock_uac_start:
            r_uac_ok = await async_client.post("/api/v1/system/apps/launch", json={"app_name": "Reg Tool"})
            assert r_uac_ok.status_code == 200
            assert r_uac_ok.json()["requires_elevation"] is True
            mock_uac_start.assert_called_once_with(str(fake_reg_exe))

        with patch("subprocess.Popen", side_effect=err_740), patch("os.startfile", side_effect=err_740):
            r_uac_409 = await async_client.post("/api/v1/system/apps/launch", json={"app_name": "Reg Tool"})
            assert r_uac_409.status_code == 409
            assert "UAC" in r_uac_409.json()["error"]["message"]

    # 6. Permission restricted -> 403 Forbidden
    await async_client.put(
        "/api/v1/system/permissions/app_control",
        json={"permission_key": "app_control", "is_enabled": False},
    )
    try:
        r_perm = await async_client.post("/api/v1/system/apps/launch", json={"app_name": "notepad"})
        assert r_perm.status_code == 403
    finally:
        await async_client.put(
            "/api/v1/system/permissions/app_control",
            json={"permission_key": "app_control", "is_enabled": True},
        )
