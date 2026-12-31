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

    def test_daily_uptime_sampler_is_connected_to_debounced_status_and_persistence(self):
        self.assertIn("function recordDailyUptimeSample(", self.source)
        self.assertIn("DAILY_UPTIME_MAX_GAP_MS=120000", self.source)
        self.assertIn("recordDailyUptimeSample(wasConnected===null?null:isConnected,wasConnected===null?null:internetOk);", self.source)
        self.assertIn("daily_uptime_sampled", self.source)
        self.assertIn("dailyUptimeHistory=stored.daily_uptime_history.filter", self.source)

    def test_tkt_unsigned_restore_requires_explicit_warning_confirmation(self):
        self.assertIn("window.__tktBackupPreviewSignatureStatus = preview.signature?.status || 'unknown';", self.source)
        self.assertIn("PERINGATAN: BACKUP TANPA SIGNATURE", self.source)
        self.assertIn("signatureStatus === 'unsigned'", self.source)
        self.assertIn("if (!accepted) return;", self.source)
        self.assertIn("SHA-256", self.source)

    def test_tkt_valid_untrusted_signature_is_distinguished_from_unsigned(self):
        self.assertIn("signatureStatus === 'valid_untrusted'", self.source)
        self.assertIn("PERINGATAN: SIGNATURE BELUM DIPERCAYA", self.source)
        self.assertIn("Valid · Trusted", self.source)
        self.assertIn("Unsigned / Legacy", self.source)


if __name__ == "__main__":
    unittest.main()
