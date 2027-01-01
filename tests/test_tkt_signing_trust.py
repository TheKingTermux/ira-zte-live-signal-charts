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
