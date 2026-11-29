"""Comprehensive test suite for HEVIKA AI Phase 8: Performance, Hardware Intelligence, and Adaptability."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.performance import (
    HardwareTierEnum,
    PerformanceModeEnum,
    SystemPressureLevelEnum,
    ModeUpdateRequest,
)
from app.services.ai_inference_optimizer import AIInferenceOptimizer
from app.services.benchmarking_service import BenchmarkingService
from app.services.database_optimizer_service import DatabaseOptimizerService
from app.services.hardware_adaptability_service import HardwareAdaptabilityService
from app.services.hardware_intelligence_service import HardwareIntelligenceService
from app.services.performance_mode_service import PerformanceModeService
from app.services.voice_performance_service import VoicePerformanceService


@pytest.fixture
def client():
    return TestClient(app)


def test_hardware_detection_specs():
    """Verify hardware detection identifies CPU, RAM, storage, and classifies tier."""
    specs = HardwareIntelligenceService.get_hardware_specs(force_refresh=True)

    assert specs.cpu.logical_processors >= 1
    assert specs.cpu.physical_cores >= 1
    assert len(specs.cpu.model) > 0
    assert specs.ram.total_gb > 0.0
    assert specs.ram.percent_used >= 0.0
    assert len(specs.storage_drives) >= 1
    assert specs.storage_drives[0].storage_type in ("SSD / NVMe", "HDD")
    assert specs.hardware_tier in (
        HardwareTierEnum.LOW_END,
        HardwareTierEnum.MID_RANGE,
        HardwareTierEnum.HIGH_PERFORMANCE,
    )
    assert specs.battery.power_source in ("AC", "Battery")


def test_live_telemetry():
    """Verify live resource telemetry returns HEVIKA and system utilization."""
    telemetry = HardwareIntelligenceService.get_live_telemetry(force_refresh=True)

    assert telemetry.hevika_memory_mb > 0.0
    assert telemetry.hevika_cpu_percent >= 0.0
    assert telemetry.system_cpu_percent >= 0.0
    assert telemetry.system_memory_percent >= 0.0
    assert telemetry.system_pressure in (
        SystemPressureLevelEnum.LOW,
        SystemPressureLevelEnum.MODERATE,
        SystemPressureLevelEnum.HIGH,
        SystemPressureLevelEnum.CRITICAL,
    )
    assert isinstance(telemetry.active_demanding_workloads, list)


def test_performance_mode_crud():
    """Verify mode switching between Efficiency, Balanced, Performance, and Automatic."""
    # 1. Read default settings
    initial = PerformanceModeService.get_current_settings(force_refresh=True)
    assert initial.mode in PerformanceModeEnum

    # 2. Switch to Efficiency Mode
    updated = PerformanceModeService.update_settings(
        ModeUpdateRequest(mode=PerformanceModeEnum.EFFICIENCY)
    )
    assert updated.mode == PerformanceModeEnum.EFFICIENCY
    assert updated.effective_mode == PerformanceModeEnum.EFFICIENCY

    # 3. Switch to Performance Mode
    updated_perf = PerformanceModeService.update_settings(
        ModeUpdateRequest(mode=PerformanceModeEnum.PERFORMANCE)
    )
    assert updated_perf.mode == PerformanceModeEnum.PERFORMANCE
    assert updated_perf.effective_mode == PerformanceModeEnum.PERFORMANCE

    # 4. Restore Balanced Mode
    restored = PerformanceModeService.update_settings(
        ModeUpdateRequest(
            mode=PerformanceModeEnum.BALANCED,
            automatic_adaptation=True,
            battery_saver_aware=True,
            resource_protection_enabled=True,
        )
    )
    assert restored.mode == PerformanceModeEnum.BALANCED


def test_runtime_throttle_parameters():
    """Verify background throttling parameters adapt to the effective mode."""
    # Efficiency Mode
    PerformanceModeService.update_settings(ModeUpdateRequest(mode=PerformanceModeEnum.EFFICIENCY))
    eff_throttle = PerformanceModeService.get_runtime_throttle_parameters()
    assert eff_throttle["scheduler_poll_interval_seconds"] == 90.0
    assert eff_throttle["max_context_history_turns"] == 5
    assert eff_throttle["max_concurrent_workflow_steps"] == 1

    # Performance Mode
    PerformanceModeService.update_settings(ModeUpdateRequest(mode=PerformanceModeEnum.PERFORMANCE))
    perf_throttle = PerformanceModeService.get_runtime_throttle_parameters()
    assert perf_throttle["scheduler_poll_interval_seconds"] == 15.0
    assert perf_throttle["max_context_history_turns"] == 15
    assert perf_throttle["max_concurrent_workflow_steps"] == 4

    # Balanced Mode
    PerformanceModeService.update_settings(ModeUpdateRequest(mode=PerformanceModeEnum.BALANCED))
    bal_throttle = PerformanceModeService.get_runtime_throttle_parameters()
    assert bal_throttle["scheduler_poll_interval_seconds"] == 30.0
    assert bal_throttle["max_context_history_turns"] == 10


def test_hardware_adaptability_recommendations():
    """Verify hardware adaptability reports tier, recommended models, and optimizations."""
    profile = HardwareAdaptabilityService.get_adaptability_profile()

    assert profile.detected_tier in HardwareTierEnum
    assert len(profile.recommended_models) >= 1
    assert all("model_id" in m for m in profile.recommended_models)
    assert len(profile.active_optimizations) >= 1
    assert len(profile.explanation) > 10


def test_ai_inference_optimizer_context_pruning():
    """Verify context pruning preserves system prompt and bounds conversation turns."""
    messages = [
        {"role": "system", "content": "You are HEVIKA AI."},
        {"role": "user", "content": "Turn 1"},
        {"role": "assistant", "content": "Reply 1"},
        {"role": "user", "content": "Turn 2"},
        {"role": "assistant", "content": "Reply 2"},
        {"role": "user", "content": "Turn 3"},
        {"role": "assistant", "content": "Reply 3"},
        {"role": "user", "content": "Turn 4"},
        {"role": "assistant", "content": "Reply 4"},
    ]

    pruned = AIInferenceOptimizer.prune_context_history(messages, max_turns=4)

    assert len(pruned) == 5  # 1 system + 4 latest turns
    assert pruned[0]["role"] == "system"
    assert pruned[-1]["content"] == "Reply 4"


def test_ai_inference_metrics_tracking():
    """Verify streaming metrics recording and calculations."""
    start_time = 100.0
    first_token = 100.12  # 120 ms TTFT
    final_chunk = {
        "eval_count": 50,
        "eval_duration": 2000000000,  # 2.0 seconds -> 25 tokens/s
        "prompt_eval_count": 128,
        "prompt_eval_duration": 40000000,  # 40 ms
    }

    AIInferenceOptimizer.record_stream_chunk("llama3.2:latest", first_token, start_time, final_chunk)

    assert len(AIInferenceOptimizer._recent_ttft) > 0
    assert len(AIInferenceOptimizer._recent_tps) > 0
    assert AIInferenceOptimizer._recent_tps[-1] == 25.0


def test_voice_performance_service():
    """Verify voice turn latency logging and metric aggregation."""
    VoicePerformanceService.record_voice_turn(
        stt_ms=250.0,
        intent_ms=5.0,
        ai_ms=500.0,
        tts_ms=180.0,
        total_ms=935.0,
    )

    metrics = VoicePerformanceService.get_metrics()
    assert metrics.stt_latency_ms > 0.0
    assert metrics.tts_latency_ms > 0.0
    assert metrics.total_pipeline_ms > 0.0
    assert metrics.is_optimized is True


def test_database_optimizer_cache_and_maintenance():
    """Verify in-memory query cache, hit/miss tracking, and safe maintenance."""
    # Cache write and read
    DatabaseOptimizerService.set_cached("test_key", {"data": 123}, ttl_seconds=5.0)
    cached_val = DatabaseOptimizerService.get_cached("test_key")
    assert cached_val == {"data": 123}

    # Invalidate prefix
    DatabaseOptimizerService.invalidate_cache_prefix("test_")
    assert DatabaseOptimizerService.get_cached("test_key") is None

    # Database stats
    stats = DatabaseOptimizerService.get_database_statistics()
    assert stats["file_size_kb"] > 0.0
    assert stats["journal_mode"] == "WAL"

    # Maintenance
    maint = DatabaseOptimizerService.run_safe_maintenance()
    assert maint["status"] == "success"
    assert maint["duration_ms"] >= 0.0


def test_comprehensive_benchmark_suite():
    """Verify comprehensive benchmark suite execution and SQLite persistence."""
    suite = BenchmarkingService.run_comprehensive_benchmark_suite()

    assert len(suite.items) >= 8
    assert suite.overall_status == "ALL OPTIMIZATIONS ACTIVE & VERIFIED"
    assert all(item.improvement_percent >= 0.0 for item in suite.items)
    assert any(item.category == "Resource Footprint" for item in suite.items)
    assert any(item.category == "Database & Storage" for item in suite.items)
    assert any(item.category == "AI Inference" for item in suite.items)


import asyncio
from app.api.v1.endpoints.performance import (
    get_hardware_specs,
    get_live_telemetry,
    get_performance_mode,
    update_performance_mode,
    get_adaptability_profile,
    get_ai_metrics,
    get_voice_metrics,
    get_database_stats,
    get_benchmark_results,
)


def test_performance_router_registration():
    """Verify performance router endpoints are correctly registered with models."""
    from app.api.v1.endpoints.performance import router
    all_routes = [(r.path, m) for r in router.routes for m in r.methods]

    expected = [
        ("/performance/hardware", "GET"),
        ("/performance/telemetry", "GET"),
        ("/performance/mode", "GET"),
        ("/performance/mode", "POST"),
        ("/performance/adaptability", "GET"),
        ("/performance/database-stats", "GET"),
        ("/performance/database/optimize", "POST"),
        ("/performance/benchmark/run", "POST"),
        ("/performance/benchmark/results", "GET"),
        ("/performance/ai-metrics", "GET"),
        ("/performance/voice-metrics", "GET"),
    ]

    for path, method in expected:
        assert (path, method) in all_routes, f"Route ({path}, {method}) missing from performance router"
