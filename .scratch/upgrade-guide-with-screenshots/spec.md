# Spec: Existing-User Version Upgrade Guide with Step-by-Step Visuals

Status: ready-for-agent

## Problem Statement

Existing users who have already installed an earlier version of **Bandcamp Hub** (such as v1.x or v2.x) lack a dedicated, step-by-step upgrade manual explaining how to update safely to the current version (**Studio Edition v3.0.0**) without losing their local **Evergreen Vault** curation history or Gmail OAuth credentials:

1. **Confusion around GitHub ZIP downloads**: Non-developer users who installed via GitHub ZIP download do not know whether simply downloading and unzipping the latest release is sufficient. Unzipping and launching a fresh folder starts with an empty database and missing OAuth credentials, creating anxiety that historical **Releases**, **Listened** progress, **Starred** **Tracks**, **Base BPM**, **Dual Key (`K1` / `K2`)**, and waveform caches have been lost.
2. **Risk of SQLite WAL data corruption during manual file copying**: Because the local **Evergreen Vault** database operates in SQLite Write-Ahead Logging (WAL) mode, users who copy database files while the old local server is still running risk leaving uncommitted `-wal` changes behind.
3. **Platform-specific friction on Windows and macOS**: macOS Finder hides dot-prefixed directories (such as the OAuth credentials folder) by default, causing macOS users to miss their Gmail credentials during migration; users on both platforms also frequently copy the old Python virtual environment directory unnecessarily, which breaks path-bound executables.
4. **Lack of visual guidance and post-upgrade confidence**: Users have no annotated visual walkthrough showing exactly where to click on GitHub, how to stop the old server, which directories to copy (and skip), how to handle first-launch environment rebuilding and macOS script permissions, or how to verify that the upgrade succeeded before deleting the old folder.
5. **Unclear expectations for v2 → v3.0.0 automatic migration and OAuth expiry**: Users upgrading from v2.x need clear reassurance that legacy **Release**-level stars are automatically migrated to **Track**-level **Starred** entries under **ADR 0005**, and that a 7-day Google Testing-mode token expiry after copying credentials does not mean credentials were lost.

## Solution

Publish a dedicated, Traditional Chinese, step-by-step visual upgrade guide linked prominently from the primary user guide, built around a zero-risk **side-by-side migration workflow** for GitHub ZIP users on Windows and macOS, plus a concise appendix for Git users:

1. **Dedicated standalone upgrade guide with prominent entry points**: Provide a standalone upgrade guide so the primary user guide stays concise, while adding clear links from the primary user guide's table of contents, backup/migration FAQ, and v2 → v3.0.0 migration FAQ.
2. **Clear upfront answer and directory decision table**: Lead with a direct answer ("Yes, you can download the ZIP from GitHub, but do not launch it directly without migrating your local data") and a crisp table distinguishing required user-state directories (local database vault and OAuth credentials) from the virtual environment directory that must be skipped and rebuilt automatically.
3. **Safe side-by-side 5-step visual walkthrough (Windows & macOS)**: Guide users through (1) downloading the latest ZIP from GitHub's green Code menu (with Releases noted as an alternative) and extracting into a new folder, (2) shutting down the running old server cleanly so SQLite WAL flushes completely, (3) copying only the database and OAuth folders into the new folder (with dedicated Windows Explorer and macOS Finder instructions including the hidden-file shortcut and one-line Terminal copy fallback), (4) launching the new startup script (with macOS execute-permission and Gatekeeper guidance plus first-launch 1–2 minute wait expectation), and (5) verifying three post-upgrade checkpoints before deleting the old folder.
4. **Six annotated step visuals with zero privacy leakage**: Pair each step with a dedicated, high-contrast annotated PNG—combining real, annotated browser captures of the public GitHub download screen and an isolated synthetic-data **Bandcamp Hub** v3.0.0 verification screen with clean, consistent Windows and macOS OS-step diagrams.
5. **Upgrade FAQ and Git quick-update appendix**: Document automatic **ADR 0005** star migration, 7-day Google OAuth Testing-mode refresh reconnection, first-launch virtual environment creation wait time, instant rollback via the untouched old folder, and a three-step pull-and-restart path for users who originally cloned via Git.

## User Stories

