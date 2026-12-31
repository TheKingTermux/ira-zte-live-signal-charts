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
| signature.status | unsigned, present-unverified, valid, invalid, or unsupported |
| signature.algorithm | Signature algorithm, or null |
| signature.signer | Publisher identity/fingerprint, or null |
| trust.status | trusted, untrusted, unknown, or not_applicable |
| trust.authority | Trust anchor used for the decision, or null |

The canonical JSON representation uses schema `org.thekingtermux.artifact-metadata`, version 1. `present-unverified` is an additional safe state used when a signature blob exists but the current reader has not cryptographically checked it.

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

A native Windows Shell Property Handler exposes canonical properties for `.tkt`, `.apk`, and supported first-party scripts. PE `.exe`/`.dll` files use VERSIONINFO resources and a live WinVerifyTrust check. The handler must not report a TKT signature as valid or trusted from self-declared JSON fields; without native Ed25519 verification it reports `present-unverified` / `unknown`. Custom Owner, Archive ID, Signature Status, and Trust Status descriptions are registered from the property schema.

## Compatibility and rollout

- Existing archives lacking this schema remain readable as legacy/unsigned where applicable.
- Metadata migration must preserve Archive ID when modifying an existing artifact only if it remains the same logical artifact; a rebuilt release gets a new ID.
- Every build pipeline must generate the canonical metadata once, then pass it to each format adapter.
- Tests must cover field parity, timestamps, signature tampering, trusted/untrusted/unknown signer states, unsigned files, and format-specific property extraction.


## Current first-party implementation

- `artifact_metadata.py` is the canonical Python schema/validator.
- `scripts/generate_artifact_metadata.py --file <path>` creates a canonical sidecar for one file.
- `scripts/generate_source_metadata.py --root <repo>` creates adjacent `<filename>.metadata.json` sidecars for supported source files. The Windows handler reads these for `.py`, `.ps1`, `.psm1`, `.bat`, `.cmd`, `.sh`, `.kt`, `.kts`, `.cpp`, `.h`, `.hpp`, `.c`, `.cs`, `.js`, `.ts`, `.java`, `.go`, `.rs`, `.rb`, `.php`, `.sql`, `.swift`, `.lua`, `.dart`, `.vue`, `.svelte`, `.jsx`, `.tsx`, `.gradle`, `.yml`, `.yaml`, `.toml`, `.ini`, `.cfg`, `.properties`, `.iss`, `.def`, `.rc`, `.md`, `.html`, `.css`, `.json`, `.txt`, `.patch`, `.diff`, `.lock`, `.xml`, and `.apk`.
- `scripts/make_version_info.py` generates EXE VERSIONINFO; `scripts/make_pe_resource.py` generates native PE VERSIONINFO for DLL/EXE resources.
- `windows/tkt_property_handler.cpp` implements a per-user COM `IPropertyStore` handler. The app copies the signed DLL to a stable LocalAppData path and registers it for the current user. Custom Archive ID, Signature Status, and Trust Status property descriptions are registered from `windows/tkt_property_schema.xml`.
- Unencrypted `.tkt` files store `metadata.json` as the first uncompressed ZIP entry for Explorer. Encrypted `.tkt` files expose only the non-secret `public_metadata` header; Explorer deliberately reports signature as `present-unverified` and trust as `unknown` because the header is not authenticated until decryption. The app verifies AES-GCM before trusting any protected metadata.
- APK builds embed `assets/artifact-metadata.json`; the Android runtime independently compares the installed APK signer SHA-256 fingerprint with the embedded signer and reports `valid` or `invalid`. The post-build `.apk.metadata.json` sidecar reuses the embedded Archive ID and records the verified signature. Publisher trust remains `unknown` without an independent trust anchor.
- Windows EXE/DLL sidecars reuse the Archive ID from their embedded VERSIONINFO resource; Explorer independently evaluates Authenticode validity and local Windows trust with WinVerifyTrust. A cryptographically valid self-signed signature can therefore correctly show `valid` + `untrusted`.

## Trust onboarding

A first-party signature can be cryptographically valid while its publisher is not trusted. This is intentional.

- TKT Ed25519 trust is per-user and device-local. After independently comparing a publisher fingerprint over a trusted channel, pin it with `python scripts/trust_tkt_publisher.py --fingerprint <64-hex> --confirm-fingerprint <same-64-hex> --label "TheKingTermux"`.
- Windows Authenticode certificates can be installed for the current user only after independently verifying the thumbprint: `scripts/trust_windows_publisher.ps1 -File <signed-file> -ExpectedThumbprint <thumbprint> -AcceptTrust`.
- Never trust a key/certificate solely because it is embedded in the file being checked. A valid self-signed certificate is not automatically a trusted publisher.
- The Windows trust script does not create public CA reputation or SmartScreen reputation. Self-signed publisher trust is local to the current Windows profile.


## Validation status

The native handler is compiled by the PR Windows CI job. A successful compile is necessary but is not proof that Windows Explorer renders every custom property on every Windows build; Explorer Details/runtime registration must still be checked on a real Windows desktop before declaring the feature production-verified.


## First-party repository rollout

The same schema and Python adapters are being adopted by the active, non-fork first-party repositories. Each repository has its own PR and CI run; none is merged automatically:

- [IRA ZTE Live Signal Charts PR #65](https://github.com/TheKingTermux/ira-zte-live-signal-charts/pull/65)
- [Alice PR #1499](https://github.com/TheKingTermux/alice/pull/1499)
- [TheKingTermux profile scripts PR #41](https://github.com/TheKingTermux/TheKingTermux/pull/41)
- [MyAnimeList/NekoPoi Scraper PR #22](https://github.com/TheKingTermux/myanimelist-nekopoi-scrapper/pull/22)
- [NekoPoi Renamer PR #34](https://github.com/TheKingTermux/nekopoi-renamer/pull/34)
- [Genshin Update Announcement Scraper PR #7](https://github.com/TheKingTermux/genshin-update-announcement-scrapper/pull/7)
- [GitHub Pages website PR #3](https://github.com/TheKingTermux/thekingtermux.github.io/pull/3)
- [AdsBlock PR #1](https://github.com/TheKingTermux/AdsBlock/pull/1)
- [Newbie PR #24](https://github.com/TheKingTermux/Newbie/pull/24)
- [src-integrations PR #1](https://github.com/TheKingTermux/src-integrations/pull/1)
- [src-vancedplus PR #1](https://github.com/TheKingTermux/src-vancedplus/pull/1)

Forked repositories are intentionally not modified. Archived repositories are left archived rather than silently unarchived for metadata rollout.
