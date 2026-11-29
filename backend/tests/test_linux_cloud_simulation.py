"""Simulation test to verify that all modules load and run cleanly in Linux/Cloud environment."""

import sys
import unittest
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

class TestLinuxCloudEnvironment(unittest.TestCase):
    def test_app_import(self):
        """Verify that FastAPI app and all endpoints load without winreg/wintypes errors."""
        from app.main import app
        self.assertIsNotNone(app)
        self.assertEqual(app.title, "HEVIKA AI")

    def test_win_compat_shims(self):
        """Verify that win_compat provides necessary attributes."""
        import app.core.win_compat as win_compat
        self.assertTrue(hasattr(win_compat, "IS_WINDOWS"))
        self.assertTrue(hasattr(win_compat.wintypes, "DWORD"))
        self.assertTrue(hasattr(win_compat.winreg, "HKEY_LOCAL_MACHINE"))

if __name__ == "__main__":
    unittest.main()
