"""E6 portable .tkt interoperability, resilience, and hostile-archive tests.

These tests exercise the platform-neutral archive contract through the current
Python reader/writer. They do not claim to execute the Android application.
"""
import json
import tempfile
import unittest
import zipfile
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
import sys

# Running this file directly sets sys.path[0] to tests/, not the repository root.
REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import backup_manager
from backup_manager import TktBackupManager


class E6InteroperabilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = TktBackupManager(self.root / "source", app_version="e6-source")
        self.destination = TktBackupManager(self.root / "destination", app_version="e6-destination")
        self._seed(self.source.data_dir, "SOURCE")
        self._seed(self.destination.data_dir, "LOCAL")

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def _seed(folder, marker):
        folder.mkdir(parents=True, exist_ok=True)
        values = {
            "config.json": {"router_ip": "192.0.2.1", "router_ip_confirmed": True,
                            "router_password_protected": "LOCAL-DEVICE-SECRET",
                            "ui_settings": {"router_theme": "dark"}},
            "history.json": {"signal_history": [{"id": "signal-1", "rsrp": -91, "origin": marker}],
                             "quality_score_history": [{"id": "quality-1", "score": 88}]},
            "device.json": {"devices": [{"mac": "AA:BB:CC", "origin": marker}]},
            "keylog.json": {"events": [{"id": "event-1", "origin": marker}]},
            "data_usage.json": {"daily": [{"date": "2026-12-30", "download": 123}]},
        }
        for name, value in values.items():
            (folder / name).write_text(json.dumps(value), encoding="utf-8")

    def _export_with_platform(self, path, platform_name):
        with patch("backup_manager.platform.system", return_value=platform_name):
            result = self.source.export(path)
        self.assertTrue(result["success"])
        return path

    def test_windows_archive_is_portable_to_android_reader_and_back(self):
        # Android is represented by the documented platform-neutral reader contract.
        # This is not a substitute for running the Android APK/SAF implementation.
        archive = self._export_with_platform(self.root / "windows-export.tkt", "Windows")
        preview = self.destination.inspect(archive)
        self.assertEqual(preview["source_platform"], "windows")
        self.assertTrue(self.destination.restore(archive, mode="replace")["success"])
        history = json.loads((self.destination.data_dir / "history.json").read_text(encoding="utf-8"))
        self.assertEqual(history["signal_history"][0]["origin"], "SOURCE")
        self.assertEqual(json.loads((self.destination.data_dir / "config.json").read_text(encoding="utf-8"))["router_ip"],
                         "192.0.2.1")

        # Reverse direction: a backup authored with Android platform metadata is
        # consumed by the Windows-side reader without changing the .tkt schema.
        android_archive = self.root / "android-export.tkt"
        with patch("backup_manager.platform.system", return_value="Android"):
            self.source.export(android_archive)
        self.assertEqual(self.destination.inspect(android_archive)["source_platform"], "android")
        self.assertTrue(self.destination.restore(android_archive, mode="merge")["success"])

    def test_merge_is_idempotent_and_replace_keeps_device_bound_settings(self):
        archive = self._export_with_platform(self.root / "merge.tkt", "Windows")
        first = self.destination.restore(archive, mode="merge")
        second = self.destination.restore(archive, mode="merge")
        self.assertGreater(first["summary"]["duplicates_skipped"], 0)
        self.assertGreater(second["summary"]["duplicates_skipped"], 0)
        config_path = self.destination.data_dir / "config.json"
        local = json.loads(config_path.read_text(encoding="utf-8"))
        local["router_ip"] = "198.51.100.77"
        local["router_password_protected"] = "DESTINATION-SECRET"
        config_path.write_text(json.dumps(local), encoding="utf-8")
        replaced = self.destination.restore(archive, mode="replace")
        self.assertTrue(replaced["recovery_backup"])
        restored = json.loads(config_path.read_text(encoding="utf-8"))
        self.assertEqual(restored["router_ip"], "198.51.100.77")
        self.assertEqual(restored["router_password_protected"], "DESTINATION-SECRET")

    def test_selected_category_and_missing_optional_file_preserve_local_data(self):
        archive = self.root / "partial.tkt"
        (self.source.data_dir / "device.json").unlink()
        self.source.export(archive, categories={"devices", "monitoring"})
        local_device = {"devices": [{"mac": "LOCAL:ONLY"}]}
        (self.destination.data_dir / "device.json").write_text(json.dumps(local_device), encoding="utf-8")
        preview = self.destination.inspect(archive)
        self.assertIn("device.json", preview["missing_optional_files"])
        result = self.destination.restore(archive, mode="replace", categories={"devices", "monitoring"})
        self.assertIn("devices", result["summary"]["skipped_categories"])
        self.assertEqual(json.loads((self.destination.data_dir / "device.json").read_text(encoding="utf-8")),
                         local_device)

    def test_restore_failure_rolls_back_already_applied_files(self):
        archive = self._export_with_platform(self.root / "rollback.tkt", "Windows")
        before = {name: (self.destination.data_dir / name).read_bytes()
                  for name in ("config.json", "history.json", "device.json", "keylog.json", "data_usage.json")}
        real_atomic_write = backup_manager._atomic_write
        calls = {"count": 0}

        def fail_during_second_apply(path, data):
            calls["count"] += 1
            # Replace first writes its recovery archive; fail on the second
            # staged target write after one target has already been replaced.
            if calls["count"] == 3:
                raise OSError("E6 injected write failure")
            return real_atomic_write(path, data)

        with patch("backup_manager._atomic_write", side_effect=fail_during_second_apply):
            with self.assertRaisesRegex(OSError, "E6 injected"):
                self.destination.restore(archive, mode="replace")
        after = {name: (self.destination.data_dir / name).read_bytes() for name in before}
        self.assertEqual(after, before)

    def test_future_schema_and_checksum_tampering_are_rejected(self):
        archive = self._export_with_platform(self.root / "schema.tkt", "Windows")
        rewritten = BytesIO()
        with zipfile.ZipFile(archive) as source, zipfile.ZipFile(rewritten, "w") as target:
            for name in source.namelist():
                data = source.read(name)
                if name == "manifest.json":
                    manifest = json.loads(data)
                    manifest["schema_version"] = backup_manager.SCHEMA_VERSION + 100
                    data = json.dumps(manifest).encode()
                target.writestr(name, data)
        future = self.root / "future.tkt"
        future.write_bytes(rewritten.getvalue())
        with self.assertRaisesRegex(ValueError, "schema"):
            self.destination.inspect(future)

        corrupt = self.root / "corrupt.tkt"
        rewritten = BytesIO()
        with zipfile.ZipFile(archive) as source, zipfile.ZipFile(rewritten, "w") as target:
            for name in source.namelist():
                data = source.read(name)
                if name == "history.json":
                    data += b" "
                target.writestr(name, data)
        corrupt.write_bytes(rewritten.getvalue())
        with self.assertRaisesRegex(ValueError, "Checksum|ukuran"):
            self.destination.inspect(corrupt)

    def test_duplicate_entry_symlink_and_path_traversal_are_rejected(self):
        for filename, entry_name, symlink in (
            ("duplicate.tkt", "history.json", False),
            ("traversal.tkt", "../outside.json", False),
            ("symlink.tkt", "history.json", True),
        ):
            archive_path = self.root / filename
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("manifest.json", "{}")
                archive.writestr("metadata.json", "{}")
                info = zipfile.ZipInfo(entry_name)
                if symlink:
                    info.create_system = 3
                    info.external_attr = (0o120777 << 16)
                archive.writestr(info, "{}")
                if filename == "duplicate.tkt":
                    archive.writestr(info, "{}")
            with self.assertRaises(ValueError, msg=filename):
                self.destination.inspect(archive_path)

    def test_encrypted_backup_authenticates_before_restore(self):
        try:
            import cryptography  # noqa: F401
        except ImportError:
            self.skipTest("cryptography dependency unavailable")
        archive = self.root / "encrypted.tkt"
        self.source.export(archive, password="E6-interoperability-password")
        self.assertTrue(self.destination.inspect(archive, password="E6-interoperability-password")["encrypted"])
        before = (self.destination.data_dir / "history.json").read_bytes()
        with self.assertRaisesRegex(ValueError, "Password salah"):
            self.destination.restore(archive, mode="replace", password="incorrect-password")
        self.assertEqual((self.destination.data_dir / "history.json").read_bytes(), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
