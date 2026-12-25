# 01: ISO Week 選擇器 Bottom Sheet 與直接跳轉

**What to build:** Let **Mobile Companion** listeners tap the center **ISO Week** label inside the week navigation bar (keeping `‹` / `›` buttons for single-week stepping) to open a Studio dark **Bottom Sheet** listing loaded **ISO Weeks** and jump straight to any week without interrupting **Active Release** playback.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Center **ISO Week** label in the week bar becomes an accessible button displaying `YYYY-Www`, the active-filter count chip (`N 未聽` / `N 張`), and a subtle `▾` chevron, while keeping `‹` and `›` single-week buttons intact and preventing wrapping on narrow phone screens.
- [x] Tapping the button opens a Studio dark **Bottom Sheet** matching the existing **Playlist** curation sheet styling, safe-area padding, and scrollable `max-height` behavior (never stacking concurrently over the curation sheet or full-screen Now Playing sheet).
- [x] Each row shows the **ISO Week** code (`YYYY-Www`), its compact calendar date range (`MM/DD ~ MM/DD`, computed in UTC using the ISO 8601 Jan-4 anchor rule to match **Desktop Studio**), and its active-filter count badge (`N 未聽` when hiding **Listened** **Releases**; `N 張` when `顯示已聽` is on, without fabricating an unavailable denominator in unlistened mode).
- [x] The currently browsed **ISO Week** row is highlighted with a check marker (`✓`); when the **Active Release** is playing from a different **ISO Week**, that row displays a subtle playback marker (`▸`).
- [x] Opening the picker sheet automatically scrolls the list so the currently selected **ISO Week** is centered in view.
- [x] Selecting a different **ISO Week** closes the sheet immediately, switches the browsed week, collapses any previously expanded **Release** card, and scrolls the weekly content list back to the top without interrupting **Active Release** playback or its continuous cross-week queue.
- [x] Tapping the already-selected **ISO Week**, backdrop scrim, or close button dismisses the sheet without re-rendering or resetting scroll position.
- [x] When at most one **ISO Week** is loaded and no unloaded older weeks exist on the server, the `▾` chevron is hidden and the picker trigger is disabled.
- [x] Toggling `顯示已聽` on or off preserves the currently selected **ISO Week** when it still exists in the refreshed response, falling back to the default initial-week heuristic only when absent; fully **Listened** **ISO Weeks** remain excluded when `顯示已聽` is off.
- [x] Shared testable core pure helpers cover ISO week date-range formatting (including year boundaries and malformed inputs) and picker view-state modeling (trigger enablement, count labels, selected marker, playing-elsewhere marker), verified through the existing Node.js-backed mobile behavior test suite plus lightweight wiring contract checks.
