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

    def test_advanced_settings_exposes_cross_platform_reset_and_storage_diagnostics(self):
        self.assertIn('Reset Semua Pengaturan', self.source)
        self.assertIn('checkStorageDiagnostics()', self.source)
        self.assertIn('resetAllApplicationSettings()', self.source)
        self.assertIn('api.reset_all_settings()', self.source)
        self.assertIn('api.get_storage_diagnostics()', self.source)
        self.assertIn('configuration_validation', self.source)
        self.assertIn('safeStorage.clearPreferences()', self.source)
        self.assertIn('window.localStorage.removeItem(key)', self.source)
        self.assertNotIn('window.localStorage.clear()', self.source)

    def test_reset_all_settings_preserves_user_data_and_clears_router_credentials(self):
        self.assertIn('def reset_all_settings(self):', self.source)
        self.assertIn('router_password_protected=None', self.source)
        self.assertIn('router_remember_password=False', self.source)
        self.assertIn('router_auto_login=False', self.source)
        self.assertIn('"history.json"', self.source)
        self.assertIn('"data_usage.json"', self.source)
        self.assertIn('"backups"', self.source)

    def test_android_reset_bridge_clears_preferences_without_deleting_history_files(self):
        asset = (ROOT / "android/app/src/main/assets/index.html").read_text(encoding="utf-8")
        native = (ROOT / "android/app/src/main/java/com/thekingtermux/iraztelivesignalcharts/MainActivity.kt").read_text(encoding="utf-8")
        self.assertIn('resetAllSettings()', asset)
        self.assertIn('getStorageDiagnostics()', asset)
        self.assertIn('settings.edit().clear().commit()', native)
        self.assertIn('routerKeyAlias', native)
        self.assertIn('history.json', native)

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
        self.assertIn("BACKUP TANPA SIGNATURE", self.source)
        self.assertIn("signatureStatus === 'unsigned'", self.source)
        self.assertIn("if (!accepted) return;", self.source)
        self.assertIn("SHA-256", self.source)

    def test_tkt_valid_untrusted_signature_is_distinguished_from_unsigned(self):
        self.assertIn("signatureStatus === 'valid_untrusted'", self.source)
        self.assertIn("SIGNATURE BELUM DIPERCAYA", self.source)
        self.assertIn("Valid · Trusted", self.source)
        self.assertIn("Unsigned / Legacy", self.source)

    def test_tkt_identity_trust_uses_copyable_custom_fingerprint_modal(self):
        self.assertIn("function showTktFingerprintTrustModal(identity)", self.source)
        self.assertIn("Copy fingerprint", self.source)
        self.assertIn("if (navigator.clipboard?.writeText)", self.source)
        self.assertIn("await navigator.clipboard.writeText(fingerprint)", self.source)
        self.assertIn("document.execCommand('copy')", self.source)
        self.assertIn("Fingerprint SHA-256 · 64 karakter", self.source)
        self.assertIn("border-2 border-amber-500/80 p-6 rounded-2xl max-w-md", self.source)
        self.assertIn("bg-amber-600 hover:bg-amber-500", self.source)
        self.assertIn("Konfirmasi fingerprint", self.source)
        self.assertIn("backup_identity_trust_pending(entered)", self.source)
        identity_flow = self.source.split("async function importTktPublicIdentity()", 1)[1].split("async function revokeTktPublicIdentity()", 1)[0]
        self.assertNotIn("window.prompt(", identity_flow)
        self.assertIn("FINGERPRINT TIDAK COCOK", identity_flow)
        self.assertIn("continue;", identity_flow)
        self.assertIn("IDENTITY BERHASIL DIPERCAYA", identity_flow)
        self.assertIn("identityName", identity_flow)

    def test_tkt_backup_export_does_not_restart_application(self):
        export_flow = self.source.split("async function exportTktBackup()", 1)[1].split("async function previewTktBackup()", 1)[0]
        self.assertIn("Backup .tkt berhasil dibuat dan diverifikasi.", export_flow)
        self.assertNotIn("showTktRestartCountdownModal", export_flow)

    def test_tkt_restore_shows_five_second_restart_countdown_after_success(self):
        restore_flow = self.source.split("async function restoreTktBackup()", 1)[1].split("async function openTktBackupFolder()", 1)[0]
        self.assertIn("showTktRestartCountdownModal(api", restore_flow)
        self.assertIn("title: 'RESTORE BERHASIL'", restore_flow)
        self.assertIn("seconds: 5", restore_flow)
        countdown = self.source.split("function showTktRestartCountdownModal", 1)[1].split("async function restoreTktBackup()", 1)[0]
        self.assertIn("seconds = 5", countdown)
        self.assertIn("Aplikasi akan restart dalam ", countdown)
        self.assertIn("setInterval(", countdown)
        self.assertIn("api.reload_application()", countdown)
        self.assertIn("restore_restart_countdown_started", countdown)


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
