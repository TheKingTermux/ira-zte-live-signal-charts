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


def load_trusted_fingerprints(include_local_identity: bool = False) -> set[str]:
    path = trusted_publisher_store_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        entries = data.get("publishers", [])
        stored = {str(item.get("fingerprint", "")).lower().replace(":", "")
                  for item in entries if isinstance(item, dict) and item.get("fingerprint")}
        trusted = stored | {OFFICIAL_PUBLISHER_FINGERPRINT}
    except FileNotFoundError:
        trusted = {OFFICIAL_PUBLISHER_FINGERPRINT}
    except Exception:
        # Fail closed for user-added entries, but retain the compiled-in official pin.
        trusted = {OFFICIAL_PUBLISHER_FINGERPRINT}
    if include_local_identity and os.name == "nt":
        try:
            _, local_identity = get_default_signing_identity()
            trusted.add(local_identity["fingerprint"])
        except Exception:
            pass
    return trusted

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
        signer = metadata.get("signer") if isinstance(metadata, dict) else None
        if isinstance(signer, dict):
            declared_fingerprint = str(signer.get("fingerprint") or "").lower().replace(":", "")
            if declared_fingerprint != fingerprint:
                raise ValueError("Fingerprint signer metadata tidak cocok dengan kunci penanda tangan.")
            if signer.get("identity_type") == "official" and fingerprint != OFFICIAL_PUBLISHER_FINGERPRINT:
                raise ValueError("Metadata mengklaim publisher resmi tetapi fingerprint bukan kunci resmi.")
            if signer.get("identity_type") not in {"official", "personal"}:
                raise ValueError("Jenis signing identity tidak dikenal.")
        public_key.verify(raw_signature, signature_payload(metadata, manifest))
        trusted = fingerprint in set(trusted_fingerprints or ())
        return {
            "status": "trusted" if trusted else "valid_untrusted",
            "valid": True,
            "trusted": trusted,
            "signer_fingerprint": fingerprint,
            "signer_name": (signer.get("display_name") if isinstance(signer, dict) else None),
            "identity_type": (signer.get("identity_type") if isinstance(signer, dict) else None),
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
            # Fail closed: never sign while the known plaintext source remains.
            # The verified DPAPI copy is retained, so the next run can retry cleanup.
            raise RuntimeError(
                "Kunci sudah tersimpan dan terverifikasi dengan DPAPI, tetapi "
                "file PEM plaintext belum berhasil dihapus. Hapus file PEM secara "
                "manual sebelum mengekspor backup."
            ) from exc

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


# ---------------------------------------------------------------------------
# Personal signing identities
# ---------------------------------------------------------------------------

PERSONAL_IDENTITY_SCHEMA = "org.thekingtermux.tkt-personal-identity"
PERSONAL_IDENTITY_VERSION = 1


def _windows_dpapi_transform(data: bytes, decrypt: bool = False) -> bytes:
    """Protect/unprotect bytes with the current Windows user's DPAPI scope."""
    if os.name != "nt":
        raise RuntimeError("DPAPI hanya tersedia pada Windows.")
    import ctypes
    from ctypes import wintypes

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

    source_buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source = DATA_BLOB(len(data), ctypes.cast(source_buffer, ctypes.POINTER(ctypes.c_ubyte)))
    output = DATA_BLOB()
    if decrypt:
        ok = crypt32.CryptUnprotectData(
            ctypes.byref(source), None, None, None, None, 0x1, ctypes.byref(output)
        )
    else:
        ok = crypt32.CryptProtectData(
            ctypes.byref(source), "IRA TKT personal signing identity",
            None, None, None, 0x1, ctypes.byref(output)
        )
    if not ok:
        raise OSError(ctypes.get_last_error(), "Windows DPAPI operation failed")
    try:
        return ctypes.string_at(output.pbData, output.cbData)
    finally:
        kernel32.LocalFree(output.pbData)


def personal_identity_paths():
    """Return the private DPAPI blob and public identity descriptor paths."""
    if os.name != "nt":
        raise RuntimeError(
            "Secure personal identity provider belum tersedia pada platform ini; "
            "backup tetap dapat dibuat tanpa signature."
        )
    root = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    folder = root / "IRA ZTE Live Signal Charts"
    return folder / "tkt_personal_identity.dpapi", folder / "tkt_personal_identity.json"


def _atomic_private_write(path: Path, data: bytes):
    import secrets
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + "." + secrets.token_hex(8) + ".tmp")
    try:
        with temp.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def get_or_create_personal_identity(display_name: str | None = None):
    """Return (private_key, public identity); private material is DPAPI-only."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    key_path, identity_path = personal_identity_paths()
    if key_path.exists() != identity_path.exists():
        raise RuntimeError(
            "Identitas personal tidak lengkap. Pemulihan diperlukan; "
            "kunci baru tidak akan dibuat otomatis agar fingerprint tidak berubah."
        )

    if key_path.exists():
        # The DPAPI-protected private key is the cryptographic source of truth.
        # The adjacent JSON descriptor contains public metadata only and can be
        # safely reconstructed if an older build wrote a stale/mismatched copy.
        private_raw = _windows_dpapi_transform(key_path.read_bytes(), decrypt=True)
        private_key = Ed25519PrivateKey.from_private_bytes(private_raw)
        public_key = private_key.public_key()
        fingerprint = public_key_fingerprint(public_key)
        public_hex = _raw_public_bytes(public_key).hex()
        repaired = False
        try:
            identity = json.loads(identity_path.read_text(encoding="utf-8"))
            if not isinstance(identity, dict):
                identity = {}
                repaired = True
        except Exception:
            identity = {}
            repaired = True

        if (identity.get("fingerprint") != fingerprint
                or identity.get("public_key") != public_hex
                or identity.get("identity_type") != "personal"):
            # Preserve the old public descriptor for diagnosis; never overwrite
            # or regenerate the protected private key during this repair.
            if identity_path.exists():
                recovery_path = identity_path.with_suffix(".recovery.json")
                if not recovery_path.exists():
                    try:
                        recovery_path.write_bytes(identity_path.read_bytes())
                    except OSError:
                        pass
            display_name = str(identity.get("display_name") or
                               os.environ.get("USERNAME") or "Personal").strip()[:120] or "Personal"
            identity = {
                "schema": PERSONAL_IDENTITY_SCHEMA,
                "version": PERSONAL_IDENTITY_VERSION,
                "display_name": display_name,
                "identity_type": "personal",
                "algorithm": "Ed25519",
                "fingerprint": fingerprint,
                "public_key": public_hex,
            }
            _atomic_private_write(identity_path, canonical_json(identity) + b"\n")
            repaired = True
        if repaired:
            identity["_descriptor_repaired"] = True
        return private_key, identity

    private_key = Ed25519PrivateKey.generate()
    raw = private_key.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_key = private_key.public_key()
    name = str(display_name or os.environ.get("USERNAME") or os.environ.get("USER") or "Personal").strip()
    name = name[:120] or "Personal"
    identity = {
        "schema": PERSONAL_IDENTITY_SCHEMA,
        "version": PERSONAL_IDENTITY_VERSION,
        "display_name": name,
        "identity_type": "personal",
        "algorithm": "Ed25519",
        "fingerprint": public_key_fingerprint(public_key),
        "public_key": _raw_public_bytes(public_key).hex(),
    }
    _atomic_private_write(key_path, _windows_dpapi_transform(raw))
    _atomic_private_write(identity_path, canonical_json(identity) + b"\n")
    return private_key, identity


def _select_personal_signing_identity(warning):
    """Return a display-safe personal identity without mutating its persisted descriptor."""
    personal_key, personal_identity = get_or_create_personal_identity()
    personal_identity = dict(personal_identity)
    fallback_name = str(personal_identity.get("display_name") or "").strip()
    if fallback_name.casefold() == OFFICIAL_PUBLISHER.casefold():
        fallback_name = OFFICIAL_PUBLISHER + " (Personal)"
    return personal_key, {
        **personal_identity,
        "display_name": fallback_name or "Personal",
        "identity_type": "personal",
        "_selection_warning": warning,
    }


def get_default_signing_identity():
    """Use the pinned official key only when its fingerprint is exact; otherwise use a personal key."""
    if os.name != "nt":
        raise RuntimeError("Secure signing provider belum tersedia pada platform ini.")
    root = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    official_path = root / "IRA ZTE Live Signal Charts" / "tkt_signing_key.dpapi"
    legacy_pem = Path.home() / "IRA ZTE TKT Signing" / "TheKingTermux-TKT-PRIVATE.pem"
    if official_path.exists() or legacy_pem.exists():
        try:
            key = get_or_create_windows_private_key()
        except RuntimeError as exc:
            message = str(exc)
            # Older builds could leave a non-official/local key in the legacy
            # official-key slot. Never relabel or sign with it as publisher;
            # preserve the file for diagnosis and use this Windows user's
            # separate personal DPAPI identity instead.
            if "bukan kunci resmi TheKingTermux" not in message and (
                "Fingerprint private key PEM tidak cocok" not in message
            ):
                raise
            # Never present a legacy non-official key as the pinned publisher.
            return _select_personal_signing_identity(
                "legacy_key_not_official_personal_identity_selected"
            )
        return key, {
            "schema": PERSONAL_IDENTITY_SCHEMA,
            "version": PERSONAL_IDENTITY_VERSION,
            "display_name": OFFICIAL_PUBLISHER,
            "identity_type": "official",
            "algorithm": "Ed25519",
            "fingerprint": public_key_fingerprint(key.public_key()),
            "public_key": _raw_public_bytes(key.public_key()).hex(),
        }
    # No official publisher key is provisioned: make the personal nature explicit.
    return _select_personal_signing_identity(
        "official_publisher_key_unavailable_personal_identity_selected"
    )


def export_public_identity(identity=None, path=None):
    """Export only public identity data; never export private key material."""
    if identity is None:
        _, identity = get_default_signing_identity()
    public = {
        "schema": PERSONAL_IDENTITY_SCHEMA,
        "version": PERSONAL_IDENTITY_VERSION,
        "display_name": str(identity.get("display_name") or "Personal")[:120],
        "identity_type": "official" if identity.get("identity_type") == "official" else "personal",
        "algorithm": "Ed25519",
        "fingerprint": str(identity.get("fingerprint") or "").lower(),
        "public_key": str(identity.get("public_key") or "").lower(),
    }
    try:
        raw_key = bytes.fromhex(public["public_key"])
        if len(raw_key) != 32 or hashlib.sha256(raw_key).hexdigest() != public["fingerprint"]:
            raise ValueError
    except Exception as exc:
        raise ValueError("Public identity tidak valid.") from exc
    encoded = canonical_json(public) + b"\n"
    if path is not None:
        _atomic_private_write(Path(path), encoded)
    return public


def import_public_identity(source):
    """Parse a public identity file/value. Importing does not automatically trust it."""
    if isinstance(source, (str, Path)) and Path(source).is_file():
        data = json.loads(Path(source).read_text(encoding="utf-8"))
    elif isinstance(source, (bytes, bytearray)):
        data = json.loads(bytes(source).decode("utf-8"))
    elif isinstance(source, dict):
        data = dict(source)
    else:
        raise ValueError("Sumber public identity tidak dikenal.")
    if data.get("schema") != PERSONAL_IDENTITY_SCHEMA or data.get("algorithm") != "Ed25519":
        raise ValueError("Format public identity tidak didukung.")
    raw_key = bytes.fromhex(str(data.get("public_key") or ""))
    fingerprint = hashlib.sha256(raw_key).hexdigest()
    if len(raw_key) != 32 or fingerprint != str(data.get("fingerprint") or "").lower():
        raise ValueError("Fingerprint public identity tidak cocok.")
    return {
        "schema": PERSONAL_IDENTITY_SCHEMA,
        "version": PERSONAL_IDENTITY_VERSION,
        "display_name": str(data.get("display_name") or "Personal")[:120],
        "identity_type": "official" if data.get("identity_type") == "official" else "personal",
        "algorithm": "Ed25519",
        "fingerprint": fingerprint,
        "public_key": raw_key.hex(),
    }


def revoke_trusted_publisher(fingerprint: str):
    """Revoke a locally trusted personal key; the compiled-in official pin is immutable."""
    normalized = str(fingerprint).lower().replace(":", "").strip()
    if normalized == OFFICIAL_PUBLISHER_FINGERPRINT:
        raise ValueError("Identitas publisher resmi yang dipin aplikasi tidak dapat dicabut.")
    path = trusted_publisher_store_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False
    except Exception as exc:
        raise ValueError("Trust store rusak; tidak akan diubah.") from exc
    entries = data.get("publishers", [])
    kept = [item for item in entries if str(item.get("fingerprint", "")).lower().replace(":", "") != normalized]
    if len(kept) == len(entries):
        return False
    data["publishers"] = kept
    _atomic_private_write(path, json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
    return True


def list_trusted_identities():
    """List trusted public identities without exposing any private-key material."""
    path = trusted_publisher_store_path()
    result = [{
        "display_name": OFFICIAL_PUBLISHER,
        "identity_type": "official",
        "fingerprint": OFFICIAL_PUBLISHER_FINGERPRINT,
        "pinned": True,
    }]
    if os.name == "nt":
        try:
            _, local_identity = get_default_signing_identity()
            if local_identity.get("identity_type") == "personal" and local_identity.get("fingerprint") != OFFICIAL_PUBLISHER_FINGERPRINT:
                result.append({
                    "display_name": local_identity.get("display_name", "Personal"),
                    "identity_type": "personal",
                    "fingerprint": local_identity["fingerprint"],
                    "pinned": False,
                    "self": True,
                })
        except Exception:
            pass
    known = {item["fingerprint"] for item in result}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        for item in data.get("publishers", []):
            if not isinstance(item, dict):
                continue
            fingerprint = str(item.get("fingerprint") or "").lower().replace(":", "")
            if len(fingerprint) == 64 and all(ch in "0123456789abcdef" for ch in fingerprint):
                if fingerprint in known:
                    continue
                known.add(fingerprint)
                result.append({
                    "display_name": str(item.get("label") or "Personal")[:120],
                    "identity_type": "personal",
                    "fingerprint": fingerprint,
                    "pinned": False,
                })
    except FileNotFoundError:
        pass
    except Exception as exc:
        raise ValueError("Trust store rusak; daftar identitas tidak dapat dibaca.") from exc
    return result
