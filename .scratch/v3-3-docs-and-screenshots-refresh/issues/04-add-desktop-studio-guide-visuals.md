# 04: Add flagship `v3.3.0` Desktop Studio guide visuals & list-view prose

**What to build:** Add three new annotated **Dark Studio** walkthrough visuals showcasing flagship `v3.3.0` **Desktop Studio** features—**Release List View** with `v3` stacked RGB mini waveforms, **Floating Deck** (`400px` Full and `320px` Mini Pill) with glowing playhead and dual-level controls, and **ADR 0009** left-click **Playlist** popover paired with the 14-column **Starred Export** modal—and update the primary user guide to embed them alongside the per-week expand-all/collapse-all toggle documentation.

**Blocked by:** 01: Isolated synthetic `v3.3.0` demo server & raw capture pipeline

**Status:** resolved

- [x] **Release List View** visual highlights the three-zone fixed grid, per-week expand-all/collapse-all control, `v3` stacked RGB mini waveforms, separated **Track** count vs. **Analysis Completeness** denominator, and locked/unplayable **Track** indicators
- [x] **Floating Deck** visual pairs `400px` Full Deck (`v3` waveform with glowing cyan playhead and triangle marker, 7-column track table, `↻ --` failed retry) with `320px` Mini Pill interactive scrubber and header vs. track-row hierarchy notes
- [x] **Playlist** & export visual pairs the flat favorites view and open **ADR 0009** left-click floating popover (with the violet-cyan export button highlighted) alongside the 14-column **Starred Export** modal
- [x] Primary user guide documents the per-week `全部展開` / `全部收合` toggle in §4.2 and embeds all three visuals cleanly in their corresponding sections

## Comments

- Generated and visually verified all three new Desktop Studio guide PNGs (fine-tuning bounding-box alignment on the List View controls and the sidebar export button) and embedded them in the primary user guide Chapter 4.
