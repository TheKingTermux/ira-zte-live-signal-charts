# TKT Backup Format Specification

Status: schema version 1. This document is the platform-neutral contract for Python/Windows and future Android implementations.

## 1. Container

- File extension: `.tkt`.
- Unencrypted backups are standard ZIP archives using UTF-8 entry names and DEFLATE compression.
- Every entry is stored at the archive root; directory entries are not permitted.
- Required entries: `manifest.json` and `metadata.json`.
- Data entries are optional when a source file is unavailable, and missing optional entries must be listed in `manifest.json`.
- Do not extract archive paths to disk. Validate entries and read their bytes directly.

## 2. Schema v1 manifest

All JSON is UTF-8. The manifest has this shape:

```json
{
  "format": "ira-zte-live-signal-charts-backup",
  "schema_version": 1,
  "app_version": "1.3-dev.9",
  "source_platform": "windows",
  "exported_at": "2026-12-30T10:00:00Z",
  "files": {
    "config.json": {
      "size": 123,
      "sha256": "lowercase-hex-sha256",
      "category": "configuration"
    },
    "history.json": {
      "size": 456,
      "sha256": "lowercase-hex-sha256",
      "category": "monitoring"
    }
  },
  "missing_optional_files": ["device.json"],
  "portable_files": [
    "preferences.json",
    "history.json",
    "device.json",
    "keylog.json",
    "data_usage.json",
    "wan_diagnostics.json"
  ],
  "device_specific_fields": {
    "config.json": ["router_ip", "router_ip_confirmed"]
  },
  "excluded_device_bound_secrets": [
    "router_password_protected (DPAPI)",
    "router_remember_password",
    "router_auto_login",
    "session_token",
    "cookie"
  ],
  "encryption": {
    "enabled": false
  }
}
```

The example is illustrative: each actual data file must have its real byte size and SHA-256 checksum. The manifest `files` map must exactly match the data entries in the ZIP. Do not include `manifest.json` or `metadata.json` in that map.

## 3. Data files and categories

| File | Category | Purpose |
|---|---|---|
| `config.json` | `configuration` | Portable configuration only; preserve router IP and confirmation state from the destination device on restore. |
| `preferences.json` | `preferences` | Portable UI preferences extracted from the active config's `ui_settings`; never duplicate them in the exported config payload. |
| `history.json` | `monitoring` | Signal, quality score, uptime, and related monitoring history. |
| `device.json` | `devices` | Connected-device records. |
| `keylog.json` | `events` | Restart and service event history. |
| `data_usage.json` | `data_usage` | Data usage history and counters. |
| `wan_diagnostics.json` | `wan_diagnostics` | Persistent WAN/tower/internet transitions, outage and recovery events, telemetry snapshots, and recovery auto-login outcomes. Schema version 1; maximum 2,000 events and 5 MiB. Secret-like fields are excluded. |

The `category` value in each manifest file entry must match this table. Missing source files are optional and must not cause a destination file to be cleared during restore. Older schema-v1 archives without `wan_diagnostics.json` remain valid and leave local WAN diagnostics untouched during restore.

## 4. metadata.json

Required JSON object:

- `app_name`: `IRA ZTE Live Signal Charts`.
- `created_at`: UTC ISO-8601 timestamp matching the export.
- `record_counts`: best-effort counts of arrays/records by data file.

## 5. Encrypted envelope

Encrypted backups use the same ZIP payload, encrypted as one authenticated blob. The outer `.tkt` file is:

1. ASCII magic bytes: `IRA-TKT-ENC1\n`.
2. Four-byte unsigned big-endian JSON header length.
3. UTF-8 JSON header bytes.
4. AES-GCM ciphertext followed by the 16-byte authentication tag.

Header fields:

- `algorithm`: `AES-256-GCM`.
- `kdf`: `PBKDF2-HMAC-SHA256`.
- `iterations`: 600000 for schema v1 writer.
- `salt`: 16 random bytes encoded as lowercase hex.
- `nonce`: 12 random bytes encoded as lowercase hex.

Derive a 32-byte key with PBKDF2-HMAC-SHA256 from the user password and the header salt. AES-GCM associated data is the exact magic bytes concatenated with the exact header JSON bytes. The same encryption metadata must also appear in `manifest.json` under `encryption` with `enabled: true`. The outer header and manifest must agree.

Readers must reject KDF iteration counts outside 100000–2000000, malformed salt/nonce lengths, unsupported algorithms, and failed authentication before attempting restore. Passwords are never written to the archive or logs. The application currently requires passwords of at least 10 characters.

## 6. Validation and safety limits

Schema v1 reader limits:

- Maximum decrypted ZIP payload: 64 MiB.
- Maximum individual entry: 16 MiB.
- Maximum number of ZIP entries: 17.
- Maximum total uncompressed size: 64 MiB.
- Reject duplicate names, unknown entries, directories, symbolic links, absolute paths, parent traversal, backslash paths, and compression ratios above 200:1.
- Validate manifest format/schema, metadata, every file's byte size, SHA-256, JSON root type, category, and secret-field denylist before restore.
- Never write or extract an archive entry before the complete archive validates.

## 7. Merge and Replace semantics

- Merge is recursive. Local scalar values win conflicts. Lists are deduplicated using stable identity in this order: `id`, `event_id`, `timestamp + type/event`, `day`, `date`, `mac`; otherwise canonical JSON identity is used.
- Replace affects only selected categories. Create and verify a local recovery backup before changing any destination file.
- Stage all new JSON bytes first, then atomically replace files. If any write fails, restore the pre-restore snapshots; report a rollback failure explicitly.
- Preserve destination router IP, router confirmation state, and DPAPI/Keystore-bound credentials. Never import session tokens or credential ciphertext.
- A file absent from the backup is not an instruction to delete or empty the destination file.

## 8. Schema migration

The reader must reject unsupported future schema versions. When a future writer increments `schema_version`, add an explicit migration function for each prior version and run it only after verifying the original archive checksums. Migrations must be deterministic and must not overwrite device-specific destination settings.

## 9. Platform status

Schema v1 and the Windows Python/EXE reader/writer are implemented in PR #65. Android implementation and Windows↔Android interoperability tests are intentionally deferred; they must follow this document without changing the runtime storage format.
