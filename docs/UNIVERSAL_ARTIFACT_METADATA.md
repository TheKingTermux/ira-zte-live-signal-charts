# Universal Artifact Metadata Standard

Status: draft v1.0. This contract is shared by every first-party application, script, package, backup, and release artifact.

## Canonical fields

Every artifact adapter MUST expose these fields using the same names and meanings:

| Canonical field | Meaning |
|---|---|
| author | Identity that created or published the artifact |
| owner | Account or organization that owns the artifact |
| title | Human-readable artifact title |
| subject | Short purpose/description |
| created | UTC RFC 3339 timestamp of initial creation |
| modified | UTC RFC 3339 timestamp of last content modification |
| keywords | Array of searchable keywords |
| copyright | Rights notice |
| archive_id | Stable unique identifier for this exact artifact |
| signature.status | unsigned, valid, invalid, or unsupported |
| signature.algorithm | Signature algorithm, or null |
| signature.signer | Publisher identity/fingerprint, or null |
| trust.status | trusted, untrusted, unknown, or not_applicable |
| trust.authority | Trust anchor used for the decision, or null |

The canonical JSON representation uses schema `org.thekingtermux.artifact-metadata`, version 1.

## Canonical JSON example

```json
{
  "schema": "org.thekingtermux.artifact-metadata",
  "schema_version": 1,
  "author": "TheKingTermux",
  "owner": "TheKingTermux",
  "title": "IRA ZTE Live Signal Charts",
  "subject": "Application release",
  "created": "2026-12-31T00:00:00Z",
  "modified": "2026-12-31T00:00:00Z",
  "keywords": ["IRA", "ZTE", "network-monitoring"],
  "copyright": "Copyright (c) TheKingTermux",
  "archive_id": "UUID",
  "signature": {
    "status": "valid",
    "algorithm": "Ed25519",
    "signer": "sha256:...",
    "verified_at": "2026-12-31T00:00:00Z"
  },
  "trust": {
    "status": "untrusted",
    "authority": null,
    "reason": "Signer is cryptographically valid but is not in the trusted publisher store."
  }
}
```

## Security semantics

- Signature validity and publisher trust are independent decisions.
- A valid signature proves that the signed bytes match the signature; it does not prove who controls the key.
- Trust is granted only when the signer chains to an OS trust anchor or matches an independently provisioned/pinned publisher fingerprint.
- A public key or certificate embedded only in the artifact being checked MUST NOT make that artifact trusted.
- Never silently promote unknown or untrusted signers to trusted.
- Never claim a file is signed when it is unsigned, nor valid when verification was skipped or unsupported.
- Private signing keys must remain in protected CI secrets, Windows certificate stores/DPAPI, or Android Keystore. Never embed private keys in source, scripts, EXE, DLL, or APK.
- Created/modified timestamps describe the artifact, not the time it was copied or downloaded. Preserve source timestamps only when trustworthy; otherwise generate them during packaging and document that policy.

## Format adapters

One canonical object is produced at build time and adapted without changing its meaning:

- Windows PE (.exe/.dll): VERSIONINFO string fields for Author/Owner, Title, Subject, Created, Modified, Keywords, Copyright, Archive ID, Signature Status, and Trust Status; Authenticode signature verification remains authoritative for PE signing/trust.
- .tkt: canonical metadata JSON plus detached signature; unencrypted archives expose metadata to the Windows Shell Property Handler. Encrypted archives require an authenticated public metadata header if Windows Details must show metadata without a password.
- Android APK: Android manifest/package metadata plus APK signing-certificate verification; a canonical metadata asset is included for fields not represented by the manifest.
- Python (.py): canonical metadata sidecar/embedded declaration for scripts and distribution metadata for packages; no claim that Windows Explorer reads arbitrary Python comments as file properties.
- Other scripts/artifacts: canonical JSON sidecar named `<artifact>.metadata.json` unless the format has a native metadata mechanism.

## Windows Explorer Details

A native Windows Shell Property Handler is required for custom properties on .tkt. VERSIONINFO resources cover PE files, but do not substitute for a .tkt handler. The handler must expose the canonical properties through IPropertyStore and must not report trust as trusted unless the configured trust policy succeeds.

## Compatibility and rollout

- Existing archives lacking this schema remain readable as legacy/unsigned where applicable.
- Metadata migration must preserve Archive ID when modifying an existing artifact only if it remains the same logical artifact; a rebuilt release gets a new ID.
- Every build pipeline must generate the canonical metadata once, then pass it to each format adapter.
- Tests must cover field parity, timestamps, signature tampering, trusted/untrusted/unknown signer states, unsigned files, and format-specific property extraction.
