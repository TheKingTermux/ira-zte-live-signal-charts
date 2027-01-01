"""Portable .tkt backup format and Windows-first backup/restore services.

The archive is a ZIP container for interoperability. Sensitive router credentials and
OS-bound encrypted secrets are never included. Encrypted .tkt files wrap the complete
ZIP payload in an AES-256-GCM envelope.
"""
from __future__ import annotations

import errno
import getpass
import hashlib
import json
import os
import platform
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from datetime import datetime, timedelta, timezone
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

from tkt_signing import create_signature, get_default_signing_identity, verify_signature, load_trusted_fingerprints
from artifact_metadata import canonical_metadata, local_now, _timezone_label

FORMAT_ID = "ira-zte-live-signal-charts-backup"
SCHEMA_VERSION = 1
APP_VERSION = "1.1-dev.3"
ENCRYPTED_MAGIC = b"IRA-TKT-ENC1\n"
MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
MAX_FILE_BYTES = 16 * 1024 * 1024
MAX_ENTRIES = 17
KDF_ITERATIONS = 600_000
SCHEMA_MIGRATIONS = {}
TASK_NAME = "IRA ZTE Live Signal Charts Automatic Backup"
TASK_LOGON_NAME = "IRA ZTE Live Signal Charts Backup Catch-up on Logon"
KNOWN_FILES = {
    "config.json": "configuration",
    "preferences.json": "preferences",
    "history.json": "monitoring",
    "device.json": "devices",
    "keylog.json": "events",
    "data_usage.json": "data_usage",
    "wan_diagnostics.json": "wan_diagnostics",
}
PORTABLE_PREFERENCE_KEYS = {
    "auto_update_check", "router_freq", "router_ping_freq", "router_theme",
    "suppress_internet_popup", "suppress_tower_popup", "update_channel",
    "update_hidden_series", "update_skipped_tag", "signal_history_paused",
    "quality_history_paused", "history_pointer_details_hidden", "usage_history_paused",
    "signal_history_paused_phase", "quality_history_paused_phase", "usage_history_paused_phase",
}
SENSITIVE_CONFIG_KEYS = {
    "router_password_protected", "router_password", "router_login_password",
    "router_remember_password", "router_auto_login", "password", "password_protected",
    "cookie", "session_token", "router_session_token", "sessiontoken", "webtoken",
}
SENSITIVE_KEY_PARTS = ("password", "passwd", "cookie", "token", "secret",
                       "credential", "authorization", "apikey", "privatekey", "session")


def _wib_now():
    return local_now()


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _json_bytes(value):
    return json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8")


def _public_metadata(metadata):
    """Return the deliberately non-secret metadata projection exposed by encrypted TKT envelopes."""
    keys = ("schema", "schema_version", "author", "owner", "title", "subject",
            "created", "modified", "keywords", "copyright", "archive_id")
    public = {key: metadata.get(key) for key in keys if key in metadata}
    signature = metadata.get("signature") if isinstance(metadata.get("signature"), dict) else {}
    public["signature"] = {
        "status": signature.get("status", "unsigned"),
        "algorithm": signature.get("algorithm"),
        "signer": signature.get("signer"),
        "verified_at": signature.get("verified_at"),
    }
    public["trust"] = {
        "status": "not_applicable" if signature.get("status", "unsigned") == "unsigned" else "unknown",
        "authority": None,
        "reason": "Encrypted envelope metadata is not trusted until AES-GCM authentication succeeds.",
    }
    return public


def _redact_sensitive(value):
    """Recursively remove credentials and session material from every exported JSON source."""
    sensitive = {''.join(ch for ch in key.lower() if ch.isalnum()) for key in SENSITIVE_CONFIG_KEYS}
    if isinstance(value, dict):
        clean = {}
        for key, item in value.items():
            normalized = ''.join(ch for ch in str(key).lower() if ch.isalnum())
            if normalized in sensitive or any(part in normalized for part in SENSITIVE_KEY_PARTS):
                continue
            clean[str(key)] = _redact_sensitive(item)
        return clean
    if isinstance(value, list):
        return [_redact_sensitive(item) for item in value]
    return value


def _pid_is_alive(pid):
    """Check process existence without sending a signal on Windows."""
    try:
        pid = int(pid)
        if pid <= 0:
            return False
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            kernel32.OpenProcess.restype = wintypes.HANDLE
            kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
            kernel32.GetExitCodeProcess.restype = wintypes.BOOL
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel32.CloseHandle.restype = wintypes.BOOL
            handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
            if not handle:
                return False
            try:
                exit_code = wintypes.DWORD()
                return bool(kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
                            and exit_code.value == 259)  # STILL_ACTIVE
            finally:
                kernel32.CloseHandle(handle)
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except OSError as exc:
            return exc.errno != errno.ESRCH
    except (TypeError, ValueError, OverflowError):
        return False


def _safe_json(path):
    path = Path(path)
    if path.is_symlink():
        raise ValueError(f"{path.name} tidak boleh berupa symbolic link.")
    if not path.is_file():
        return None, "missing"
    raw = path.read_bytes()
    size_limit = 5 * 1024 * 1024 if path.name == "wan_diagnostics.json" else MAX_FILE_BYTES
    if len(raw) > size_limit:
        raise ValueError(f"{path.name} melebihi batas ukuran {size_limit} byte.")
    value = json.loads(raw.decode("utf-8"))
    if not isinstance(value, (dict, list)):
        raise ValueError(f"Root {path.name} harus berupa objek atau array JSON.")
    return value, "present"


def _atomic_write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f".{os.getpid()}.{threading.get_ident()}.{time.time_ns()}.tmp")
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


def _list_identity(item):
    if not isinstance(item, dict):
        return _canonical(item)
    for key in ("id", "event_id"):
        if item.get(key) not in (None, ""):
            return (key, str(item[key]))
    if item.get("timestamp") not in (None, ""):
        return ("timestamp", str(item.get("timestamp")), str(item.get("type") or item.get("event") or ""))
    if item.get("day") not in (None, ""):
        return ("day", str(item["day"]))
    if item.get("date") not in (None, ""):
        return ("date", str(item["date"]))
    if item.get("mac") not in (None, ""):
        return ("mac", str(item["mac"]).strip().lower())
    return _canonical(item)


def _count_records(value):
    if isinstance(value, list):
        return len(value) + sum(_count_records(item) for item in value)
    if isinstance(value, dict):
        return sum(_count_records(item) for item in value.values())
    return 0


