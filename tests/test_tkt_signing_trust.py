import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import tkt_signing


class TktTrustStoreTests(unittest.TestCase):
    def test_signature_validity_is_separate_from_trust(self):
        key = Ed25519PrivateKey.generate()
        metadata = {"title": "Test"}
        manifest = {"files": {}}
        signature = tkt_signing.create_signature(metadata, manifest, key)
        fingerprint = signature["signer_fingerprint"]

        untrusted = tkt_signing.verify_signature(metadata, manifest, signature, set())
        self.assertTrue(untrusted["valid"])
        self.assertFalse(untrusted["trusted"])
        self.assertEqual(untrusted["status"], "valid_untrusted")

        trusted = tkt_signing.verify_signature(metadata, manifest, signature, {fingerprint})
        self.assertTrue(trusted["valid"])
        self.assertTrue(trusted["trusted"])
        self.assertEqual(trusted["status"], "trusted")

    def test_non_official_legacy_key_falls_back_to_personal_identity(self):
        class FakePath:
            def __init__(self, value):
                self.value = str(value)

            @classmethod
            def home(cls):
                return cls("HOME")

            def __truediv__(self, other):
                return FakePath(self.value + "/" + str(other))

            def exists(self):
                return True

        personal = (object(), {"identity_type": "personal", "display_name": "Test"})
        with patch.object(tkt_signing.os, "name", "nt"), \
             patch.object(tkt_signing, "Path", FakePath), \
             patch.object(
                 tkt_signing,
                 "get_or_create_windows_private_key",
                 side_effect=RuntimeError(
                     "Kunci TKT lokal bukan kunci resmi TheKingTermux."
                 ),
             ), \
             patch.object(
                 tkt_signing, "get_or_create_personal_identity", return_value=personal
             ) as create_personal:
            result = tkt_signing.get_default_signing_identity()

        self.assertIs(result[0], personal[0])
        self.assertEqual(result[1]["identity_type"], "personal")
        self.assertEqual(
            result[1]["_selection_warning"],
            "legacy_key_not_official_personal_identity_selected",
        )
        create_personal.assert_called_once_with()

    def test_unrelated_official_key_error_does_not_silently_fallback(self):
        class FakePath:
            def __init__(self, value):
                self.value = str(value)

            @classmethod
            def home(cls):
                return cls("HOME")

            def __truediv__(self, other):
                return FakePath(self.value + "/" + str(other))

            def exists(self):
                return True

        with patch.object(tkt_signing.os, "name", "nt"), \
             patch.object(tkt_signing, "Path", FakePath), \
             patch.object(
                 tkt_signing,
                 "get_or_create_windows_private_key",
                 side_effect=RuntimeError("DPAPI access denied"),
             ), \
             patch.object(tkt_signing, "get_or_create_personal_identity") as personal:
            with self.assertRaisesRegex(RuntimeError, "DPAPI access denied"):
                tkt_signing.get_default_signing_identity()
            personal.assert_not_called()

    def test_stale_personal_public_descriptor_is_rebuilt_from_dpapi_key(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            key_path = root / "tkt_personal_identity.dpapi"
            identity_path = root / "tkt_personal_identity.json"
            key = Ed25519PrivateKey.generate()
            raw = key.private_bytes(
                encoding=__import__("cryptography.hazmat.primitives.serialization", fromlist=["Encoding"]).Encoding.Raw,
                format=__import__("cryptography.hazmat.primitives.serialization", fromlist=["PrivateFormat"]).PrivateFormat.Raw,
                encryption_algorithm=__import__("cryptography.hazmat.primitives.serialization", fromlist=["NoEncryption"]).NoEncryption(),
            )
            key_path.write_bytes(raw)
            identity_path.write_text(
                '{"display_name":"My PC","identity_type":"personal","fingerprint":"' + ("0" * 64) + '","public_key":"' + ("00" * 32) + '"}',
                encoding="utf-8",
            )
            with patch.object(tkt_signing, "personal_identity_paths", return_value=(key_path, identity_path)), \
                 patch.object(tkt_signing, "_windows_dpapi_transform", side_effect=lambda data, decrypt=False: data):
                restored_key, identity = tkt_signing.get_or_create_personal_identity()

            expected = tkt_signing.public_key_fingerprint(restored_key.public_key())
            self.assertEqual(identity["fingerprint"], expected)
            self.assertEqual(identity["public_key"], tkt_signing._raw_public_bytes(restored_key.public_key()).hex())
            self.assertTrue(identity.get("_descriptor_repaired"))
            self.assertTrue(identity_path.with_suffix(".recovery.json").exists())
            persisted = __import__("json").loads(identity_path.read_text(encoding="utf-8"))
            self.assertEqual(persisted["fingerprint"], expected)

    def test_trust_store_requires_valid_sha256_fingerprint(self):
        with tempfile.TemporaryDirectory() as temp:
            store = Path(temp) / "trusted_publishers.json"
            with patch.object(tkt_signing, "trusted_publisher_store_path", return_value=store):
                with self.assertRaises(ValueError):
                    tkt_signing.add_trusted_publisher("not-a-fingerprint", "Publisher")
                fingerprint = "a" * 64
                tkt_signing.add_trusted_publisher(fingerprint, "Test Publisher")
                self.assertEqual(
                    tkt_signing.load_trusted_fingerprints(),
                    {fingerprint, tkt_signing.OFFICIAL_PUBLISHER_FINGERPRINT},
                )


if __name__ == "__main__":
    unittest.main()
