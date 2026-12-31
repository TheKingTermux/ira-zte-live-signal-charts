# TKT Signed Metadata — design and security contract

## Goals

- Detect any edit to `metadata.json` or the signed manifest fields.
- Use Ed25519 detached signatures and SHA-256 public-key fingerprints.
- Keep legacy archives readable as `unsigned`; unsigned is not the same as corrupt.
- Separate cryptographic validity from author trust. A self-contained public key
  can prove consistency, but cannot prove who owns that key.
- Never ship a private signing key in source code, EXE, APK, workflow secrets,
  or a shared application-wide constant.

## Signature contract

The optional ZIP entry `signature.json` uses format `tkt-ed25519-v1` and
contains algorithm, raw public key, SHA-256 fingerprint, and detached signature.
The signature payload is domain-separated and covers canonical UTF-8 JSON for
all of `metadata.json` and the manifest, excluding only the `encryption`
object. AES-GCM already authenticates its envelope parameters; excluding this
object lets the same signed ZIP be wrapped in an encrypted envelope without
invalidating its metadata signature. The manifest's file SHA-256 values remain
inside the signed payload.

## Verification states

- `unsigned`: no signature entry (legacy compatibility).
- `valid_untrusted`: cryptographic signature is valid, but its fingerprint is
  not in the local trusted-key store.
- `trusted`: signature is valid and its fingerprint is trusted out-of-band.
- `invalid`: malformed signature, fingerprint mismatch, or verification failure.

Never label `valid_untrusted` as an authenticated author. Never silently
downgrade an invalid signature to unsigned.

## Key lifecycle

The signing primitive intentionally accepts a private-key object and does not
persist it. A platform adapter must generate and protect per-installation keys:
Windows should use DPAPI/CNG-backed storage; Android should use Android Keystore
where the selected Ed25519 provider is supported. If a platform cannot protect
Ed25519 private keys, signing must be unavailable rather than falling back to
plaintext storage or a key embedded in the app.

Trusted public-key fingerprints must be added through an explicit trust action
(e.g. verify a fingerprint out-of-band before accepting it). Importing an archive
must never automatically trust its embedded key.

## Metadata editing

Metadata in an existing signed archive is immutable. An editor must create a
new archive identity and re-sign it with a key the user controls. If no signing
key is available, the editor may create an unsigned copy only after an explicit
warning; it must not retain the old signature.

## Compatibility and rollout

Archives without `signature.json` remain readable and report `unsigned`.
A malformed or invalid signature is a hard verification failure. Do not restore
an invalidly signed archive by default. Any future override must be explicit,
logged, and visibly marked as an untrusted recovery operation.

## Current implementation status

- Python archive creation signs metadata and manifest on Windows.
- The per-user Ed25519 private key is encrypted with Windows DPAPI; no plaintext
  private-key file or application-wide embedded secret is used.
- The Windows Python/EXE path verifies Ed25519 signatures using the
  platform-independent `cryptography` verifier; the EXE build installs and
  bundles that dependency. Android's native Kotlin import/export path is not
  wired yet, so this does not imply APK support.
- Python import verifies signatures and rejects malformed or invalid signatures.
- Metadata supports bounded `author`, `description`, and unique `archive_id`
  fields; preview exposes these fields together with signature state and
  signer fingerprint.
- Legacy archives without a signature remain importable as `unsigned`. The
  Windows EXE shows an explicit confirmation warning before restoring one,
  explaining that SHA-256 file integrity checks do not authenticate its author.
- Valid but untrusted signatures also require a separate confirmation warning;
  they are never presented as trusted author identities.
- Valid signatures currently report `valid_untrusted` unless the fingerprint
  is explicitly supplied to the trust verifier. Trust management UI/store is
  not yet implemented.
- Android Keystore Ed25519 signing and Android-side verification are not yet
  wired into the APK. Until that work is complete, do not claim Windows ↔
  Android signed-author authentication is supported.
- Python/Linux environments without a platform key-store adapter do not sign;
  they must not fall back to storing a plaintext private key.

The feature is in staged implementation. The PR checks must pass, and Android
key-store support plus explicit trusted-key management remain required before
calling Signed Metadata fully cross-platform and production-complete.
