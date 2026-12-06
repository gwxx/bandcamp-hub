# 01: Floating Deck Shell, Three-Stage Collapse, Dual Glass Themes & Tempo Adjust

**What to build:** Replace the full-width bottom docked player and its upward popovers with a compact translucent floating Deck anchored at the bottom-right by default, freely draggable by its header with persisted viewport-clamped coordinates, collapsible across three stages (Full Deck, Compact Deck, and Mini Pill), and switchable between Dark Studio Frosted Glass (default) and Light Bandcamp Deck Frosted Glass inside Deck settings. Preserve all existing playback transport controls, `1/3` / `1/2` / `2/3` cue jumps, shuffle/loop, volume, **Starred** and **Listened** actions, Bandcamp external link, **Active Release** / **Selected Release** identity anchoring, **Audition History** dimming, deferred **Listened** commit, and keyboard shortcuts, while upgrading the collapsible Tempo Adjust drawer with a `Key Lock` toggle and a switchable `±20%` / `±8%` fine-control range.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Playing any **Release** opens the translucent floating Deck anchored at the bottom-right (~380–420px wide) instead of a full-width bottom bar, leaving the **Weekly Digest** timeline unobscured across the rest of the viewport.
- [x] Dragging the Deck header repositions the floating window smoothly across the screen, persists coordinates in client storage across reloads, and automatically clamps coordinates inside the visible viewport on mount and window resize.
- [x] Clicking the bottom chevron toggles between **Full Deck** (showing header, waveform/progress slot, transport, BPM/Key bar, and scrollable **Track** table) and **Compact Deck** (folding the **Track** table away).
- [x] Clicking the header minimize control collapses the Deck into a corner **Mini Pill** displaying cover art, play/pause, active title, BPM/Key summary, slim progress bar, and a one-click restore button; clicking close stops playback, commits any pending deferred **Listened** state, and hides the Deck.
- [x] The Deck defaults to Dark Studio Frosted Glass and provides a persisted Dark / Light Frosted Glass switch inside its settings menu (`🔧`).
- [x] Clicking the turntable icon toggles the collapsible Tempo Adjust drawer containing a persisted `Key Lock` switch (default on, controlling pitch preservation), a switchable `±20%` (`0.80x–1.20x`) and `±8%` (`0.92x–1.08x`) speed range (safely clamping active pitch when entering fine mode), `-1 BPM` / `+1 BPM` nudges, and `1.0x` reset, while preserving active pitch multiplier across **Track** switches and recalculating **Effective BPM** live.
- [x] All existing DJ controls and keyboard shortcuts (`Space`, `←/→`, `1/2/3`, `[/]`, `J/K`, `S`, `L`, `O`, `T`, `M`, `Esc`), cross-tab playback sync, **Active Release** / **Selected Release** highlighting, and multi-track **Audition History** + full-release **Listened** gate remain green in the unified end-to-end player harness without regressions.
