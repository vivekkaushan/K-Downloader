"""The window's Python API and the page that calls it (no window is opened)."""
import os
import re
import tempfile
import unittest

import _bootstrap  # noqa: F401
from kdownloader.config import SettingsStore
from kdownloader.history import HistoryStore
from kdownloader.webui import Api, page_path


class WebUiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.api = Api(SettingsStore(os.path.join(self.tmp.name, "s.json")),
                       HistoryStore(os.path.join(self.tmp.name, "h.json")))

    def tearDown(self):
        self.tmp.cleanup()

    def test_page_only_calls_methods_that_exist(self):
        html = page_path().read_text(encoding="utf-8")
        called = set(re.findall(r"api\(\)\.(\w+)\(", html)) | set(re.findall(r"call\('(\w+)'", html))
        self.assertTrue(called)
        for name in called:
            self.assertTrue(callable(getattr(self.api, name, None)), name)

    def test_boot_settings_and_state(self):
        self.assertTrue(self.api.boot()["presets"]["video"])
        self.assertEqual(self.api.save_settings({"theme": "light", "bogus": 1})["theme"], "light")
        self.assertEqual(self.api.state()["items"], [])
        self.assertEqual(self.api.history(), [])
        self.assertIn("error", self.api.lookup("not a link"))
        self.assertIn("error", self.api.download("nope", [0], "mp4_1080"))


if __name__ == "__main__":
    unittest.main()
