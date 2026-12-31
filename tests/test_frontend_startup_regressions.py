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


    def test_tkt_restore_reloads_embedded_webview_html_and_replays_splash(self):
        self.assertIn("const reloadResult = await api.reload_application();", self.source)
        self.assertIn("window.sessionStorage.removeItem('ira_splash_seen')", self.source)
        self.assertIn("window.load_html(HTML_CONTENT)", self.source)
        restore = self.source.split("async function restoreTktBackup()", 1)[1].split("async function openTktBackupFolder()", 1)[0]
        self.assertNotIn("window.location.reload()", restore)
        self.assertIn("restore_ui_reload_failed", self.source)

    def test_tkt_restore_warnings_use_accessible_tower_style_custom_modal(self):
        self.assertIn('id="tktConfirmModal"', self.source)
        self.assertIn('id="tktConfirmBox"', self.source)
        self.assertIn('role="alertdialog"', self.source)
        self.assertIn("function showTktConfirmModal(", self.source)
        self.assertIn("await showTktConfirmModal({", self.source)
        self.assertIn("accept.removeEventListener('click', onAccept)", self.source)
        self.assertIn("event.key === 'Escape'", self.source)
        restore = self.source.split("async function restoreTktBackup()", 1)[1].split("async function openTktBackupFolder()", 1)[0]
        self.assertNotIn("confirm(", restore)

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


    def test_signal_history_defaults_to_one_hour_but_keeps_all_option(self):
        start = self.source.index('<select id="signal-history-period"')
        end = self.source.index('</select>', start)
        selector = self.source[start:end]
        self.assertIn('<option value="3600000" selected>1 jam</option>', selector)
        self.assertIn('<option value="all">Semua</option>', selector)
        self.assertIn("const period = document.getElementById('signal-history-period')?.value || '86400000';", self.source)

    def test_quality_score_history_defaults_to_one_hour_without_trimming_saved_data(self):
        start = self.source.index('<select id="quality-score-history-period"')
        end = self.source.index('</select>', start)
        selector = self.source[start:end]
        self.assertIn('<option value="3600000" selected>1 jam</option>', selector)
        self.assertIn('<option value="all">Semua</option>', selector)
        self.assertIn('const cutoff=period===\'all\'?0:Date.now()-Number(period);', self.source)
        self.assertIn('persistedQualityScoreHistory=all.slice(-QUALITY_SCORE_HISTORY_LIMIT);', self.source)
        self.assertIn('Grafik mengikuti periode pilihan; seluruh data tetap tersimpan di history.json.', self.source)


if __name__ == "__main__":
    unittest.main()
