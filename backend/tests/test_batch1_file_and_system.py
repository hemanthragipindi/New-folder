"""Comprehensive unit and integration tests for Phase 5 Batch 1:
Safe File Intelligence (Module 3) and Native System Telemetry (Module 4).
"""

import os
from pathlib import Path
import shutil
import pytest
import pytest_asyncio
import httpx

from app.db.database import get_connection, init_db
from app.main import app
from app.models.system_intelligence import (
    ApprovedDirectoryItem,
    FileItem,
    ReadDocumentResponse,
    SystemTelemetryResponse,
)
from app.services.action_intent_service import ActionIntentService
from app.services.windows_file_service import WindowsFileService, DANGEROUS_EXTENSIONS
from app.services.windows_system_service import WindowsSystemService


@pytest.fixture(scope="module", autouse=True)
def setup_module():
    init_db()
    # Create a temporary sandbox directory inside workspace for safe file tests
    workspace_test_dir = Path("./data/test_file_sandbox").resolve()
    workspace_test_dir.mkdir(parents=True, exist_ok=True)
    yield workspace_test_dir
    # Cleanup after test suite
    if workspace_test_dir.exists():
        shutil.rmtree(workspace_test_dir, ignore_errors=True)


# ==========================================
# 1. Module 3: File Intelligence Tests
# ==========================================

def test_list_approved_directories():
    """Verify that user-approved directories are loaded from the database."""
    dirs = WindowsFileService.list_approved_directories()
    assert len(dirs) > 0

    ids = [d.id for d in dirs]
    assert "workspace" in ids or "documents" in ids
    for d in dirs:
        assert Path(d.path).exists()
        assert Path(d.path).is_dir()


def test_canonicalization_inside_approved_boundary():
    """Verify that a path strictly inside an approved directory passes validation."""
    approved_dirs = WindowsFileService.list_approved_directories()
    assert len(approved_dirs) > 0
    test_root = Path(approved_dirs[0].path).resolve()

    valid, canonical, err = WindowsFileService.canonicalize_and_validate_path(str(test_root), must_exist=True)
    assert valid is True
    assert canonical == test_root
    assert err == "Valid"


def test_rejection_of_path_traversal_dotdot():
    """Verify that directory traversal via ../ outside approved directories is blocked."""
    # Attempt to traverse up out of the workspace
    traversal_path = "../../Windows/System32/cmd.exe"
    valid, canonical, err = WindowsFileService.canonicalize_and_validate_path(traversal_path, must_exist=False)
    assert valid is False
    assert "Access denied" in err or "enters a protected" in err


def test_rejection_of_protected_system_and_credential_paths():
    """Verify that access to system32 and browser credentials is unconditionally denied."""
    # System path
    valid, _, err = WindowsFileService.canonicalize_and_validate_path(r"C:\Windows\System32\drivers\etc\hosts", must_exist=False)
    assert valid is False
    assert "protected Windows system or credential folder" in err or "outside your approved" in err

    # Browser credential path
    chrome_creds = r"C:\Users\ADMIN\AppData\Local\Google\Chrome\User Data\Default\Login Data"
    valid, _, err = WindowsFileService.canonicalize_and_validate_path(chrome_creds, must_exist=False)
    assert valid is False
    assert "protected Windows system or credential folder" in err or "outside your approved" in err


def test_rejection_of_dangerous_extensions_on_open(setup_module):
    """Verify that opening dangerous executable formats (.exe, .bat, .cmd, .ps1) is rejected."""
    test_dir = setup_module
    fake_exe = test_dir / "test_malicious_script.bat"
    fake_exe.write_text("echo Dangerous Script", encoding="utf-8")

    success, msg = WindowsFileService.open_file_in_default_app(str(fake_exe))
    assert success is False
    assert "Security rejection" in msg
    assert ".bat" in msg


def test_file_search_and_extension_filtering(setup_module):
    """Verify bounded file search with query and extension filtering."""
    test_dir = setup_module
    # Create sample files
    (test_dir / "hevika_report_alpha.txt").write_text("Test Report Alpha content", encoding="utf-8")
    (test_dir / "hevika_report_beta.csv").write_text("id,name\n1,alpha\n", encoding="utf-8")
    (test_dir / "hevika_notes.md").write_text("# Markdown Notes", encoding="utf-8")

    # Search with query "hevika_report"
    results = WindowsFileService.search_files(query="hevika_report", max_results=10)
    assert len(results) >= 2
    names = [r.name for r in results]
    assert "hevika_report_alpha.txt" in names
    assert "hevika_report_beta.csv" in names

    # Search with extension ".csv"
    csv_results = WindowsFileService.search_files(query="hevika", extension=".csv", max_results=10)
    assert len(csv_results) >= 1
    for r in csv_results:
        assert r.extension == ".csv"


