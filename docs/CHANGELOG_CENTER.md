# PR D — Dashboard & UX (Windows EXE first)

PR D is being implemented and validated on **Windows Python/Portable EXE/Installer first**. Android APK feature work is deliberately deferred until the Windows implementation, storage model, and interaction patterns are stable.

## PR D scope

All five workstreams stay together in PR #90:

- **D1 — Custom Dashboard:** choose visible cards/widgets, reorder and arrange them, persist layout locally, provide defaults/reset, and avoid background work for disabled widgets.
- **D2 — Compact Mode:** denser dashboard and monitoring panels without sacrificing readability; persist the preference.
- **D3 — Fullscreen:** enter/exit controls, correct viewport/chart resize, usable navigation/modals/settings, and safe fallback.
- **D4 — Notification Center:** categorized notifications, timestamps/details/read state/source, read-all/delete actions, persistent local history, deduplication, and category filters.
- **D5 — Changelog Center & Build History:** published GitHub Releases starting at **version 1.0.0**, categorized release notes, artifact names/links, and /build beta /build stable CI history with pagination and safe rendering.

## Windows-first implementation rules

- Windows Python/EXE is the active feature target and acceptance platform for PR D.
- Use the existing storage/configuration mechanisms. Do not create parallel JSON stores or erase user history.
- Keep UI behavior responsive and usable at supported desktop window sizes and scaling levels.
- Avoid unnecessary polling/animation for hidden or disabled widgets.
- Every feature must emit useful Debug Log lifecycle, validation, success, and failure events without recording credentials or secrets.
- Validate with unit tests, frontend tests, Windows EXE builds, and real Windows runtime checks where available.
- Keep Android source and behavior unchanged while this Windows foundation is being developed. Do not port partial PR D behavior to Android yet.

## Android follow-up phase

After the Windows EXE implementation is complete and stable, port D1–D5 to Android APK in a dedicated follow-up phase. Reuse the established data contract and behavior, then adapt navigation, touch interactions, screen constraints, native lifecycle, and persistence to Android. Android parity/runtime validation is intentionally deferred and is not a blocker for the Windows-first PR D milestone.

## D1–D4 Windows implementation

The Windows frontend now includes:
- **D1 Custom Dashboard:** reorder top-level dashboard sections, hide/show sections, reset the default layout, and persist the layout through the existing `ui_settings` configuration API.
- **D2 Compact Mode:** toggle denser dashboard spacing and chart height; persist the preference and dispatch resize events.
- **D3 Fullscreen:** use the WebView fullscreen API with a graceful unsupported-runtime fallback and chart resize notifications.
- **D4 Notification Center:** category filters, local persistent history, read/unread state, mark-all-read, clear-history, and short-window duplicate suppression. Notification text is rendered with DOM text nodes. History is capped at 200 entries.
- All controls write lifecycle and failure diagnostics through the existing startup/debug reporting path. No credentials or router secrets are stored in notification content by these controls.

Preferences for D1–D4 are persisted in the existing `config.json` under the `ui_settings` object (keys prefixed `pr_d_`); no parallel settings file is created. The layout editor identifies the first signal-chart section as **5G Signal Charts**. D1 visibility changes, editor/notification dialogs, compact-mode density changes, and controls use fade/selection/transition animations while respecting the operating system's reduced-motion preference. D3 calls pywebview's native window fullscreen toggle through the Python bridge; it does not rely on the WebView DOM Fullscreen API, so it targets the actual Windows window/display fullscreen mode.

These are initial Windows-first implementations and still require real Windows EXE interaction testing, including persistence across restart, DPI/window sizing, fullscreen behavior, and notification lifecycle coverage.

## Changelog feed and GitHub Releases

The Changelog Center includes the repository's **published GitHub Releases from version 1.0.0 onward**. Version 1.0.0 is the lower bound for the release feed: releases older than 1.0.0 are not included. The feed uses the GitHub Release tag/version, release title, publication date, release notes, prerelease/draft status where provided, and downloadable asset names/URLs when available. Releases are presented newest first; stable releases and published prereleases are identified distinctly rather than silently treating a prerelease as stable.

The feed also reads the `.github/workflows/release-command.yml` workflow history for /build beta and /build stable activity. It paginates GitHub API results in batches of 100 (up to 2,000 entries per feed), and release notes remain available even if Actions history is unavailable. Remote metadata and release notes are rendered as text rather than executable HTML. Only public repository metadata and public asset links are displayed; credentials, tokens, and other secrets are never included.
