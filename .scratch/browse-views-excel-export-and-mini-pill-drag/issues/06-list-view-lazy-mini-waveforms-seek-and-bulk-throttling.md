# 06: Release List View Lazy 3-Band Mini Waveforms, Click-to-Seek & Bulk-Expand Throttling

**What to build:** Upgrade analyzed **Track** rows in **Release List View** with interactive 3-band frequency mini waveforms drawn from cached track waveform data, allowing one-click playback and fractional seeking directly from any expanded row, displaying a live progress playhead on the currently playing **Track**, and enforcing `IntersectionObserver` lazy canvas rendering plus redraw throttling so expanding 20+ **Releases** simultaneously stays smooth.

**Blocked by:** 05: Browse View Switcher & Rekordbox-Style Release List View

**Status:** resolved

- [x] Analyzed **Tracks** in **Release List View** render a 3-band (`low` / `mid` / `high`) mini waveform canvas from persisted `tracks_json` waveform data (sharing core 3-band bar drawing logic with **Floating Deck** and adapting cleanly to theme/notation updates) without re-fetching audio.
- [x] Clicking at any horizontal position on an analyzed **Track**'s mini waveform immediately plays that **Track** (switching **Active Release** / active track if needed) and seeks playback to the corresponding fractional timestamp.
- [x] While a **Track** is actively playing, its visible mini waveform in **Release List View** renders a synchronized progress playhead whose redraws are throttled (updating only the active **Track**'s canvas rather than re-rendering all expanded rows).
- [x] Mini waveform canvases use `IntersectionObserver` lazy rendering so off-screen expanded **Track** rows defer canvas drawing until entering (or approaching) the viewport.
- [x] End-to-end player harness tests verify static 3-band mini waveform drawing for analyzed **Tracks**, click-to-seek on both active and inactive **Tracks**, active playhead synchronization, and lazy `IntersectionObserver` gating + redraw isolation when 20+ **Releases** are expanded simultaneously.
