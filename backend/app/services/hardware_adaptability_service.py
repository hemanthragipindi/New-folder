"""Universal Hardware Adaptability and Model Recommendation Service.

Classifies system capability into low-end, mid-range, or high-performance tiers,
provides transparent local AI model recommendations based on RAM, CPU, and VRAM,
and explains active performance adaptations without automating model downloads.
"""

from typing import Any, Dict, List
from app.models.performance import (
    HardwareAdaptabilityResponse,
    HardwareTierEnum,
    PerformanceModeEnum,
)
from app.services.hardware_intelligence_service import HardwareIntelligenceService


class HardwareAdaptabilityService:
    """Provides capability recommendations tailored to host machine specifications."""

    @classmethod
    def get_adaptability_profile(cls) -> HardwareAdaptabilityResponse:
        """Inspects detected hardware and produces a transparent capability report."""
        specs = HardwareIntelligenceService.get_hardware_specs()
        tier = specs.hardware_tier

        ram_total = specs.ram.total_gb
        has_dgpu = any(g.is_dedicated for g in specs.gpus)
        dgpu_vram = max([g.dedicated_vram_mb for g in specs.gpus] + [0.0])

        if tier == HardwareTierEnum.LOW_END:
            recommended_mode = PerformanceModeEnum.EFFICIENCY
            recommended_models = [
                {
                    "model_id": "llama3.2:1b",
                    "display_name": "Llama 3.2 (1B Q4_K_M)",
                    "parameter_size": "1.2B",
                    "quantization": "Q4_K_M",
                    "disk_size_gb": 1.3,
                    "ram_required_gb": 3.0,
                    "recommended_for": "Fast lightweight reasoning on CPU with low memory impact.",
                    "is_compact": True,
                },
                {
                    "model_id": "qwen2.5:1.5b",
                    "display_name": "Qwen 2.5 (1.5B)",
                    "parameter_size": "1.5B",
                    "quantization": "Q4_K_M",
                    "disk_size_gb": 1.6,
                    "ram_required_gb": 3.5,
                    "recommended_for": "Concise structured output and code snippets on low-RAM machines.",
                    "is_compact": True,
                },
            ]
            supported = [
                "Full local AI chat with 1B-3B quantized models",
                "Floating Assistant & Alt+Space shortcuts",
                "Task and calendar management",
                "Personal memory engine",
                "Multi-step desktop workflows",
                "Controlled file and application automation",
            ]
            constrained = [
                "Heavy 8B+ models may induce swap thrashing on 8GB RAM laptops",
                "Concurrent multi-step AI execution should be serialized to avoid memory spikes",
            ]
            optimizations = [
                "Bounded conversation history (max 5 turns during background operation)",
                "Low-priority background scheduler polling (90-second intervals)",
                "Proactive idle garbage collection and WAL page cache management",
            ]
            explanation = (
                f"Detected {ram_total:.1f} GB RAM with {specs.cpu.physical_cores} physical CPU cores "
                "and integrated graphics. HEVIKA is configured for maximum efficiency, ensuring your "
                "laptop remains smooth and responsive during multitasking."
            )

        elif tier == HardwareTierEnum.HIGH_PERFORMANCE:
            recommended_mode = PerformanceModeEnum.PERFORMANCE
            recommended_models = [
                {
                    "model_id": "llama3.1:8b",
                    "display_name": "Llama 3.1 (8B Instruct)",
                    "parameter_size": "8.0B",
                    "quantization": "Q4_0",
                    "disk_size_gb": 4.7,
                    "ram_required_gb": 6.5,
                    "recommended_for": "Complex autonomous planning, deep code analysis, and articulate writing.",
                    "is_compact": False,
                },
                {
                    "model_id": "mistral:7b",
                    "display_name": "Mistral (7B Instruct)",
                    "parameter_size": "7.2B",
                    "quantization": "Q4_0",
                    "disk_size_gb": 4.1,
                    "ram_required_gb": 6.0,
                    "recommended_for": "High-throughput instruction following and technical drafting.",
                    "is_compact": False,
                },
            ]
            supported = [
                "Full high-throughput 8B local AI inference",
                "Concurrent multi-step workflow execution",
                "Real-time voice processing and continuous wake-word listening",
                "Deep autonomous planning and multi-tool orchestration",
            ]
            constrained = []
            optimizations = [
                "Parallelized independent workflow steps",
                "High-performance SQLite WAL caching (64MB memory temp store)",
                "Sub-15 second autonomous workflow polling",
            ]
            gpu_desc = f"with {dgpu_vram / 1024:.1f} GB dedicated VRAM" if has_dgpu else "high memory bandwidth"
            explanation = (
                f"Detected high-performance hardware: {ram_total:.1f} GB RAM, {specs.cpu.logical_processors} logical cores, "
                f"{gpu_desc}. HEVIKA can operate at peak responsiveness while preserving desktop fluidity."
            )

        else:
            # Mid-Range (Default)
            recommended_mode = PerformanceModeEnum.BALANCED
            recommended_models = [
                {
                    "model_id": "llama3.2:latest",
                    "display_name": "Llama 3.2 (3B Instruct - Default)",
                    "parameter_size": "3.2B",
                    "quantization": "Q4_K_M",
                    "disk_size_gb": 2.0,
                    "ram_required_gb": 4.5,
                    "recommended_for": "Ideal balance of reasoning speed, accuracy, and lightweight footprint.",
                    "is_compact": True,
                },
                {
                    "model_id": "phi3:mini",
                    "display_name": "Phi-3 Mini (3.8B)",
                    "parameter_size": "3.8B",
                    "quantization": "Q4_K_M",
                    "disk_size_gb": 2.3,
                    "ram_required_gb": 4.8,
                    "recommended_for": "Fast reasoning and problem-solving on balanced laptops.",
                    "is_compact": True,
                },
            ]
            supported = [
                "Standard 3B model inference with high response quality",
                "Floating Assistant & Alt+Space shortcuts",
                "Autonomous workflows and scheduled automation",
                "Personal intelligence, tasks, reminders, and calendar",
                "Windows system and application automation",
            ]
            constrained = [
                "Running multiple concurrent 8B models may increase RAM pressure beyond 80%",
            ]
            optimizations = [
                "Adaptive background throttling based on live power and CPU pressure",
                "SQLite WAL and index-accelerated query caching",
                "Smart prompt pruning and bounded context management",
            ]
            explanation = (
                f"Detected balanced hardware: {ram_total:.1f} GB RAM and {specs.cpu.physical_cores} physical cores. "
                "HEVIKA provides responsive local intelligence using the default 3B model while keeping background "
                "resource usage invisible."
            )

        return HardwareAdaptabilityResponse(
            detected_tier=tier,
            recommended_mode=recommended_mode,
            recommended_models=recommended_models,
            supported_features=supported,
            constrained_features=constrained,
            active_optimizations=optimizations,
            explanation=explanation,
        )
