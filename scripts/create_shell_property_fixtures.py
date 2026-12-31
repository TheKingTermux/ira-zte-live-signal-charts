#!/usr/bin/env python3
"""Create safe fixtures for the Windows Shell property-handler COM smoke test."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import zipfile


def metadata(*, signature_status: str, trust_status: str, archive_id: str) -> dict:
    return {
        "schema": "org.thekingtermux.artifact-metadata",
        "schema_version": 1,
        "author": "CI Author",
        "owner": "CI Owner",
        "title": "CI Metadata Fixture",
        "subject": "Native property-handler integration test",
        "created": "2026-12-31T00:00:00Z",
        "modified": "2026-12-31T00:00:00Z",
        "keywords": ["CI", "TKT", "metadata"],
        "copyright": "Copyright (c) CI",
        "archive_id": archive_id,
        "signature": {
            "status": signature_status,
            "algorithm": "Ed25519" if signature_status != "unsigned" else None,
            "signer": "ci-fingerprint" if signature_status != "unsigned" else None,
            "verified_at": None,
        },
        "trust": {"status": trust_status, "authority": None, "reason": None},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    root = Path(args.output).resolve()
    root.mkdir(parents=True, exist_ok=True)

    script = root / "sample.py"
    script.write_text("# first-party metadata fixture\n", encoding="utf-8")
    script_meta = metadata(signature_status="unsigned", trust_status="not_applicable",
                           archive_id="CI-SCRIPT-ARCHIVE")
    (root / "sample.py.metadata.json").write_text(
        json.dumps(script_meta, ensure_ascii=False), encoding="utf-8"
    )

    tkt_meta = metadata(signature_status="present", trust_status="unknown",
                        archive_id="CI-TKT-ARCHIVE")
    tkt = root / "sample.tkt"
    with zipfile.ZipFile(tkt, "w") as archive:
        info = zipfile.ZipInfo("metadata.json")
        info.compress_type = zipfile.ZIP_STORED
        archive.writestr(info, json.dumps(tkt_meta, ensure_ascii=False))

    public_meta = metadata(signature_status="present", trust_status="unknown",
                           archive_id="CI-ENCRYPTED-TKT-ARCHIVE")
    header = {
        "algorithm": "AES-256-GCM",
        "kdf": "PBKDF2-HMAC-SHA256",
        "iterations": 600000,
        "salt": "00" * 16,
        "nonce": "00" * 12,
        "public_metadata": public_meta,
    }
    header_bytes = json.dumps(header, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    (root / "sample-encrypted.tkt").write_bytes(
        b"IRA-TKT-ENC1\n" + len(header_bytes).to_bytes(4, "big") + header_bytes + b"fixture-ciphertext"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
