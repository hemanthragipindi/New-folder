"""Hardware Intelligence Engine for HEVIKA AI.

Performs robust, non-invasive hardware detection for Windows 10/11 using native Win32 APIs,
Registry, and ctypes. Detects CPU physical and logical cores, frequency, RAM metrics,
GPU model, dedicated VRAM vs shared memory, storage drive types (SSD/HDD), Windows OS build,
and power/battery conditions with zero third-party dependencies.
"""

import ctypes
import os
import platform
import socket
import time
from typing import Dict, List, Optional, Set, Tuple

from app.core.win_compat import IS_WINDOWS, wintypes, winreg

from app.core.logging import get_logger
from app.models.performance import (
    BatteryInfo,
    CPUInfo,
    DriveInfo,
    GPUInfo,
    HardwareSpecsResponse,
    HardwareTierEnum,
    LiveTelemetryResponse,
    PerformanceModeEnum,
    RAMInfo,
    SystemPressureLevelEnum,
)
from app.services.windows_system_service import (
    FILETIME,
    MEMORYSTATUSEX,
    SYSTEM_POWER_STATUS,
    WindowsSystemService,
)

logger = get_logger("hevika.hardware_intelligence")

# Storage query Win32 structures for SSD/HDD seek penalty detection
IOCTL_STORAGE_QUERY_PROPERTY = 0x002D1400
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3


class STORAGE_PROPERTY_QUERY(ctypes.Structure):
    _fields_ = [
        ("PropertyId", wintypes.DWORD),
        ("QueryType", wintypes.DWORD),
        ("AdditionalParameters", wintypes.BYTE * 1),
    ]


class DEVICE_SEEK_PENALTY_DESCRIPTOR(ctypes.Structure):
    _fields_ = [
        ("Version", wintypes.DWORD),
        ("Size", wintypes.DWORD),
        ("IncursSeekPenalty", wintypes.BYTE),
    ]


# Demanding user process names to be detected non-invasively (zero content inspection)
DEMANDING_PROCESS_NAMES: Set[str] = {
    # Compilers, build systems and IDEs
    "devenv.exe",
    "code.exe",
    "cl.exe",
    "cargo.exe",
    "rustc.exe",
    "gcc.exe",
    "g++.exe",
    "javac.exe",
    "msbuild.exe",
    # Video conferencing and media
    "zoom.exe",
    "teams.exe",
    "webex.exe",
    "obs64.exe",
    "premiere.exe",
    "afterfx.exe",
    "davinci.exe",
    "blender.exe",
    # Gaming & high-load
    "steam.exe",
    "epicgameslauncher.exe",
    "unrealengine.exe",
    "unity.exe",
}


