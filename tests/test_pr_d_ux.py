"""Regression checks for the Windows-first PR D dashboard UX integration."""
from pathlib import Path
import unittest

SOURCE = (Path(__file__).resolve().parents[1] / "router_app.py").read_text(encoding="utf-8")


class PrDUxIntegrationTests(unittest.TestCase):
    def test_all_windows_controls_are_wired_into_dashboard(self):
        for marker in (
            "PR D — Windows-first dashboard and UX controls.",
            "make('pr-d-dashboard'",
            "make('pr-d-compact'",
            "make('pr-d-fullscreen'",
            "Notification Center",
            "Custom Dashboard",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, SOURCE)

    def test_dashboard_and_notification_preferences_use_existing_ui_settings(self):
        self.assertIn("api.get_ui_settings()", SOURCE)
        self.assertIn("api.set_ui_setting(key,text)", SOURCE)
        self.assertIn("pr_d_dashboard_layout", SOURCE)
        self.assertIn("pr_d_notifications", SOURCE)
        self.assertIn("pr_d_compact", SOURCE)

    def test_layout_preferences_are_written_to_config_json_ui_settings(self):
        self.assertIn('self._load_config().get("ui_settings", {})', SOURCE)
        self.assertIn('self._save_config(ui_settings=settings)', SOURCE)

    def test_layout_animation_and_native_fullscreen_are_present(self):
        for marker in (
            "@keyframes prDUxFadeIn",
            "@keyframes prDUxFadeOut",
            "input[type=checkbox]:checked::before",
            "return '5G Signal Charts'",
            "def set_fullscreen(self, enabled)",
            "window.toggle_fullscreen()",
            "pr_d_dashboard_accordions",
            "data-accordion-list",
            "ux-dashboard-expanded",
            "duration:isMoved?340:300",
            "signalCharts:true",
            "towerNetwork:true",
            "setupAccordionWidgets()",
            "TOWER & NETWORK INFORMATION",
            "data-ux-accordion-content",
            "ux-is-collapsed",
            "720ms cubic-bezier(.16,1,.3,1)",
            "api.set_fullscreen(!nativeFullscreen)",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, SOURCE)

    def test_dashboard_defaults_and_all_accordion_titles_remain_available(self):
        for marker in (
            "accordions:{signalCharts:true,internetPing:true,routerAdditional:false,signalCriteria:false}",
            "internetPing:{widget:'internetPing'",
            "makeHeader(ping,'internetPing','INTERNET PING')",
            "{key:'internetPing',label:'Internet Ping'}",
            "['signalCharts','internetPing','routerAdditional','signalCriteria']",
            "Tower keeps its original title and card background; it is never an accordion.",
            "PR D final accordion contract: headers and borders remain stable in every state.",
            "visibility:visible!important",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, SOURCE)

    def test_remote_or_notification_text_is_rendered_as_text(self):
        self.assertIn("title.textContent=n.title", SOURCE)
        self.assertIn("detail.textContent=n.message", SOURCE)
        self.assertIn("slice(-200)", SOURCE)

    def test_notifications_are_deduplicated_and_have_read_state(self):
        self.assertIn("Date.now()-last.timestamp<60000", SOURCE)
        self.assertIn("read:false", SOURCE)
        self.assertIn("n.read=true", SOURCE)


if __name__ == "__main__":
    unittest.main()
