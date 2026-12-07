# 01: Release Header Analysis Completeness Cleanup & Multi-Track BPM Isolation

**What to build:** Remove representative **Track** BPM and Key text from **Release** headers in both **Release Card View** and **Release List View** across all **Releases** (including single-track **Releases**), leaving the four-state **Analysis Completeness** badge focused strictly on completion status and analyzed **Track** count (`completed/total`, or gray dot only for unanalyzed and **Degraded Releases**). Simultaneously isolate multi-track **Floating Deck** BPM resolution so unanalyzed **Tracks** on multi-track **Releases** never inherit Track 1's cached BPM, while preserving database compatibility and **Degraded Release** **Starred Export** fallback.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] **Release** headers in both **Release Card View** and **Release List View** never display representative **Track** BPM or Key text for either multi-track or single-track **Releases**.
- [x] The **Analysis Completeness** badge on **Release** headers displays green/amber/red dot plus `completed/total` for `Complete`, `Partial`, and `Failed` states (when playable **Tracks** >= 1), and displays only the gray dot (with no `0/N` or `0/0` text) for `Unanalyzed` **Releases** and **Degraded Releases** (zero playable **Tracks**), while retaining full descriptive hover tooltips.
- [x] Per-**Track** inline **Base BPM** and key displays in **Release Card View** (`K1`) and expanded **Release List View** (`K1` / `K2`) remain intact and continue updating live when switching between `Camelot` and `Musical` key notation.
- [x] When playing or inspecting an unanalyzed **Track** on a multi-track **Release** whose first **Track** is already analyzed, **Floating Deck** displays `-- BPM` and an "analyze current track" prompt rather than inheriting Track 1's cached BPM into readouts, edit defaults, or nudge baselines (legacy **Release**-level BPM fallback applies strictly to single-track **Releases**).
- [x] Existing SQLite schema and **Degraded Release** **Starred Export** fallback behavior remain untouched with zero regressions.
- [x] Full-stack interactive harness tests verify **Release** header badges across both browse views (single-track, multi-track, all four **Analysis Completeness** states, and **Degraded Releases**) and verify multi-track unanalyzed **Track** BPM isolation.
