"""Performance measurement benchmark for HEVIKA AI Phase 5.
Measures real CPU, RAM, file search latency, telemetry overhead, and database query timings.
"""

import time
import os
import sys

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from app.services.windows_system_service import WindowsSystemService
from app.services.windows_file_service import WindowsFileService
from app.services.controlled_automation_service import ControlledAutomationService
from app.services.windows_notification_service import WindowsNotificationService
from app.db.database import get_connection

def run_benchmarks():
    print("=== HEVIKA AI PHASE 5 PERFORMANCE BENCHMARKS ===")
    
    # 1. Idle Hardware Telemetry
    t1 = WindowsSystemService.get_system_telemetry(force_refresh=True)
    hw = WindowsSystemService.get_detailed_hardware_metrics()
    print(f"Hardware Model: {hw['cpu_model']}")
    print(f"Logical Cores: {hw['logical_processors']}")
    print(f"Idle CPU: {t1.cpu_percent}%")
    print(f"RAM Total: {t1.ram_total_gb} GB")
    print(f"RAM Used: {t1.ram_used_gb} GB ({t1.ram_percent}%)")
    print(f"RAM Available: {t1.ram_free_gb} GB")

    # 2. File Search Resource & Latency
    start_search = time.time()
    files = WindowsFileService.search_files(query="a", max_results=50)
    search_duration_ms = round((time.time() - start_search) * 1000, 2)
    print(f"File Search Latency (50 results): {search_duration_ms} ms (Found {len(files)} files)")

    # 3. Telemetry Rate-Limit Sampling Latency
    start_telemetry = time.time()
    for _ in range(100):
        WindowsSystemService.get_system_telemetry(force_refresh=False)
    telemetry_100_ms = round((time.time() - start_telemetry) * 1000, 2)
    print(f"Cached Telemetry Query (100 samples): {telemetry_100_ms} ms ({round(telemetry_100_ms/100, 3)} ms/query)")

    # 4. SQLite Audit Query Latency
    start_db = time.time()
    conn = get_connection()
    try:
        cursor = conn.cursor()
        rows = cursor.execute("SELECT * FROM action_audit_log ORDER BY created_at DESC LIMIT 50").fetchall()
        db_duration_ms = round((time.time() - start_db) * 1000, 2)
        print(f"Audit Log SQLite Read (50 rows): {db_duration_ms} ms")
    finally:
        conn.close()

    # 5. Multi-Step Workflow Execution Latency
    from app.models.system_intelligence import WorkflowExecuteRequest, WorkflowStepRequest
    wf_req = WorkflowExecuteRequest(
        workflow_name="Benchmark Workflow",
        steps=[
            WorkflowStepRequest(step_id="b1", name="Query Telemetry", action_type="get_telemetry", parameters={}),
            WorkflowStepRequest(step_id="b2", name="Inspect Hardware", action_type="get_hardware_info", parameters={}),
        ]
    )
    start_wf = time.time()
    wf_res = ControlledAutomationService.execute_workflow(wf_req)
    wf_duration_ms = round((time.time() - start_wf) * 1000, 2)
    print(f"Two-Step Workflow Execution: {wf_duration_ms} ms (Status: {wf_res.status})")

    print("=== BENCHMARK COMPLETE ===")

if __name__ == "__main__":
    run_benchmarks()