def _merge_values(local, incoming, stats=None):
    """Recursive merge with stable record identity; local values win conflicts."""
    stats = stats if stats is not None else {}
    stats.setdefault("records_added", 0)
    stats.setdefault("duplicates_skipped", 0)
    stats.setdefault("conflicts_preserved", 0)
    if isinstance(local, dict) and isinstance(incoming, dict):
        result = dict(local)
        for key, value in incoming.items():
            if key in result:
                result[key] = _merge_values(result[key], value, stats)
            else:
                result[key] = value
                stats["records_added"] += _count_records(value)
        return result
    if isinstance(local, list) and isinstance(incoming, list):
        result = list(local)
        seen = {_list_identity(item) for item in result}
        for item in incoming:
            marker = _list_identity(item)
            if marker not in seen:
                result.append(item)
                seen.add(marker)
                stats["records_added"] += 1
            else:
                stats["duplicates_skipped"] += 1
        return result
    if local != incoming:
        stats["conflicts_preserved"] += 1
    return local


def _migrate_archive_payloads(schema_version, payloads):
    """Schema migration dispatcher. Add a (version -> migration) step when schema advances."""
    version = int(schema_version)
    migrated = dict(payloads)
    while version < SCHEMA_VERSION:
        migration = SCHEMA_MIGRATIONS.get(version)
        if migration is None:
            raise ValueError(f"Tidak ada migrasi backup dari schema {version} ke {version + 1}.")
        migrated = migration(migrated)
        version += 1
    return migrated


def _validate_json_file(name, value):
    expected = {
        "config.json": dict, "preferences.json": dict, "history.json": dict,
        "device.json": dict, "keylog.json": dict, "data_usage.json": dict,
        "wan_diagnostics.json": dict,
    }[name]
    if not isinstance(value, expected):
        raise ValueError(f"Format isi {name} tidak sesuai.")
    if name == "preferences.json":
        if set(value) - PORTABLE_PREFERENCE_KEYS:
            raise ValueError("preferences.json berisi preferensi yang tidak diizinkan.")
    if name == "wan_diagnostics.json":
        events = value.get("events")
        if value.get("schema_version") != 1 or not isinstance(events, list):
            raise ValueError("Skema wan_diagnostics.json tidak valid.")
        if len(events) > 2000 or any(not isinstance(event, dict) for event in events):
            raise ValueError("Riwayat WAN harus berisi maksimal 2.000 event berbentuk objek.")


