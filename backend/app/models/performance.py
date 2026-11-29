"""Pydantic data models for Phase 8: Performance, Hardware Intelligence, and Adaptability."""

from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class PerformanceModeEnum(str, Enum):
    """Configurable HEVIKA operating modes."""
    EFFICIENCY = "efficiency"
    BALANCED = "balanced"
    PERFORMANCE = "performance"
    AUTOMATIC = "automatic"


class HardwareTierEnum(str, Enum):
    """Categorized hardware capabilities."""
    LOW_END = "low_end"
    MID_RANGE = "mid_range"
    HIGH_PERFORMANCE = "high_performance"


class SystemPressureLevelEnum(str, Enum):
    """System-wide resource pressure levels."""
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    CRITICAL = "critical"


class CPUInfo(BaseModel):
    manufacturer: str
    model: str
    physical_cores: int
    logical_processors: int
    base_frequency_mhz: Optional[float] = None
    architecture: str = "x86_64"


class RAMInfo(BaseModel):
    total_gb: float
    available_gb: float
    used_gb: float
    percent_used: float


class GPUInfo(BaseModel):
    name: str
    vendor: str
    is_dedicated: bool
    dedicated_vram_mb: float
    shared_memory_mb: float
    driver_version: Optional[str] = None


class DriveInfo(BaseModel):
    drive_letter: str
    path: str
    total_gb: float
    free_gb: float
    used_gb: float
    percent_used: float
    storage_type: str = "SSD / NVMe"
    is_system_drive: bool = False


class BatteryInfo(BaseModel):
    has_battery: bool
    is_charging: Optional[bool] = None
    percent: Optional[int] = None
    power_source: str = "AC"
    battery_saver_active: bool = False
    estimated_runtime_minutes: Optional[int] = None


class HardwareSpecsResponse(BaseModel):
    cpu: CPUInfo
    ram: RAMInfo
    gpus: List[GPUInfo]
    storage_drives: List[DriveInfo]
    os_edition: str
    os_version: str
    os_build: str
    battery: BatteryInfo
    hardware_tier: HardwareTierEnum
    thermal_status: str = "Standard (Hardware sensors managed by Windows OEM firmware)"


class LiveTelemetryResponse(BaseModel):
    hevika_cpu_percent: float
    hevika_memory_mb: float
    system_cpu_percent: float
    system_memory_percent: float
    system_memory_available_gb: float
    system_pressure: SystemPressureLevelEnum
    battery_percent: Optional[int] = None
    is_on_battery: bool = False
    battery_saver_active: bool = False
    active_demanding_workloads: List[str] = Field(default_factory=list)
    effective_mode: PerformanceModeEnum
    protection_active: bool = False
    protection_reason: Optional[str] = None
    timestamp: str


class PerformanceSettingsModel(BaseModel):
    id: str = "current"
    mode: PerformanceModeEnum = PerformanceModeEnum.BALANCED
    effective_mode: PerformanceModeEnum = PerformanceModeEnum.BALANCED
    automatic_adaptation: bool = True
    battery_saver_aware: bool = True
    max_background_cpu_percent: float = 15.0
    max_background_ram_mb: int = 512
    resource_protection_enabled: bool = True
    adaptation_reason: Optional[str] = "Normal balanced operation"
    updated_at: str


class ModeUpdateRequest(BaseModel):
    mode: PerformanceModeEnum
    automatic_adaptation: Optional[bool] = None
    battery_saver_aware: Optional[bool] = None
    resource_protection_enabled: Optional[bool] = None


class HardwareAdaptabilityResponse(BaseModel):
    detected_tier: HardwareTierEnum
    recommended_mode: PerformanceModeEnum
    recommended_models: List[Dict[str, Any]]
    supported_features: List[str]
    constrained_features: List[str]
    active_optimizations: List[str]
    explanation: str


class AIPerformanceMetrics(BaseModel):
    active_model: str
    is_ready: bool
    time_to_first_token_ms: Optional[float] = None
    tokens_per_second: Optional[float] = None
    prompt_eval_duration_ms: Optional[float] = None
    total_response_duration_ms: Optional[float] = None
    context_tokens: Optional[int] = None
    loaded_ram_mb: Optional[float] = None
    loaded_vram_mb: Optional[float] = None
    sample_count: int = 0


class VoicePerformanceMetrics(BaseModel):
    stt_latency_ms: float
    intent_latency_ms: float
    ai_latency_ms: float
    tts_latency_ms: float
    total_pipeline_ms: float
    is_optimized: bool = True


class BenchmarkComparisonItem(BaseModel):
    category: str
    metric_name: str
    baseline_value: float
    optimized_value: float
    unit: str
    improvement_percent: float
    status: str
    notes: Optional[str] = None


class BenchmarkSuiteResponse(BaseModel):
    timestamp: str
    hardware_tier: str
    power_source: str
    overall_status: str
    items: List[BenchmarkComparisonItem]