1. As an existing **Bandcamp Hub** user visiting the primary user guide, I want a prominent link to the version upgrade guide right in the table of contents and relevant FAQ entries, so that I can immediately find update instructions without reading the entire onboarding manual again.
2. As a non-developer user wondering whether I can simply download the latest code from GitHub, I want an upfront quick answer at the top of the upgrade guide explaining what GitHub ZIP downloads do and do not include, so that I do not accidentally start with an empty **Evergreen Vault**.
3. As an existing user preparing to upgrade, I want a concise comparison table showing which local folders must be copied (database vault and Gmail OAuth credentials) and which must be skipped (Python virtual environment), so that I never copy broken path-bound environment files.
4. As a user downloading the update from GitHub without Git installed, I want an annotated real screenshot of the repository page highlighting both the green Code → Download ZIP menu and the Releases sidebar, so that I know the exact buttons to click.
5. As a user currently running an older version of **Bandcamp Hub**, I want an explicit warning and visual guide instructing me to stop the old local server before copying files, so that SQLite Write-Ahead Logging flushes cleanly and zero **Listened**, **Starred**, or analysis data is lost.
6. As a Windows user migrating my local data, I want a side-by-side Windows File Explorer visual showing how to copy the database and OAuth folders from the old directory into the newly extracted directory while skipping the virtual environment, so that I can follow along without mistakes.
7. As a macOS user migrating my local data, I want a dedicated macOS Finder visual highlighting the shortcut to reveal hidden dot-prefixed folders so I can locate and copy the hidden OAuth folder alongside the database folder, plus an optional one-line Terminal copy command.
8. As a cautious user worried about breaking my working setup, I want the guide to recommend copying (not cutting) into a separate new folder rather than overwriting the old folder in place, so that I retain an untouched backup I can immediately revert to if anything goes wrong.
9. As a Windows user launching the upgraded version for the first time, I want clear instructions to double-click the Windows launcher script and an explicit note that first-time virtual environment creation takes 1–2 minutes, so that I do not prematurely close the terminal window while dependencies install.
10. As a macOS user launching the upgraded version for the first time, I want a reminder that a newly extracted folder requires granting execute permission to the macOS launcher script (and how to handle macOS Gatekeeper if prompted), so that I am not blocked on startup.
11. As an upgraded user opening the browser for the first time after migration, I want an annotated screenshot of **Bandcamp Hub** v3.0.0 pointing out three concrete verification checkpoints (new **Release Card View** / **Release List View** switcher, preserved **ISO Week** history and progress, and connected Gmail status in Settings), so that I know with certainty the upgrade succeeded before deleting the old folder.
12. As a user who wants to rename the newly upgraded folder back to my preferred directory name after deleting the old copy, I want a clear reminder to stop the server before renaming and how to recover if the virtual environment breaks after a path rename, so that I avoid broken launcher paths.
13. As a v2.x user upgrading to v3.0.0, I want clear assurance in the upgrade FAQ that startup automatically adds new schema columns and idempotently migrates legacy **Release**-level stars to **Track**-level **Starred** markers under **ADR 0005** (including single-stream **Releases** and **Degraded Releases**), so that I trust my favorites and **Base BPM** cache are preserved.
14. As an upgraded user who sees an expired Gmail authorization message upon syncing after copying my OAuth folder, I want the upgrade FAQ to explain Google's 7-day Testing-mode refresh token expiration and show how to reconnect in 10 seconds without re-uploading credentials or reconfiguring Google Cloud, so that I do not panic or redo setup.
15. As a user who encounters an unexpected issue after upgrading, I want explicit rollback steps confirming I can close the new server and relaunch the untouched old folder immediately, so that upgrading feels completely low-risk.
16. As an advanced user who originally installed **Bandcamp Hub** via Git clone, I want a concise appendix explaining how to stop the server, pull the latest commits, and relaunch so dependencies and schema migrations run automatically without manual folder copying.
17. As a repository maintainer publishing public documentation, I want all live UI verification screenshots captured against an isolated synthetic demo dataset with zero personal **Releases**, emails, or credentials exposed, so that private user data is never leaked into the repository.
18. As a maintainer enforcing documentation consistency, I want the upgrade guide to use canonical domain glossary terminology (**Release**, **Track**, **ISO Week**, **Listened**, **Starred**, **Degraded Release**, **Evergreen Vault**, **Floating Deck**) and reference only active ADRs, so that terminology stays unified across the entire repository.

## Implementation Decisions

