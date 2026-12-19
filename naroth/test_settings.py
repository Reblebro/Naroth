import importlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import settings


class SettingsTests(unittest.TestCase):
    def tearDown(self):
        importlib.reload(settings)

    def test_seth_native_home_override_reload(self):
        with tempfile.TemporaryDirectory() as tmp:
            override = Path(tmp) / 'override-home'
            fallback = Path(tmp) / 'fallback-home'
            with patch.dict(os.environ, {'SETH_NATIVE_HOME': str(override)}, clear=False), \
                    patch.object(Path, 'home', return_value=fallback):
                module = importlib.reload(settings)
                self.assertIsInstance(module.HOME, Path)
                self.assertEqual(module.HOME, override)

    def test_default_home_reload_with_patched_path_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'home'
            env = dict(os.environ)
            env.pop('SETH_NATIVE_HOME', None)
            with patch.dict(os.environ, env, clear=True), \
                    patch.object(Path, 'home', return_value=home):
                module = importlib.reload(settings)
                self.assertIsInstance(module.HOME, Path)
                self.assertEqual(module.HOME, home / '.local/share/seth-native')


if __name__ == '__main__':
    unittest.main()
