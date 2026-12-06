# 03: Interactive Three-Band Frequency Waveform & Playable Fallback

**What to build:** Render an interactive HiDPI 3-band stacked frequency waveform (Low, Mid, and High bands in theme-aware color shades) inside the floating Deck so DJs can visually inspect intros, drops, and breakdowns and scrub precisely with pointer click, drag, and hover time tooltips, overlaid with subtle `1/3`, `1/2`, and `2/3` cue markers. While a **Track** is downloading, analyzing, or failed, provide an immediately interactive linear progress bar with a subtle loading shimmer in the same footprint so playback and seeking are never blocked, fading the waveform smoothly into place once analysis finishes without interrupting audio.

**Blocked by:** 02 (Active-Track Auto-Analysis Tracer Bullet (Local WASM Worker, Proxy Resilience & SQLite Cache))

**Status:** resolved

- [x] When a **Track** has cached 3-band waveform peaks, the Deck renders a crisp HiDPI canvas stacking Low, Mid, and High amplitude envelopes in three harmonious shades adapted to the active Dark or Light frosted-glass theme.
- [x] Audio to the left of the vertical playhead renders in desaturated grayscale, and subtle vertical guide markers appear at `1/3`, `1/2`, and `2/3` of the **Track** duration.
- [x] Clicking or dragging anywhere on the waveform seeks playback accurately, displays a hover timestamp tooltip tracking pointer position, and preserves cumulative unpaused playback time semantics for the **Audition History** / **Listened** timer.
- [x] Before waveform analysis finishes (or when analysis fails / yields partial BPM-only data without waveform peaks), the exact waveform slot displays an immediately clickable and draggable linear progress bar (with a non-blocking shimmer animation during active download/analysis) so playback and seeking work immediately via native audio streaming.
- [x] When analysis completes mid-playback, the 3-band waveform transitions smoothly into view synchronized to the live playhead without pausing, restarting, or glitching audio playback.
- [x] Verified end-to-end in the unified player harness covering cached waveform rendering, fallback seeking prior to completion, live transition upon analysis completion, and theme-switching updates.
