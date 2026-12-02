"""Performance, Hardware Intelligence, and Adaptability API Endpoints."""

from typing import Any, Dict
from fastapi import APIRouter, Depends, HTTPException, status
from app.core.security import enforce_loopback_only

from app.models.performance import (
    AIPerformanceMetrics,
    BenchmarkSuiteResponse,
    HardwareAdaptabilityResponse,
    HardwareSpecsResponse,
    LiveTelemetryResponse,
    ModeUpdateRequest,
    PerformanceSettingsModel,
    VoicePerformanceMetrics,
)
from app.services.ai_inference_optimizer import AIInferenceOptimizer
from app.services.benchmarking_service import BenchmarkingService
from app.services.database_optimizer_service import DatabaseOptimizerService
from app.services.hardware_adaptability_service import HardwareAdaptabilityService
from app.services.hardware_intelligence_service import HardwareIntelligenceService
from app.services.performance_mode_service import PerformanceModeService
from app.services.voice_performance_service import VoicePerformanceService

router = APIRouter(
    prefix="/performance",
    tags=["Performance & Hardware"],
    dependencies=[Depends(enforce_loopback_only)],
)


@router.get(
    "/hardware",
    response_model=HardwareSpecsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Hardware Specifications",
    description="Detects CPU cores/frequency, RAM, GPU/VRAM, storage drives (SSD/HDD), OS, and battery.",
)
@router.get("/specs", response_model=HardwareSpecsResponse, include_in_schema=False)
async def get_hardware_specs() -> HardwareSpecsResponse:
    """Retrieve comprehensive static hardware capability profile."""
    return HardwareIntelligenceService.get_hardware_specs()


@router.get(
    "/telemetry",
    response_model=LiveTelemetryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Live Resource Telemetry",
    description="Measures HEVIKA CPU/RAM, system CPU/RAM, resource pressure level, and active demanding software.",
)
async def get_live_telemetry() -> LiveTelemetryResponse:
    """Fetch live system resource metrics with rate-limiting cache."""
    return HardwareIntelligenceService.get_live_telemetry()


@router.get(
    "/mode",
    response_model=PerformanceSettingsModel,
    status_code=status.HTTP_200_OK,
    summary="Get Performance Settings & Active Mode",
    description="Returns current operating mode (Efficiency, Balanced, Performance, Automatic) and effective mode.",
)
async def get_performance_mode() -> PerformanceSettingsModel:
    """Query active performance mode settings."""
    return PerformanceModeService.get_current_settings()


@router.post(
    "/mode",
    response_model=PerformanceSettingsModel,
    status_code=status.HTTP_200_OK,
    summary="Update Performance Mode",
    description="Allows switching between Efficiency, Balanced, Performance, and Automatic modes.",
)
async def update_performance_mode(req: ModeUpdateRequest) -> PerformanceSettingsModel:
    """Update operating mode and adaptation options."""
    try:
        return PerformanceModeService.update_settings(req)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update performance mode: {str(e)}",
        )


@router.get(
    "/adaptability",
    response_model=HardwareAdaptabilityResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Universal Hardware Adaptability Report",
    description="Provides transparent local AI model recommendations tailored to detected RAM, CPU, and VRAM.",
)
async def get_adaptability_profile() -> HardwareAdaptabilityResponse:
    """Get hardware capability classification and model guidance."""
    return HardwareAdaptabilityService.get_adaptability_profile()


@router.get(
    "/ai-metrics",
    response_model=AIPerformanceMetrics,
    status_code=status.HTTP_200_OK,
    summary="Get AI Inference Performance Metrics",
    description="Returns measured Time to First Token (TTFT), tokens/sec, response duration, and loaded model RAM/VRAM.",
)
@router.get("/ai", response_model=AIPerformanceMetrics, include_in_schema=False)
async def get_ai_metrics(check_ollama: bool = False) -> AIPerformanceMetrics:
    """Fetch real-time inference latency and throughput metrics."""
    return await AIInferenceOptimizer.get_metrics(check_ollama=check_ollama)


@router.get(
    "/voice-metrics",
    response_model=VoicePerformanceMetrics,
    status_code=status.HTTP_200_OK,
    summary="Get Voice Pipeline Latency Breakdown",
    description="Returns round-trip and stage-by-stage voice latency (STT, Intent, AI, TTS).",
)
@router.get("/voice", response_model=VoicePerformanceMetrics, include_in_schema=False)
async def get_voice_metrics() -> VoicePerformanceMetrics:
    """Fetch voice pipeline latency breakdown."""
    return VoicePerformanceService.get_metrics()


@router.get(
    "/database-stats",
    status_code=status.HTTP_200_OK,
    summary="Get SQLite Database Optimization Statistics",
    description="Returns database file size, WAL size, page metrics, and in-memory cache hit rate.",
)
@router.get("/database", include_in_schema=False)
async def get_database_stats() -> Dict[str, Any]:
    """Inspect database size and caching metrics."""
    return DatabaseOptimizerService.get_database_statistics()


@router.post(
    "/database-optimize",
    status_code=status.HTTP_200_OK,
    summary="Run Safe Database Optimization",
    description="Executes PRAGMA optimize and ANALYZE to refresh SQLite query planner statistics safely.",
)
@router.post("/database/optimize", include_in_schema=False)
async def optimize_database() -> Dict[str, Any]:
    """Execute safe SQLite maintenance."""
    return DatabaseOptimizerService.run_safe_maintenance()


@router.post(
    "/benchmark/run",
    response_model=BenchmarkSuiteResponse,
    status_code=status.HTTP_200_OK,
    summary="Run Comprehensive Performance Benchmark Suite",
    description="Executes reproducible benchmarks across startup, AI, resources, voice, database, workflows, and stability.",
)
@router.post("/benchmarks/run", response_model=BenchmarkSuiteResponse, include_in_schema=False)
async def run_benchmark_suite() -> BenchmarkSuiteResponse:
    """Execute benchmark suite and record results."""
    try:
        return BenchmarkingService.run_comprehensive_benchmark_suite()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Benchmark execution failed: {str(e)}",
        )


@router.get(
    "/benchmark/results",
    response_model=BenchmarkSuiteResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Latest Benchmark Comparison Results",
    description="Returns baseline vs optimized comparison metrics for all subsystems.",
)
@router.get("/benchmarks", response_model=BenchmarkSuiteResponse, include_in_schema=False)
async def get_benchmark_results() -> BenchmarkSuiteResponse:
    """Retrieve latest benchmark comparison table."""
    return BenchmarkingService.get_latest_results()
