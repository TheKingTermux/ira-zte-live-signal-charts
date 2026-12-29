import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import router_app


class AuxiliaryJsonPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        root = Path(self.temp_dir.name)
        self.api = router_app.Api.__new__(router_app.Api)
        self.api._aux_json_lock = threading.Lock()
        self.api._errors = router_app.ErrorLog()
        self.api._device_file = root / "device.json"
        self.api._keylog_file = root / "keylog.json"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_missing_files_are_valid_empty_archives(self):
        device = self.api.get_device_json()
        keylog = self.api.get_keylog_json()
        self.assertTrue(device["success"])
        self.assertTrue(device["missing"])
        self.assertEqual(device["data"], {})
        self.assertTrue(keylog["success"])
        self.assertTrue(keylog["missing"])
        self.assertEqual(keylog["data"], {})

    def test_device_and_keylog_round_trip(self):
        device_payload = {
            "version": 2,
            "devices": {"mac:AA:BB:CC:DD:EE:FF": {"mac_address": "AA:BB:CC:DD:EE:FF"}},
            "lan_devices": [{"hostname": "router-client"}],
        }
        keylog_payload = {"version": 1, "events": [{"type": "explicit_boot_marker"}]}
        self.assertTrue(self.api.save_device_json(json.dumps(device_payload))["success"])
        self.assertTrue(self.api.save_keylog_json(json.dumps(keylog_payload))["success"])
        self.assertEqual(self.api.get_device_json()["data"], device_payload)
        self.assertEqual(self.api.get_keylog_json()["data"], keylog_payload)

    def test_corrupt_archive_reports_failure_and_preserves_original_bytes(self):
        original = b'{"devices": ['
        self.api._device_file.write_bytes(original)
        result = self.api.get_device_json()
        self.assertFalse(result["success"])
        self.assertIn("JSONDecodeError", result["error"])
        self.assertEqual(self.api._device_file.read_bytes(), original)

    def test_failed_read_is_not_reported_as_an_empty_success(self):
        self.api._keylog_file.write_text("{}", encoding="utf-8")
        with patch.object(Path, "read_text", side_effect=PermissionError("access denied")):
            result = self.api.get_keylog_json()
        self.assertFalse(result["success"])
        self.assertIn("PermissionError", result["error"])


class WanClassificationTests(unittest.TestCase):
    def test_known_wan_states_and_unknown_states(self):
        classify = router_app.Api._classify_wan_status
        self.assertEqual(classify("CONNECTED"), "connected")
        self.assertEqual(classify("ipv4_connected"), "connected")
        self.assertEqual(classify("DISCONNECTED"), "disconnected")
        self.assertEqual(classify("wan_down"), "disconnected")
        self.assertEqual(classify("connecting"), "unknown")
        self.assertEqual(classify(None), "unknown")

    def test_missing_signal_telemetry_is_unknown_not_an_outage(self):
        api = router_app.Api.__new__(router_app.Api)
        api._router_ip = Mock(return_value="192.168.0.1")
        api._router_request = Mock(return_value={"current_wan_status": "CONNECTED"})
        api._internet_state = Mock(return_value=True)
        api._reset_internet_cache = Mock()
        result = api.get_router_data()
        self.assertFalse(result["_signal_telemetry_available"])
        self.assertEqual(result["_wan_state"], "connected")
        self.assertIsNone(result["internet_ok"])
        api._internet_state.assert_not_called()
        api._reset_internet_cache.assert_not_called()

    def test_explicit_zero_signal_is_a_real_tower_down_observation(self):
        api = router_app.Api.__new__(router_app.Api)
        api._router_ip = Mock(return_value="192.168.0.1")
        api._router_request = Mock(return_value={"signalbar": "0"})
        api._internet_state = Mock(return_value=True)
        api._reset_internet_cache = Mock()
        result = api.get_router_data()
        self.assertTrue(result["_signal_telemetry_available"])
        self.assertFalse(result["internet_ok"])
        api._internet_state.assert_not_called()
        api._reset_internet_cache.assert_called_once()


if __name__ == "__main__":
    unittest.main()
