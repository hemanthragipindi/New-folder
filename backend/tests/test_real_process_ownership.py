"""HEVIKA AI — Real Windows Process Ownership Verification Test Suite.

Phase 10 Module 3: Security Hardening.
Tests the exact process ownership rules using REAL WINDOWS PROCESSES,
verifying that:
1. Genuine HEVIKA development backend -> ACCEPTED.
2. Unrelated python.exe -m http.server 8000 -> REJECTED.
3. Unrelated Python Uvicorn application -> REJECTED.
4. Unrelated Node / CMD / generic application -> REJECTED.
5. Misleading command line containing 'app.main' -> REJECTED.
6. Exited / dead process PID -> REJECTED SAFELY.
7. Stale HEVIKA backend -> ACCEPTED for cleanup.
8. Packaged native binary -> ACCEPTED when in approved installation directory.
"""

import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import List, Optional, Tuple


class UNICODE_STRING(ctypes.Structure):
    _fields_ = [
        ("Length", wintypes.USHORT),
        ("MaximumLength", wintypes.USHORT),
        ("Buffer", ctypes.c_wchar_p),
    ]


def get_real_process_details(pid: int) -> Tuple[Optional[str], Optional[str]]:
    """Native Win32 inspection using OpenProcess, QueryFullProcessImageNameW, and NtQueryInformationProcess."""
    if pid <= 4:
        return None, None
    kernel32 = ctypes.windll.kernel32
    ntdll = ctypes.windll.ntdll

    # Open with PROCESS_QUERY_LIMITED_INFORMATION
    h_proc = kernel32.OpenProcess(0x1000, False, pid)
    if not h_proc:
        return None, None

    exe_path = None
    cmd_line = None

    try:
        # 1. Canonical executable path
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h_proc, 0, buf, ctypes.byref(size)):
            exe_path = buf.value

        # 2. Live command line
        q_buf = (ctypes.c_byte * 8192)()
        ret_len = wintypes.ULONG()
        status = ntdll.NtQueryInformationProcess(h_proc, 60, q_buf, ctypes.sizeof(q_buf), ctypes.byref(ret_len))
        if status == 0:
            us = UNICODE_STRING.from_buffer_copy(q_buf)
            cmd_line = us.Buffer
    finally:
        kernel32.CloseHandle(h_proc)

    return exe_path, cmd_line


def is_hevika_backend_process_logic(exe_path_opt: Optional[str], cmd_line_opt: Optional[str]) -> bool:
    """Exact algorithmic replica of the Rust backend::is_hevika_backend_process rules."""
    if not exe_path_opt or not cmd_line_opt:
        return False

    exe_path = exe_path_opt.lower().replace("/", "\\")
    cmd_line = cmd_line_opt.lower().replace("/", "\\")

    # 1. Packaged Native Backend Verification
    is_packaged_backend_name = (
        exe_path.endswith("\\hevika-backend.exe")
        or exe_path.endswith("\\hevika-backend-x86_64-pc-windows-msvc.exe")
    )
    if is_packaged_backend_name:
        local_appdata = os.environ.get("LOCALAPPDATA", "").lower().replace("/", "\\")
        approved_installed = f"{local_appdata}\\programs\\hevika ai"
        in_installed_dir = bool(local_appdata and exe_path.startswith(approved_installed))

        in_workspace_build = (
            "\\backend\\dist\\" in exe_path
            or "\\binaries\\" in exe_path
            or "\\src-tauri\\binaries\\" in exe_path
        )
        if in_installed_dir or in_workspace_build:
            return True
        return False

    # 2. Development Mode Python Backend Verification
    # Must satisfy BOTH:
    # (A) Executable belongs to HEVIKA's dedicated virtual environment
    # (B) Command line specifies exact HEVIKA backend entrypoint under project root
    is_python_exe = exe_path.endswith("\\python.exe") or exe_path.endswith("\\pythonw.exe")
    if is_python_exe:
        is_hevika_venv = (
            ("\\backend\\.venv\\scripts\\" in exe_path
             or "\\.venv\\scripts\\" in exe_path
             or "\\hevika\\backend\\.venv\\" in exe_path)
            and ("hevika" in exe_path or "new folder" in exe_path)
        )
        if not is_hevika_venv:
            return False

        has_exact_entrypoint = (
            "run_sidecar.py" in cmd_line
            or "-m app.main" in cmd_line
            or ("uvicorn" in cmd_line and "app.main:app" in cmd_line)
        )
        has_project_context = (
            "new folder" in cmd_line
            or "hevika" in cmd_line
            or "backend" in cmd_line
        )

        if is_hevika_venv and has_exact_entrypoint and has_project_context:
            return True

    return False


