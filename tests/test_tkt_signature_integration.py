import json
import tempfile
import unittest
import zipfile
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from backup_manager import TktBackupManager\nfrom tkt_signing import public_key_fingerprint, _raw_public_bytes


class TktSignedArchiveIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.manager = TktBackupManager(self.root / "data", app_version="signed-test")
        (self.manager.data_dir / "config.json").write_text(
            json.dumps({"router_ip": "192.0.2.10"}), encoding="utf-8"
        )
        self.key = Ed25519PrivateKey.generate()
        self.identity = (self.key, {
            "schema": "org.thekingtermux.tkt-personal-identity",
            "version": 1,
            "display_name": "Test Signer",
            "identity_type": "personal",
            "algorithm": "Ed25519",
            "fingerprint": public_key_fingerprint(self.key.public_key()),
            "public_key": _raw_public_bytes(self.key.public_key()).hex(),
        })

    def tearDown(self):
        self.temp.cleanup()

    def test_export_includes_signature_and_custom_metadata(self):
        target = self.root / "signed.tkt"
        with patch("backup_manager.os.name", "nt"), patch(
            "backup_manager.get_default_signing_identity", return_value=self.identity
        ):
            result = self.manager.export(
                target, author="Test Author", description="Signed archive description"
            )
        self.assertTrue(result["success"])
        preview = self.manager.inspect(target)
        self.assertEqual(preview["signature"]["status"], "valid_untrusted")
        self.assertTrue(preview["signature"]["valid"])
        with zipfile.ZipFile(target) as archive:
            metadata = json.loads(archive.read("metadata.json"))
            self.assertIn("signature.json", archive.namelist())
        self.assertEqual(metadata["author"], "Test Author")
        self.assertEqual(metadata["description"], "Signed archive description")
        self.assertTrue(metadata["archive_id"].startswith("TKT-"))
        self.assertEqual(preview["metadata"]["author"], "Test Author")
        self.assertEqual(preview["metadata"]["description"], "Signed archive description")

    def test_metadata_tampering_blocks_inspection_and_restore(self):
        target = self.root / "signed.tkt"
        with patch("backup_manager.os.name", "nt"), patch(
            "backup_manager.get_default_signing_identity", return_value=self.identity
        ):
            self.manager.export(target, author="Original")
        rewritten = BytesIO()
        with zipfile.ZipFile(target, "r") as source, zipfile.ZipFile(
            rewritten, "w", compression=zipfile.ZIP_DEFLATED
        ) as output:
            for name in source.namelist():
                data = source.read(name)
                if name == "metadata.json":
                    metadata = json.loads(data)
                    metadata["author"] = "Forged"
                    data = json.dumps(metadata).encode("utf-8")
                output.writestr(name, data)
        target.write_bytes(rewritten.getvalue())
        with self.assertRaisesRegex(ValueError, "Signature metadata"):
            self.manager.inspect(target)
        with self.assertRaisesRegex(ValueError, "Signature metadata"):
            self.manager.restore(target, mode="replace")

    def test_unsigned_legacy_archive_remains_readable(self):
        target = self.root / "legacy.tkt"
        with patch("backup_manager.get_default_signing_identity", return_value=self.identity):
            raw = self.manager._build_zip()
        rewritten = BytesIO()
        with zipfile.ZipFile(BytesIO(raw), "r") as source, zipfile.ZipFile(
            rewritten, "w", compression=zipfile.ZIP_DEFLATED
        ) as output:
            for name in source.namelist():
                if name != "signature.json":
                    output.writestr(name, source.read(name))
        target.write_bytes(rewritten.getvalue())
        preview = self.manager.inspect(target)
        self.assertEqual(preview["signature"]["status"], "unsigned")


if __name__ == "__main__":
    unittest.main(verbosity=2)