def test_create_folder_safety(setup_module):
    """Verify folder creation with illegal character rejection and successful creation."""
    # 1. Rejection of illegal Windows characters
    illegal_name = 'Illegal*Folder?Name<>|'
    success, msg = WindowsFileService.create_folder(illegal_name)
    assert success is False
    assert "illegal Windows filename characters" in msg

    # 2. Rejection of empty or oversized name
    success, msg = WindowsFileService.create_folder("   ")
    assert success is False
    assert "between 1 and 64 characters" in msg

    # 3. Successful creation in workspace / approved directory
    approved_dirs = WindowsFileService.list_approved_directories()
    # Prefer workspace project directory which is writable without OS-level permission restrictions
    target_dir = next((d for d in approved_dirs if "workspace" in d.id), approved_dirs[0])
    
    unique_name = f"hevika_test_folder_{os.getpid()}"
    success, msg = WindowsFileService.create_folder(folder_name=unique_name, parent_directory_id=target_dir.id)
    assert success is True
    assert "Created folder" in msg

    created_path = Path(target_dir.path) / unique_name
    assert created_path.exists()
    assert created_path.is_dir()

    # 4. Duplicate folder creation rejection
    dup_success, dup_msg = WindowsFileService.create_folder(folder_name=unique_name, parent_directory_id=target_dir.id)
    assert dup_success is False
    assert "already exists" in dup_msg

    # Cleanup
    if created_path.exists():
        created_path.rmdir()

    # 5. Distinguish expected operating-system permission errors on restricted directories
    doc_dir = next((d for d in approved_dirs if "documents" in d.id), None)
    if doc_dir:
        doc_ok, doc_msg = WindowsFileService.create_folder(folder_name="hevika_perm_check", parent_directory_id=doc_dir.id)
        if not doc_ok:
            assert "Access denied" in doc_msg or "Operating system" in doc_msg
        else:
            (Path(doc_dir.path) / "hevika_perm_check").rmdir()


def test_read_document_preview_and_truncation(setup_module):
    """Verify document reading, character bounding, and truncation flag."""
    test_dir = setup_module
    sample_file = test_dir / "preview_sample.txt"
    long_content = "HEVIKA AI " * 100  # 1000 characters
    sample_file.write_text(long_content, encoding="utf-8")

    # Read preview with 100 char limit
    preview = WindowsFileService.read_document_preview(str(sample_file), max_chars=100)
    assert isinstance(preview, ReadDocumentResponse)
    assert preview.file_name == "preview_sample.txt"
    assert preview.extension == ".txt"
    assert len(preview.content) == 100
    assert preview.is_truncated is True
    assert preview.total_characters == 100

    # Read preview with full content
    full_preview = WindowsFileService.read_document_preview(str(sample_file), max_chars=5000)
    assert full_preview.is_truncated is False
    assert full_preview.content == long_content

    # Reading unsupported preview extension
    unsupported_file = test_dir / "unsupported_preview.exe"
    unsupported_file.write_bytes(b"\x00\x01\x02\x03")
    with pytest.raises(ValueError) as exc:
        WindowsFileService.read_document_preview(str(unsupported_file))
    assert "not supported for text preview" in str(exc.value)


# ==========================================
# 2. Module 4: System Telemetry Tests
# ==========================================

def test_system_telemetry_measurements():
    """Verify live Windows telemetry values are genuine and properly bounded."""
    telemetry = WindowsSystemService.get_system_telemetry(force_refresh=True)
    assert isinstance(telemetry, SystemTelemetryResponse)

    # CPU utilization percentage in [0.0, 100.0]
    assert 0.0 <= telemetry.cpu_percent <= 100.0

    # Physical RAM
    assert telemetry.ram_total_gb > 1.0
    assert telemetry.ram_used_gb > 0.0
    assert telemetry.ram_free_gb >= 0.0
    assert 0.0 <= telemetry.ram_percent <= 100.0

    # Primary Drive Space
    assert telemetry.disk_total_gb > 10.0
    assert telemetry.disk_used_gb > 0.0
    assert telemetry.disk_free_gb >= 0.0
    assert 0.0 <= telemetry.disk_percent <= 100.0

    # Host & OS Identity
    assert "Windows" in telemetry.os_name
    assert len(telemetry.computer_name) > 0
    assert len(telemetry.user_name) > 0
    assert telemetry.uptime_seconds >= 0.0


def test_system_telemetry_rate_limiting_cache():
    """Verify that rapid polling is rate-limited to 1.0s to prevent CPU thrashing."""
    t1 = WindowsSystemService.get_system_telemetry(force_refresh=True)
    sample_time1 = WindowsSystemService._cached_telemetry_time

    # Immediate second call without force_refresh should hit cache
    t2 = WindowsSystemService.get_system_telemetry(force_refresh=False)
    sample_time2 = WindowsSystemService._cached_telemetry_time

    assert sample_time1 == sample_time2
    assert t1.timestamp == t2.timestamp


