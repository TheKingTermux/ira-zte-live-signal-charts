# PR D — Dashboard & UX (Windows EXE first)

PR D is implemented and stabilized on **Windows Python/Portable EXE/Installer first**. Android APK feature work is deliberately deferred until the Windows implementation, storage model, and interaction patterns are stable.

## PR D scope

All five workstreams stay together in PR #90:

- **D1 — Custom Dashboard:** choose visible cards/widgets, reorder and arrange them, persist layout locally, provide defaults/reset, and avoid background work for disabled widgets.
- **D2 — Compact Mode:** denser dashboard and monitoring panels without sacrificing readability; persist the preference.
- **D3 — Fullscreen:** enter/exit controls, correct viewport/chart resize, usable navigation/modals/settings, and safe fallback.
- **D4 — Notification Center:** categorized notifications, timestamps/details/read state/source, read-all/delete actions, persistent local history, deduplication, and category filters.
- **D5 — Changelog Center & Build History:** published Stable/Beta releases, categorized release notes, artifact names/links, and /build beta /build stable CI history with pagination and safe rendering.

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

## Changelog feed

The Changelog Center reads public GitHub Release metadata and the .github/workflows/release-command.yml workflow history. It paginates in batches of 100 (up to 2,000 entries per feed), shows release notes even if Actions history is unavailable, and renders remote metadata as text rather than executable HTML. The feed contains public repository metadata only.
