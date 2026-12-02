# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build specification for HEVIKA AI Backend Sidecar."""

import sys
import os
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

datas = []
hiddenimports = [
    "uvicorn",
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "h11",
    "anyio",
    "anyio._backends._asyncio",
    "pyttsx3",
    "pyttsx3.drivers",
    "pyttsx3.drivers.sapi5",
    "sounddevice",
    "soundfile",
    "scipy",
    "scipy.signal",
    "sqlite3",
    "app.main",
    "app.api.v1.router",
    "app.api.v1.endpoints.ai",
    "app.api.v1.endpoints.assistant",
    "app.api.v1.endpoints.auth",
    "app.api.v1.endpoints.info",
    "app.api.v1.endpoints.voice",
    "app.api.v1.endpoints.system_intelligence",
    "app.api.v1.endpoints.personal_intelligence",
    "app.api.v1.endpoints.workflows",
    "app.api.v1.endpoints.performance",
    "app.api.v1.endpoints.updates",
    "app.api.v1.endpoints.cross_device",
    "onnxruntime",
    "openwakeword",
    "app.services.action_intent_service",
    "app.services.agent_orchestrator_service",
    "app.services.ai_chat_service",
    "app.services.assistant_service",
    "app.services.audio_device_service",
    "app.services.auth_service",
    "app.services.calendar_service",
    "app.services.controlled_automation_service",
    "app.services.conversation_service",
    "app.services.ollama_service",
    "app.services.personal_memory_service",
    "app.services.personal_overview_service",
    "app.services.personal_profile_service",
    "app.services.personal_reminder_service",
    "app.services.personal_task_service",
    "app.services.productivity_integrations_service",
    "app.services.speaker_service",
    "app.services.stt_service",
    "app.services.system_service",
    "app.services.tool_registry_service",
    "app.services.tts_service",
    "app.services.update_policy_service",
    "app.services.voice_pipeline_service",
    "app.services.wakeword_service",
    "app.services.windows_app_service",
    "app.services.windows_file_service",
    "app.services.windows_notification_service",
    "app.services.windows_system_service",
    "app.services.workflow_approval_service",
    "app.services.workflow_planner_service",
    "app.services.workflow_scheduler_service",
    "app.services.workflow_verification_service",
    "app.services.hardware_intelligence_service",
    "app.services.performance_mode_service",
    "app.services.hardware_adaptability_service",
    "app.services.ai_inference_optimizer",
    "app.services.voice_performance_service",
    "app.services.database_optimizer_service",
    "app.services.benchmarking_service",
    "app.db.database",
    "app.models.ai",
    "app.models.assistant",
    "app.models.base",
    "app.models.personal_intelligence",
    "app.models.responses",
    "app.models.system_intelligence",
    "app.models.voice",
    "app.models.workflow_engine",
    "app.models.performance",
    "app.core.errors",
    "app.core.logging",
    "app.config",
]

# Collect submodules and data if packages are installed
try:
    hiddenimports += collect_submodules("app")
except Exception:
    pass

try:
    hiddenimports += collect_submodules("faster_whisper")
    datas += collect_data_files("faster_whisper")
except Exception:
    pass

try:
    hiddenimports += collect_submodules("openwakeword")
    datas += collect_data_files("openwakeword")
except Exception:
    pass

try:
    hiddenimports += collect_submodules("onnxruntime")
    datas += collect_data_files("onnxruntime")
except Exception:
    pass

try:
    hiddenimports += collect_submodules("av")
    datas += collect_data_files("av")
except Exception:
    pass

a = Analysis(
    ["run_sidecar.py"],
    pathex=["."],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "pytest", "_pytest", "pluggy", "IPython", "jupyter", "notebook"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="hevika-backend",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,  # Hidden by Tauri via CREATE_NO_WINDOW (0x08000000)
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="../frontend/src-tauri/icons/icon.ico",
)
