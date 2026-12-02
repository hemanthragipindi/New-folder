"""Standalone entrypoint for the HEVIKA AI Backend PyInstaller Sidecar."""

import asyncio
import multiprocessing
import os
import sys
import time
from pathlib import Path

# Safe line-buffered stdout and stderr configuration for Windows
if sys.platform == "win32":
    try:
        if sys.stdout is not None:
            sys.stdout.reconfigure(line_buffering=True)
        if sys.stderr is not None:
            sys.stderr.reconfigure(line_buffering=True)
    except Exception:
        pass
    # Set Windows Selector event loop policy for Uvicorn / asyncio compatibility
    try:
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    except Exception:
        pass

# Ensure backend root is in sys.path
backend_root = Path(__file__).resolve().parent
if str(backend_root) not in sys.path:
    sys.path.insert(0, str(backend_root))


def safe_print(msg: str):
    try:
        if sys.stdout is not None:
            print(msg, flush=True)
    except Exception:
        pass


if __name__ == "__main__":
    # Required for frozen executables spawning processes on Windows
    multiprocessing.freeze_support()

    import uvicorn
    from app.config import get_settings
    from app.main import app

    settings = get_settings()

    # Retry socket binding with backoff if port 8000 is temporarily in TIME_WAIT from prior instance
    max_attempts = 10
    for attempt in range(1, max_attempts + 1):
        try:
            safe_print(f"[HEVIKA Sidecar] Launching FastAPI backend on {settings.HOST}:{settings.PORT} (attempt {attempt}/{max_attempts})...")
            config = uvicorn.Config(
                app=app,
                host=settings.HOST,
                port=settings.PORT,
                log_level=settings.LOG_LEVEL.lower(),
                access_log=False,
            )
            server = uvicorn.Server(config)
            app.state.sidecar_server = server
            server.run()
            break
        except OSError as e:
            err_str = str(e).lower()
            if getattr(e, "winerror", None) == 10048 or "10048" in err_str or "address already in use" in err_str:
                safe_print(f"[HEVIKA Sidecar] Port {settings.PORT} in TIME_WAIT/busy. Waiting 1s before retry ({attempt}/{max_attempts})...")
                time.sleep(1.0)
            else:
                safe_print(f"[HEVIKA Sidecar] Fatal OSError: {e}")
                raise e
        except Exception as ex:
            safe_print(f"[HEVIKA Sidecar] Unexpected exception: {ex}")
            raise ex
