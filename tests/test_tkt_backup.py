import getpass
import json
import tempfile
import unittest
import zipfile
from io import BytesIO
from pathlib import Path

from backup_manager import TktBackupManager


class TktBackupManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.manager = TktBackupManager(self.root)
        (self.root / "config.json").write_text(json.dumps({
            "router_ip": "192.168.0.1",
            "router_ip_confirmed": True,
            "router_password_protected": "DPAPI-CIPHERTEXT-MUST-NOT-LEAVE-DEVICE",
            "router_remember_password": True,
            "router_auto_login": True,
            "ui_settings": {"router_theme": "dark", "update_channel": "beta"},
        }), encoding="utf-8")
        (self.root / "history.json").write_text(json.dumps({
            "version": 1,
            "signal_history": [{"timestamp": 1000, "rsrp": -90}],
            "quality_score_history": [{"timestamp": 1000, "score": 90}],
            "daily_uptime_history": [],
            "smart_signal_settings": {"enabled": True, "rsrp": -110, "rsrq": -18, "snr": 3},
        }), encoding="utf-8")
        (self.root / "device.json").write_text(json.dumps({"devices": [{"mac": "AA:BB", "ip": "192.168.0.2"}]}), encoding="utf-8")
        (self.root / "keylog.json").write_text(json.dumps({"events": [{
            "id": "boot-1", "session_token": "NEVER-EXPORT", "accessToken": "NEVER-EXPORT",
            "apiKey": "NEVER-EXPORT", "routerPassword": "NEVER-EXPORT", "secretKey": "NEVER-EXPORT"
        }]}), encoding="utf-8")
        (self.root / "data_usage.json").write_text(json.dumps({"total": {"download": 123, "upload": 45}}), encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_export_preview_and_restore_merge(self):
        target = self.root / "export.tkt"
        result = self.manager.export(target)
        self.assertTrue(result["success"])
        progress = self.manager.operation_status()
        self.assertTrue(progress["done"])
        self.assertEqual(progress["percent"], 100)
        preview = self.manager.inspect(target)
        self.assertTrue(preview["valid"])
        with zipfile.ZipFile(target) as archive:
            first = archive.infolist()[0]
            self.assertEqual(first.filename, "metadata.json")
            self.assertEqual(first.compress_type, zipfile.ZIP_STORED)
            manifest = json.loads(archive.read("manifest.json"))
        self.assertIn("router_ip", manifest["device_specific_fields"]["config.json"])
        with zipfile.ZipFile(target) as archive:
            metadata = json.loads(archive.read("metadata.json"))
        self.assertTrue(metadata["owner"])
        self.assertEqual(metadata["author"], metadata["owner"])
        self.assertEqual(metadata["title"], "IRA ZTE Live Signal Charts Backup")
        self.assertIn("TKT", metadata["keywords"])
        self.assertIn("preferences.json", manifest["portable_files"])
        self.assertEqual(preview["source_platform"], "windows" if __import__("os").name == "nt" else __import__("platform").system().lower())
        # Re-importing the same backup is idempotent for list records.
        first_restore = self.manager.restore(target, mode="merge")
        second_restore = self.manager.restore(target, mode="merge")
        self.assertGreaterEqual(first_restore["summary"]["duplicates_skipped"], 2)
        self.assertGreaterEqual(second_restore["summary"]["duplicates_skipped"], 2)
        history = json.loads((self.root / "history.json").read_text(encoding="utf-8"))
        self.assertEqual(len(history["signal_history"]), 1)
        self.assertEqual(len(history["quality_score_history"]), 1)

    def test_backup_manifest_and_metadata_timestamps_use_local_timezone(self):
        target = self.root / "wib-export.tkt"
        self.manager.export(target)
        with zipfile.ZipFile(target) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            metadata = json.loads(archive.read("metadata.json"))
        from datetime import datetime
        expected_offset = datetime.now().astimezone().utcoffset()
        for value in (manifest["exported_at"], metadata["created"], metadata["modified"]):
            self.assertEqual(datetime.fromisoformat(value).utcoffset(), expected_offset)

    def test_custom_backup_author_does_not_replace_owner_account(self):
        target = self.root / "author-owner.tkt"
        self.manager.export(target, author="Backup Operator")
        with zipfile.ZipFile(target) as archive:
            metadata = json.loads(archive.read("metadata.json"))
        self.assertEqual(metadata["author"], "Backup Operator")
        self.assertEqual(metadata["owner"], getpass.getuser() or "unknown")
    def test_encrypted_tkt_exposes_only_public_metadata_header(self):
        target = self.root / "encrypted-metadata.tkt"
        result = self.manager.export(target, password="correct horse battery")
        self.assertTrue(result["success"])
        raw = target.read_bytes()
        magic = b"IRA-TKT-ENC1\n"
        self.assertTrue(raw.startswith(magic))
        offset = len(magic)
        header_length = int.from_bytes(raw[offset:offset + 4], "big")
        header = json.loads(raw[offset + 4:offset + 4 + header_length].decode("utf-8"))
        public = header["public_metadata"]
        self.assertEqual(public["title"], "IRA ZTE Live Signal Charts Backup")
        self.assertEqual(public["archive_id"], result["preview"]["metadata"]["archive_id"])
        self.assertIn("author", public)
        self.assertIn("owner", public)
        self.assertIn("created", public)
        self.assertIn("modified", public)
        self.assertIn("keywords", public)
        self.assertIn("copyright", public)
        self.assertEqual(public["trust"]["status"], "unknown" if __import__("os").name == "nt" else "not_applicable")
        self.assertNotIn("router_ip", public)
        self.assertNotIn("owner_legacy", public)
        self.assertNotIn(b"correct horse battery", raw)
        self.assertNotIn(b'"router_ip"', raw[:offset + 4 + header_length])
        self.assertTrue(public["archive_id"])
        self.assertNotIn(b'"router_ip"', raw[offset + 4 + header_length:])
        preview = self.manager.inspect(target, password="correct horse battery")
        self.assertTrue(preview["valid"])
        self.assertTrue(preview["encrypted"])

    def test_wan_diagnostics_is_in_full_backup_and_restores_with_merge(self):
        source = self.root / "wan_diagnostics.json"
        source.write_text(json.dumps({
            "schema_version": 1,
            "updated_at": 1767000000000,
            "events": [
                {"event": "outage_started", "timestamp": 1767000000000, "reason": "WAN down"},
                {"event": "recovery_confirmed", "timestamp": 1767000012000, "duration_ms": 12000},
            ],
        }), encoding="utf-8")
        target = self.root / "wan-full.tkt"
        self.manager.export(target)
        with zipfile.ZipFile(target) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            saved = json.loads(archive.read("wan_diagnostics.json"))
        self.assertEqual(manifest["files"]["wan_diagnostics.json"]["category"], "wan_diagnostics")
        self.assertEqual(len(saved["events"]), 2)
        source.write_text(json.dumps({"schema_version": 1, "events": [
            {"event": "local_event", "timestamp": 1767000020000}
        ]}), encoding="utf-8")
        self.manager.restore(target, mode="merge")
        restored = json.loads(source.read_text(encoding="utf-8"))
        self.assertEqual({event["event"] for event in restored["events"]},
                         {"outage_started", "recovery_confirmed", "local_event"})

    def test_wan_diagnostics_can_be_custom_exported_and_replaced(self):
        source = self.root / "wan_diagnostics.json"
        source.write_text(json.dumps({"schema_version": 1, "events": [
            {"event": "outage_started", "timestamp": 1}
        ]}), encoding="utf-8")
        target = self.root / "wan-only.tkt"
        self.manager.export(target, categories={"wan_diagnostics"})
        with zipfile.ZipFile(target) as archive:
            self.assertEqual(archive.namelist().count("wan_diagnostics.json"), 1)
            self.assertNotIn("history.json", archive.namelist())
        source.write_text(json.dumps({"schema_version": 1, "events": [
            {"event": "local_only", "timestamp": 2}
        ]}), encoding="utf-8")
        result = self.manager.restore(target, mode="replace", categories={"wan_diagnostics"})
        restored = json.loads(source.read_text(encoding="utf-8"))
        self.assertTrue(result["success"])
        self.assertEqual([event["event"] for event in restored["events"]], ["outage_started"])

    def test_wan_diagnostics_rejects_invalid_schema_and_redacts_secret_fields(self):
        source = self.root / "wan_diagnostics.json"
        source.write_text(json.dumps({"schema_version": 2, "events": []}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Skema wan_diagnostics"):
            self.manager.export(self.root / "invalid-wan.tkt")
        source.write_text(json.dumps({"schema_version": 1, "events": [
            {"event": "bad", "timestamp": 1, "session_token": "must-not-export"}
        ]}), encoding="utf-8")
        target = self.root / "secret-wan.tkt"
        self.manager.export(target)
        with zipfile.ZipFile(target) as archive:
            saved = json.loads(archive.read("wan_diagnostics.json"))
        self.assertNotIn("session_token", saved["events"][0])

    def test_nested_session_tokens_are_redacted(self):
        target = self.root / "redacted.tkt"
        self.manager.export(target)
        with zipfile.ZipFile(target) as archive:
            keylog = json.loads(archive.read("keylog.json"))
        for key in ("session_token", "accessToken", "apiKey", "routerPassword", "secretKey"):
            self.assertNotIn(key, keylog["events"][0])

    def test_sensitive_config_is_never_exported(self):
        target = self.root / "safe.tkt"
        self.manager.export(target)
        import zipfile
        with zipfile.ZipFile(target) as archive:
            config = json.loads(archive.read("config.json"))
        self.assertNotIn("router_password_protected", config)
        self.assertNotIn("router_remember_password", config)
        self.assertNotIn("router_auto_login", config)
        self.assertEqual(config["router_ip"], "192.168.0.1")

    def test_replace_preserves_local_router_and_protected_credentials(self):
        target = self.root / "replace.tkt"
        self.manager.export(target)
        config_path = self.root / "config.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        config["router_ip"] = "192.168.10.1"
        config["router_password_protected"] = "LOCAL-DPAPI"
        config_path.write_text(json.dumps(config), encoding="utf-8")
        result = self.manager.restore(target, mode="replace")
        self.assertTrue(result["success"])
        restored = json.loads(config_path.read_text(encoding="utf-8"))
        self.assertEqual(restored["router_ip"], "192.168.10.1")
        self.assertEqual(restored["router_password_protected"], "LOCAL-DPAPI")
        self.assertTrue(result["recovery_backup"])

    def test_preferences_are_separate_and_can_be_restored_alone(self):
        target = self.root / "preferences-only.tkt"
        self.manager.export(target, categories={"preferences"})
        with zipfile.ZipFile(target) as archive:
            self.assertIn("preferences.json", archive.namelist())
            self.assertNotIn("config.json", archive.namelist())
        config_path = self.root / "config.json"
        local = json.loads(config_path.read_text(encoding="utf-8"))
        local["router_ip"] = "192.168.8.1"
        local["ui_settings"] = {"router_theme": "light"}
        config_path.write_text(json.dumps(local), encoding="utf-8")
        self.manager.restore(target, mode="replace", categories={"preferences"})
        restored = json.loads(config_path.read_text(encoding="utf-8"))
        self.assertEqual(restored["router_ip"], "192.168.8.1")
        self.assertEqual(restored["ui_settings"], {"router_theme": "dark", "update_channel": "beta"})
        self.assertEqual(restored["router_password_protected"], "DPAPI-CIPHERTEXT-MUST-NOT-LEAVE-DEVICE")

    def test_corrupt_checksum_is_rejected(self):
        target = self.root / "corrupt.tkt"
        self.manager.export(target)
        altered = BytesIO()
        with zipfile.ZipFile(target, "r") as source, zipfile.ZipFile(altered, "w") as dest:
            for name in source.namelist():
                data = source.read(name)
                if name == "history.json":
                    data += b" "
                dest.writestr(name, data)
        target.write_bytes(altered.getvalue())
        with self.assertRaisesRegex(ValueError, "Checksum|ukuran"):
            self.manager.inspect(target)

    def test_missing_preferences_file_preserves_local_ui_settings(self):
        target = self.root / "config-without-preferences.tkt"
        self.manager.export(target, categories={"configuration"})
        config_path = self.root / "config.json"
        local = json.loads(config_path.read_text(encoding="utf-8"))
        local["ui_settings"] = {"router_theme": "light", "update_channel": "stable"}
        config_path.write_text(json.dumps(local), encoding="utf-8")
        result = self.manager.restore(target, mode="replace", categories={"configuration", "preferences"})
        restored = json.loads(config_path.read_text(encoding="utf-8"))
        self.assertEqual(restored["ui_settings"], {"router_theme": "light", "update_channel": "stable"})
        self.assertIn("preferences", result["summary"]["skipped_categories"])

    def test_absent_optional_file_never_clears_local_data(self):
        (self.root / "device.json").unlink()
        target = self.root / "without-device.tkt"
        self.manager.export(target)
        device_path = self.root / "device.json"
        local_device = {"devices": [{"mac": "LOCAL:DEVICE", "ip": "192.168.50.2"}]}
        device_path.write_text(json.dumps(local_device), encoding="utf-8")
        self.manager.restore(target, mode="replace")
        self.assertEqual(json.loads(device_path.read_text(encoding="utf-8")), local_device)

    def test_auto_backup_retains_seven_and_preserves_manual_exports(self):
        manual = self.root / "manual-export.tkt"
        self.manager.export(manual)
        for _ in range(8):
            result = self.manager.run_auto_backup(force=True)
            self.assertTrue(result["success"], result)
        status = self.manager.status()
        self.assertEqual(status["automatic_count"], 7)
        self.assertTrue(manual.is_file())

    def test_windows_pid_liveness_uses_query_only_process_api(self):
        import ctypes
        from ctypes import wintypes
        from types import SimpleNamespace
        from unittest.mock import MagicMock, patch
        from backup_manager import _pid_is_alive

        def get_exit_code(handle, pointer):
            ctypes.cast(pointer, ctypes.POINTER(wintypes.DWORD)).contents.value = 259
            return 1

        open_process = MagicMock(return_value=123)
        kernel = SimpleNamespace(
            OpenProcess=open_process,
            GetExitCodeProcess=MagicMock(side_effect=get_exit_code),
            CloseHandle=MagicMock(return_value=1),
        )
        with patch("backup_manager.os.name", "nt"), \
             patch("ctypes.WinDLL", return_value=kernel, create=True):
            self.assertTrue(_pid_is_alive(4321))
        open_process.assert_called_once_with(0x1000, False, 4321)

    def test_windows_scheduler_registers_daily_task_and_non_elevated_logon_fallback(self):
        from types import SimpleNamespace
        from unittest.mock import patch, MagicMock
        import sys
        class FakeKey:
            def __enter__(self): return self
            def __exit__(self, *args): return False
        fake_winreg = SimpleNamespace(
            HKEY_CURRENT_USER=1, KEY_SET_VALUE=2, REG_SZ=3,
            CreateKeyEx=MagicMock(return_value=FakeKey()),
            SetValueEx=MagicMock(),
        )
        executable = self.root / "IRA.exe"
        executable.write_bytes(b"portable exe test")
        with patch("backup_manager.os.name", "nt"), \
             patch("backup_manager.sys.frozen", True, create=True), \
             patch("backup_manager.sys.executable", str(executable)), \
             patch("backup_manager.subprocess.run", return_value=SimpleNamespace(returncode=0, stderr="", stdout="")) as run, \
             patch.dict(sys.modules, {"winreg": fake_winreg}):
            result = self.manager.ensure_windows_task()
        self.assertTrue(result["success"], result)
        self.assertEqual(run.call_count, 1)
        args = run.call_args.args[0]
        self.assertIn("DAILY", args)
        self.assertIn("00:00", args)
        self.assertIn("/MO", args)
        self.assertIn("1", args)
        launcher = self.manager.data_dir / "auto_backup_launcher.cmd"
        self.assertTrue(launcher.is_file())
        launcher_text = launcher.read_text(encoding="utf-8")
        launcher_target = Path(launcher_text.split('if not exist "', 1)[1].split('"', 1)[0])
        self.assertTrue(launcher_target.samefile(executable))
        self.assertIn("--auto-backup", launcher_text)
        scheduled_action = args[args.index("/TR") + 1]
        self.assertIn("auto_backup_launcher.cmd", scheduled_action)
        self.assertNotIn("--auto-backup", scheduled_action)
        fake_winreg.CreateKeyEx.assert_called_once()
        run_action = fake_winreg.SetValueEx.call_args.args[-1]
        self.assertIn("auto_backup_launcher.cmd", run_action)
        self.assertNotIn("--auto-backup", run_action)

    def test_windows_scheduler_keeps_logon_fallback_when_daily_task_is_denied(self):
        from types import SimpleNamespace
        from unittest.mock import patch, MagicMock
        import sys
        class FakeKey:
            def __enter__(self): return self
            def __exit__(self, *args): return False
        fake_winreg = SimpleNamespace(
            HKEY_CURRENT_USER=1, KEY_SET_VALUE=2, REG_SZ=3,
            CreateKeyEx=MagicMock(return_value=FakeKey()),
            SetValueEx=MagicMock(),
        )
        executable = self.root / "IRA.exe"
        executable.write_bytes(b"portable exe test")
        with patch("backup_manager.os.name", "nt"), \
             patch("backup_manager.sys.frozen", True, create=True), \
             patch("backup_manager.sys.executable", str(executable)), \
             patch("backup_manager.subprocess.run", return_value=SimpleNamespace(returncode=1, stderr="Access denied", stdout="")), \
             patch.dict(sys.modules, {"winreg": fake_winreg}):
            result = self.manager.ensure_windows_task()
        self.assertTrue(result["success"], result)
        self.assertIn("Fallback login Windows", result["schedule"])
        launcher = self.manager.data_dir / "auto_backup_launcher.cmd"
        self.assertTrue(launcher.is_file())
        launcher_text = launcher.read_text(encoding="utf-8")
        launcher_target = Path(launcher_text.split('if not exist "', 1)[1].split('"', 1)[0])
        self.assertTrue(launcher_target.samefile(executable))
        fake_winreg.CreateKeyEx.assert_called_once()
        fake_winreg.SetValueEx.assert_called_once()
        self.assertIn("auto_backup_launcher.cmd", fake_winreg.SetValueEx.call_args.args[-1])

    def test_auto_backup_interval_is_exactly_24_hours(self):
        import time
        first = self.manager.run_auto_backup(force=True)
        self.assertTrue(first["success"], first)
        second = self.manager.run_auto_backup()
        self.assertTrue(second["success"], second)
        self.assertTrue(second["skipped"])
        self.assertIn("24 jam", second["reason"])
        self.manager._write_state(last_success_epoch=time.time() - (24 * 3600) - 1)
        due = self.manager.run_auto_backup()
        self.assertTrue(due["success"], due)
        self.assertFalse(due.get("skipped", False))

    def test_auto_backup_does_not_create_duplicate_catchup(self):
        first = self.manager.run_auto_backup(force=True)
        second = self.manager.run_auto_backup()
        self.assertTrue(first["success"], first)
        self.assertTrue(second["success"], second)
        self.assertTrue(second["skipped"])
        self.assertEqual(len(list(self.manager.auto_dir.glob("IRA-ZTE-Auto-*.tkt"))), 1)
        self.assertRegex(first["path"], r"-(?:WIB|WITA|WIT|[A-Z]{2,5})-")

    def test_auto_backup_retention_also_prunes_corrupt_old_archives(self):
        import os
        for _ in range(7):
            result = self.manager.run_auto_backup(force=True)
            self.assertTrue(result["success"], result)
        oldest = min(self.manager.auto_dir.glob("IRA-ZTE-Auto-*.tkt"), key=lambda path: path.stat().st_mtime_ns)
        oldest.write_bytes(b"corrupt automatic archive")
        os.utime(oldest, (1, 1))
        result = self.manager.run_auto_backup(force=True)
        self.assertTrue(result["success"], result)
        self.assertEqual(len(list(self.manager.auto_dir.glob("IRA-ZTE-Auto-*.tkt"))), 7)
        self.assertEqual(result["retained_count"], 7)

    def test_failed_auto_backup_never_deletes_existing_backups(self):
        for _ in range(7):
            result = self.manager.run_auto_backup(force=True)
            self.assertTrue(result["success"], result)
        before = sorted(path.name for path in self.manager.auto_dir.glob("IRA-ZTE-Auto-*.tkt"))
        from unittest.mock import patch
        with patch.object(self.manager, "export", side_effect=OSError("simulated disk failure")):
            failed = self.manager.run_auto_backup(force=True)
        self.assertFalse(failed["success"])
        after = sorted(path.name for path in self.manager.auto_dir.glob("IRA-ZTE-Auto-*.tkt"))
        self.assertEqual(after, before)

    def test_path_traversal_is_rejected(self):
        target = self.root / "evil.tkt"
        with zipfile.ZipFile(target, "w") as archive:
            archive.writestr("../escape.json", "{}")
        with self.assertRaisesRegex(ValueError, "Path berbahaya"):
            self.manager.inspect(target)

    def test_encrypted_backup_authentication(self):
        try:
            import cryptography  # noqa: F401
        except Exception:
            self.skipTest("cryptography is not installed in this test environment")
        target = self.root / "encrypted.tkt"
        self.manager.export(target, password="correct horse battery")
        self.assertTrue(self.manager.inspect(target, password="correct horse battery")["encrypted"])
        with self.assertRaisesRegex(ValueError, "Password salah"):
            self.manager.inspect(target, password="wrong password")

    def test_missing_optional_files_are_allowed(self):
        (self.root / "device.json").unlink()
        target = self.root / "partial.tkt"
        self.manager.export(target)
        preview = self.manager.inspect(target)
        self.assertIn("device.json", preview["missing_optional_files"])


if __name__ == "__main__":
    unittest.main()
