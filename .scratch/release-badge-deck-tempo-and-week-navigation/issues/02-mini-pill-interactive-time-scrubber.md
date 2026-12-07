# 02: Floating Deck Mini Pill Interactive Time Scrubber

**What to build:** Upgrade the static progress bar inside the **Floating Deck** `Mini Pill` into an interactive click-and-drag time scrubber isolated from window dragging, complete with an enlarged clickable hit zone, hover/drag thumb, viewport-aware hover time preview tooltip, and `elapsed / duration` time display—so users can audition and seek across a **Track** without expanding the player while keeping the rest of the `Mini Pill` freely draggable and visually compact.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] The `Mini Pill` time readout displays `elapsed / duration` (for example `1:23 / 4:50`) and stays synchronized across track load, metadata load, playback progress updates, seeking, and keyboard seek shortcuts (`ArrowLeft`/`ArrowRight`, `1`/`2`/`3`).
- [x] Clicking anywhere on the `Mini Pill` progress bar jumps playback immediately to that timestamp, and pressing and dragging across the bar scrubs playback continuously with a visible thumb and updated progress fill, keeping `Full Deck` / `Compact Deck` and active **Release List View** mini waveforms in sync.
- [x] The `Mini Pill` scrubber exposes a vertical hit zone of at least `16px` marked as non-draggable (`data-no-drag`) and excluded by the **Floating Deck** drag gesture handler so clicking or dragging the progress bar never moves the `Mini Pill` window or mutates persisted coordinates, while non-button areas outside the scrubber remain freely draggable.
- [x] Hovering over the `Mini Pill` progress bar shows a preview timestamp tooltip above the rail by default and automatically flips the tooltip below the rail whenever the `Mini Pill` sits near the top edge of the viewport (insufficient clearance, e.g., `< 36px`) so the preview is never clipped.
- [x] Clicking or dragging the `Mini Pill` scrubber while audio is paused updates the playback position without auto-playing; clicks, drags, and hover tooltips are safely ignored whenever audio duration is unavailable (`NaN` or `<= 0`).
- [x] The `Mini Pill` remains compact without adding extra `±10s` seek buttons or a mini waveform canvas.
- [x] Full-stack interactive harness tests cover `Mini Pill` click and drag seeking, non-drag isolation (`bc_hub_deck_pos` unchanged during scrub and draggable outside), `elapsed / duration` formatting, pause preservation, invalid-duration guard, and top-edge tooltip flip.
