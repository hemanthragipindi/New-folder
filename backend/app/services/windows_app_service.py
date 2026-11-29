"""Windows Application Intelligence Service.

Discovers installed software via Registry and Start Menu, enumerates running processes,
validates launch targets, and provides confirmation-gated graceful termination.
"""

import ctypes
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import time
from typing import Dict, List, Optional, Set, Tuple

from app.core.win_compat import IS_WINDOWS, wintypes, winreg

from app.core.logging import get_logger
from app.db.database import get_connection
from app.models.system_intelligence import (
    ActionStatusEnum,
    AppCloseConfirmResponse,
    AppItem,
    ProcessItem,
)

logger = get_logger("hevika.services.windows_app")

# Protected processes that MUST NEVER be terminated
PROTECTED_PROCESSES: Set[str] = {
    "system",
    "registry",
    "smss.exe",
    "csrss.exe",
    "wininit.exe",
    "services.exe",
    "lsass.exe",
    "svchost.exe",
    "fontdrvhost.exe",
    "winlogon.exe",
    "dwm.exe",
    "spoolsv.exe",
    "explorer.exe",
    "runtimebroker.exe",
    "searchhost.exe",
    "shellexperiencehost.exe",
    "startmenuexperiencehost.exe",
    "ctfmon.exe",
    "securityhealthservice.exe",
    "securityhealthsystray.exe",
    "msmpeng.exe",
    "hevika-desktop.exe",
    "hevika-backend.exe",
    "hevika.exe",
    "ollama.exe",
}

# Standard built-in Windows applications and their canonical commands
BUILTIN_APPS: List[Dict[str, str]] = [
    {"name": "notepad", "display_name": "Notepad", "executable_path": "notepad.exe", "publisher": "Microsoft Corporation"},
    {"name": "calculator", "display_name": "Calculator", "executable_path": "calc.exe", "publisher": "Microsoft Corporation"},
    {"name": "paint", "display_name": "Paint", "executable_path": "mspaint.exe", "publisher": "Microsoft Corporation"},
    {"name": "taskmgr", "display_name": "Task Manager", "executable_path": "taskmgr.exe", "publisher": "Microsoft Corporation"},
    {"name": "cmd", "display_name": "Command Prompt", "executable_path": "cmd.exe", "publisher": "Microsoft Corporation"},
    {"name": "powershell", "display_name": "Windows PowerShell", "executable_path": "powershell.exe", "publisher": "Microsoft Corporation"},
    {"name": "explorer", "display_name": "File Explorer", "executable_path": "explorer.exe", "publisher": "Microsoft Corporation"},
    {"name": "edge", "display_name": "Microsoft Edge", "executable_path": "msedge.exe", "publisher": "Microsoft Corporation"},
    {"name": "control", "display_name": "Control Panel", "executable_path": "control.exe", "publisher": "Microsoft Corporation"},
]

# Process API Win32 Structures
TH32CS_SNAPPROCESS = 0x00000002
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_VM_READ = 0x0010
PROCESS_TERMINATE = 0x0001
WM_CLOSE = 0x0010


class FILETIME(ctypes.Structure):
    _fields_ = [
        ("dwLowDateTime", wintypes.DWORD),
        ("dwHighDateTime", wintypes.DWORD),
    ]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


