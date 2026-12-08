# 03: v3.0.0 Changelog Consolidation & Cross-Surface Parity Verification

**What to build:** Prepend a single consolidated `v3.0.0 - Studio Edition (目前最新版本) - 2026-12` release entry to the project changelog summarizing all four shipped milestones since `v2.1.0` across four thematic sections (Floating Deck & Local Audio Analysis/RYB Waveform, Dual Browse Views & ISO Week Navigation, Track-Level Starring under **ADR-0005** & 12-Column **Starred Export**, and Playback Resilience & HTTP 429 Rate-Limit Protection), followed by an explicit `v2.1.0 → v3.0.0` upgrade and automatic startup migration note. Preserve the historical `v2.1.0`, `v2.0.0`, and `v1.0.0` entries as accurate historical records—removing the `(目前最新版本)` marker from `v2.1.0` and adding a brief historical note next to `ADR 0004` under `v2.0.0` clarifying it was superseded by `ADR 0005` in `v3.0.0`. Complete the automated regression suite with changelog contract assertions and cross-surface parity checks confirming that the declared FastAPI version, primary user guide version/edition, and latest changelog heading stay strictly synchronized, then verify the entire test suite and repository hygiene gate pass cleanly.

**Blocked by:** 01: App Version Alignment & In-App Help Modal Synchronization, 02: v3.0.0 Studio Edition Primary User Guide Overhaul

**Status:** resolved

- [x] The changelog leads with `## [v3.0.0] - Studio Edition (目前最新版本) - 2026-12`, organized into clear thematic highlights covering all shipped features since `v2.1.0` plus an explicit `v2.1.0 → v3.0.0` upgrade and automatic migration note.
- [x] Historical `v2.1.0`, `v2.0.0`, and `v1.0.0` changelog sections remain intact, `(目前最新版本)` is removed from `v2.1.0`, and `v2.0.0`'s reference to `ADR 0004` clearly notes it was superseded by `ADR 0005` in `v3.0.0`.
- [x] Automated contract tests verify changelog structure, historical preservation, and cross-surface version/edition parity across FastAPI OpenAPI metadata, the primary user guide, and the changelog.
- [x] The full test suite and repository hygiene check pass with zero regressions or warnings.
