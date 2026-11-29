"""Windows compatibility module for cross-platform safety (Linux/Cloud & Windows)."""

import sys
import ctypes

IS_WINDOWS = sys.platform == "win32"

# 1. wintypes compatibility
try:
    from ctypes import wintypes
except (ImportError, ValueError, AttributeError):
    wintypes = None

if wintypes is None or not hasattr(wintypes, "DWORD"):
    class _DummyWinTypes:
        DWORD = ctypes.c_uint32
        WORD = ctypes.c_uint16
        BYTE = ctypes.c_uint8
        BOOL = ctypes.c_int
        HWND = ctypes.c_void_p
        LPARAM = ctypes.c_long
        LONG = ctypes.c_long
        HANDLE = ctypes.c_void_p
        WCHAR = ctypes.c_wchar
    wintypes = _DummyWinTypes()  # type: ignore

# 2. winreg compatibility
if IS_WINDOWS:
    try:
        import winreg
    except ImportError:
        winreg = None
else:
    winreg = None

if winreg is None:
    class _DummyWinreg:
        HKEY_LOCAL_MACHINE = 0
        HKEY_CURRENT_USER = 1
        HKEY_CLASSES_ROOT = 2
        HKEY_USERS = 3
        KEY_READ = 0
        KEY_WOW64_32KEY = 0
        KEY_WOW64_64KEY = 0

        @staticmethod
        def OpenKey(*args, **kwargs):
            raise FileNotFoundError("winreg is only available on Windows")

        @staticmethod
        def QueryValueEx(*args, **kwargs):
            raise FileNotFoundError("winreg is only available on Windows")

        @staticmethod
        def QueryInfoKey(*args, **kwargs):
            return (0, 0, 0)

        @staticmethod
        def EnumKey(*args, **kwargs):
            raise OSError("winreg is only available on Windows")

        @staticmethod
        def EnumValue(*args, **kwargs):
            raise OSError("winreg is only available on Windows")

        @staticmethod
        def CloseKey(*args, **kwargs):
            pass

    winreg = _DummyWinreg()  # type: ignore
