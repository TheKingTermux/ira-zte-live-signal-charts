#!/usr/bin/env python3
"""Pin an Ed25519 TKT publisher fingerprint after independent out-of-band verification."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tkt_signing import add_trusted_publisher


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fingerprint", required=True, help="64-hex SHA-256 public-key fingerprint")
    parser.add_argument("--label", required=True, help="Human-readable publisher label")
    parser.add_argument("--confirm-fingerprint", required=True,
                        help="Must exactly repeat the fingerprint after independent verification")
    args = parser.parse_args()
    if args.fingerprint.lower().replace(":", "") != args.confirm_fingerprint.lower().replace(":", ""):
        parser.error("Confirmation does not match the fingerprint.")
    path = add_trusted_publisher(args.fingerprint, args.label)
    print(f"Trusted publisher pinned in local user store: {path}")
    print("This affects only this user profile on this device; transfer trust out-of-band to other devices.")


if __name__ == "__main__":
    main()
