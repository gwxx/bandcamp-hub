# 04: Release Card View Inline Track Metadata, Widescreen Proportions & Arrow-Key Navigation

**What to build:** Optimize **Release Card View** for widescreen DJ curation by widening the main workspace container to `1920px`, narrowing the left **ISO Week** timeline sidebar, deferring the 4-column card grid breakpoint to ultra-wide viewports (`1720px+`), displaying compact **Base BPM** and primary key (`K1`) alongside duration on analyzed **Tracks** inside each **Release** card (live-synced with global key notation while keeping unanalyzed rows uncluttered), and adding `ArrowUp` / `ArrowDown` cursor navigation for **Selected Release**.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Each analyzed **Track** row inside a **Release** card displays its **Base BPM** and primary key `K1` (formatted in the active `Camelot` or `Musical` notation and updating live when the **Floating Deck** notation setting changes) next to the track duration on the right side of the row.
- [x] Unanalyzed **Tracks** inside **Release** cards display only the play indicator and duration on the right without noisy placeholder text or dashes.
- [x] The main workspace container (along with matching top banner and pagination wrappers) expands its max-width from `1560px` to `1920px`, narrows the desktop **ISO Week** timeline sidebar to `240px` (`w-60`), and defers the 4-column card grid breakpoint to `1720px+` (`xl: 3 cols`, `1720px+: 4 cols`) so cards have ample horizontal room for inline **Track** metadata.
- [x] Pressing `ArrowUp` or `ArrowDown` (outside text inputs and open modals) prevents default page scrolling, steps **Selected Release** backward or forward just like `K` / `J`, and smoothly scrolls the newly **Selected Release** into view.
- [x] End-to-end player harness tests verify inline card **Track** `BPM`/`K1` rendering, clean unanalyzed **Track** rows, live `Camelot` ↔ `Musical` re-rendering on cards, widescreen container/grid classes, and `ArrowUp` / `ArrowDown` **Selected Release** navigation.
