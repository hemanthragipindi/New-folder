import sys, asyncio
sys.path.insert(0, 'A:/New folder/backend')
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
from app.models.performance import ModeUpdateRequest, PerformanceModeEnum

async def run():
    print('[1] get_hardware_specs...', flush=True)
    hw = await get_hardware_specs()
    print('[2] get_live_telemetry...', flush=True)
    t = await get_live_telemetry()
    print('[3] get_performance_mode...', flush=True)
    m = await get_performance_mode()
    print('[4] update_performance_mode...', flush=True)
    u = await update_performance_mode(ModeUpdateRequest(mode=PerformanceModeEnum.BALANCED, automatic_adaptation=True))
    print('[5] get_adaptability_profile...', flush=True)
    a = await get_adaptability_profile()
    print('[6] get_database_stats...', flush=True)
    d = await get_database_stats()
    print('[7] get_benchmark_results...', flush=True)
    b = await get_benchmark_results()
    print('[8] get_ai_metrics...', flush=True)
    ai = await get_ai_metrics()
    print('[9] get_voice_metrics...', flush=True)
    v = await get_voice_metrics()
    print('[DONE] All endpoints passed!', flush=True)

if __name__ == '__main__':
    asyncio.run(run())