class TktBackupManager:
    def __init__(self, data_dir, app_version=APP_VERSION):
        self.data_dir = Path(data_dir).expanduser().resolve()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.app_version = str(app_version)
        self.backup_root = self.data_dir / "backups"
        self.auto_dir = self.backup_root / "automatic"
        self.recovery_dir = self.backup_root / "recovery"
        self.state_file = self.auto_dir / "backup_state.json"
        self._lock = threading.RLock()
        self._progress_lock = threading.Lock()
        self._operation_progress = {"stage": "Siap", "percent": 0, "done": True, "error": None}
        self._pending_import = None
        self._last_error = None
        self._last_result = None
        self.event_logger = None

    def _log_event(self, operation, message, level="info", **details):
        """Emit safe structured diagnostics; never pass passwords or archive payloads."""
        callback = self.event_logger
        if callback:
            try:
                callback("backup", operation, message, level=level, **details)
            except Exception:
                pass

    def _set_progress(self, stage, percent, done=False, error=None):
        with self._progress_lock:
            self._operation_progress = {
                "stage": str(stage), "percent": max(0, min(100, int(percent))),
                "done": bool(done), "error": str(error)[:500] if error else None,
                "updated_at": _wib_now(),
            }

    def operation_status(self):
        with self._progress_lock:
            return dict(self._operation_progress)

    def source_paths(self):
        return {name: self.data_dir / name for name in (
            "config.json", "history.json", "device.json", "keylog.json",
            "data_usage.json", "wan_diagnostics.json",
        )}

    def _collect(self, categories=None):
        selected = set(categories or set(KNOWN_FILES.values()))
        self._set_progress("Membaca sumber data aktif", 15)
        payloads, missing = {}, []
        preference_source = {}
        paths = self.source_paths()
        for name, category in KNOWN_FILES.items():
            if category not in selected:
                continue
            if name == "preferences.json":
                continue
            path = paths.get(name)
            if path is None:
                continue
            value, status = _safe_json(path)
            if status == "missing":
                missing.append(name)
                continue
            value = _redact_sensitive(value)
            if name == "config.json":
                ui = value.get("ui_settings")
                if isinstance(ui, dict):
                    preference_source = {k: v for k, v in ui.items() if k in PORTABLE_PREFERENCE_KEYS}
                    value.pop("ui_settings", None)
            _validate_json_file(name, value)
            payloads[name] = _json_bytes(value)
        if "preferences" in selected:
            prefs = preference_source
            if "config.json" not in payloads:
                config_path = self.source_paths()["config.json"]
                config_value, config_status = _safe_json(config_path)
                if config_status == "present" and isinstance(config_value, dict):
                    ui = config_value.get("ui_settings", {})
                    prefs = {k: v for k, v in ui.items() if k in PORTABLE_PREFERENCE_KEYS} if isinstance(ui, dict) else {}
            if prefs:
                prefs = {k: v for k, v in prefs.items() if k in PORTABLE_PREFERENCE_KEYS}
                _validate_json_file("preferences.json", prefs)
                payloads["preferences.json"] = _json_bytes(prefs)
            else:
                missing.append("preferences.json")
        if not payloads:
            raise ValueError("Tidak ada data aplikasi yang tersedia untuk dibackup.")
        self._set_progress("Menyiapkan manifest dan checksum", 35)
        return payloads, missing

    def _build_zip(self, categories=None, author=None, description=""):
        payloads, missing = self._collect(categories)
        file_entries = {}
        for name, data in payloads.items():
            file_entries[name] = {"size": len(data), "sha256": _sha256(data), "category": KNOWN_FILES[name]}
        manifest = {
            "format": FORMAT_ID,
            "schema_version": SCHEMA_VERSION,
            "app_version": self.app_version,
            "source_platform": platform.system().lower() or "unknown",
            "exported_at": _wib_now(),
            "files": file_entries,
            "missing_optional_files": sorted(set(missing)),
            "portable_files": ["preferences.json", "history.json", "device.json", "keylog.json", "data_usage.json", "wan_diagnostics.json"],
            "device_specific_fields": {"config.json": ["router_ip", "router_ip_confirmed"]},
            "excluded_device_bound_secrets": ["router_password_protected (DPAPI)", "router_remember_password", "router_auto_login", "session_token", "cookie"],
            "encryption": {"enabled": False},
        }
        owner_account = (getpass.getuser() or "").strip()[:120] or "unknown"
        owner_name = str(author or owner_account).strip()[:120] or owner_account
        signature = None
        will_sign = os.name == "nt"
        signing_key = None
        signing_identity = None
        if will_sign:
            # The official publisher key is used only on its provisioned owner PC.
            # Other Windows users receive a distinct DPAPI-protected personal key.
            signing_key, signing_identity = get_default_signing_identity()
            self._log_event(
                "signing_identity_selected",
                "Signing identity berhasil dimuat dari secure storage.",
                level="success",
                identity_type=signing_identity.get("identity_type"),
                signer_name=signing_identity.get("display_name"),
                signer_fingerprint=signing_identity.get("fingerprint"),
            )
            if signing_identity.get("_descriptor_repaired"):
                self._log_event(
                    "personal_identity_descriptor_repaired",
                    "Metadata public identity personal dipulihkan dari private key DPAPI yang berhasil dibuka; private key tidak diubah.",
                    level="warning",
                    identity_type="personal",
                    signer_fingerprint=signing_identity.get("fingerprint"),
                )
            if signing_identity.get("_selection_warning"):
                self._log_event(
                    "official_key_mismatch_personal_fallback",
                    "Kunci lokal pada slot official tidak cocok dengan fingerprint publisher; backup memakai identitas personal terpisah. File lama dipertahankan untuk diagnosis.",
                    level="warning",
                    identity_type=signing_identity.get("identity_type"),
                    signer_fingerprint=signing_identity.get("fingerprint"),
                    reason=signing_identity.get("_selection_warning"),
                )
        signer_name = (signing_identity or {}).get("display_name") or owner_name
        archive_id = "TKT-" + secrets.token_hex(12).upper()
        canonical = canonical_metadata(
            title="IRA ZTE Live Signal Charts Backup",
            subject=str(description or "Configuration and monitoring data backup").strip()[:1000],
            author=owner_name,
            owner=owner_account,
            created=manifest["exported_at"],
            modified=manifest["exported_at"],
            keywords=["TKT", "Backup", "IRA ZTE Live Signal Charts"],
            copyright=f"Copyright (c) {signer_name}" if will_sign else "Backup created by application user",
            archive_id=archive_id,
            signature={"status": "present" if will_sign else "unsigned",
                       "algorithm": "Ed25519" if will_sign else None},
            trust={"status": "unknown" if will_sign else "not_applicable",
                   "reason": "Signer trust is evaluated separately from signature validity."},
        )
        metadata = {
            **canonical,
            # Backward-compatible v1 aliases retained for existing importers.
            "app_name": "IRA ZTE Live Signal Charts",
            "product": "IRA ZTE Live Signal Charts",
            "created_at": canonical["created"],
            "modified_at": canonical["modified"],
            "record_counts": self._record_counts(payloads),
            "owner_legacy": {"name": owner_name, "account": owner_account, "scope": "local-user"},
            "description": canonical["subject"],
            "property_schema": "org.thekingtermux.artifact-metadata/v1",
        }
        if will_sign:
            metadata["signer"] = {
                "display_name": signing_identity["display_name"],
                "identity_type": signing_identity["identity_type"],
                "fingerprint": signing_identity["fingerprint"],
                "algorithm": "Ed25519",
            }
            signature = create_signature(metadata, manifest, signing_key)
            self._log_event(
                "archive_signature_created",
                "Signature Ed25519 backup berhasil dibuat.",
                level="success",
                identity_type=signing_identity.get("identity_type"),
                signer_fingerprint=signing_identity.get("fingerprint"),
                algorithm="Ed25519",
            )
        with tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024) as spool:
            with zipfile.ZipFile(spool, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
                # Explorer's native property handler reads this first uncompressed
                # local-file member without extracting the archive. Never put secrets here.
                metadata_info = zipfile.ZipInfo("metadata.json")
                metadata_info.compress_type = zipfile.ZIP_STORED
                metadata_info.external_attr = 0o600 << 16
                archive.writestr(metadata_info, _json_bytes(metadata))
                archive.writestr("manifest.json", _json_bytes(manifest))
                if signature is not None:
                    archive.writestr("signature.json", _json_bytes(signature))
                for name, data in payloads.items():
                    archive.writestr(name, data)
            spool.seek(0)
            raw = spool.read(MAX_ARCHIVE_BYTES + 1)
        if len(raw) > MAX_ARCHIVE_BYTES:
            raise ValueError("Ukuran backup melebihi batas 64 MB.")
        self._set_progress("Arsip ZIP selesai dibuat", 65)
        return raw

    @staticmethod
    def _record_counts(payloads):
        counts = {}
        for name, raw in payloads.items():
            try:
                value = json.loads(raw.decode("utf-8"))
                if isinstance(value, list):
                    counts[name] = len(value)
                elif isinstance(value, dict):
                    counts[name] = sum(len(v) for v in value.values() if isinstance(v, list))
            except Exception:
                counts[name] = 0
        return counts

    @staticmethod
    def _encrypt(raw, password):
        if not isinstance(password, str) or len(password) < 10:
            raise ValueError("Password Encrypted Backup minimal 10 karakter.")
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except Exception as exc:
            raise RuntimeError("Modul cryptography belum tersedia; Encrypted Backup tidak dapat digunakan.") from exc
        salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
        from hashlib import pbkdf2_hmac
        key = pbkdf2_hmac("sha256", password.encode("utf-8"), salt, KDF_ITERATIONS, dklen=32)
        # Only non-secret canonical fields are exposed. The entire header, including
        # public_metadata, is authenticated as AES-GCM associated data.
        from io import BytesIO
        source_buffer = BytesIO(raw)
        with zipfile.ZipFile(source_buffer, "r") as source:
            metadata = json.loads(source.read("metadata.json").decode("utf-8"))
        header = {
            "algorithm": "AES-256-GCM",
            "kdf": "PBKDF2-HMAC-SHA256",
            "iterations": KDF_ITERATIONS,
            "salt": salt.hex(),
            "nonce": nonce.hex(),
            "public_metadata": _public_metadata(metadata),
        }
        # The manifest carries only encryption parameters; public metadata stays in
        # the authenticated envelope header and is cross-checked after decryption.
        manifest_header = {key: value for key, value in header.items() if key != "public_metadata"}
        rewritten = BytesIO()
        with zipfile.ZipFile(BytesIO(raw), "r") as source, zipfile.ZipFile(rewritten, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as target:
            for info in source.infolist():
                data = source.read(info.filename)
                if info.filename == "manifest.json":
                    manifest = json.loads(data.decode("utf-8"))
                    manifest["encryption"] = {"enabled": True, **manifest_header}
                    data = _json_bytes(manifest)
                target.writestr(info.filename, data)
        raw = rewritten.getvalue()
        if len(raw) > MAX_ARCHIVE_BYTES:
            raise ValueError("Ukuran backup terenkripsi melebihi batas 64 MB.")
        header_bytes = _json_bytes(header)
        ciphertext = AESGCM(key).encrypt(nonce, raw, ENCRYPTED_MAGIC + header_bytes)
        return ENCRYPTED_MAGIC + len(header_bytes).to_bytes(4, "big") + header_bytes + ciphertext

    @staticmethod
    def _decrypt(raw, password):
        if not raw.startswith(ENCRYPTED_MAGIC):
            return raw, False, None
        if not password:
            raise ValueError("Backup terenkripsi. Masukkan password backup.")
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            from hashlib import pbkdf2_hmac
            offset = len(ENCRYPTED_MAGIC)
            header_len = int.from_bytes(raw[offset:offset + 4], "big")
            if header_len <= 0 or header_len > 4096:
                raise ValueError("Header enkripsi backup tidak valid.")
            header_bytes = raw[offset + 4:offset + 4 + header_len]
            header = json.loads(header_bytes.decode("utf-8"))
            if header.get("algorithm") != "AES-256-GCM" or header.get("kdf") != "PBKDF2-HMAC-SHA256":
                raise ValueError("Algoritma backup tidak didukung.")
            iterations = int(header.get("iterations", 0))
            if not 100_000 <= iterations <= 2_000_000:
                raise ValueError("Parameter KDF backup tidak aman atau tidak didukung.")
            salt, nonce = bytes.fromhex(header["salt"]), bytes.fromhex(header["nonce"])
            if len(salt) != 16 or len(nonce) != 12:
                raise ValueError("Parameter salt/nonce backup tidak valid.")
            key = pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, dklen=32)
            cipher = raw[offset + 4 + header_len:]
            plain = AESGCM(key).decrypt(nonce, cipher, ENCRYPTED_MAGIC + header_bytes)
            return plain, True, header
        except (ModuleNotFoundError, ImportError) as exc:
            raise RuntimeError("Modul cryptography belum tersedia untuk membuka Encrypted Backup.") from exc
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError("Password salah atau autentikasi Encrypted Backup gagal.") from exc

    def export(self, destination, categories=None, password=None, author=None, description=""):
        with self._lock:
            try:
                selected = sorted(set(categories or set(KNOWN_FILES.values())))
                self._log_event("export_started", "Ekspor backup dimulai.", categories=selected,
                                encrypted=bool(password), destination_extension=".tkt")
                self._set_progress("Memulai ekspor backup", 5)
                raw = self._build_zip(categories, author=author, description=description)
                if password:
                    self._set_progress("Mengenkripsi arsip AES-256-GCM", 75)
                    raw = self._encrypt(raw, password)
                destination = Path(destination).expanduser().resolve()
                if destination.suffix.lower() != ".tkt":
                    destination = destination.with_suffix(".tkt")
                destination.parent.mkdir(parents=True, exist_ok=True)
                self._set_progress("Menulis file backup", 85)
                _atomic_write(destination, raw)
                self._set_progress("Memverifikasi checksum dan isi arsip", 95)
                preview = self.inspect(destination, password=password)
                self._set_progress("Backup selesai dan terverifikasi", 100, done=True)
                self._log_event("export_succeeded", "Backup berhasil dibuat dan diverifikasi.",
                                level="success", categories=selected, encrypted=bool(password),
                                size_bytes=destination.stat().st_size, file_count=len(preview.get("files", [])))
                return {"success": True, "path": str(destination), "size_bytes": destination.stat().st_size, "preview": preview}
            except Exception as exc:
                self._set_progress("Ekspor backup gagal", 0, done=True, error=f"{type(exc).__name__}: {exc}")
                self._log_event("export_failed", f"{type(exc).__name__}: {exc}", level="error",
                                encrypted=bool(password), categories=sorted(set(categories or set(KNOWN_FILES.values()))))
                raise

    def _read_archive(self, path, password=None):
        path = Path(path).expanduser().resolve()
        if path.suffix.lower() != ".tkt" or not path.is_file():
            raise ValueError("Pilih file backup berekstensi .tkt yang tersedia.")
        if path.stat().st_size > MAX_ARCHIVE_BYTES + 1024 * 1024:
            raise ValueError("File backup melebihi batas ukuran.")
        raw = path.read_bytes()
        plain, encrypted, encryption_header = self._decrypt(raw, password)
        if len(plain) > MAX_ARCHIVE_BYTES:
            raise ValueError("Isi backup melebihi batas ukuran 64 MB.")
        try:
            from io import BytesIO
            archive = zipfile.ZipFile(BytesIO(plain), "r")
        except Exception as exc:
            raise ValueError("Kontainer ZIP backup rusak atau tidak valid.") from exc
        with archive:
            infos = archive.infolist()
            if len(infos) > MAX_ENTRIES:
                raise ValueError("Backup memiliki terlalu banyak entri.")
            names = [info.filename for info in infos]
            if len(names) != len(set(names)):
                raise ValueError("Backup memiliki nama file duplikat.")
            allowed = {"manifest.json", "metadata.json", "signature.json"} | set(KNOWN_FILES)
            payloads = {}
            total = 0
            for info in infos:
                pure = PurePosixPath(info.filename)
                if pure.is_absolute() or ".." in pure.parts or len(pure.parts) != 1 or "\\" in info.filename:
                    raise ValueError("Path berbahaya ditemukan di dalam backup.")
                if info.filename not in allowed:
                    raise ValueError(f"File tidak dikenal di dalam backup: {info.filename}")
                import stat
                entry_limit = 5 * 1024 * 1024 if info.filename == "wan_diagnostics.json" else MAX_FILE_BYTES
                if info.is_dir() or stat.S_ISLNK(info.external_attr >> 16) or info.file_size > entry_limit:
                    raise ValueError("Ukuran atau struktur file backup tidak diizinkan.")
                total += info.file_size
                if total > MAX_ARCHIVE_BYTES:
                    raise ValueError("Total hasil ekstraksi melebihi batas.")
                if info.compress_size == 0 and info.file_size > 0:
                    raise ValueError("Rasio kompresi backup tidak valid.")
                if info.compress_size and info.file_size / info.compress_size > 200:
                    raise ValueError("Rasio kompresi terlalu tinggi; backup ditolak.")
                payloads[info.filename] = archive.read(info)
        manifest = payloads.get("manifest.json")
        if not manifest:
            raise ValueError("manifest.json tidak ditemukan.")
        try:
            manifest = json.loads(manifest.decode("utf-8"))
        except Exception as exc:
            raise ValueError("manifest.json rusak.") from exc
        if not isinstance(manifest, dict):
            raise ValueError("Root manifest.json harus berupa objek.")
        metadata_raw = payloads.get("metadata.json")
        if not metadata_raw:
            raise ValueError("metadata.json tidak ditemukan.")
        try:
            metadata = json.loads(metadata_raw.decode("utf-8"))
        except Exception as exc:
            raise ValueError("metadata.json rusak.") from exc
        if not isinstance(metadata, dict) or metadata.get("app_name") != "IRA ZTE Live Signal Charts":
            raise ValueError("metadata.json tidak valid.")
        for field, limit in (("author", 120), ("description", 1000), ("archive_id", 80)):
            value = metadata.get(field, "")
            if not isinstance(value, str) or len(value) > limit:
                raise ValueError(f"Metadata {field} tidak valid.")
        if manifest.get("format") != FORMAT_ID:
            raise ValueError("Format backup bukan IRA ZTE Live Signal Charts.")
        schema = int(manifest.get("schema_version", 0))
        if schema > SCHEMA_VERSION or schema < 1:
            raise ValueError(f"Versi schema backup {schema} tidak didukung.")
        files = manifest.get("files")
        if not isinstance(files, dict) or not files:
            raise ValueError("Daftar file manifest tidak valid.")
        if set(files) - set(KNOWN_FILES):
            raise ValueError("Manifest memuat file yang tidak dikenal.")
        if encrypted and isinstance(encryption_header, dict) and "public_metadata" in encryption_header:
            if _canonical(encryption_header["public_metadata"]) != _canonical(_public_metadata(metadata)):
                raise ValueError("Public metadata header does not match the authenticated archive metadata.")
        if encrypted:
            encryption = manifest.get("encryption", {})
            if (not isinstance(encryption, dict) or encryption.get("enabled") is not True
                    or not isinstance(encryption_header, dict)
                    or any(encryption.get(key) != encryption_header.get(key)
                           for key in ("algorithm", "kdf", "iterations", "salt", "nonce"))):
                raise ValueError("Metadata enkripsi pada manifest tidak cocok dengan envelope.")
        elif manifest.get("encryption", {}).get("enabled") is True:
            raise ValueError("Manifest menyatakan terenkripsi tetapi file tidak memakai envelope enkripsi.")
        for name, entry in files.items():
            if not isinstance(entry, dict) or entry.get("category") != KNOWN_FILES[name]:
                raise ValueError(f"Metadata file {name} pada manifest tidak valid.")
            data = payloads.get(name)
            if data is None:
                raise ValueError(f"File {name} yang tercantum di manifest hilang.")
            if len(data) != int(entry.get("size", -1)) or _sha256(data) != entry.get("sha256"):
                raise ValueError(f"Checksum atau ukuran {name} tidak cocok.")
            try:
                value = json.loads(data.decode("utf-8"))
            except Exception as exc:
                raise ValueError(f"Isi {name} bukan JSON valid.") from exc
            if _redact_sensitive(value) != value:
                raise ValueError(f"{name} berisi kredensial atau material sesi yang tidak boleh dipulihkan.")
            _validate_json_file(name, value)
        if set(payloads) - {"manifest.json", "metadata.json", "signature.json"} != set(files):
            raise ValueError("Isi arsip dan daftar file manifest tidak cocok.")
        signature_status = {"status": "unsigned", "valid": False, "trusted": False,
                            "reason": "Archive legacy tidak memiliki signature."}
        signature_raw = payloads.get("signature.json")
        if signature_raw is not None:
            try:
                signature_data = json.loads(signature_raw.decode("utf-8"))
            except Exception as exc:
                raise ValueError("signature.json rusak.") from exc
            signature_status = verify_signature(metadata, manifest, signature_data, load_trusted_fingerprints(include_local_identity=True))
            if not signature_status.get("valid"):
                raise ValueError("Signature metadata .tkt tidak valid; arsip ditolak.")
        # Verify original bytes/checksums first; only then migrate validated schema payloads.
        payloads = _migrate_archive_payloads(schema, payloads)
        for name in files:
            migrated_data = payloads.get(name)
            if migrated_data is None:
                raise ValueError(f"Migrasi schema menghilangkan file wajib {name}.")
            migrated_value = json.loads(migrated_data.decode("utf-8"))
            if _redact_sensitive(migrated_value) != migrated_value:
                raise ValueError(f"{name} berisi kredensial atau material sesi yang tidak boleh dipulihkan.")
            _validate_json_file(name, migrated_value)
        return manifest, payloads, encrypted, signature_status, metadata

    def inspect(self, path, password=None):
        try:
            manifest, payloads, encrypted, signature_status, metadata = self._read_archive(path, password)
            result = {
            "valid": True,
            "encrypted": encrypted,
            "app_version": manifest.get("app_version", "unknown"),
            "source_platform": manifest.get("source_platform", "unknown"),
            "exported_at": manifest.get("exported_at"),
            "schema_version": manifest.get("schema_version"),
            "files": [{"name": name, "category": KNOWN_FILES[name], "size_bytes": len(payloads[name]),
                       "record_count": self._record_counts({name: payloads[name]}).get(name, 0)}
                      for name in manifest["files"]],
            "missing_optional_files": manifest.get("missing_optional_files", []),
            "size_bytes": Path(path).stat().st_size,
            "warnings": self._version_warnings(manifest.get("app_version", "unknown")),
            "signature": signature_status,
            "metadata": {
                "author": metadata.get("author", ""),
                "owner": metadata.get("owner", ""),
                "title": metadata.get("title", ""),
                "subject": metadata.get("subject", metadata.get("description", "")),
                "description": metadata.get("description", metadata.get("subject", "")),
                "created": metadata.get("created", metadata.get("created_at", manifest.get("exported_at"))),
                "modified": metadata.get("modified", metadata.get("modified_at", manifest.get("exported_at"))),
                "keywords": metadata.get("keywords", []),
                "copyright": metadata.get("copyright", ""),
                "archive_id": metadata.get("archive_id", ""),
                "signature_status": signature_status.get("status", "unknown"),
                "trust_status": ("not_applicable" if signature_status.get("status") == "unsigned" else
                                 "trusted" if signature_status.get("trusted") else
                                 "untrusted" if signature_status.get("valid") else "unknown"),
            },
            }
            self._log_event("archive_validated", "Arsip .tkt berhasil divalidasi.",
                            level="success", encrypted=encrypted,
                            schema_version=result["schema_version"], source_platform=result["source_platform"],
                            file_count=len(result["files"]), size_bytes=result["size_bytes"],
                            signature_status=signature_status.get("status", "unknown"),
                            signature_valid=bool(signature_status.get("valid")),
                            signature_trusted=bool(signature_status.get("trusted")),
                            signer_fingerprint=signature_status.get("signer_fingerprint"))
            return result
        except Exception as exc:
            self._log_event("archive_validation_failed", f"{type(exc).__name__}: {exc}",
                            level="error", encrypted=bool(password), file_extension=Path(path).suffix.lower())
            raise

    def _version_warnings(self, source_version):
        if source_version == self.app_version:
            return []
        return [f"Backup berasal dari versi {source_version}; aplikasi saat ini {self.app_version}. Data akan divalidasi sebelum diterapkan."]

    def restore(self, path, mode="merge", categories=None, password=None):
        if mode not in {"merge", "replace"}:
            raise ValueError("Mode restore harus Merge atau Replace.")
        selected = set(categories or set(KNOWN_FILES.values()))
        with self._exclusive_data_operation(), self._lock:
            self._log_event("restore_started", "Restore dimulai.", mode=mode, categories=sorted(selected),
                            encrypted=bool(password), source_extension=Path(path).suffix.lower())
            manifest, payloads, encrypted, signature_status, _metadata = self._read_archive(path, password)
            self._log_event("restore_signature_checked", "Status signature arsip diperiksa sebelum restore.",
                            level="success" if signature_status.get("valid") else "warning",
                            signature_status=signature_status.get("status", "unknown"),
                            signature_valid=bool(signature_status.get("valid")),
                            signature_trusted=bool(signature_status.get("trusted")),
                            signer_fingerprint=signature_status.get("signer_fingerprint"))
            available_categories = {KNOWN_FILES[name] for name in manifest.get("files", {}) if name in KNOWN_FILES}
            skipped_categories = sorted(selected - available_categories)
            merge_stats = {"records_added": 0, "duplicates_skipped": 0, "conflicts_preserved": 0}
            incoming = {}
            for name, raw in payloads.items():
                if name not in KNOWN_FILES or KNOWN_FILES[name] not in selected:
                    continue
                value = json.loads(raw.decode("utf-8"))
                incoming[name] = value
            if "preferences.json" in incoming:
                preference_data = incoming.pop("preferences.json")
                if "config.json" not in incoming:
                    local_config, _ = _safe_json(self.source_paths()["config.json"])
                    incoming["config.json"] = local_config if isinstance(local_config, dict) else {}
                config_value = incoming["config.json"]
                current_preferences = config_value.get("ui_settings", {}) if isinstance(config_value.get("ui_settings"), dict) else {}
                if mode == "merge":
                    config_value["ui_settings"] = _merge_values(current_preferences, preference_data, merge_stats)
                else:
                    config_value["ui_settings"] = preference_data
            if not incoming:
                raise ValueError("Tidak ada kategori terpilih yang tersedia di backup.")
            paths = self.source_paths()
            staged = {}
            for name, value in incoming.items():
                target = paths.get(name)
                if target is None:
                    continue
                local, status = _safe_json(target)
                if name == "config.json":
                    local = local if isinstance(local, dict) else {}
                    value = dict(value)
                    # Router address and OS-bound protected credentials always remain local.
                    preserve_keys = ["router_ip", "router_ip_confirmed", "router_password_protected",
                                     "router_remember_password", "router_auto_login"]
                    if "preferences" not in available_categories:
                        preserve_keys.append("ui_settings")
                    for key in preserve_keys:
                        if key in local:
                            value[key] = local[key]
                        else:
                            value.pop(key, None)
                    if mode == "merge":
                        value = _merge_values(local, value, merge_stats)
                        value["router_ip"] = local.get("router_ip", value.get("router_ip"))
                elif mode == "merge" and status == "present":
                    value = _merge_values(local, value, merge_stats)
                _validate_json_file(name, value)
                staged[name] = _json_bytes(value)
            if not staged:
                raise ValueError("Tidak ada file data yang dapat dipulihkan.")
            if mode == "replace":
                self.recovery_dir.mkdir(parents=True, exist_ok=True)
                recovery_stamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S") + "-" + _timezone_label(datetime.now().astimezone()) + f"-{time.time_ns() % 1_000_000_000:09d}"
                recovery = self.recovery_dir / f"pre-restore-{recovery_stamp}.tkt"
                self.export(recovery, categories=set(KNOWN_FILES.values()))
            before = {name: (paths[name].read_bytes() if paths[name].is_file() else None) for name in staged}
            applied = []
            try:
                for name, data in staged.items():
                    _atomic_write(paths[name], data)
                    applied.append(name)
            except Exception as original_error:
                rollback_errors = []
                for name in reversed(applied):
                    previous = before[name]
                    try:
                        if previous is None:
                            paths[name].unlink(missing_ok=True)
                        else:
                            _atomic_write(paths[name], previous)
                    except Exception as rollback_error:
                        rollback_errors.append(f"{name}: {type(rollback_error).__name__}: {rollback_error}")
                if rollback_errors:
                    self._log_event("rollback_failed", "Restore gagal dan rollback tidak sepenuhnya berhasil.",
                                    level="error", applied_files=applied, rollback_errors=rollback_errors)
                    raise RuntimeError(
                        "Restore gagal dan rollback tidak sepenuhnya berhasil: " + "; ".join(rollback_errors)
                    ) from original_error
                self._log_event("restore_rolled_back", f"Restore gagal; {len(applied)} file dikembalikan ke kondisi sebelumnya.",
                                level="warning", applied_files=applied, error_type=type(original_error).__name__)
                raise
            summary = {
                "files_written": len(applied),
                "files_updated": len(applied) if mode == "merge" else 0,
                "files_skipped_missing_from_backup": len(skipped_categories),
                "skipped_categories": skipped_categories,
                "records_added": merge_stats["records_added"] if mode == "merge" else _count_records(incoming),
                "duplicates_skipped": merge_stats["duplicates_skipped"] if mode == "merge" else 0,
                "conflicts_preserved_local": merge_stats["conflicts_preserved"] if mode == "merge" else 0,
                "files_replaced": len(applied) if mode == "replace" else 0,
                "failed": 0,
            }
            self._log_event("restore_succeeded", "Restore berhasil diterapkan.",
                            level="success", mode=mode, categories=sorted(selected),
                            restored_files=sorted(applied), summary=summary, encrypted=encrypted,
                            signature_status=signature_status.get("status", "unknown"),
                            signature_valid=bool(signature_status.get("valid")),
                            signature_trusted=bool(signature_status.get("trusted")),
                            signer_fingerprint=signature_status.get("signer_fingerprint"),
                            recovery_backup_created=bool(mode == "replace"))
            return {"success": True, "mode": mode, "restored_files": sorted(applied),
                    "summary": summary, "preserved_device_settings": True, "encrypted": encrypted,
                    "recovery_backup": str(recovery) if mode == "replace" else None}

    @contextmanager
    def _exclusive_data_operation(self):
        lock = self._auto_lock()
        if lock is None:
            raise RuntimeError("Backup otomatis sedang berjalan. Coba lagi setelah proses tersebut selesai.")
        try:
            yield
        finally:
            try:
                lock.unlink(missing_ok=True)
            except OSError:
                pass

    def _read_state(self):
        try:
            data = json.loads(self.state_file.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _write_state(self, **changes):
        state = self._read_state()
        state.update(changes)
        state["updated_at"] = _wib_now()
        _atomic_write(self.state_file, _json_bytes(state))
        return state

    def _auto_lock(self):
        self.auto_dir.mkdir(parents=True, exist_ok=True)
        lock = self.auto_dir / ".backup.lock"
        try:
            fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode("ascii"))
            os.close(fd)
            return lock
        except FileExistsError:
            try:
                owner_pid = int(lock.read_text(encoding="ascii").strip())
                owner_alive = _pid_is_alive(owner_pid)
                if not owner_alive or time.time() - lock.stat().st_mtime > 6 * 3600:
                    lock.unlink(missing_ok=True)
                    return self._auto_lock()
            except (OSError, ValueError):
                try:
                    if time.time() - lock.stat().st_mtime > 6 * 3600:
                        lock.unlink(missing_ok=True)
                        return self._auto_lock()
                except OSError:
                    pass
            return None

    def run_auto_backup(self, force=False):
        lock = self._auto_lock()
        if lock is None:
            self._log_event("auto_backup_skipped_locked", "Backup otomatis dilewati karena proses lain sedang berjalan.",
                            level="warning")
            return {"success": False, "skipped": True, "error": "Backup otomatis lain sedang berjalan."}
        try:
            state = self._read_state()
            last = state.get("last_success_epoch", 0)
            if not force and isinstance(last, (int, float)) and time.time() - last < 24 * 3600:
                remaining_seconds = max(0, int(24 * 3600 - (time.time() - last)))
                self._log_event("auto_backup_skipped_interval", "Backup otomatis belum jatuh tempo.",
                                last_backup=state.get("last_backup"),
                                interval_hours=24, remaining_seconds=remaining_seconds)
                return {"success": True, "skipped": True,
                        "reason": "Backup otomatis berikutnya dijadwalkan 24 jam setelah backup terakhir.",
                        "last_backup": state.get("last_backup"), "remaining_seconds": remaining_seconds}
            local_now_dt = datetime.now().astimezone()
            stamp = local_now_dt.strftime("%Y%m%d-%H%M%S") + "-" + _timezone_label(local_now_dt) + f"-{time.time_ns() % 1_000_000_000:09d}"
            target = self.auto_dir / f"IRA-ZTE-Auto-{stamp}.tkt"
            result = self.export(target)
            verified = self.inspect(target)
            if not verified.get("valid"):
                raise ValueError("Verifikasi backup otomatis gagal.")
            candidates = list(self.auto_dir.glob("IRA-ZTE-Auto-*.tkt"))
            valid_count = 0
            for candidate in candidates:
                try:
                    self.inspect(candidate)
                    valid_count += 1
                except Exception:
                    # Corrupt automatic archives are still part of the managed
                    # retention set and must not accumulate forever.
                    continue
            candidates.sort(key=lambda p: (p.stat().st_mtime_ns, p.name), reverse=True)
            retention_errors = []
            for old in candidates[7:]:
                try:
                    old.unlink()
                except OSError as exc:
                    retention_errors.append(f"{old.name}: {type(exc).__name__}: {exc}")
            retained_count = sum(1 for _ in self.auto_dir.glob("IRA-ZTE-Auto-*.tkt"))
            valid_count = 0
            for candidate in self.auto_dir.glob("IRA-ZTE-Auto-*.tkt"):
                try:
                    self.inspect(candidate)
                    valid_count += 1
                except Exception:
                    continue
            retention_error = "; ".join(retention_errors)[:500] if retention_errors else None
            self._write_state(last_success_epoch=time.time(), last_backup=target.name,
                              last_backup_at=_wib_now(), retained_count=retained_count,
                              valid_count=valid_count, last_error=None, retention_error=retention_error)
            self._log_event("auto_backup_succeeded", "Backup otomatis berhasil dan diverifikasi.",
                            level="success", size_bytes=target.stat().st_size,
                            retained_count=retained_count, valid_count=valid_count,
                            retention_deleted=max(0, len(candidates) - retained_count),
                            retention_error=retention_error)
            return {"success": True, "path": str(target), "retained_count": retained_count,
                    "valid_count": valid_count, "retention_error": retention_error}
        except Exception as exc:
            self._last_error = f"{type(exc).__name__}: {exc}"
            self._write_state(last_error=self._last_error)
            self._log_event("auto_backup_failed", self._last_error, level="error")
            return {"success": False, "error": self._last_error}
        finally:
            try:
                lock.unlink(missing_ok=True)
            except OSError:
                pass

    def ensure_windows_task(self):
        if os.name != "nt":
            return {"success": False, "supported": False, "error": "Penjadwalan otomatis desktop hanya tersedia di Windows."}
        try:
            # Keep scheduled actions stable when a Portable EXE is moved.
            # Refresh this per-user launcher on each normal app start.
            if getattr(sys, "frozen", False):
                executable = self.data_dir.__class__(sys.executable).expanduser().resolve()
                if not executable.is_file():
                    self._log_event("scheduler_executable_missing",
                                    "Portable EXE tidak ditemukan; jadwal backup tidak diubah.",
                                    level="error", executable_path=str(executable))
                    return {"success": False, "supported": True,
                            "error": f"Portable EXE tidak ditemukan: {executable}"}
                launch_args = [str(executable), "--auto-backup"]
            else:
                executable = Path(sys.executable).expanduser().resolve()
                script = self.data_dir.__class__(sys.argv[0]).expanduser().resolve()
                missing = [str(path) for path in (executable, script) if not path.is_file()]
                if missing:
                    self._log_event("scheduler_launcher_target_missing",
                                    "Interpreter atau script backup tidak ditemukan; jadwal tidak diubah.",
                                    level="error", missing_paths=missing)
                    return {"success": False, "supported": True,
                            "error": "Interpreter/script backup tidak ditemukan: " + "; ".join(missing)}
                launch_args = [str(executable), str(script), "--auto-backup"]

            launcher_path = self.data_dir / "auto_backup_launcher.cmd"
            launcher_path.parent.mkdir(parents=True, exist_ok=True)
            launch_command = subprocess.list2cmdline(launch_args)
            launcher_content = (
                "@echo off\\r\\n"
                "setlocal\\r\\n"
                f'if not exist "{executable}" exit /b 2\\r\\n'
                f'start "" /wait {launch_command}\\r\\n'
                "exit /b %errorlevel%\\r\\n"
            )
            _atomic_write(launcher_path, launcher_content.encode("utf-8"))
            command_processor = os.environ.get("COMSPEC") or str(
                self.data_dir.__class__(os.environ.get("WINDIR", r"C:\\Windows")) / "System32" / "cmd.exe"
            )
            command = f'"{command_processor}" /d /s /c ""{launcher_path}""'
            self._log_event("scheduler_launcher_prepared",
                            "Launcher auto-backup diperbarui ke lokasi executable saat ini.",
                            level="success", executable_path=str(executable),
                            launcher_path=str(launcher_path), frozen=bool(getattr(sys, "frozen", False)))

            # Preserve the 24-hour task and existing HKCU Run catch-up.
            args = ["schtasks", "/Create", "/SC", "DAILY", "/MO", "1", "/ST", "00:00",
                    "/TN", TASK_NAME, "/TR", command, "/F", "/RL", "LIMITED", "/IT"]
            result = subprocess.run(
                args, capture_output=True, text=True, timeout=20,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            registered = []
            failures = []
            if result.returncode == 0:
                registered.append("jadwal harian setiap 24 jam")
            else:
                message = (result.stderr or result.stdout or "Task Scheduler menolak jadwal harian.").strip()
                failures.append(f"jadwal harian setiap 24 jam: {message[:300]}")
                self._log_event("scheduler_registration_failed", message[:400],
                                level="warning", task_label="jadwal harian setiap 24 jam",
                                return_code=result.returncode)

            try:
                import winreg
                run_key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
                with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, run_key_path, 0,
                                        winreg.KEY_SET_VALUE) as run_key:
                    winreg.SetValueEx(run_key, "IRA ZTE Live Signal Charts Auto Backup", 0,
                                      winreg.REG_SZ, command)
                fallback = True
                self._log_event("scheduler_logon_fallback_registered",
                                "Catch-up backup saat login didaftarkan melalui HKCU Run tanpa UAC.",
                                level="success", registered_triggers=registered,
                                failed_triggers=failures)
            except Exception as fallback_error:
                fallback = False
                self._log_event("scheduler_logon_fallback_failed",
                                f"{type(fallback_error).__name__}: {fallback_error}",
                                level="error", failed_triggers=failures)
                return {"success": False, "supported": True,
                        "error": "; ".join(failures)[:500] +
                                 f"; fallback login gagal: {type(fallback_error).__name__}: {fallback_error}"}

            self._log_event("scheduler_registered",
                            "Penjadwalan backup berhasil dikonfigurasi.",
                            level="success", triggers=registered,
                            logon_fallback=fallback)
            return {"success": True, "supported": True,
                    "schedule": ("Task Scheduler: " + ", ".join(registered) if registered else
                                 "Fallback login Windows (HKCU Run)") +
                                "; pemeriksaan backup berkala juga berjalan selama aplikasi terbuka."}
        except Exception as exc:
            self._log_event("scheduler_registration_error", f"{type(exc).__name__}: {exc}", level="error")
            return {"success": False, "supported": True, "error": f"{type(exc).__name__}: {exc}"}

    def status(self):
        state = self._read_state()
        files = []
        self.auto_dir.mkdir(parents=True, exist_ok=True)
        for path in sorted(self.auto_dir.glob("IRA-ZTE-Auto-*.tkt"), key=lambda p: p.stat().st_mtime, reverse=True):
            files.append({"name": path.name, "path": str(path), "size_bytes": path.stat().st_size,
                          "modified_at": datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(timespec="seconds")})
        task = {"success": False, "supported": os.name == "nt", "error": "Belum diperiksa."}
        if os.name == "nt":
            try:
                query_periodic = subprocess.run(["schtasks", "/Query", "/TN", TASK_NAME, "/FO", "LIST"],
                                                capture_output=True, text=True, timeout=10,
                                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                task_ok = query_periodic.returncode == 0
                errors = []
                if not task_ok:
                    errors.append((query_periodic.stderr or query_periodic.stdout or "Jadwal periodik belum tersedia.").strip())
                fallback_ok = False
                try:
                    import winreg
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                        r"Software\Microsoft\Windows\CurrentVersion\Run",
                                        0, winreg.KEY_READ) as run_key:
                        winreg.QueryValueEx(run_key, "IRA ZTE Live Signal Charts Auto Backup")
                    fallback_ok = True
                except OSError:
                    pass
                task = {"success": task_ok or fallback_ok, "supported": True,
                        "status": ("Terjadwal (harian + catch-up login)" if task_ok and fallback_ok else
                                   "Jadwal harian aktif; catch-up login belum tersedia" if task_ok else
                                   "Fallback login aktif; pemeriksaan berkala saat aplikasi terbuka" if fallback_ok else
                                   "Jadwal belum lengkap"),
                        "periodic": task_ok,
                        "logon_task": False,
                        "logon_fallback": fallback_ok,
                        "error": None if task_ok or fallback_ok else "; ".join(errors)[:400]}
            except Exception as exc:
                task = {"success": False, "supported": True, "error": str(exc)[:300]}
        last_epoch = state.get("last_success_epoch")
        next_epoch = last_epoch + 24 * 3600 if isinstance(last_epoch, (int, float)) and last_epoch > 0 else None
        return {"success": True, "last_backup": state.get("last_backup"),
                "last_backup_at": state.get("last_backup_at"), "next_due_epoch": next_epoch,
                "last_error": state.get("last_error"), "automatic_count": len(files),
                "automatic_backups": files, "automatic_directory": str(self.auto_dir),
                "task": task, "schedule_error": state.get("schedule_error"),
                "retention_error": state.get("retention_error"), "retention": 7}

    def delete_automatic(self):
        removed = 0
        with self._exclusive_data_operation():
            self.auto_dir.mkdir(parents=True, exist_ok=True)
            for path in self.auto_dir.glob("IRA-ZTE-Auto-*.tkt"):
                try:
                    path.unlink()
                    removed += 1
                except OSError:
                    continue
            self._write_state(last_success_epoch=0, last_backup=None, last_backup_at=None,
                              retained_count=0, last_error=None, retention_error=None)
        self._log_event("automatic_backups_deleted", "Backup otomatis dihapus atas permintaan pengguna.",
                        level="warning", deleted_count=removed)
        return {"success": True, "deleted": removed}
