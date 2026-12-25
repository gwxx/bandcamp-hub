# Spec: v3.3.0 User Manual Refresh, Current-Version Visuals, and Mobile Companion Section

Status: resolved

## Problem Statement

Users reading the **Bandcamp Hub** primary user guide and version upgrade guide currently encounter outdated visual walkthroughs and documentation drift relative to the shipped **Studio Edition v3.3.0** release:

1. **Outdated screenshots depicting retired UI and old versions**: Eight of the ten existing visual assets in the user guide and upgrade guide were captured against `v3.0.0` or `v3.1.0`. They still display the removed listening-progress overview card, the retired CSV export button inside Settings, legacy star toggles instead of the unified `+ / ✓` curation toggle, missing **Release Date** values, missing `v3.3.0` version badges, outdated `v3.0.0` directory labels, and an obsolete startup log message that does not reflect hash-based dependency checking.
2. **Stale GitHub Releases callout**: The upgrade guide's GitHub download walkthrough previously implied that the repository's Releases sidebar offered the latest `v3.3.0` archive, whereas the latest published GitHub Release tag remains `v3.0.0 - Studio Edition`.
3. **Missing visual guidance for flagship `v3.3.0` workflows**: The primary user guide had no screenshots demonstrating the three-zone **Release List View** with `v3` stacked RGB mini waveforms, the `400px` / `320px` **Floating Deck** with glowing playhead and dual-level controls, the **ADR 0009** left-click floating **Playlist** popover alongside the 14-column **Starred Export** modal, or the **Mobile Companion** PWA (`/m`).
4. **Minor prose drift and structural gaps**: The primary user guide's Feed sync walkthrough still described manually entering start and end date fields instead of using the single-calendar range picker, omitted mention of the per-week expand-all/collapse-all toggle in **Release List View**, and surfaced **Mobile Companion** only briefly inside the FAQ rather than giving it a dedicated section in Chapter 4 alongside **Desktop Studio**.

## Solution

Refresh all outdated documentation visuals against an isolated synthetic `v3.3.0` demonstration instance, add four new flagship feature walkthrough visuals, align the remaining prose drift across both the primary user guide and the upgrade guide while keeping the version locked at **`Studio Edition v3.3.0`**, and update the existing documentation contract test suites to guard the expanded asset set:

1. **Hybrid annotated Dark Studio visuals (14 total assets)**: Preserve the two version-agnostic diagrams that remain accurate (browser DevTools Cookie capture and stopping the old local server prior to database migration), regenerate all eight stale or version-stamped assets using real headless-browser captures of `v3.3.0` (plus the live public GitHub repository page) and consistent Dark Studio OS/terminal diagrams, and create four new walkthrough visuals for **Release List View**, **Floating Deck**, **Playlist** popover / **Starred Export**, and **Mobile Companion** (`/m`).
2. **Zero-privacy-leakage synthetic dataset**: Capture every **Bandcamp Hub** screenshot against an isolated temporary **Evergreen Vault** database containing synthetic **Releases**, **Tracks**, `v3` 3-band waveforms, **Release Dates**, **Release Sources** (`Mail` and `Bandcamp Feed`), **Playlists**, and mocked connected account states—never touching real user databases, OAuth credentials, or operating-system keyring entries.
3. **Truthful GitHub download guidance**: Capture the live public repository with the `Code → Download ZIP` menu open and accurately note that the published Releases tag currently lags behind `main` (`v3.0.0 - Studio Edition`), directing users to `Download ZIP` or `git pull origin main` for `v3.3.0`.
4. **Synchronized user guide & upgrade guide prose**: Update the primary user guide to reflect the single-calendar Feed date-range picker, the per-week expand-all/collapse-all control in **Release List View**, and a dedicated **Mobile Companion** (`/m`) overview subsection under Chapter 4 (linking to the upgrade guide for one-time `tailscale serve` setup while keeping the in-app `?` shortcut modal strictly **Desktop Studio**). Embed the **Mobile Companion** visual in the upgrade guide's remote-listening section as well.
5. **Expanded automated documentation contracts**: Update the existing documentation-contract test suites to validate the expanded image counts, PNG integrity, new section headings, and accurate feature coverage while preserving every existing terminology, CSV column-order, version-lockstep, and active-ADR check.

## User Stories