- **Document placement & navigation integration**:
  - Publish the upgrade manual as a dedicated standalone guide under the documentation directory rather than inflating the already lengthy primary user guide.
  - Link to the standalone upgrade guide from three high-visibility touchpoints in the primary user guide: the table of contents (under quick-start), the backup/migration FAQ, and the v2 → v3.0.0 migration FAQ.
- **Primary upgrade strategy (side-by-side copy over in-place overwrite)**:
  - Standardize on side-by-side migration (extract ZIP to a fresh folder → stop old server → copy database folder and OAuth folder → launch new folder → verify checkpoints → delete old folder) as the sole recommended ZIP workflow, eliminating stale-file residue and guaranteeing instant rollback.
  - Explicitly instruct users to skip the Python virtual environment directory because it embeds absolute paths and is automatically rebuilt by both platform launcher scripts on first startup.
- **Dual-platform coverage & Git appendix**:
  - Cover both Windows and macOS equally throughout the five core steps, giving macOS its own dedicated hidden-folder visual and both Finder shortcut and Terminal one-liner options.
  - Include GitHub Releases as an explicit alternative download entry alongside the primary Code → Download ZIP flow, and provide a concise Git pull appendix for clone-based installations.
- **Hybrid visual asset strategy & privacy isolation**:
  - Store all six numbered step visuals as PNG assets in a dedicated upgrade images subdirectory referenced via relative Markdown links.
  - Use real browser captures with vector red/amber bounding boxes and numbered callouts for web surfaces (the public GitHub repository page with the Code dropdown open and Releases visible, plus the upgraded **Bandcamp Hub** v3.0.0 workspace).
  - Use clean, uniform dark-studio annotated diagrams for OS-specific steps (stopping Windows/macOS servers, Windows Explorer side-by-side copy, macOS Finder hidden-file copy, and dual-OS first launch) so both platforms share consistent visual polish without exposing host paths.
  - Capture the live **Bandcamp Hub** v3.0.0 verification screenshot against an isolated temporary demo database with synthetic releases and mocked connected auth status, never reading or modifying the maintainer's real local database or OAuth credentials.
- **Domain modeling & ADR boundary**:
  - No new ADR or glossary edits are required because the upgrade guide documents existing local-first architecture and startup migration behavior without introducing new architectural decisions.
  - Strictly adhere to canonical glossary vocabulary and active ADR references (specifically **ADR 0005** for **Track**-level **Starred** migration).

## Testing Decisions

- **What makes a good test here**: Verify observable external documentation contracts—the existence and required coverage of the published upgrade guide, the resolution and non-emptiness of every referenced image asset, the presence of working entry links from the primary user guide, canonical terminology / active ADR compliance, and repository hygiene—without coupling assertions to fragile prose phrasing, CSS layout, or pixel-level image comparisons.
- **Single highest-level test seam**: Reuse the existing Python `unittest` document-contract regression pattern alongside the repository's deterministic hygiene script:
  1. **Published Document & Asset Contract**: Assert that the upgrade guide covers Windows and macOS side-by-side migration, stopping the old server prior to copy, copying database and OAuth directories while skipping the virtual environment, macOS hidden-file disclosure, all three post-upgrade verification checkpoints, all four upgrade FAQs (**ADR 0005** migration, 7-day OAuth expiry, first-launch virtual environment wait, rollback), and the Git pull appendix; assert that every Markdown image link resolves to an existing non-empty PNG file; assert that the primary user guide links cleanly to the upgrade guide from its table of contents and relevant FAQs; and assert absence of retired ADR references.
  2. **Repository Hygiene Gate**: Run the existing repository hygiene check to confirm `.scratch/` layout, ADR references, and overall repository cleanliness pass cleanly.
- **Prior art**: Follows the same document-contract seam established in the v3.0.0 user guide and help synchronization specification.

## Out of Scope

- Building an in-app auto-updater, version-check API, or one-click self-updating script.
- Packaging standalone binary installers (`.exe`, `.msi`, `.dmg`, or Homebrew formulas).
- Modifying database schema, startup launcher scripts, or runtime migration logic.
- Creating new Architecture Decision Records (ADRs) or altering existing domain glossary definitions.
- Translating the upgrade guide into languages other than Traditional Chinese.

## Further Notes

- The upgrade guide, all six annotated visual assets, and the primary user guide entry links were produced and verified during the preceding `/grill-with-docs` session; this specification captures the finalized design decisions, user stories, and testing seam for permanent traceability in the local issue tracker.