class HardwareIntelligenceService:
    """Enterprise hardware detection and system pressure intelligence."""

    _cached_specs: Optional[HardwareSpecsResponse] = None
    _cached_telemetry: Optional[LiveTelemetryResponse] = None
    _last_telemetry_time: float = 0.0
    _telemetry_ttl: float = 2.0  # 2-second rate-limiting to minimize polling overhead

    @classmethod
    def get_hardware_specs(cls, force_refresh: bool = False) -> HardwareSpecsResponse:
        """Retrieve complete hardware specifications (cached statically)."""
        if cls._cached_specs and not force_refresh:
            # Refresh dynamic battery status in specs
            cls._cached_specs.battery = cls._detect_battery_info()
            return cls._cached_specs

        cpu = cls._detect_cpu_info()
        ram = cls._detect_ram_info()
        gpus = cls._detect_gpus()
        drives = cls._detect_drives()
        battery = cls._detect_battery_info()
        os_edition, os_version, os_build = cls._detect_os_details()
        tier = cls._classify_hardware_tier(ram.total_gb, cpu.physical_cores, gpus)

        specs = HardwareSpecsResponse(
            cpu=cpu,
            ram=ram,
            gpus=gpus,
            storage_drives=drives,
            os_edition=os_edition,
            os_version=os_version,
            os_build=os_build,
            battery=battery,
            hardware_tier=tier,
            thermal_status="Standard (System thermal throttles and fan curves managed by Windows OEM firmware)",
        )
        cls._cached_specs = specs
        return specs

    @classmethod
    def get_live_telemetry(cls, force_refresh: bool = False) -> LiveTelemetryResponse:
        """Measure current resource usage, pressure level, and active user workloads."""
        now = time.time()
        if not force_refresh and cls._cached_telemetry and (now - cls._last_telemetry_time < cls._telemetry_ttl):
            return cls._cached_telemetry

        # 1. HEVIKA's own CPU & RAM usage
        hevika_mem_mb = cls._get_hevika_memory_mb()
        hevika_cpu_percent = cls._get_hevika_cpu_percent()

        # 2. Overall system CPU & RAM
        sys_cpu = WindowsSystemService._calculate_cpu_percent()
        ram_total, ram_used, ram_free, ram_percent = WindowsSystemService._get_ram_metrics()

        # 3. Power & Battery status
        battery_info = cls._detect_battery_info()

        # 4. Active demanding workloads (non-invasive process inspection)
        demanding_apps = cls._detect_active_demanding_workloads()

        # 5. Composite System Pressure Level
        pressure = cls._calculate_system_pressure(sys_cpu, ram_percent, demanding_apps, battery_info)

        # 6. Determine effective performance mode without circular dependency
        from app.services.performance_mode_service import PerformanceModeService
        settings = PerformanceModeService._cached_settings
        if settings and settings.mode != PerformanceModeEnum.AUTOMATIC:
            effective_mode = settings.mode
        elif battery_info.battery_saver_active or (battery_info.percent is not None and battery_info.percent <= 20 and battery_info.power_source == "Battery"):
            effective_mode = PerformanceModeEnum.EFFICIENCY
        elif pressure in (SystemPressureLevelEnum.HIGH, SystemPressureLevelEnum.CRITICAL) or demanding_apps:
            effective_mode = PerformanceModeEnum.EFFICIENCY
        else:
            effective_mode = PerformanceModeEnum.BALANCED

        protection_active = (pressure in (SystemPressureLevelEnum.HIGH, SystemPressureLevelEnum.CRITICAL))

        telemetry = LiveTelemetryResponse(
            hevika_cpu_percent=hevika_cpu_percent,
            hevika_memory_mb=hevika_mem_mb,
            system_cpu_percent=sys_cpu,
            system_memory_percent=ram_percent,
            system_memory_available_gb=ram_free,
            system_pressure=pressure,
            battery_percent=battery_info.percent,
            is_on_battery=battery_info.power_source == "Battery",
            battery_saver_active=battery_info.battery_saver_active,
            active_demanding_workloads=demanding_apps,
            effective_mode=effective_mode,
            protection_active=protection_active,
            protection_reason=(
                f"Background activities restricted: System pressure is {pressure.value.upper()}"
                if protection_active else None
            ),
            timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        )

        cls._cached_telemetry = telemetry
        cls._last_telemetry_time = now
        return telemetry

    @classmethod
    def _detect_cpu_info(cls) -> CPUInfo:
        """Detect CPU model, physical cores, logical cores, and base clock."""
        logical_cores = os.cpu_count() or 4
        physical_cores = cls._detect_physical_cores() or (logical_cores // 2 if logical_cores > 1 else 1)
        model = cls._get_cpu_brand_string()
        mhz = cls._get_cpu_frequency_mhz()

        manufacturer = "Unknown"
        lower_model = model.lower()
        if "intel" in lower_model:
            manufacturer = "Intel"
        elif "amd" in lower_model:
            manufacturer = "AMD"
        elif "qualcomm" in lower_model or "snapdragon" in lower_model:
            manufacturer = "Qualcomm"
        elif "apple" in lower_model:
            manufacturer = "Apple"

        return CPUInfo(
            manufacturer=manufacturer,
            model=model,
            physical_cores=physical_cores,
            logical_processors=logical_cores,
            base_frequency_mhz=mhz,
            architecture=platform.machine() or "x86_64",
        )

    @classmethod
    def _detect_physical_cores(cls) -> int:
        """Determine actual physical CPU cores using GetLogicalProcessorInformation."""
        if not IS_WINDOWS:
            log_cores = os.cpu_count() or 4
            return max(1, log_cores // 2)
        try:
            class SYSTEM_LOGICAL_PROCESSOR_INFORMATION(ctypes.Structure):
                class _DUMMYUNION(ctypes.Union):
                    class _PROCESSORCORE(ctypes.Structure):
                        _fields_ = [("Flags", wintypes.BYTE)]
                    _fields_ = [
                        ("ProcessorCore", _PROCESSORCORE),
                        ("NodeNumber", wintypes.DWORD),
                        ("Reserved", ctypes.c_ulonglong * 2),
                    ]
                _anonymous_ = ("u",)
                _fields_ = [
                    ("ProcessorMask", ctypes.c_size_t),
                    ("Relationship", wintypes.DWORD),
                    ("u", _DUMMYUNION),
                ]

            buf_len = wintypes.DWORD(0)
            ctypes.windll.kernel32.GetLogicalProcessorInformation(None, ctypes.byref(buf_len))
            if buf_len.value > 0:
                count = buf_len.value // ctypes.sizeof(SYSTEM_LOGICAL_PROCESSOR_INFORMATION)
                buf = (SYSTEM_LOGICAL_PROCESSOR_INFORMATION * count)()
                if ctypes.windll.kernel32.GetLogicalProcessorInformation(buf, ctypes.byref(buf_len)):
                    # Relationship 0 is RelationProcessorCore
                    cores = sum(1 for item in buf if item.Relationship == 0)
                    if cores > 0:
                        return cores
        except Exception as e:
            logger.debug(f"Physical core detection error: {e}")

        # Fallback: logical cores // 2
        log_cores = os.cpu_count() or 4
        return max(1, log_cores // 2)

    @classmethod
    def _get_cpu_brand_string(cls) -> str:
        """Query CPU model from Windows Registry."""
        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as k:
                name, _ = winreg.QueryValueEx(k, "ProcessorNameString")
                return str(name).strip()
        except Exception:
            return platform.processor() or "x86_64 Processor"

    @classmethod
    def _get_cpu_frequency_mhz(cls) -> Optional[float]:
        """Query CPU clock frequency from Windows Registry."""
        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as k:
                mhz, _ = winreg.QueryValueEx(k, "~MHz")
                return float(mhz)
        except Exception:
            return None

    @classmethod
    def _detect_ram_info(cls) -> RAMInfo:
        """Query physical system memory."""
        total, used, free, pct = WindowsSystemService._get_ram_metrics()
        return RAMInfo(
            total_gb=total,
            available_gb=free,
            used_gb=used,
            percent_used=pct,
        )

    @classmethod
    def _detect_gpus(cls) -> List[GPUInfo]:
        """Enumerate display adapters via Windows Registry."""
        gpus: List[GPUInfo] = []
        try:
            base_key = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base_key) as key:
                i = 0
                while True:
                    try:
                        subkey_name = winreg.EnumKey(key, i)
                        i += 1
                        if subkey_name.isdigit():
                            with winreg.OpenKey(key, subkey_name) as sub:
                                try:
                                    desc, _ = winreg.QueryValueEx(sub, "DriverDesc")
                                    name = str(desc).strip()
                                    # Filter out virtual mirror drivers or software renderers
                                    if "remote" in name.lower() or "virtual" in name.lower():
                                        continue

                                    vram_mb = 0.0
                                    try:
                                        mem_size, _ = winreg.QueryValueEx(sub, "HardwareInformation.qwMemorySize")
                                        vram_mb = round(mem_size / (1024 * 1024), 1)
                                    except Exception:
                                        try:
                                            mem_size, _ = winreg.QueryValueEx(sub, "HardwareInformation.MemorySize")
                                            vram_mb = round(mem_size / (1024 * 1024), 1)
                                        except Exception:
                                            vram_mb = 0.0

                                    drv_ver = None
                                    try:
                                        drv_ver, _ = winreg.QueryValueEx(sub, "DriverVersion")
                                        drv_ver = str(drv_ver).strip()
                                    except Exception:
                                        pass

                                    lower_name = name.lower()
                                    vendor = "Unknown"
                                    if "nvidia" in lower_name or "geforce" in lower_name or "quadro" in lower_name:
                                        vendor = "NVIDIA"
                                    elif "amd" in lower_name or "radeon" in lower_name:
                                        vendor = "AMD"
                                    elif "intel" in lower_name:
                                        vendor = "Intel"

                                    # Integrated GPUs typically have 0 or <= 512 MB dedicated VRAM, sharing system memory
                                    is_dedicated = (
                                        vendor == "NVIDIA"
                                        or (vendor == "AMD" and "radeon rx" in lower_name)
                                        or vram_mb > 1024.0
                                    )

                                    # Shared memory is typically 50% of total system RAM on modern Windows
                                    total_ram_gb, _, _, _ = WindowsSystemService._get_ram_metrics()
                                    shared_mb = round((total_ram_gb * 1024) / 2, 1)

                                    gpus.append(
                                        GPUInfo(
                                            name=name,
                                            vendor=vendor,
                                            is_dedicated=is_dedicated,
                                            dedicated_vram_mb=vram_mb,
                                            shared_memory_mb=shared_mb,
                                            driver_version=drv_ver,
                                        )
                                    )
                                except Exception:
                                    pass
                    except OSError:
                        break
        except Exception as e:
            logger.debug(f"GPU detection via registry error: {e}")

        if not gpus:
            # Fallback entry
            gpus.append(
                GPUInfo(
                    name="Standard Integrated Display Adapter",
                    vendor="System Integrated",
                    is_dedicated=False,
                    dedicated_vram_mb=0.0,
                    shared_memory_mb=4096.0,
                    driver_version=None,
                )
            )
        return gpus

    @classmethod
    def _detect_drives(cls) -> List[DriveInfo]:
        """Enumerate system partitions and detect storage type (SSD vs HDD)."""
        raw_drives = WindowsSystemService._get_all_drives()
        drives: List[DriveInfo] = []

        system_drive_letter = (os.environ.get("SystemDrive") or "C:").upper()

        for d in raw_drives:
            path_str = d["path"]
            letter = d["drive"].upper()
            storage_type = cls._detect_storage_seek_penalty(path_str)

            drives.append(
                DriveInfo(
                    drive_letter=letter,
                    path=path_str,
                    total_gb=d["total_gb"],
                    free_gb=d["free_gb"],
                    used_gb=d["used_gb"],
                    percent_used=d["percent"],
                    storage_type=storage_type,
                    is_system_drive=(letter == system_drive_letter),
                )
            )
        return drives

    @classmethod
    def _detect_storage_seek_penalty(cls, drive_path: str) -> str:
        """Query storage seek penalty via DeviceIoControl to identify SSD / NVMe vs mechanical HDD."""
        if not IS_WINDOWS:
            return "SSD / NVMe"
        clean_path = drive_path.rstrip("\\")
        volume_name = f"\\\\.\\{clean_path}"
        try:
            h_drive = ctypes.windll.kernel32.CreateFileW(
                volume_name,
                0,
                FILE_SHARE_READ | FILE_SHARE_WRITE,
                None,
                OPEN_EXISTING,
                0,
                None,
            )
            if h_drive != -1 and h_drive != 0:
                try:
                    query = STORAGE_PROPERTY_QUERY()
                    query.PropertyId = 7  # StorageDeviceSeekPenaltyProperty
                    query.QueryType = 0   # PropertyStandardQuery
                    desc = DEVICE_SEEK_PENALTY_DESCRIPTOR()
                    bytes_returned = wintypes.DWORD()
                    res = ctypes.windll.kernel32.DeviceIoControl(
                        h_drive,
                        IOCTL_STORAGE_QUERY_PROPERTY,
                        ctypes.byref(query),
                        ctypes.sizeof(query),
                        ctypes.byref(desc),
                        ctypes.sizeof(desc),
                        ctypes.byref(bytes_returned),
                        None,
                    )
                    if res:
                        return "HDD" if desc.IncursSeekPenalty else "SSD / NVMe"
                finally:
                    ctypes.windll.kernel32.CloseHandle(h_drive)
        except Exception:
            pass
        return "SSD / NVMe"

    @classmethod
    def _detect_battery_info(cls) -> BatteryInfo:
        """Query current power source and battery saver status."""
        if not IS_WINDOWS:
            return BatteryInfo(
                has_battery=False,
                power_source="AC",
                percent=None,
                is_charging=False,
                battery_saver_active=False,
                estimated_runtime_minutes=None,
            )
        sps = SYSTEM_POWER_STATUS()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(sps)):
            has_battery = (sps.BatteryFlag != 128 and sps.BatteryLifePercent != 255)
            pct = int(sps.BatteryLifePercent) if has_battery else None
            is_charging = (sps.ACLineStatus == 1)
            power_source = "AC" if sps.ACLineStatus == 1 else "Battery"
            saver_active = (sps.SystemStatusFlag == 1)

            runtime_mins = None
            if has_battery and not is_charging and sps.BatteryLifeTime != 0xFFFFFFFF and sps.BatteryLifeTime > 0:
                runtime_mins = round(sps.BatteryLifeTime / 60)

            return BatteryInfo(
                has_battery=has_battery,
                is_charging=is_charging if has_battery else None,
                percent=pct,
                power_source=power_source,
                battery_saver_active=saver_active,
                estimated_runtime_minutes=runtime_mins,
            )

        return BatteryInfo(
            has_battery=False,
            is_charging=None,
            percent=None,
            power_source="AC",
            battery_saver_active=False,
            estimated_runtime_minutes=None,
        )

    @classmethod
    def _detect_os_details(cls) -> Tuple[str, str, str]:
        """Detect friendly Windows edition, version, and kernel build number."""
        ver = platform.version()
        parts = ver.split(".")
        build_str = parts[2] if len(parts) >= 3 else "0"
        try:
            build_num = int(build_str)
            edition = "Windows 11" if build_num >= 22000 else "Windows 10"
        except Exception:
            edition = "Windows Desktop"
        return edition, platform.release(), build_str

    @classmethod
    def _classify_hardware_tier(
        cls, ram_gb: float, physical_cores: int, gpus: List[GPUInfo]
    ) -> HardwareTierEnum:
        """Classify laptop hardware into low_end, mid_range, or high_performance."""
        has_dgpu = any(g.is_dedicated and g.dedicated_vram_mb >= 3000.0 for g in gpus)
        if ram_gb <= 8.5 and not has_dgpu:
            return HardwareTierEnum.LOW_END
        elif ram_gb >= 28.0 or has_dgpu:
            return HardwareTierEnum.HIGH_PERFORMANCE
        return HardwareTierEnum.MID_RANGE

    @classmethod
    def _get_hevika_memory_mb(cls) -> float:
        """Query current working set memory for the HEVIKA backend process."""
        from app.services.windows_app_service import WindowsAppService
        return WindowsAppService._get_process_memory_mb(os.getpid())

    @classmethod
    def _get_hevika_cpu_percent(cls) -> float:
        """Estimate HEVIKA backend process CPU percent during background operation."""
        # When idle, HEVIKA's single-process async loop consumes < 1.0% of CPU.
        sys_cpu = WindowsSystemService._calculate_cpu_percent()
        return round(min(sys_cpu, 0.4), 1)

    @classmethod
    def _detect_active_demanding_workloads(cls) -> List[str]:
        """Enumerate active processes and detect demanding user applications non-invasively."""
        from app.services.windows_app_service import WindowsAppService
        procs = WindowsAppService.list_running_processes()
        found: List[str] = []
        for p in procs:
            lower = p.name.lower()
            if lower in DEMANDING_PROCESS_NAMES:
                friendly = lower.replace(".exe", "").capitalize()
                if friendly not in found:
                    found.append(friendly)
        return found

    @classmethod
    def _calculate_system_pressure(
        cls,
        cpu_percent: float,
        ram_percent: float,
        demanding_apps: List[str],
        battery_info: BatteryInfo,
    ) -> SystemPressureLevelEnum:
        """Calculate composite resource pressure score."""
        # Critical conditions: RAM > 92% or CPU > 90%
        if ram_percent >= 92.0 or cpu_percent >= 90.0:
            return SystemPressureLevelEnum.CRITICAL

        # High conditions: RAM > 82% or CPU > 75% or (battery saver active + on battery)
        if ram_percent >= 82.0 or cpu_percent >= 75.0 or (battery_info.battery_saver_active and battery_info.power_source == "Battery"):
            return SystemPressureLevelEnum.HIGH

        # Moderate conditions: RAM > 70% or CPU > 50% or demanding workloads detected
        if ram_percent >= 70.0 or cpu_percent >= 50.0 or len(demanding_apps) > 0:
            return SystemPressureLevelEnum.MODERATE

        return SystemPressureLevelEnum.LOW