1. As a new **Bandcamp Hub** user reading the primary user guide's Feed setup walkthrough, I want the Settings screenshot to show the real `v3.3.0` Settings modal (including key notation switching and historical **Release Date** backfill, without the retired export button), so that the screenshots match what I actually see in the app.
2. As a user configuring a **Bandcamp Feed** scan, I want both the prose and screenshot of the sync popover to depict the single-calendar date-range picker and preset buttons (`近 7 天` / `近 14 天` / `近 30 天`), so that I am not confused by instructions referencing obsolete dual date inputs.
3. As a user learning to distinguish **Release Source** badges, I want the source-filter screenshot to show the live `v3.3.0` **Release Card View** (with `v3.3.0` version badge, **Release Dates**, unified `+ / ✓` curation toggles, cyan `Feed` and violet `Mail` badges, and no retired progress card), so that my visual mental model matches the current interface.
4. As an existing user upgrading via GitHub ZIP download, I want an authentic live capture of the repository's `Code → Download ZIP` dropdown paired with an honest note explaining the current `Releases` tag lag (`v3.0.0`), so that I download the right `v3.3.0` code without chasing a nonexistent release tag.
5. As a Windows user upgrading from an older version, I want the Windows folder-migration diagram to show `v3.3.0 新版` labels, emphasize copying the database and OAuth directories while skipping the virtual environment, and remind me that **Bandcamp Feed** credentials persist via the OS credential manager (**ADR 0006**).
6. As a macOS user upgrading from an older version, I want the macOS Finder migration diagram to show `v3.3.0 新版` labels alongside the hidden-folder shortcut (`⌘ Command + ⇧ Shift + .`) and one-line Terminal copy alternative, plus Keychain credential preservation (**ADR 0006**).
7. As an upgrading user launching the new version, I want the dual-OS startup diagram to accurately illustrate hash-based dependency checking (skipping `pip` on routine launches for fast offline startup), single-instance detection, and automatic smooth schema migration (including **ADR 0005**, **ADR 0008**, **Sync Watermark** hardening under **ADR 0003**, and lazy `v3` waveform upgrades).
8. As an upgrading user verifying my migration before deleting the old folder, I want the post-upgrade verification screenshot to show the live `v3.3.0` interface with the three concrete checkpoints highlighted (`v3.3.0` version badge and toolbar controls, preserved **ISO Week** history, and connected account status in Settings).
9. As a DJ browsing in **Release List View** (`☰ 清單`), I want a dedicated annotated screenshot and updated text explaining the three-zone fixed-column grid, the per-week expand-all/collapse-all toggle, the separation between total **Track** count and **Analysis Completeness** denominator, locked key indicators, unplayable **Track** rows, and `v3` stacked RGB mini waveforms.
10. As a DJ operating the **Floating Deck**, I want a dedicated annotated visual contrasting **Full Deck** (`400px`, showing the `v3` RGB stacked waveform with glowing cyan playhead and triangle marker, 7-column track table, `↻ --` failed retry, and header vs. track-row hierarchy) with **Mini Pill** (`320px`, showing the interactive scrub bar) and noting **Compact Deck** (`400px`).
11. As a DJ curating **Starred** **Tracks** across **Playlists**, I want a dedicated side-by-side visual pairing the **ADR 0009** left-click anchor **Floating Popover** (showing search, inline creation with newest-prepended ordering, **Uncategorized Playlist** mutual exclusion under **ADR 0008**, and batch commit) with the 14-column **Starred Export** modal and its distinct violet-cyan export icon.
12. As a listener wanting to audition **Weekly Digests** and **Playlists** on a phone, I want a dedicated **Mobile Companion** (`/m`) overview subsection in Chapter 4 of the primary user guide—complete with a three-phone visual showing **Weekly Digest**, the **ISO Week** picker Bottom Sheet, and the **Now Playing** screen with mirrored 3-band RGB waveform—linking directly to the upgrade guide's `tailscale serve` setup instructions (**ADR 0010**).
13. As a user pressing `?` inside **Desktop Studio**, I want the in-app keyboard shortcut modal to remain focused solely on **Desktop Studio** controls without conflating **Mobile Companion** details.
14. As a maintainer publishing the documentation publicly, I want every live **Bandcamp Hub** screenshot generated from an isolated synthetic demo dataset so zero private **Releases**, emails, cookies, or database records are ever committed.
15. As a maintainer preventing future documentation drift, I want the automated documentation-contract tests to verify every embedded image link (8 in the primary user guide and 7 in the upgrade guide), PNG validity, required section coverage, exact 14-column CSV order, version lockstep, active-ADR compliance, and absence of barred glossary terminology.

## Implementation Decisions

- **Version lock and documentation scope**:
  - Keep the application version locked at `Studio Edition v3.3.0` with zero version bump and zero behavioral changes to runtime application code.
  - Refresh the primary user guide and the standalone upgrade guide; leave the in-app `?` shortcut modal (**Desktop Studio** only), changelog, domain glossary, and ADR records untouched.
- **Hybrid screenshot & diagram strategy (14 assets total)**:
  - Retain the two version-agnostic diagrams that remain accurate: DevTools Cookie extraction and stopping the running server before migration.
  - Regenerate the eight outdated or version-stamped assets: Settings Feed connection before/after pair, sync popover with the single-calendar range picker, **Release Card View** source filter & badges, live public GitHub repository `Code → Download ZIP` capture, Windows migration diagram, macOS migration diagram, dual-OS launch diagram reflecting SHA-256 dependency checks and single-instance detection, and the `v3.3.0` post-upgrade verification screen.
  - Add four new walkthrough assets in a dedicated guide images group: **Release List View** with `v3` stacked RGB mini waveforms, **Floating Deck** (`400px` Full & `320px` Mini Pill) with waveform playhead glow and hierarchy notes, **Playlist** left-click popover paired with the 14-column **Starred Export** modal, and a three-phone **Mobile Companion** (`/m`) showcase (**Weekly Digest**, **ISO Week** picker Bottom Sheet, and **Now Playing**).
  - Standardize all generated visuals on the established Dark Studio visual language (dark ambient backdrop, high-contrast numbered callout pills, non-overlapping bounding boxes, and consistent Traditional Chinese captions).
