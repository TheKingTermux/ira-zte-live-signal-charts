"""Ed25519 signing primitives for portable TKT archive metadata.

This module deliberately does not persist private keys. Platform key stores must
supply private keys through an adapter; embedding a signing key in the application
would let an extracted copy impersonate every installation.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

SIGNATURE_FORMAT = "tkt-ed25519-v1"
SIGNATURE_ENTRY = "signature.json"


def canonical_json(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def _raw_public_bytes(public_key) -> bytes:
    from cryptography.hazmat.primitives import serialization

    return public_key.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )


def public_key_fingerprint(public_key) -> str:
    """Return a stable SHA-256 fingerprint for out-of-band key trust."""
    return hashlib.sha256(_raw_public_bytes(public_key)).hexdigest()


def signature_payload(metadata: dict, manifest: dict) -> bytes:
    """Bind all metadata and file checksums while excluding mutable encryption envelope fields."""
    if not isinstance(metadata, dict) or not isinstance(manifest, dict):
        raise ValueError("Metadata dan manifest harus berupa objek JSON.")
    signed_manifest = dict(manifest)
    # Encryption parameters are authenticated by AES-GCM's envelope. Excluding
    # them keeps the same archive signature valid when the ZIP is wrapped.
    signed_manifest.pop("encryption", None)
    return (
        b"IRA-TKT-SIGNED-METADATA\x00"
        + canonical_json(metadata)
        + b"\x00"
        + canonical_json(signed_manifest)
    )


def create_signature(metadata: dict, manifest: dict, private_key) -> dict:
    """Create a detached Ed25519 signature for metadata + manifest."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    if not isinstance(private_key, Ed25519PrivateKey):
        raise TypeError("Private key harus berupa Ed25519PrivateKey.")
    public_key = private_key.public_key()
    return {
        "format": SIGNATURE_FORMAT,
        "algorithm": "Ed25519",
        "signer_fingerprint": public_key_fingerprint(public_key),
        "public_key": _raw_public_bytes(public_key).hex(),
        "signature": private_key.sign(signature_payload(metadata, manifest)).hex(),
    }


def verify_signature(metadata: dict, manifest: dict, signature: dict | None,
                     trusted_fingerprints=None) -> dict:
    """Verify cryptographic validity and separately report whether the key is trusted.

    A public key embedded in the archive proves only self-consistency. The caller
    must compare its fingerprint against a trusted-key store to authenticate author.
    """
    if signature is None:
        return {"status": "unsigned", "valid": False, "trusted": False,
                "reason": "Archive tidak memiliki signature."}
    if not isinstance(signature, dict) or signature.get("format") != SIGNATURE_FORMAT:
        return {"status": "invalid", "valid": False, "trusted": False,
                "reason": "Format signature tidak dikenal."}
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        raw_public = bytes.fromhex(signature["public_key"])
        raw_signature = bytes.fromhex(signature["signature"])
        if len(raw_public) != 32 or len(raw_signature) != 64:
            raise ValueError("Panjang public key atau signature tidak valid.")
        public_key = Ed25519PublicKey.from_public_bytes(raw_public)
        fingerprint = public_key_fingerprint(public_key)
        if fingerprint != signature.get("signer_fingerprint"):
            raise ValueError("Fingerprint public key tidak cocok.")
        public_key.verify(raw_signature, signature_payload(metadata, manifest))
        trusted = fingerprint in set(trusted_fingerprints or ())
        return {
            "status": "trusted" if trusted else "valid_untrusted",
            "valid": True,
            "trusted": trusted,
            "signer_fingerprint": fingerprint,
            "reason": None if trusted else "Signature valid, tetapi public key belum dipercaya.",
        }
    except Exception as exc:
        return {"status": "invalid", "valid": False, "trusted": False,
                "reason": f"Verifikasi signature gagal: {type(exc).__name__}."}
