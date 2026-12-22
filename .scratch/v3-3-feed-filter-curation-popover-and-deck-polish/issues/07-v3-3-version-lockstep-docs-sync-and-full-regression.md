# 07: v3.3.0 Version Lockstep, In-App Help, User Docs Sync & Full Regression

**What to build:** Finalize the **`v3.3.0`** release by synchronizing the version identifier across all four lockstep surfaces, updating in-app `#help-modal` copy, the primary user guide, changelog, and upgrade guide to match every shipped `v3.3.0` behavior (Bandcamp Feed Story-level four-gate noise filtering, violet-to-cyan inline SVG export icon, **Release List View** three-zone fixed-column layout, left-click **Floating Popover** curation with **Release**-level tri-state batch assignment on the **Floating Deck** header per **ADR-0009**, and updated **Floating Deck** tracklist/retry/playhead behavior), and completing full automated regression and repository hygiene verification.

**Blocked by:** `01: Bandcamp Feed Story-Level Four-Gate Noise Filter & Offline Fixture Suite`, `02: Distinct Violet-to-Cyan Export SVG Icon & Sidebar Toolbar Layout`, `03: Release List View Three-Zone Fixed-Column Grid & Container Query Degeneration`, `04: Single-Track Floating Popover Curation & Favorites Table Cleanup (ADR-0009)`, `05: Atomic Release Batch Playlist Endpoint & Floating Deck Header Tri-State Mode`, `06: Floating Deck 400px/320px Shell, Tracklist Polish, Active Retry & Waveform Playhead`

**Status:** ready-for-agent

- [ ] Application version constant, FastAPI declared version, primary README heading, and top CHANGELOG release entry are all bumped in lockstep to `v3.3.0`.
- [ ] In-app `#help-modal` copy accurately documents left-click `+ / ✓` **Floating Popover** curation (removing outdated right-click instructions), **Floating Deck** header **Release**-level controls, and updated shortcut/icon behavior with zero non-canonical terms (`作品`/`歌曲`).
- [ ] Primary README (including Feed noise filtering sections and Q&A), CHANGELOG (`v3.3.0` entry), and upgrade guide reflect all `v3.3.0` UI controls, export icon distinction, **Release List View** layout, **ADR-0009** curation workflow, and **Floating Deck** refinements.
- [ ] Full Python API + Node.js Player Harness test suite passes with zero failures or skipped regressions.
- [ ] Repository hygiene check passes cleanly (version lockstep, domain glossary copy, section anchors, inline JS syntax/semantics, Harness action/state indexing & coverage, ADR references, markdown images, and `.scratch/` structure).
