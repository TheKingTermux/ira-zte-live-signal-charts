"""Regression tests for embedded frontend startup and WebView storage."""
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class FrontendStartupRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "router_app.py").read_text(encoding="utf-8")

    def test_runtime_storage_uses_security_error_safe_wrapper(self):
        marker = "        // ===== Pengaturan yang bertahan antar-sesi ====="
        self.assertIn(marker, self.source)
        runtime = self.source.split(marker, 1)[1]
        self.assertNotRegex(runtime, r"\blocalStorage\s*\.")
        self.assertIn("const safeStorage = (function()", self.source)
        self.assertIn("window.localStorage.getItem(k)", self.source)

    def test_optional_daily_uptime_renderer_cannot_abort_history_loading(self):
        self.assertIn("if(typeof renderDailyUptimeHistory==='function')renderHistoryStep('daily_uptime',renderDailyUptimeHistory);", self.source)
        self.assertIn("history_file_render_failed", self.source)
        self.assertIn("renderHistoryStep('signal',renderSignalHistory);", self.source)
        self.assertIn("renderHistoryStep('quality',renderNetworkQualityHistory);", self.source)


if __name__ == "__main__":
    unittest.main()
