"""Ed25519 signing and verification primitives for portable TKT metadata.

Signature verification is platform-independent and uses the bundled
cryptography implementation. Private-key creation/storage is platform-specific:
Windows uses per-user DPAPI; other platforms must provide a native secure-key
adapter. Never embed a shared signing key or fall back to plaintext persistence.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

SIGNATURE_FORMAT = "tkt-ed25519-v1"
SIGNATURE_ENTRY = "signature.json"
OFFICIAL_PUBLISHER = "TheKingTermux"
# Public SHA-256 fingerprint only. Never place the corresponding private key in app packages.
OFFICIAL_PUBLISHER_FINGERPRINT = "3913d3f1254af11e621f17807815e9d482454ab8270381c5eb40dd3f010a9df7"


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



def trusted_publisher_store_path() -> Path:
    """Per-user trust store; never populated from keys embedded in an archive."""
    if os.name == "nt":
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    else:
        root = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return root / "IRA ZTE Live Signal Charts" / "trusted_publishers.json"


def load_trusted_fingerprints() -> set[str]:
    path = trusted_publisher_store_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        entries = data.get("publishers", [])
        stored = {str(item.get("fingerprint", "")).lower().replace(":", "")
                  for item in entries if isinstance(item, dict) and item.get("fingerprint")}
        # The official publisher key is pinned in the application, not learned from an archive.
        return stored | {OFFICIAL_PUBLISHER_FINGERPRINT}
    except FileNotFoundError:
        return {OFFICIAL_PUBLISHER_FINGERPRINT}
    except Exception:
        # Fail closed for user-added entries, but retain the compiled-in official pin.
        return {OFFICIAL_PUBLISHER_FINGERPRINT}


def add_trusted_publisher(fingerprint: str, label: str) -> Path:
    """Explicit local trust action; caller must independently verify fingerprint."""
    normalized = str(fingerprint).lower().replace(":", "").strip()
    if len(normalized) != 64 or any(ch not in "0123456789abcdef" for ch in normalized):
        raise ValueError("Fingerprint Ed25519 harus berupa 64 karakter hex SHA-256.")
    if not str(label).strip():
        raise ValueError("Label publisher wajib diisi.")
    path = trusted_publisher_store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        data = {"schema": "org.thekingtermux.trusted-publishers", "version": 1, "publishers": []}
    except Exception as exc:
        raise ValueError("Trust store rusak; tidak akan ditimpa otomatis.") from exc
    entries = data.setdefault("publishers", [])
    entries = [item for item in entries if str(item.get("fingerprint", "")).lower().replace(":", "") != normalized]
    entries.append({"fingerprint": normalized, "label": str(label).strip()[:120]})
    data["publishers"] = entries
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, path)
    return path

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
    if (not isinstance(signature, dict)
            or signature.get("format") != SIGNATURE_FORMAT
            or signature.get("algorithm") != "Ed25519"):
        return {"status": "invalid", "valid": False, "trusted": False,
                "reason": "Format atau algoritma signature tidak dikenal."}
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


def get_or_create_windows_private_key(storage_path=None):
    """Load or create a per-Windows-user Ed25519 key protected by DPAPI.

    No plaintext private-key file is written. Other platforms must provide their
    native keystore adapter instead of silently falling back to plaintext.
    """
    import os
    from pathlib import Path
    if os.name != "nt":
        raise RuntimeError("Native secure signing-key storage is unavailable on this platform.")
    import ctypes
    from ctypes import wintypes
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(DATA_BLOB), wintypes.LPCWSTR, ctypes.POINTER(DATA_BLOB),
        wintypes.LPVOID, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(DATA_BLOB),
    ]
    crypt32.CryptProtectData.restype = wintypes.BOOL
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(DATA_BLOB), ctypes.POINTER(wintypes.LPWSTR),
        ctypes.POINTER(DATA_BLOB), wintypes.LPVOID, wintypes.LPVOID,
        wintypes.DWORD, ctypes.POINTER(DATA_BLOB),
    ]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [wintypes.HLOCAL]
    kernel32.LocalFree.restype = wintypes.HLOCAL

    def blob(data):
        buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
        return DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte))), buf

    def protect(data, decrypt=False):
        source, keepalive = blob(data)
        output = DATA_BLOB()
        if decrypt:
            ok = crypt32.CryptUnprotectData(ctypes.byref(source), None, None, None, None,
                                            0x1, ctypes.byref(output))
        else:
            ok = crypt32.CryptProtectData(ctypes.byref(source), "IRA TKT signing key",
                                          None, None, None, 0x1, ctypes.byref(output))
        if not ok:
            raise OSError(ctypes.get_last_error(), "Windows DPAPI operation failed")
        try:
            return ctypes.string_at(output.pbData, output.cbData)
        finally:
            kernel32.LocalFree(output.pbData)

    if storage_path is None:
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home())
        storage_path = base / "IRA ZTE Live Signal Charts" / "tkt_signing_key.dpapi"
    path = Path(storage_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pem_path = Path.home() / "IRA ZTE TKT Signing" / "TheKingTermux-TKT-PRIVATE.pem"

    def _remove_plaintext_pem_after_verified_import():
        """Best-effort removal only after the protected DPAPI key has been verified."""
        if not pem_path.exists():
            return
        try:
            if pem_path.is_symlink() or not pem_path.is_file():
                raise RuntimeError("Sumber PEM bukan file reguler; tidak dihapus otomatis.")
            pem_path.unlink()
        except OSError as exc:
            # Signing can continue because the DPAPI copy is already verified, but
            # the user must be warned that a plaintext copy remains on disk.
            import logging
            logging.getLogger("ira_zte.backup").critical(
                "TKT plaintext PEM cleanup failed (error_type=%s). "
                "Remove the local PEM file manually; no key material was logged.",
                type(exc).__name__,
            )

    def _load_and_validate(raw):
        key_obj = Ed25519PrivateKey.from_private_bytes(raw)
        if public_key_fingerprint(key_obj.public_key()) != OFFICIAL_PUBLISHER_FINGERPRINT:
            raise RuntimeError(
                "Kunci TKT lokal bukan kunci resmi TheKingTermux. "
                "Jangan menandatangani backup dengan identitas yang tidak dikenal."
            )
        return key_obj

    if path.exists():
        private_raw = protect(path.read_bytes(), decrypt=True)
        key = _load_and_validate(private_raw)
        # Also clean up a leftover PEM if a previous run completed DPAPI import
        # but was interrupted before removing the plaintext source file.
        _remove_plaintext_pem_after_verified_import()
        return key

    # One-time migration of the existing PEM into per-user Windows DPAPI.
    # Never package the PEM or expose it to an untrusted CI/PR workflow.
    if not pem_path.is_file() or pem_path.is_symlink():
        raise RuntimeError(
            "Kunci resmi TheKingTermux belum tersedia untuk impor DPAPI. "
            "Tidak ada private key plaintext yang dibuat otomatis."
        )
    try:
        pem_bytes = pem_path.read_bytes()
        key = serialization.load_pem_private_key(pem_bytes, password=None)
    except Exception as exc:
        raise RuntimeError("File private key PEM tidak dapat dibaca.") from exc
    if not isinstance(key, Ed25519PrivateKey):
        raise RuntimeError("Private key harus menggunakan algoritma Ed25519.")
    if public_key_fingerprint(key.public_key()) != OFFICIAL_PUBLISHER_FINGERPRINT:
        raise RuntimeError("Fingerprint private key PEM tidak cocok dengan publisher resmi.")

    private_raw = key.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    protected = protect(private_raw)
    temp = path.with_name(path.name + f".{os.getpid()}.{__import__('secrets').token_hex(8)}.tmp")
    try:
        # Exclusive creation prevents following/reusing a pre-created temp path.
        with temp.open("xb") as stream:
            stream.write(protected)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)

        # Read back the actual persisted blob and prove DPAPI can recover the
        # exact official identity before deleting the only plaintext source.
        persisted_raw = protect(path.read_bytes(), decrypt=True)
        persisted_key = _load_and_validate(persisted_raw)
        if _raw_public_bytes(persisted_key.public_key()) != _raw_public_bytes(key.public_key()):
            raise RuntimeError("Verifikasi pasca-penyimpanan DPAPI tidak cocok.")
    finally:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass

    _remove_plaintext_pem_after_verified_import()
    return persisted_key
