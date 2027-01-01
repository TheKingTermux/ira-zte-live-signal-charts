import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import tkt_signing


class TktPersonalIdentityTests(unittest.TestCase):
    def test_personal_identity_is_stable_and_private_blob_is_protected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            paths = (root / "identity.dpapi", root / "identity.json")
            with patch.object(tkt_signing, "personal_identity_paths", return_value=paths), patch.object(tkt_signing, "_windows_dpapi_transform", side_effect=lambda data, decrypt=False: data):
                first_key, first_identity = tkt_signing.get_or_create_personal_identity("Alice")
                second_key, second_identity = tkt_signing.get_or_create_personal_identity("Ignored")
            self.assertEqual(first_identity["fingerprint"], second_identity["fingerprint"])
            self.assertEqual(first_identity["display_name"], "Alice")
            raw_first = first_key.private_bytes(
                serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                serialization.NoEncryption())
            raw_second = second_key.private_bytes(
                serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                serialization.NoEncryption())
            self.assertEqual(raw_first, raw_second)
            stored = paths[1].read_text(encoding="utf-8")
            self.assertNotIn("private", stored.lower())
            self.assertNotIn(raw_first.hex(), stored)

    def test_incomplete_personal_identity_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            paths = (Path(temp) / "identity.dpapi", Path(temp) / "identity.json")
            paths[0].write_bytes(b"protected")
            with patch.object(tkt_signing, "personal_identity_paths", return_value=paths):
                with self.assertRaisesRegex(RuntimeError, "tidak lengkap"):
                    tkt_signing.get_or_create_personal_identity()

    def test_personal_fallback_is_visibly_distinguished_from_official_publisher(self):
        key = Ed25519PrivateKey.generate()
        identity = {
            "schema": tkt_signing.PERSONAL_IDENTITY_SCHEMA,
            "version": tkt_signing.PERSONAL_IDENTITY_VERSION,
            "display_name": tkt_signing.OFFICIAL_PUBLISHER,
            "identity_type": "personal",
            "algorithm": "Ed25519",
            "fingerprint": tkt_signing.public_key_fingerprint(key.public_key()),
            "public_key": tkt_signing._raw_public_bytes(key.public_key()).hex(),
        }
        with patch.object(tkt_signing.os, "name", "nt"), \
             patch.object(tkt_signing, "get_or_create_windows_private_key",
                          side_effect=RuntimeError("Kunci TKT lokal bukan kunci resmi TheKingTermux.")), \
             patch.object(tkt_signing, "get_or_create_personal_identity",
                          return_value=(key, identity)):
            selected_key, selected = tkt_signing.get_default_signing_identity()
        self.assertIs(selected_key, key)
        self.assertEqual(selected["identity_type"], "personal")
        self.assertEqual(selected["display_name"], tkt_signing.OFFICIAL_PUBLISHER + " (Personal)")
        self.assertEqual(selected["_selection_warning"],
                         "official_publisher_key_unavailable_personal_identity_selected")
        self.assertEqual(identity["display_name"], tkt_signing.OFFICIAL_PUBLISHER)

    def test_public_identity_export_import_and_fingerprint_validation(self):
        key = Ed25519PrivateKey.generate()
        identity = {
            "display_name": "Alice",
            "identity_type": "personal",
            "fingerprint": tkt_signing.public_key_fingerprint(key.public_key()),
            "public_key": tkt_signing._raw_public_bytes(key.public_key()).hex(),
        }
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "alice.tkt-identity.json"
            exported = tkt_signing.export_public_identity(identity, path)
            imported = tkt_signing.import_public_identity(path)
        self.assertEqual(exported, imported)
        tampered = dict(exported, fingerprint="0" * 64)
        with self.assertRaisesRegex(ValueError, "Fingerprint"):
            tkt_signing.import_public_identity(tampered)

    def test_trust_and_revoke_personal_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            store = Path(temp) / "trusted_publishers.json"
            key = Ed25519PrivateKey.generate()
            fingerprint = tkt_signing.public_key_fingerprint(key.public_key())
            with patch.object(tkt_signing, "trusted_publisher_store_path", return_value=store):
                tkt_signing.add_trusted_publisher(fingerprint, "Alice")
                self.assertIn(fingerprint, tkt_signing.load_trusted_fingerprints())
                self.assertTrue(tkt_signing.revoke_trusted_publisher(fingerprint))
                self.assertNotIn(fingerprint, tkt_signing.load_trusted_fingerprints())
                self.assertFalse(tkt_signing.revoke_trusted_publisher(fingerprint))

    def test_official_publisher_pin_cannot_be_revoked(self):
        with self.assertRaisesRegex(ValueError, "tidak dapat dicabut"):
            tkt_signing.revoke_trusted_publisher(tkt_signing.OFFICIAL_PUBLISHER_FINGERPRINT)


if __name__ == "__main__":
    unittest.main(verbosity=2)
