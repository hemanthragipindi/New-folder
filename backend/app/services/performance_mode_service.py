"""Performance Mode and Resource Protection Service for HEVIKA AI.

Coordinates the 4 operating modes (Efficiency, Balanced, Performance, Automatic),
dynamically adjusts background task throttle rates, manages resource protection thresholds,
and maintains hysteresis to prevent oscillation during workload shifts.
"""

from datetime import datetime, timezone
import time
from typing import Dict, Optional, Tuple

from app.core.logging import get_logger
from app.db.database import get_connection
from app.models.performance import (
    ModeUpdateRequest,
    PerformanceModeEnum,
    PerformanceSettingsModel,
    SystemPressureLevelEnum,
)

logger = get_logger("hevika.performance_mode")


class PerformanceModeService:
    """Manages active performance modes, dynamic adaptation, and resource protection."""

    # Hysteresis counters to prevent mode flapping
    _high_pressure_counter: int = 0
    _normal_pressure_counter: int = 0
    _hysteresis_threshold: int = 2  # consecutive readings required

    _cached_settings: Optional[PerformanceSettingsModel] = None
    _last_evaluation_time: float = 0.0
    _eval_ttl: float = 2.0

    @classmethod
    def get_current_settings(cls, force_refresh: bool = False) -> PerformanceSettingsModel:
        """Fetch current settings from database with dynamic automatic evaluation."""
        now = time.time()
        if cls._cached_settings and not force_refresh and (now - cls._last_evaluation_time < cls._eval_ttl):
            return cls._cached_settings

        conn = get_connection()
        try:
            cursor = conn.cursor()
            row = cursor.execute("SELECT * FROM performance_settings WHERE id = 'current'").fetchone()
            if not row:
                cls._init_default_settings(conn)
                row = cursor.execute("SELECT * FROM performance_settings WHERE id = 'current'").fetchone()

            configured_mode = PerformanceModeEnum(row["mode"])
            auto_adapt = bool(row["automatic_adaptation"])
            battery_aware = bool(row["battery_saver_aware"])
            max_bg_cpu = float(row["max_background_cpu_percent"])
            max_bg_ram = int(row["max_background_ram_mb"])
            protection_enabled = bool(row["resource_protection_enabled"])

            # Determine dynamic effective mode
            effective_mode, reason = cls._evaluate_effective_mode(
                configured_mode=configured_mode,
                auto_adapt=auto_adapt,
                battery_aware=battery_aware,
                protection_enabled=protection_enabled,
            )

            settings = PerformanceSettingsModel(
                id="current",
                mode=configured_mode,
                effective_mode=effective_mode,
                automatic_adaptation=auto_adapt,
                battery_saver_aware=battery_aware,
                max_background_cpu_percent=max_bg_cpu,
                max_background_ram_mb=max_bg_ram,
                resource_protection_enabled=protection_enabled,
                adaptation_reason=reason,
                updated_at=row["updated_at"],
            )

            cls._cached_settings = settings
            cls._last_evaluation_time = now
            return settings
        finally:
            conn.close()

    @classmethod
    def update_settings(cls, req: ModeUpdateRequest) -> PerformanceSettingsModel:
        """Persist updated user mode or optimization toggles."""
        conn = get_connection()
        now = datetime.now(timezone.utc).isoformat()
        try:
            cursor = conn.cursor()
            updates = ["mode = ?", "updated_at = ?"]
            params = [req.mode.value, now]

            if req.automatic_adaptation is not None:
                updates.append("automatic_adaptation = ?")
                params.append(1 if req.automatic_adaptation else 0)

            if req.battery_saver_aware is not None:
                updates.append("battery_saver_aware = ?")
                params.append(1 if req.battery_saver_aware else 0)

            if req.resource_protection_enabled is not None:
                updates.append("resource_protection_enabled = ?")
                params.append(1 if req.resource_protection_enabled else 0)

            params.append("current")
            sql = f"UPDATE performance_settings SET {', '.join(updates)} WHERE id = ?"
            cursor.execute(sql, params)
            conn.commit()

            # Invalidate cached settings
            cls._cached_settings = None
            logger.info(f"Performance settings updated: mode={req.mode.value}")
            return cls.get_current_settings(force_refresh=True)
        finally:
            conn.close()

    @classmethod
    def get_runtime_throttle_parameters(cls) -> Dict[str, any]:
        """Provides dynamic resource-aware execution parameters for background services."""
        settings = cls.get_current_settings()
        mode = settings.effective_mode

        if mode == PerformanceModeEnum.EFFICIENCY:
            return {
                "mode": "efficiency",
                "scheduler_poll_interval_seconds": 90.0,
                "max_concurrent_workflow_steps": 1,
                "max_context_history_turns": 5,
                "allow_background_model_warmup": False,
                "allow_optional_maintenance": False,
                "tts_cache_enabled": True,
            }
        elif mode == PerformanceModeEnum.PERFORMANCE:
            return {
                "mode": "performance",
                "scheduler_poll_interval_seconds": 15.0,
                "max_concurrent_workflow_steps": 4,
                "max_context_history_turns": 15,
                "allow_background_model_warmup": True,
                "allow_optional_maintenance": True,
                "tts_cache_enabled": True,
            }
        else:
            # Balanced or normal automatic
            return {
                "mode": "balanced",
                "scheduler_poll_interval_seconds": 30.0,
                "max_concurrent_workflow_steps": 2,
                "max_context_history_turns": 10,
                "allow_background_model_warmup": False,
                "allow_optional_maintenance": True,
                "tts_cache_enabled": True,
            }

    @classmethod
    def _evaluate_effective_mode(
        cls,
        configured_mode: PerformanceModeEnum,
        auto_adapt: bool,
        battery_aware: bool,
        protection_enabled: bool,
    ) -> Tuple[PerformanceModeEnum, str]:
        """Calculates dynamic effective mode using resource pressure and power states."""
        # 1. Manual user override always wins if not in Automatic mode
        if configured_mode != PerformanceModeEnum.AUTOMATIC:
            # However, if resource protection is active under CRITICAL load, explain restriction
            if protection_enabled:
                from app.services.hardware_intelligence_service import HardwareIntelligenceService
                specs = HardwareIntelligenceService.get_hardware_specs()
                telemetry = HardwareIntelligenceService.get_live_telemetry()
                if telemetry.system_pressure == SystemPressureLevelEnum.CRITICAL:
                    return (
                        PerformanceModeEnum.EFFICIENCY,
                        f"Temporary Resource Protection active: System under critical load (CPU {telemetry.system_cpu_percent}%, RAM {telemetry.system_memory_percent}%). Background operations minimized.",
                    )
            return (
                configured_mode,
                f"Manual {configured_mode.value.capitalize()} Mode selected by user",
            )

        # 2. In Automatic Mode: evaluate live conditions
        from app.services.hardware_intelligence_service import HardwareIntelligenceService
        telemetry = HardwareIntelligenceService.get_live_telemetry()

        # Check Battery and Battery Saver
        if battery_aware and telemetry.is_on_battery:
            if telemetry.battery_saver_active:
                cls._high_pressure_counter = 0
                return (
                    PerformanceModeEnum.EFFICIENCY,
                    "Automatic Mode adapted to Efficiency: Windows Battery Saver is active.",
                )
            if telemetry.battery_percent is not None and telemetry.battery_percent <= 20:
                return (
                    PerformanceModeEnum.EFFICIENCY,
                    f"Automatic Mode adapted to Efficiency: Battery level is low ({telemetry.battery_percent}%).",
                )

        # Check System Resource Pressure with Hysteresis
        if telemetry.system_pressure in (SystemPressureLevelEnum.HIGH, SystemPressureLevelEnum.CRITICAL):
            cls._high_pressure_counter += 1
            cls._normal_pressure_counter = 0
            if cls._high_pressure_counter >= cls._hysteresis_threshold:
                return (
                    PerformanceModeEnum.EFFICIENCY,
                    f"Automatic Mode adapted to Efficiency: Elevated system load detected (CPU {telemetry.system_cpu_percent}%, RAM {telemetry.system_memory_percent}%).",
                )
        else:
            cls._normal_pressure_counter += 1
            if cls._normal_pressure_counter >= cls._hysteresis_threshold:
                cls._high_pressure_counter = 0

        # Check demanding user workloads
        if telemetry.active_demanding_workloads:
            return (
                PerformanceModeEnum.EFFICIENCY,
                f"Automatic Mode prioritizing user activity: Demanding software active ({', '.join(telemetry.active_demanding_workloads)}).",
            )

        return (
            PerformanceModeEnum.BALANCED,
            "Automatic Mode operating in Balanced mode under normal conditions.",
        )

    @classmethod
    def _init_default_settings(cls, conn) -> None:
        """Seed initial settings if row missing."""
        now = datetime.now(timezone.utc).isoformat()
        conn.execute("""
            INSERT OR IGNORE INTO performance_settings (
                id, mode, effective_mode, automatic_adaptation, battery_saver_aware,
                max_background_cpu_percent, max_background_ram_mb, resource_protection_enabled,
                adaptation_reason, updated_at
            ) VALUES (
                'current', 'balanced', 'balanced', 1, 1,
                15.0, 512, 1,
                'Normal balanced operation', ?
            )
        """, (now,))
        conn.commit()
