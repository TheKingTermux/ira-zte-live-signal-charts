#!/usr/bin/env python3
"""Generate the canonical metadata sidecar/asset for any first-party artifact."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
from datetime import datetime, timedelta, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from artifact_metadata import canonical_metadata, to_json_bytes, validate_metadata

WIB = timezone(timedelta(hours=7), name="WIB")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", required=True, help="Artifact file being described")
    parser.add_argument("--title")
    parser.add_argument("--subject", default="")
    parser.add_argument("--created", help="Explicit ISO-8601 creation timestamp; use the +07:00 offset for WIB.")
    parser.add_argument("--modified", help="Explicit ISO-8601 modification timestamp; use the +07:00 offset for WIB.")
    parser.add_argument("--author", default="TheKingTermux")
    parser.add_argument("--owner", default="TheKingTermux")
    parser.add_argument("--keywords", default="")
    parser.add_argument("--copyright", default="Copyright (c) TheKingTermux")
    parser.add_argument("--archive-id", help="Explicit stable Archive ID for the artifact.")
    parser.add_argument("--signature-status", choices=("unsigned", "present", "present-unverified", "valid", "invalid", "unsupported"), default="unsigned")
    parser.add_argument("--algorithm")
    parser.add_argument("--signer")
    parser.add_argument("--trust-status", choices=("trusted", "untrusted", "unknown", "not_applicable"), default="unknown")
    parser.add_argument("--trust-authority")
    parser.add_argument("--output")
    parser.add_argument("--template", help="Reuse an existing canonical metadata JSON, preserving its Archive ID and identity fields.")
    args = parser.parse_args()

    artifact = Path(args.file)
    if not artifact.is_file():
        parser.error(f"artifact does not exist: {artifact}")
    stat = artifact.stat()
    created = args.created or datetime.fromtimestamp(getattr(stat, "st_birthtime", None) or stat.st_mtime, WIB).isoformat(timespec="seconds")
    modified = args.modified or datetime.fromtimestamp(stat.st_mtime, WIB).isoformat(timespec="seconds")
    if args.signature_status != "valid" and args.trust_status == "trusted":
        parser.error("A signature that is not verified cannot be marked trusted.")
    if args.template:
        metadata = json.loads(Path(args.template).read_text(encoding="utf-8"))
        validate_metadata(metadata)
        metadata = dict(metadata)
        now = datetime.now(WIB).isoformat(timespec="seconds")
        metadata["archive_id"] = args.archive_id or metadata["archive_id"]
        metadata["created"] = args.created or metadata["created"]
        metadata["modified"] = args.modified or metadata["modified"]
        metadata["signature"] = {
            "status": args.signature_status,
            "algorithm": args.algorithm,
            "signer": args.signer,
            "verified_at": now if args.signature_status == "valid" else None,
        }
        metadata["trust"] = {
            "status": args.trust_status,
            "authority": args.trust_authority,
            "reason": args.trust_authority,
        }
        validate_metadata(metadata)
    else:
        metadata = canonical_metadata(
            title=args.title or artifact.name,
            subject=args.subject or f"First-party artifact: {artifact.name}",
            author=args.author,
            owner=args.owner,
            created=created,
            modified=modified,
            keywords=[part.strip() for part in args.keywords.split(",") if part.strip()],
            copyright=args.copyright,
            archive_id=args.archive_id,
            signature={"status": args.signature_status, "algorithm": args.algorithm, "signer": args.signer},
            trust={"status": args.trust_status, "authority": args.trust_authority},
        )
    output = Path(args.output) if args.output else artifact.with_name(artifact.name + ".metadata.json")
    output.write_bytes(to_json_bytes(metadata))
    print(f"Metadata written: {output}")
    print(f"Archive ID: {metadata['archive_id']}")
    print(f"Signature: {metadata['signature']['status']} | Trust: {metadata['trust']['status']}")


if __name__ == "__main__":
    main()