class WindowsAppService:
    """Enterprise-grade service for Windows application discovery, process tracking, and safe operations."""

    _cached_apps: List[AppItem] = []
    _last_cache_time: float = 0.0
    _cache_ttl_seconds: float = 600.0  # 10 minutes cache TTL

    # Map of confirmation_token -> (pid, process_name, expires_at)
    _pending_close_tokens: Dict[str, Tuple[int, str, float]] = {}

    # Map of force_confirmation_token -> (pid, process_name, expires_at, exe_path)
    _pending_force_tokens: Dict[str, Tuple[int, str, float, Optional[str]]] = {}

    @classmethod
    def get_permission_status(cls, permission_key: str = "app_control") -> bool:
        """Check whether application control is authorized in SQLite permissions."""
        conn = get_connection()
        try:
            cursor = conn.cursor()
            row = cursor.execute(
                "SELECT is_enabled FROM system_permissions WHERE permission_key = ?",
                (permission_key,),
            ).fetchone()
            if row:
                return bool(row["is_enabled"])
            return True
        finally:
            conn.close()

    @classmethod
    def discover_installed_applications(cls, force_refresh: bool = False) -> List[AppItem]:
        """Discover installed software via Registry uninstall keys, Start Menu shortcuts, and built-in tools."""
        if not IS_WINDOWS:
            return []

        now = time.time()
        if not force_refresh and cls._cached_apps and (now - cls._last_cache_time < cls._cache_ttl_seconds):
            logger.debug("Returning cached application discovery results.")
            return cls._cached_apps

        logger.info("Scanning Windows Registry and Start Menu for installed applications...")
        apps_map: Dict[str, AppItem] = {}

        # 1. Add standard built-in Windows accessories
        for b in BUILTIN_APPS:
            key = b["name"].lower()
            apps_map[key] = AppItem(
                name=b["name"],
                display_name=b["display_name"],
                executable_path=b["executable_path"],
                publisher=b["publisher"],
                is_running=False,
                source="builtin",
            )

        # 2. Scan Windows Registry (HKLM 64-bit, HKLM 32-bit, HKCU)
        registry_targets = [
            (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_LOCAL_MACHINE, r"Software\Wow6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        ]

        for root, subkey in registry_targets:
            try:
                with winreg.OpenKey(root, subkey) as key_handle:
                    subkeys_count = winreg.QueryInfoKey(key_handle)[0]
                    for i in range(subkeys_count):
                        try:
                            app_sub_name = winreg.EnumKey(key_handle, i)
                            with winreg.OpenKey(key_handle, app_sub_name) as app_key:
                                cls._parse_registry_entry(app_key, apps_map)
                        except Exception:
                            continue
            except Exception as e:
                logger.debug(f"Unable to read registry path {subkey}: {e}")

        # 3. Scan Start Menu Shortcuts (.lnk files)
        cls._scan_start_menu_shortcuts(apps_map)

        # 4. Update running status against active processes
        running_names = {p.name.lower() for p in cls.list_running_processes()}
        for app in apps_map.values():
            if app.executable_path:
                exe_name = Path(app.executable_path).name.lower()
                if exe_name in running_names or (app.name.lower() + ".exe") in running_names:
                    app.is_running = True

        result = sorted(list(apps_map.values()), key=lambda x: x.display_name.lower())
        cls._cached_apps = result
        cls._last_cache_time = now
        logger.info(f"Discovered {len(result)} unique applications.")
        return result

    @classmethod
    def _parse_registry_entry(cls, app_key, apps_map: Dict[str, AppItem]) -> None:
        """Extract and clean application metadata from a registry key."""
        try:
            display_name, _ = winreg.QueryValueEx(app_key, "DisplayName")
            if not display_name or len(display_name.strip()) == 0:
                return

            display_name = display_name.strip()
            # Ignore Windows updates, patches, and driver entries
            if re.search(r"^(KB\d+|Security Update|Update for|Hotfix)", display_name, re.I):
                return

            publisher = ""
            try:
                publisher, _ = winreg.QueryValueEx(app_key, "Publisher")
            except Exception:
                pass

            install_loc = ""
            try:
                install_loc, _ = winreg.QueryValueEx(app_key, "InstallLocation")
            except Exception:
                pass

            icon_path = ""
            try:
                icon_path, _ = winreg.QueryValueEx(app_key, "DisplayIcon")
            except Exception:
                pass

            # Resolve executable target
            target_exe = None
            if icon_path:
                cleaned_icon = icon_path.split(",")[0].strip('"').strip()
                if cleaned_icon.lower().endswith(".exe") and Path(cleaned_icon).exists():
                    target_exe = cleaned_icon

            if not target_exe and install_loc and Path(install_loc).exists():
                # Look for an executable inside install location
                for p in Path(install_loc).glob("*.exe"):
                    if not p.name.lower().startswith(("unins", "setup", "helper", "update")):
                        target_exe = str(p)
                        break

            # Deduplication key based on normalized name
            clean_key = re.sub(r"[^a-zA-Z0-9]", "", display_name).lower()
            if not clean_key or clean_key in apps_map:
                return

            apps_map[clean_key] = AppItem(
                name=clean_key,
                display_name=display_name,
                executable_path=target_exe,
                icon_path=icon_path or None,
                publisher=publisher or None,
                is_running=False,
                source="registry",
            )
        except Exception:
            pass

    @classmethod
    def _scan_start_menu_shortcuts(cls, apps_map: Dict[str, AppItem]) -> None:
        """Scan Start Menu directories for user-accessible application shortcuts."""
        start_menu_dirs = []
        if os.environ.get("ProgramData"):
            start_menu_dirs.append(Path(os.environ["ProgramData"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
        if os.environ.get("APPDATA"):
            start_menu_dirs.append(Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs")

        for s_dir in start_menu_dirs:
            try:
                if not s_dir.exists():
                    continue
                for lnk in s_dir.rglob("*.lnk"):
                    try:
                        display_name = lnk.stem
                        if re.search(r"(uninstall|help|manual|documentation|website)", display_name, re.I):
                            continue

                        clean_key = re.sub(r"[^a-zA-Z0-9]", "", display_name).lower()
                        if clean_key and clean_key not in apps_map:
                            apps_map[clean_key] = AppItem(
                                name=clean_key,
                                display_name=display_name,
                                executable_path=str(lnk),
                                publisher=None,
                                is_running=False,
                                source="start_menu",
                            )
                    except Exception:
                        continue
            except Exception as e:
                logger.debug(f"Unable to access start menu directory {s_dir}: {e}")
                continue

    @classmethod
    def list_running_processes(cls) -> List[ProcessItem]:
        """Enumerate active processes using native Windows Toolhelp32 & PSAPI."""
        processes: List[ProcessItem] = []
        if not IS_WINDOWS:
            return processes
        h_snapshot = ctypes.windll.kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if h_snapshot == -1 or not h_snapshot:
            logger.error("Failed to create Toolhelp32 process snapshot.")
            return processes

        pe = PROCESSENTRY32W()
        pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)

        try:
            if ctypes.windll.kernel32.Process32FirstW(h_snapshot, ctypes.byref(pe)):
                while True:
                    pid = pe.th32ProcessID
                    name = pe.szExeFile
                    lower_name = name.lower()

                    # Filter out idle process (PID 0)
                    if pid > 0:
                        is_protected = lower_name in PROTECTED_PROCESSES or pid <= 4
                        memory_mb = cls._get_process_memory_mb(pid)
                        exe_path = cls._get_process_executable_path(pid)

                        processes.append(
                            ProcessItem(
                                pid=pid,
                                name=name,
                                memory_mb=memory_mb,
                                cpu_percent=None,
                                exe_path=exe_path,
                                is_protected=is_protected,
                            )
                        )

                    if not ctypes.windll.kernel32.Process32NextW(h_snapshot, ctypes.byref(pe)):
                        break
        finally:
            ctypes.windll.kernel32.CloseHandle(h_snapshot)

        # Sort by memory usage descending
        processes.sort(key=lambda p: p.memory_mb, reverse=True)
        return processes

    @classmethod
    def _get_process_memory_mb(cls, pid: int) -> float:
        """Query working set memory size for a given PID in MB."""
        if not IS_WINDOWS:
            return 0.0
        h_proc = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
        if not h_proc:
            return 0.0

        try:
            pmc = PROCESS_MEMORY_COUNTERS()
            pmc.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
            if ctypes.windll.psapi.GetProcessMemoryInfo(h_proc, ctypes.byref(pmc), pmc.cb):
                return round(pmc.WorkingSetSize / (1024 * 1024), 2)
            return 0.0
        finally:
            ctypes.windll.kernel32.CloseHandle(h_proc)

    @classmethod
    def _get_process_executable_path(cls, pid: int) -> Optional[str]:
        """Retrieve full image path for a process."""
        if not IS_WINDOWS:
            return None
        h_proc = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
        if not h_proc:
            return None

        try:
            buf = ctypes.create_unicode_buffer(512)
            size = wintypes.DWORD(512)
            if ctypes.windll.kernel32.QueryFullProcessImageNameW(h_proc, 0, buf, ctypes.byref(size)):
                return buf.value
            return None
        finally:
            ctypes.windll.kernel32.CloseHandle(h_proc)

    @classmethod
    def _get_process_creation_time(cls, pid: int) -> Optional[int]:
        """Retrieve 64-bit creation timestamp ticks for a process."""
        if not IS_WINDOWS:
            return None
        h_proc = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h_proc:
            return None
        try:
            c_time = FILETIME()
            e_time = FILETIME()
            k_time = FILETIME()
            u_time = FILETIME()
            if ctypes.windll.kernel32.GetProcessTimes(
                h_proc,
                ctypes.byref(c_time),
                ctypes.byref(e_time),
                ctypes.byref(k_time),
                ctypes.byref(u_time),
            ):
                return (c_time.dwHighDateTime << 32) | c_time.dwLowDateTime
            return None
        finally:
            ctypes.windll.kernel32.CloseHandle(h_proc)

    @classmethod
    def launch_application(cls, app_name_or_query: str, executable_path: Optional[str] = None) -> Tuple[bool, str]:
        """Safely launch an application without arbitrary shell code execution."""
        if not cls.get_permission_status("app_control"):
            msg = "Action rejected: 'app_control' permission is currently disabled in HEVIKA settings."
            cls._record_audit_log("launch_app", {"query": app_name_or_query}, ActionStatusEnum.REJECTED, error=msg)
            return False, msg

        query = app_name_or_query.strip().lower()

        # Reject any shell injection symbols
        dangerous_symbols = {'&', '|', ';', '>', '<', '$', '`', '%', '\n', '\r'}
        if any(c in query for c in dangerous_symbols):
            msg = f"Security rejection: Invalid characters in launch target '{app_name_or_query}'."
            cls._record_audit_log("launch_app", {"query": app_name_or_query}, ActionStatusEnum.REJECTED, error=msg)
            return False, msg

        target_to_launch: Optional[str] = None
        display_name: str = app_name_or_query

        # 1. Direct executable path provided
        if executable_path and Path(executable_path).exists():
            if executable_path.lower().endswith((".exe", ".lnk")):
                target_to_launch = executable_path
                display_name = Path(executable_path).stem

        # 2. Check built-in apps
        if not target_to_launch:
            for b in BUILTIN_APPS:
                if query in b["name"] or query in b["display_name"].lower():
                    target_to_launch = b["executable_path"]
                    display_name = b["display_name"]
                    break

        # 3. Search discovered installed apps
        if not target_to_launch:
            apps = cls.discover_installed_applications()
            # Exact match
            for app in apps:
                if app.name.lower() == query or app.display_name.lower() == query:
                    target_to_launch = app.executable_path or (app.name + ".exe")
                    display_name = app.display_name
                    break

            # Substring match fallback
            if not target_to_launch:
                for app in apps:
                    if query in app.display_name.lower() or query in app.name.lower():
                        target_to_launch = app.executable_path or (app.name + ".exe")
                        display_name = app.display_name
                        break

        if not target_to_launch:
            msg = f"Application '{app_name_or_query}' was not found among registered software."
            cls._record_audit_log("launch_app", {"query": app_name_or_query}, ActionStatusEnum.FAILED, error=msg)
            return False, msg

        try:
            logger.info(f"Launching application target: {target_to_launch}")
            # Use os.startfile for Windows shell association or subprocess without shell=True
            if target_to_launch.endswith(".lnk") or not target_to_launch.endswith(".exe"):
                os.startfile(target_to_launch)
            else:
                subprocess.Popen([target_to_launch], close_fds=True)

            success_msg = f"Successfully launched {display_name}."
            cls._record_audit_log(
                "launch_app",
                {"target": target_to_launch, "display_name": display_name},
                ActionStatusEnum.EXECUTED,
                result={"success": True, "message": success_msg},
            )
            return True, success_msg
        except Exception as err:
            err_msg = f"Failed to launch '{display_name}': {str(err)}"
            logger.error(err_msg)
            cls._record_audit_log("launch_app", {"target": target_to_launch}, ActionStatusEnum.FAILED, error=err_msg)
            return False, err_msg

    @classmethod
    def request_close_confirmation(cls, pid: int, process_name: str) -> AppCloseConfirmResponse:
        """Step 1: Validate close request and generate a single-use confirmation token."""
        clean_name = process_name.lower().strip()

        if clean_name in PROTECTED_PROCESSES or pid <= 4:
            return AppCloseConfirmResponse(
                status="REJECTED",
                message=f"Process '{process_name}' (PID: {pid}) is a protected Windows system or HEVIKA component and cannot be closed.",
                requires_confirmation=False,
                confirmation_token=None,
                app_name=process_name,
                pid=pid,
            )

        # Verify process is actively running and name matches
        current_processes = {p.pid: p.name.lower() for p in cls.list_running_processes()}
        if pid not in current_processes:
            return AppCloseConfirmResponse(
                status="FAILED",
                message=f"Process with PID {pid} is no longer running.",
                requires_confirmation=False,
                confirmation_token=None,
                app_name=process_name,
                pid=pid,
            )

        if current_processes[pid] != clean_name and not clean_name.startswith(current_processes[pid]):
            return AppCloseConfirmResponse(
                status="REJECTED",
                message=f"Process identity mismatch: PID {pid} belongs to '{current_processes[pid]}', not '{process_name}'.",
                requires_confirmation=False,
                confirmation_token=None,
                app_name=process_name,
                pid=pid,
            )

        # Generate 2-minute secure single-use confirmation token
        token = secrets.token_hex(16)
        expires_at = time.time() + 120.0
        cls._pending_close_tokens[token] = (pid, clean_name, expires_at)

        return AppCloseConfirmResponse(
            status="PENDING_CONFIRMATION",
            message=f"Are you sure you want to close '{process_name}' (PID: {pid})? Unsaved changes may be lost.",
            requires_confirmation=True,
            confirmation_token=token,
            app_name=process_name,
            pid=pid,
        )

    @classmethod
    def confirm_and_close_application(
        cls, pid: int, process_name: str, confirmation_token: str, timeout_seconds: float = 1.0
    ) -> AppCloseConfirmResponse:
        """Step 2: Authenticate confirmation token and gracefully request application closure via WM_CLOSE.
        
        Strict Safety Invariant: NEVER automatically falls back to TerminateProcess.
        If graceful closure fails or is ignored, generates a separate force-termination token.
        """
        if not cls.get_permission_status("app_control"):
            return AppCloseConfirmResponse(
                status="REJECTED",
                message="Action rejected: 'app_control' permission is currently disabled.",
                requires_confirmation=False,
                app_name=process_name,
                pid=pid,
            )

        token_data = cls._pending_close_tokens.pop(confirmation_token, None)
        if not token_data:
            return AppCloseConfirmResponse(
                status="FAILED",
                message="Invalid or expired confirmation token. Please request to close the application again.",
                requires_confirmation=False,
                app_name=process_name,
                pid=pid,
            )

        token_pid, token_name, expires_at = token_data
        if time.time() > expires_at:
            return AppCloseConfirmResponse(
                status="FAILED",
                message="Confirmation token has expired (2-minute window). Please request again.",
                requires_confirmation=False,
                app_name=process_name,
                pid=pid,
            )

        clean_name = process_name.lower().strip()
        if token_pid != pid or token_name != clean_name:
            return AppCloseConfirmResponse(
                status="REJECTED",
                message="Token security mismatch: Target PID or process name does not match confirmation token.",
                requires_confirmation=False,
                app_name=process_name,
                pid=pid,
            )

        if clean_name in PROTECTED_PROCESSES or pid <= 4:
            return AppCloseConfirmResponse(
                status="REJECTED",
                message=f"Process '{process_name}' (PID: {pid}) is protected and cannot be closed.",
                requires_confirmation=False,
                app_name=process_name,
                pid=pid,
            )

        # Re-verify process is still alive and identity matches before sending close request
        current_processes = {p.pid: p.name.lower() for p in cls.list_running_processes()}
        if pid not in current_processes:
            msg = f"Process '{process_name}' (PID: {pid}) has already exited."
            cls._record_audit_log("close_app", {"pid": pid, "name": process_name}, ActionStatusEnum.EXECUTED, result={"success": True, "message": msg}, is_confirmed=True)
            return AppCloseConfirmResponse(
                status="EXECUTED",
                message=msg,
                requires_confirmation=False,
                app_name=process_name,
                pid=pid,
            )

        if current_processes[pid] != clean_name and not clean_name.startswith(current_processes[pid]):
            return AppCloseConfirmResponse(
                status="REJECTED",
                message=f"Process identity changed: PID {pid} now belongs to '{current_processes[pid]}'. Action aborted to prevent PID reuse attack.",
                requires_confirmation=False,
                app_name=process_name,
                pid=pid,
            )

        logger.info(f"Dispatching graceful WM_CLOSE to PID {pid} ({process_name})...")
        cls._send_wm_close_to_process_windows(pid)

        # Wait for graceful shutdown up to timeout_seconds with polling
        poll_interval = 0.1
        elapsed = 0.0
        exited = False
        while elapsed < timeout_seconds:
            time.sleep(poll_interval)
            elapsed += poll_interval
            active_pids = {p.pid for p in cls.list_running_processes()}
            if pid not in active_pids:
                exited = True
                break

        if exited:
            msg = f"Successfully closed {process_name} (PID: {pid}) gracefully."
            cls._record_audit_log("close_app", {"pid": pid, "name": process_name}, ActionStatusEnum.EXECUTED, result={"success": True, "message": msg}, is_confirmed=True)
            return AppCloseConfirmResponse(
                status="EXECUTED",
                message=msg,
                requires_confirmation=False,
                app_name=process_name,
                pid=pid,
            )

        # Graceful closure was ignored or blocked (e.g. unsaved changes dialog or background process)
        logger.warning(f"Process {process_name} (PID: {pid}) did not exit gracefully within {timeout_seconds}s timeout.")
        
        # Capture current executable path and creation timestamp for double-verification
        exe_path = cls._get_process_executable_path(pid)
        creation_time = cls._get_process_creation_time(pid)

        # Generate a separate, short-lived (60s) single-use force confirmation token
        force_token = secrets.token_hex(16)
        force_expires_at = time.time() + 60.0
        cls._pending_force_tokens[force_token] = (pid, clean_name, force_expires_at, exe_path, creation_time)

        fail_msg = (
            f"Application '{process_name}' (PID: {pid}) did not exit gracefully (it may have unsaved changes or prompt open). "
            "Force termination requires separate explicit confirmation."
        )
        cls._record_audit_log("close_app_graceful_failed", {"pid": pid, "name": process_name}, ActionStatusEnum.FAILED, error=fail_msg, is_confirmed=True)

        return AppCloseConfirmResponse(
            status="GRACEFUL_CLOSE_FAILED",
            message=fail_msg,
            requires_confirmation=False,
            requires_force_confirmation=True,
            force_confirmation_token=force_token,
            app_name=process_name,
            pid=pid,
        )

    @classmethod
    def confirm_force_terminate_application(
        cls, pid: int, process_name: str, force_confirmation_token: str
    ) -> Tuple[bool, str]:
        """Step 3: Authenticate force token and terminate process handle after explicit second confirmation.
        
        Security Invariants:
        1. Token must match exact PID, process name, and within 60s TTL.
        2. Permission 'app_control' must be active.
        3. Protected processes & HEVIKA components are strictly blocked.
        4. Revalidates live process identity immediately before OpenProcess/TerminateProcess.
        """
        if not cls.get_permission_status("app_control"):
            return False, "Action rejected: 'app_control' permission is currently disabled."

        token_data = cls._pending_force_tokens.pop(force_confirmation_token, None)
        if not token_data:
            return False, "Invalid or expired force termination token. Please request to close the application again."

        if len(token_data) == 4:
            token_pid, token_name, expires_at, expected_exe_path = token_data
            expected_creation_time = None
        else:
            token_pid, token_name, expires_at, expected_exe_path, expected_creation_time = token_data
        if time.time() > expires_at:
            return False, "Force termination token has expired (60-second window). Please retry."

        clean_name = process_name.lower().strip()
        if token_pid != pid or token_name != clean_name:
            return False, "Security mismatch: Target PID or process name does not match force termination token."

        if clean_name in PROTECTED_PROCESSES or pid <= 4:
            return False, f"Process '{process_name}' (PID: {pid}) is protected and cannot be force terminated."

        # Re-verify live process identity immediately before opening handle
        active_processes = {p.pid: p for p in cls.list_running_processes()}
        if pid not in active_processes:
            return True, f"Process '{process_name}' (PID: {pid}) has already exited."

        live_proc = active_processes[pid]
        if live_proc.name.lower() != clean_name and not clean_name.startswith(live_proc.name.lower()):
            msg = f"Security rejection: PID {pid} now belongs to '{live_proc.name}', not '{process_name}'. PID reuse detected; termination aborted."
            cls._record_audit_log("force_terminate_app", {"pid": pid, "name": process_name}, ActionStatusEnum.REJECTED, error=msg, is_confirmed=True)
            return False, msg

        # If original executable path was recorded, verify it hasn't changed
        if expected_exe_path and live_proc.exe_path:
            if expected_exe_path.lower() != live_proc.exe_path.lower():
                msg = f"Security rejection: Executable path for PID {pid} changed. PID reuse detected."
                cls._record_audit_log("force_terminate_app", {"pid": pid, "name": process_name}, ActionStatusEnum.REJECTED, error=msg, is_confirmed=True)
                return False, msg

        # If original creation timestamp was recorded, verify PID has not been recycled
        live_creation_time = cls._get_process_creation_time(pid)
        if expected_creation_time is not None and live_creation_time is not None:
            if expected_creation_time != live_creation_time:
                msg = f"Security rejection: Process creation timestamp for PID {pid} does not match authorization token. PID reuse detected; termination aborted."
                cls._record_audit_log("force_terminate_app", {"pid": pid, "name": process_name}, ActionStatusEnum.REJECTED, error=msg, is_confirmed=True)
                return False, msg

        logger.warning(f"Executing authorized force termination of PID {pid} ({process_name})...")
        if not IS_WINDOWS:
            return False, "Process termination is only supported on Windows hosts."
        h_proc = ctypes.windll.kernel32.OpenProcess(PROCESS_TERMINATE, False, pid)
        if h_proc:
            try:
                ctypes.windll.kernel32.TerminateProcess(h_proc, 1)
                msg = f"Force terminated {process_name} (PID: {pid}) after explicit secondary authorization."
                cls._record_audit_log("force_terminate_app", {"pid": pid, "name": process_name}, ActionStatusEnum.EXECUTED, result={"success": True, "message": msg}, is_confirmed=True)
                return True, msg
            finally:
                ctypes.windll.kernel32.CloseHandle(h_proc)

        err_msg = f"Could not force-terminate PID {pid}: Windows denied process termination access (WinError: {ctypes.GetLastError()})."
        cls._record_audit_log("force_terminate_app", {"pid": pid, "name": process_name}, ActionStatusEnum.FAILED, error=err_msg, is_confirmed=True)
        return False, err_msg

    @classmethod
    def _send_wm_close_to_process_windows(cls, target_pid: int) -> None:
        """Enumerate top-level windows and dispatch WM_CLOSE messages to windows belonging to target_pid."""
        if not IS_WINDOWS:
            return
        WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def enum_windows_callback(hwnd, lparam):
            lp_pid = wintypes.DWORD()
            ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(lp_pid))
            if lp_pid.value == target_pid:
                if ctypes.windll.user32.IsWindow(hwnd):
                    ctypes.windll.user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
            return True

        callback = WNDENUMPROC(enum_windows_callback)
        ctypes.windll.user32.EnumWindows(callback, 0)

    @classmethod
    def _record_audit_log(
        cls,
        action_type: str,
        parameters: dict,
        status: ActionStatusEnum,
        result: Optional[dict] = None,
        error: Optional[str] = None,
        requires_confirmation: bool = False,
        is_confirmed: bool = False,
    ) -> None:
        """Persist execution audit entry to SQLite database."""
        from datetime import datetime, timezone

        action_id = f"act_{secrets.token_hex(8)}"
        now = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO action_audit_log 
                (id, action_type, parameters_json, status, result_json, error_details, requires_confirmation, is_confirmed, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    action_id,
                    action_type,
                    json.dumps(parameters),
                    status.value,
                    json.dumps(result) if result else None,
                    error,
                    1 if requires_confirmation else 0,
                    1 if is_confirmed else 0,
                    now,
                ),
            )
            conn.commit()
        except Exception as e:
            logger.error(f"Failed to record action audit log: {e}")
        finally:
            conn.close()