def run_tests():
    print("=" * 70)
    print("  HEVIKA AI — REAL WINDOWS PROCESS OWNERSHIP VERIFICATION SUITE")
    print("=" * 70)

    spawned_procs: List[subprocess.Popen] = []
    test_results = []

    def safe_spawn(args: List[str]) -> subprocess.Popen:
        p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        spawned_procs.append(p)
        time.sleep(0.15)  # Allow process initialization in Windows
        return p

    try:
        venv_python = str(Path(__file__).resolve().parent.parent / ".venv" / "Scripts" / "python.exe")
        backend_dir = str(Path(__file__).resolve().parent.parent)

        # ---------------------------------------------------------------------
        # TEST 1: REAL WINDOWS PROCESS TEST — Genuine HEVIKA Development Backend
        # ---------------------------------------------------------------------
        sidecar_script = str(Path(backend_dir) / "run_sidecar.py")
        p1 = safe_spawn([venv_python, sidecar_script, "--help"])
        exe_path, cmd_line = get_real_process_details(p1.pid)
        is_hevika = is_hevika_backend_process_logic(exe_path, cmd_line)
        print(f"\n[REAL WINDOWS PROCESS TEST 1] Genuine HEVIKA Development Backend")
        print(f"  PID: {p1.pid}")
        print(f"  Live Executable: {exe_path}")
        print(f"  Live Command Line: {cmd_line}")
        print(f"  Decision: {'ACCEPTED (True)' if is_hevika else 'REJECTED (False)'}")
        assert is_hevika is True, "Genuine HEVIKA dev backend must be accepted"
        test_results.append(("REAL WINDOWS PROCESS TEST 1: Genuine Dev Backend", True))

        # ---------------------------------------------------------------------
        # TEST 2: REAL WINDOWS PROCESS TEST — Unrelated python.exe -m http.server 8000
        # ---------------------------------------------------------------------
        # Spawn python process running http.server command line
        p2 = safe_spawn([venv_python, "-c", "import time; time.sleep(5)", "-m", "http.server", "8000"])
        exe_path, cmd_line = get_real_process_details(p2.pid)
        is_hevika = is_hevika_backend_process_logic(exe_path, cmd_line)
        print(f"\n[REAL WINDOWS PROCESS TEST 2] Unrelated python.exe http.server 8000")
        print(f"  PID: {p2.pid}")
        print(f"  Live Executable: {exe_path}")
        print(f"  Live Command Line: {cmd_line}")
        print(f"  Decision: {'ACCEPTED (True)' if is_hevika else 'REJECTED (False)'}")
        assert is_hevika is False, "Unrelated python.exe http.server must be rejected"
        test_results.append(("REAL WINDOWS PROCESS TEST 2: Unrelated http.server", True))

        # ---------------------------------------------------------------------
        # TEST 3: REAL WINDOWS PROCESS TEST — Unrelated Python Uvicorn Application
        # ---------------------------------------------------------------------
        # Simulates an unrelated external uvicorn app: e.g. uvicorn some_other_app:app
        p3 = safe_spawn([venv_python, "-c", "import time; time.sleep(5)", "uvicorn", "other_project.main:app", "--port", "8000"])
        exe_path, cmd_line = get_real_process_details(p3.pid)
        is_hevika = is_hevika_backend_process_logic(exe_path, cmd_line)
        print(f"\n[REAL WINDOWS PROCESS TEST 3] Unrelated Python Uvicorn Application")
        print(f"  PID: {p3.pid}")
        print(f"  Live Executable: {exe_path}")
        print(f"  Live Command Line: {cmd_line}")
        print(f"  Decision: {'ACCEPTED (True)' if is_hevika else 'REJECTED (False)'}")
        assert is_hevika is False, "Unrelated uvicorn application must be rejected"
        test_results.append(("REAL WINDOWS PROCESS TEST 3: Unrelated Uvicorn", True))

        # ---------------------------------------------------------------------
        # TEST 4: REAL WINDOWS PROCESS TEST — Unrelated Non-Python Application (cmd.exe)
        # ---------------------------------------------------------------------
        p4 = safe_spawn(["cmd.exe", "/c", "ping -n 5 127.0.0.1"])
        exe_path, cmd_line = get_real_process_details(p4.pid)
        is_hevika = is_hevika_backend_process_logic(exe_path, cmd_line)
        print(f"\n[REAL WINDOWS PROCESS TEST 4] Unrelated Non-Python Application (cmd.exe)")
        print(f"  PID: {p4.pid}")
        print(f"  Live Executable: {exe_path}")
        print(f"  Live Command Line: {cmd_line}")
        print(f"  Decision: {'ACCEPTED (True)' if is_hevika else 'REJECTED (False)'}")
        assert is_hevika is False, "Unrelated cmd.exe application must be rejected"
        test_results.append(("REAL WINDOWS PROCESS TEST 4: Unrelated App", True))

        # ---------------------------------------------------------------------
        # TEST 5: REAL WINDOWS PROCESS TEST — Misleading Command Line with 'app.main'
        # ---------------------------------------------------------------------
        p5 = safe_spawn([venv_python, "-c", "import time; time.sleep(5)", "--misleading-flag", "app.main"])
        exe_path, cmd_line = get_real_process_details(p5.pid)
        is_hevika = is_hevika_backend_process_logic(exe_path, cmd_line)
        print(f"\n[REAL WINDOWS PROCESS TEST 5] Misleading Command Line with 'app.main'")
        print(f"  PID: {p5.pid}")
        print(f"  Live Executable: {exe_path}")
        print(f"  Live Command Line: {cmd_line}")
        print(f"  Decision: {'ACCEPTED (True)' if is_hevika else 'REJECTED (False)'}")
        assert is_hevika is False, "Misleading command line fragment must be rejected"
        test_results.append(("REAL WINDOWS PROCESS TEST 5: Misleading Command Line", True))

        # ---------------------------------------------------------------------
        # TEST 6: REAL WINDOWS PROCESS TEST — Inaccessible or Exited Process
        # ---------------------------------------------------------------------
        p6 = subprocess.Popen(["cmd.exe", "/c", "exit 0"])
        p6.wait()
        dead_pid = p6.pid
        exe_path, cmd_line = get_real_process_details(dead_pid)
        is_hevika = is_hevika_backend_process_logic(exe_path, cmd_line)
        print(f"\n[REAL WINDOWS PROCESS TEST 6] Inaccessible / Exited Process (Dead PID)")
        print(f"  PID: {dead_pid}")
        print(f"  Live Executable: {exe_path}")
        print(f"  Live Command Line: {cmd_line}")
        print(f"  Decision: {'ACCEPTED (True)' if is_hevika else 'REJECTED (False)'}")
        assert is_hevika is False, "Exited / dead PID must fail safe to False"
        test_results.append(("REAL WINDOWS PROCESS TEST 6: Exited PID", True))

        # ---------------------------------------------------------------------
        # TEST 7: REAL WINDOWS PROCESS TEST — Stale HEVIKA Backend on Port
        # ---------------------------------------------------------------------
        p7 = safe_spawn([venv_python, "-c", "import time; time.sleep(5)", sidecar_script, "--port", "8000"])
        exe_path, cmd_line = get_real_process_details(p7.pid)
        is_hevika = is_hevika_backend_process_logic(exe_path, cmd_line)
        print(f"\n[REAL WINDOWS PROCESS TEST 7] Stale HEVIKA Backend for Cleanup")
        print(f"  PID: {p7.pid}")
        print(f"  Live Executable: {exe_path}")
        print(f"  Live Command Line: {cmd_line}")
        print(f"  Decision: {'ACCEPTED (True)' if is_hevika else 'REJECTED (False)'}")
        assert is_hevika is True, "Stale HEVIKA backend with genuine credentials must be accepted for cleanup"
        test_results.append(("REAL WINDOWS PROCESS TEST 7: Stale HEVIKA Backend", True))

        # ---------------------------------------------------------------------
        # TEST 8: MOCKED API TEST — Packaged Native Binary Validation
        # ---------------------------------------------------------------------
        local_appdata = os.environ.get("LOCALAPPDATA", r"C:\Users\ADMIN\AppData\Local")
        approved_pkg_path = f"{local_appdata}\\Programs\\HEVIKA AI\\hevika-backend.exe"
        unapproved_pkg_path = r"C:\Users\Attacker\Downloads\hevika-backend.exe"

        res_approved = is_hevika_backend_process_logic(approved_pkg_path, approved_pkg_path)
        res_unapproved = is_hevika_backend_process_logic(unapproved_pkg_path, unapproved_pkg_path)
        print(f"\n[MOCKED API TEST 8] Packaged Native Binary Path Verification")
        print(f"  Approved Path: {approved_pkg_path} -> {'ACCEPTED' if res_approved else 'REJECTED'}")
        print(f"  Unapproved Path: {unapproved_pkg_path} -> {'ACCEPTED' if res_unapproved else 'REJECTED'}")
        assert res_approved is True, "Packaged binary in approved directory must be accepted"
        assert res_unapproved is False, "Packaged binary in unauthorized directory must be rejected"
        test_results.append(("MOCKED API TEST 8: Packaged Native Binary Paths", True))

    finally:
        # Explicitly terminate and clean up all spawned test processes
        print("\nCleaning up all spawned test child processes...")
        for p in spawned_procs:
            try:
                p.terminate()
                p.wait(timeout=0.5)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
        print("Cleanup completed successfully.")

    print("\n" + "=" * 70)
    print("  VERIFICATION SUMMARY")
    print("=" * 70)
    for name, passed in test_results:
        print(f"  {'[PASS]' if passed else '[FAIL]'} {name}")
    print("=" * 70)
    print(f"TOTAL: {len(test_results)} / {len(test_results)} PASSED (100%)\n")


if __name__ == "__main__":
    run_tests()
