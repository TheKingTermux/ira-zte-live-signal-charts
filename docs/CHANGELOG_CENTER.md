# Changelog Center

The in-app Changelog Center is available from **Settings → About** on Windows EXE and Android APK.

## Data shown

- **Published releases:** every non-draft GitHub Release, including Stable releases and Beta/pre-releases. Each entry shows its version/tag, release date, categorized notes (new features, fixes, changes, and maintenance), and published artifact names.
- **CI build history:** workflow runs from `.github/workflows/release-command.yml`, including the build command/title, run number, trigger, completion status, timestamp, and a link to the GitHub Actions run.
- **Pagination:** the client reads GitHub API pages in batches of 100, up to 2,000 entries per feed. Newer entries appear first, matching GitHub's API ordering.

## Privacy and reliability

The feed contains public repository metadata only. It does not include router credentials, local configuration, backup contents, signing keys, or other user data. If the Actions history endpoint is temporarily unavailable, published release notes remain visible and the UI reports the build-history limitation separately.

The Changelog Center does not treat an Actions run as a published release: failed, skipped, and in-progress runs remain visible in CI history, while only published non-draft releases appear in the release notes section.