- **Capture & privacy isolation architecture**:
  - Drive real headless Chromium captures via Chrome DevTools Protocol against an isolated temporary server instance seeded with synthetic **Releases**, **Tracks**, `v3` 256-bucket stacked waveforms, **Release Dates**, **Release Sources**, **Playlists**, local SVG cover art, local silent WAV audio stubs, and toggleable mocked auth status.
  - Keep all capture/compositor scripts strictly outside the repository in conversation scratch storage and terminate the temporary server once assets are rendered.
  - Capture the public GitHub repository page live and honestly annotate that the published Releases tag remains at `v3.0.0 - Studio Edition`, avoiding fabricated release tags.
- **Primary user guide & upgrade guide updates**:
  - Update the primary user guide's Feed sync section to describe the single-calendar range picker, note the per-week expand-all/collapse-all toggle in **Release List View**, embed all four new guide visuals in their corresponding subsections, and add a new **Mobile Companion** (`/m`, **ADR 0010**) subsection under Chapter 4 with a cross-link to the upgrade guide's `tailscale serve` setup section.
  - Update the upgrade guide's GitHub download step to clarify the current Releases tag lag and embed the **Mobile Companion** three-phone preview visual in the optional remote-listening section.
- **Glossary & ADR discipline**:
  - Maintain strict adherence to canonical domain glossary terms (**Release**, **Track**, **ISO Week**, **Release Date**, **Release Source**, **Listened**, **Starred**, **Uncategorized Playlist**, **Playlist**, **Weekly Digest**, **Degraded Release**, **Evergreen Vault**, **Floating Deck**, **Release Card View**, **Release List View**, **Starred Export**, **Desktop Studio**, **Mobile Companion**) and active ADRs only (**ADR 0003**, **ADR 0005**, **ADR 0006**, **ADR 0008**, **ADR 0009**, **ADR 0010**). No new ADR or glossary edits are required.

## Testing Decisions

- **What makes a good test here**: Assert observable documentation contracts—every referenced image resolves to a valid non-empty PNG, counts match the published asset sets, required `v3.3.0` section headings and feature labels exist, the live CSV export header matches documented column order, version strings stay in lockstep, and retired ADRs or barred glossary terms stay absent—without coupling tests to pixel values, CSS utility classes, or fragile prose phrasing.
- **Single highest-level test seam**: Reuse the existing Python `unittest` document-contract regression suites paired with the repository's deterministic hygiene script:
  1. **Primary user guide contract**: Update the expected embedded image count from 4 to 8 (4 Feed + 4 Guide) and add assertions covering the single-calendar date-range picker, per-week expand-all toggle, new Chapter 4 subsection for **Mobile Companion**, and **ADR 0010**.
  2. **Upgrade guide contract**: Update the expected embedded image count from 6 to 7 (6 upgrade steps + 1 **Mobile Companion** preview) while keeping all dual-OS, WAL safety, active-ADR, and cross-link checks intact.
  3. **Repository hygiene gate**: Confirm `.scratch/` organization, valid ADR references, doc image resolution, glossary compliance, and version parity pass end-to-end.
- **Prior art**: Follows the exact contract-testing seam established in the prior `v3.0.0` user guide and upgrade guide specifications.

## Out of Scope

- Changing Antigravity host/client permission settings (specifically project-level **Turbo** permission preset, which must be configured directly by the user in Settings > Projects or the composer permission menu due to environment security boundaries).
- Modifying application runtime logic, API endpoints, database schema, or startup scripts (the single targeted CSS fix to make the **Mobile Companion** **Now Playing** overlay opaque was subsequently requested and completed directly; see **Further Notes**).
- Bumping `APP_VERSION` or creating Git tags / GitHub Releases.
- Editing the in-app `?` shortcut modal, changelog, domain glossary, or existing ADR documents.
- Committing screenshot-generation helper scripts into the repository.

## Further Notes

- All visual assets, documentation updates, and contract test updates described in this spec were implemented, visually verified, and validated during the preceding `/grill-with-docs` session (12/12 documentation contract tests passing and repository hygiene check passing).
- Pre-existing uncommitted working-tree edits outside the documentation/image/test scope were intentionally left untouched.
- During visual review of the generated **Mobile Companion** preview, a minor CSS shorthand issue was spotted on the **Now Playing** overlay (where the radial gradient overwrote the solid dark base background and let the underlying **Weekly Digest** text show faintly through). This was subsequently fixed directly in the **Mobile Companion** stylesheet and `docs/images/guide/04-mobile-companion-pwa.png` was re-captured and re-verified cleanly.
