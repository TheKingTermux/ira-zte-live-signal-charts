import json
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest

from artifact_metadata import (
    canonical_metadata,
    validate_metadata,
    windows_version_strings,
)


class ArtifactMetadataTests(unittest.TestCase):
    def test_canonical_schema_contains_all_required_fields(self):
        metadata = canonical_metadata(
            title="Test Artifact",
            subject="Metadata contract test",
            author="TheKingTermux",
            owner="TheKingTermux",
            keywords=["zeta", "alpha", "alpha"],
        )
        for key in (
            "author", "owner", "title", "subject", "created", "modified",
            "keywords", "copyright", "archive_id", "signature", "trust",
        ):
            self.assertIn(key, metadata)
        self.assertEqual(metadata["keywords"], ["alpha", "zeta"])
        self.assertEqual(metadata["signature"]["status"], "unsigned")
        self.assertEqual(metadata["trust"]["status"], "not_applicable")

    def test_default_metadata_timestamps_use_wib_offset(self):
        from datetime import datetime, timedelta
        metadata = canonical_metadata(title="WIB Timestamp")
        for field in ("created", "modified"):
            parsed = datetime.fromisoformat(metadata[field])
            self.assertEqual(parsed.utcoffset(), datetime.now().astimezone().utcoffset(), field)

    def test_unsigned_or_invalid_signature_cannot_be_marked_trusted(self):
        value = canonical_metadata(title="Test Artifact")
        value["trust"]["status"] = "trusted"
        with self.assertRaisesRegex(ValueError, "cannot be trusted"):
            validate_metadata(value)

    def test_valid_signature_does_not_imply_trust(self):
        metadata = canonical_metadata(
            title="Test Artifact",
            signature={"status": "valid", "algorithm": "Ed25519"},
            trust={"status": "untrusted", "reason": "Signer is not pinned."},
        )
        self.assertEqual(metadata["signature"]["status"], "valid")
        self.assertEqual(metadata["trust"]["status"], "untrusted")

    def test_final_sidecar_template_preserves_archive_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            artifact = root / "app.apk"
            artifact.write_bytes(b"apk-test")
            template = canonical_metadata(
                title="Canonical App",
                subject="Android app",
                author="TheKingTermux",
                owner="TheKingTermux",
                created="2026-12-30T12:00:00Z",
                modified="2026-12-31T12:00:00Z",
                archive_id="APK-IDENTITY-123",
                signature={"status": "present-unverified", "algorithm": "APK v2/v3", "signer": "abc"},
                trust={"status": "unknown"},
            )
            template_path = root / "template.json"
            template_path.write_text(json.dumps(template), encoding="utf-8")
            subprocess.run([
                sys.executable,
                str(Path(__file__).resolve().parents[1] / "scripts" / "generate_artifact_metadata.py"),
                "--file", str(artifact),
                "--template", str(template_path),
                "--signature-status", "valid",
                "--algorithm", "APK v2/v3",
                "--signer", "abc",
                "--trust-status", "unknown",
            ], check=True, capture_output=True, text=True)
            result = json.loads((root / "app.apk.metadata.json").read_text(encoding="utf-8"))
            self.assertEqual(result["created"], "2026-12-30T12:00:00Z")
            self.assertEqual(result["modified"], "2026-12-31T12:00:00Z")
            self.assertEqual(result["archive_id"], "APK-IDENTITY-123")
            self.assertEqual(result["title"], "Canonical App")
            self.assertEqual(result["signature"]["status"], "valid")
            self.assertEqual(result["trust"]["status"], "unknown")

    def test_cli_accepts_explicit_archive_id_and_copyright(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            artifact = root / "script.py"
            artifact.write_text("print('metadata')\\n", encoding="utf-8")
            subprocess.run([
                sys.executable,
                str(Path(__file__).resolve().parents[1] / "scripts" / "generate_artifact_metadata.py"),
                "--file", str(artifact),
                "--archive-id", "CI-EXPLICIT-ARCHIVE",
                "--copyright", "Copyright (c) CI",
                "--signature-status", "unsigned",
                "--trust-status", "not_applicable",
            ], check=True, capture_output=True, text=True)
            result = json.loads((root / "script.py.metadata.json").read_text(encoding="utf-8"))
            self.assertEqual(result["archive_id"], "CI-EXPLICIT-ARCHIVE")
            self.assertEqual(result["copyright"], "Copyright (c) CI")
            from datetime import datetime, timedelta
            self.assertEqual(datetime.fromisoformat(result["created"]).utcoffset(), datetime.now().astimezone().utcoffset())
            self.assertEqual(datetime.fromisoformat(result["modified"]).utcoffset(), datetime.now().astimezone().utcoffset())

    def test_windows_adapter_maps_canonical_properties(self):
        metadata = canonical_metadata(
            title="Test Artifact",
            subject="Example subject",
            author="Author",
            owner="Owner",
            keywords=["one", "two"],
            signature={"status": "present", "algorithm": "Ed25519"},
            trust={"status": "unknown"},
        )
        # A signed-but-not-yet-verified marker is valid metadata, not a trust claim.
        metadata["signature"]["status"] = "unsupported"
        fields = windows_version_strings(metadata)
        self.assertEqual(fields["Author"], "Author")
        self.assertEqual(fields["Owner"], "Owner")
        self.assertEqual(fields["Title"], "Test Artifact")
        self.assertEqual(fields["Subject"], "Example subject")
        self.assertEqual(fields["Keywords"], "one; two")
        self.assertEqual(fields["TrustStatus"], "unknown")


if __name__ == "__main__":
    unittest.main()