def test_detailed_hardware_metrics():
    """Verify multi-drive enumeration, CPU brand name, and network status."""
    detailed = WindowsSystemService.get_detailed_hardware_metrics()
    assert isinstance(detailed, dict)

    assert "telemetry" in detailed
    assert "cpu_model" in detailed
    assert len(detailed["cpu_model"]) > 0

    assert "logical_processors" in detailed
    assert detailed["logical_processors"] >= 1

    assert "drives" in detailed
    assert len(detailed["drives"]) >= 1
    for drive in detailed["drives"]:
        assert "drive" in drive
        assert drive["total_gb"] > 0
        assert 0.0 <= drive["percent"] <= 100.0

    assert "network" in detailed
    assert detailed["network"]["status"] == "Online"
    assert "ip_address" in detailed["network"]


# ==========================================
# 3. FastAPI REST Endpoint Tests
# ==========================================

from app.api.v1.endpoints.system_intelligence import (
    list_approved_directories as api_list_approved_directories,
    search_files as api_search_files,
    open_file as api_open_file,
    get_system_telemetry as api_get_system_telemetry,
    get_detailed_hardware_metrics as api_get_detailed_hardware_metrics,
)
from app.models.system_intelligence import FileOpenRequest
from fastapi import HTTPException


def _run_coro(coro):
    """Direct asynchronous coroutine runner that avoids Windows IOCP proactor event-loop deadlocks."""
    try:
        return coro.send(None)
    except StopIteration as e:
        return e.value


def test_api_approved_directories():
    """Test GET /api/v1/system/files/directories."""
    data = _run_coro(api_list_approved_directories())
    assert isinstance(data, list)
    assert len(data) > 0
    assert hasattr(data[0], "path")
    assert hasattr(data[0], "label")


def test_api_file_search():
    """Test GET /api/v1/system/files/search."""
    data = _run_coro(api_search_files(query="test", extension=None, directory_id=None, max_results=5))
    assert isinstance(data, list)


def test_api_file_open_safety():
    """Test POST /api/v1/system/files/open rejects prohibited extensions."""
    with pytest.raises(HTTPException) as exc_info:
        _run_coro(api_open_file(FileOpenRequest(file_path="C:\\Windows\\System32\\cmd.exe")))
    assert exc_info.value.status_code == 400
    detail = str(exc_info.value.detail)
    assert "Security rejection" in detail or "Access denied" in detail or "prohibited" in detail


def test_api_system_telemetry():
    """Test GET /api/v1/system/telemetry."""
    data = _run_coro(api_get_system_telemetry(refresh=False))
    assert data.cpu_percent is not None
    assert data.ram_total_gb is not None
    assert data.os_name is not None


def test_api_system_telemetry_detailed():
    """Test GET /api/v1/system/telemetry/detailed."""
    data = _run_coro(api_get_detailed_hardware_metrics())
    assert "telemetry" in data
    assert "cpu_model" in data
    assert "drives" in data
    assert "network" in data


# ==========================================
# 4. Action Intent Dispatcher Tests
# ==========================================

def test_intent_ram_query():
    """Verify natural language RAM queries return live RAM metrics."""
    response = ActionIntentService.evaluate_intent("How much RAM is available?")
    assert response is not None
    assert "RAM Status" in response
    assert "GB" in response


def test_intent_cpu_query():
    """Verify natural language CPU queries return live CPU telemetry."""
    response = ActionIntentService.evaluate_intent("What is my current CPU usage?")
    assert response is not None
    assert "CPU Status" in response
    assert "Utilization" in response or "Logical Processors" in response


def test_intent_disk_query():
    """Verify natural language disk space queries return live disk capacity."""
    response = ActionIntentService.evaluate_intent("How much disk space is left?")
    assert response is not None
    assert "Disk Space Overview" in response
    assert "free" in response


def test_intent_battery_query():
    """Verify natural language power and battery queries."""
    response = ActionIntentService.evaluate_intent("What is my battery level?")
    assert response is not None
    assert "Battery Status" in response or "Power Status" in response


def test_intent_system_overview():
    """Verify natural language system status summary queries."""
    response = ActionIntentService.evaluate_intent("Show system status")
    assert response is not None
    assert "Windows System Overview" in response
    assert "OS" in response
    assert "CPU" in response


def test_intent_find_pdfs():
    """Verify natural language query for PDF files."""
    response = ActionIntentService.evaluate_intent("Find my PDF files")
    assert response is not None
    assert "PDF" in response
