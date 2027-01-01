import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tkt_signing import create_signature, public_key_fingerprint, verify_signature


class TktSigningTests(unittest.TestCase):
    def setUp(self):
        self.private_key = Ed25519PrivateKey.generate()
        self.metadata = {
            "app_name": "IRA ZTE Live Signal Charts",
            "author": "TheKingTermux",
            "description": "Test archive",
            "archive_id": "TKT-test-001",
        }
        self.manifest = {
            "format": "ira-zte-live-signal-charts-backup",
            "schema_version": 1,
            "files": {"history.json": {"size": 2, "sha256": "ab" * 32}},
            "encryption": {"enabled": False},
        }
        self.signature = create_signature(self.metadata, self.manifest, self.private_key)

    def test_signature_verifies_and_trust_is_separate(self):
        fingerprint = public_key_fingerprint(self.private_key.public_key())
        untrusted = verify_signature(self.metadata, self.manifest, self.signature)
        trusted = verify_signature(
            self.metadata, self.manifest, self.signature, {fingerprint}
        )
        self.assertEqual(untrusted["status"], "valid_untrusted")
        self.assertTrue(trusted["trusted"])

    def test_metadata_tampering_is_rejected(self):
        changed = dict(self.metadata, description="tampered")
        self.assertEqual(
            verify_signature(changed, self.manifest, self.signature)["status"],
            "invalid",
        )

    def test_manifest_checksum_tampering_is_rejected(self):
        changed = {"format": self.manifest["format"], "schema_version": 1,
                   "files": {"history.json": {"size": 2, "sha256": "cd" * 32}},
                   "encryption": {"enabled": False}}
        self.assertEqual(
            verify_signature(self.metadata, changed, self.signature)["status"],
            "invalid",
        )

    def test_encryption_envelope_fields_do_not_change_signature(self):
        changed = dict(self.manifest, encryption={
            "enabled": True, "algorithm": "AES-256-GCM", "nonce": "00" * 12
        })
        self.assertTrue(
            verify_signature(self.metadata, changed, self.signature)["valid"]
        )

    def test_signer_metadata_must_match_verified_key(self):
        fingerprint = public_key_fingerprint(self.private_key.public_key())
        metadata = dict(self.metadata, signer={
            "display_name": "TheKingTermux",
            "identity_type": "official",
            "fingerprint": fingerprint,
            "algorithm": "Ed25519",
        })
        signature = create_signature(metadata, self.manifest, self.private_key)
        result = verify_signature(metadata, self.manifest, signature, {fingerprint})
        self.assertEqual(result["status"], "invalid")
        self.assertIn("publisher resmi", result["reason"])

        metadata["signer"] = {
            "display_name": "Alice",
            "identity_type": "personal",
            "fingerprint": "0" * 64,
            "algorithm": "Ed25519",
        }
        signature = create_signature(metadata, self.manifest, self.private_key)
        result = verify_signature(metadata, self.manifest, signature, {fingerprint})
        self.assertEqual(result["status"], "invalid")
        self.assertIn("Fingerprint signer", result["reason"])

    def test_legacy_archive_is_unsigned_not_corrupt(self):
        result = verify_signature(self.metadata, self.manifest, None)
        self.assertEqual(result["status"], "unsigned")
        self.assertFalse(result["valid"])

    def test_malformed_signature_is_invalid_not_unsigned(self):
        result = verify_signature(self.metadata, self.manifest, {"format": "bad"})
        self.assertEqual(result["status"], "invalid")


if __name__ == "__main__":
    unittest.main(verbosity=2)
