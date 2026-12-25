# Spec: Mobile Companion ISO Week Picker

Status: resolved

## Problem Statement

When using **Mobile Companion** to browse **Weekly Digests**, the week navigation bar only exposes previous (`‹`) and next (`›`) buttons for stepping one **ISO Week** at a time across a hardcoded window of the latest 16 weeks. Reaching an older **ISO Week** requires many repeated taps, the user cannot see calendar date ranges or jump directly to a target week, and older historical **ISO Weeks** stored in the **Evergreen Vault** beyond the initial 16-week window are completely unreachable from mobile. In addition, toggling the listened filter (`顯示已聽`) on resets the browsed week instead of keeping the user on the week they chose.

## Solution

Turn the **ISO Week** label at the center of the **Mobile Companion** week navigation bar into a tappable trigger that opens a Studio dark **Bottom Sheet** picker (matching the existing **Playlist** curation sheet), while keeping the existing `‹` / `›` buttons for single-week stepping.

- **Direct week jumping with calendar context**: Each row shows the **ISO Week** code (`YYYY-Www`), its compact calendar date range (`MM/DD ~ MM/DD`, matching **Desktop Studio**), and a count badge matching the active filter (`N 未聽` when hiding **Listened** **Releases**, `N 張` when showing all **Releases**). The currently browsed week is highlighted with a check marker, and if the **Active Release** is playing from a different week, that week displays an active-playback indicator.
- **On-demand historical loading**: Initial startup remains lightweight at 16 **ISO Weeks**. Whenever the backend reports additional matching weeks (`total_weeks > displayed_weeks`), the Bottom Sheet displays a button to load 16 more older **ISO Weeks** at a time, preserving the expanded window across background refreshes and filter toggles during the session.
- **Playback-safe & predictable state**: Selecting a different **ISO Week** updates only the browsed list without interrupting the **Active Release** or its cross-week queue, resets any expanded card, and scrolls the list back to the top. Toggling `顯示已聽` preserves the currently selected **ISO Week** when it still exists in the filtered response (falling back to the latest week with unlistened **Releases** otherwise).

## User Stories

1. As a mobile listener browsing **Weekly Digests**, I want to tap the current **ISO Week** label in the week bar to open a picker sheet, so that I can jump directly to any loaded week without tapping `‹` / `›` repeatedly.
2. As a mobile listener who prefers quick one-week nudging, I want the existing `‹` and `›` buttons beside the **ISO Week** label to remain available, so that I can still step to adjacent weeks in a single tap.
3. As a mobile listener picking an **ISO Week**, I want to see the compact calendar date range (`MM/DD ~ MM/DD`) beneath each `YYYY-Www` code, so that I can recognize weeks by calendar dates just like in **Desktop Studio**.
4. As a mobile listener browsing unlistened **Releases** (`顯示已聽` off), I want each **ISO Week** row to show its unlistened count (`N 未聽`), so that I can spot weeks with remaining triage work immediately without fabricating an unavailable total denominator.
5. As a mobile listener with `顯示已聽` turned on, I want each **ISO Week** row to show its total **Release** count (`N 張`) and include previously completed weeks, so that I can revisit past **Weekly Digests**.
6. As a mobile listener opening the picker sheet over a long list of weeks, I want the list to scroll automatically to center the currently selected **ISO Week**, so that I immediately see where I am.
7. As a mobile listener currently playing a **Track** from one **ISO Week** while browsing another, I want the week containing the **Active Release** to display a subtle playback indicator (`▸`) in the picker, so that I can jump straight back to what is playing.
8. As a mobile listener switching to another **ISO Week** in the picker, I want the **Active Release** playback and continuous cross-week queue to continue uninterrupted, so that exploring other weeks never cuts off my audio.
9. As a mobile listener switching to another **ISO Week**, I want the sheet to close immediately, any previously expanded **Release** card to collapse, and the list to scroll back to the top, so that I start cleanly at the top of the newly chosen week.
10. As a mobile listener tapping the already-selected **ISO Week**, the backdrop scrim, or the close button, I want the sheet to close without re-rendering or resetting my scroll position, so that accidental opens are harmless.
11. As a mobile listener whose **Evergreen Vault** contains more than 16 matching **ISO Weeks**, I want startup to remain fast by fetching only the latest 16 weeks initially, so that mobile data usage and initial load latency stay small.
12. As a mobile listener looking for older **Weekly Digests** beyond the first 16 weeks, I want a「載入更早週次（尚有 X 週）」button inside the picker when more weeks exist on the server, so that I can reach historical **ISO Weeks** on demand.
13. As a mobile listener tapping「載入更早週次」, I want it to fetch 16 more **ISO Weeks**, disable itself with a「載入中…」label while in flight, keep the sheet open, and append the newly loaded weeks cleanly, so that I never trigger duplicate requests or lose context.
14. As a mobile listener whose「載入更早週次」request fails due to transient connectivity issues, I want to see an error toast while keeping all previously loaded weeks intact, so that a flaky mobile connection never clears my list.
15. As a mobile listener who expanded the loaded window beyond 16 weeks, I want that expanded limit preserved across foreground refreshes and filter toggles during the current session, so that returning to the app does not silently collapse older weeks I already loaded.
16. As a mobile listener with `<= 1` **ISO Week** loaded and no older weeks available on the server, I want the dropdown chevron hidden and the picker trigger disabled, so that I am not invited to open a pointless single-item picker.
17. As a mobile listener with only 1 **ISO Week** currently loaded while older weeks still exist on the server (`total_weeks > displayed_weeks`), I want the picker trigger to stay enabled, so that I can still open the sheet and load earlier weeks.
18. As a mobile listener who selected a specific **ISO Week** and then toggles `顯示已聽` on or off, I want to stay on that selected **ISO Week** if it exists in the refreshed results (and only fall back to the default initial week when it does not), so that toggling the filter does not unexpectedly jump me away.
19. As a mobile listener whose `顯示已聽` filter is off, I want fully **Listened** **ISO Weeks** to remain excluded from the picker, matching the canonical unlistened view behavior.
20. As a mobile listener on a narrow phone screen, I want the compact week bar header to retain only `YYYY-Www`, its count chip, and the subtle `▾` cue (keeping the full date range inside the picker sheet), so that the header never wraps or overflows.
21. As a mobile listener encountering the empty unlistened state (`這一批都聽完啦`), I want the existing quick button to reveal **Listened** **Releases** to keep working as before.

## Implementation Decisions

### UI Shell & Styling
- Reuse the existing **Bottom Sheet** scrim, header, scrollable list, and button visual tokens used by **Playlist** curation in **Mobile Companion** so both sheets share identical dark-theme aesthetics, safe-area padding, and `max-height` scrolling behavior.
- Convert the center week label inside the week bar into an accessible button displaying `YYYY-Www`, the count chip, and a subtle `▾` indicator; disable it and hide `▾` when the picker has at most one loaded week and no unloaded older weeks on the server.
- Render each picker row with the **ISO Week** code, compact calendar date range (`MM/DD ~ MM/DD`), active-filter count badge (`N 未聽` or `N 張`), selected state highlight (`✓`), and an optional playing-elsewhere indicator (`▸`) when the **Active Release** is playing from a different **ISO Week**.
- Do not allow concurrent overlay stacking with the existing **Playlist** curation sheet or full-screen Now Playing sheet.

### Pure Helper Logic (Shared Testable Core)
- Extract pure **ISO Week** utilities into **Mobile Companion**'s shared core module so they match **Desktop Studio** conventions and remain directly unit-testable outside a browser:
  - ISO week calendar date-range formatter (`start`, `end`, `full`, and `compact` `MM/DD ~ MM/DD` computed in UTC from the ISO 8601 Jan-4 anchor rule).
  - Picker model / view-state builder computing whether the trigger is enabled, per-row metadata (`week`, `dateRange`, `countLabel`, `isSelected`, `isPlayingWeek`), remaining unloaded week count (`Math.max(0, totalWeeks - displayedWeeks)`), and whether to show the load-more button.
  - Week-limit expansion helper computing the next `limit_weeks` increment (`+16` per request, bounded appropriately once all weeks are loaded) and preserving the expanded session limit across refreshes.

### State, API Reuse & Documentation Alignment
- Reuse the existing releases list endpoint without any backend API or database schema changes: pass the session's `limitWeeks` (initialized to `16`) and track `totalWeeks` and `displayedWeeks` from the response.
- Reuse the existing loading guard during「載入更早週次」requests; on failure, surface an error toast and preserve existing loaded weeks and the previous `limitWeeks` value.
- On switching to a different **ISO Week**, close the sheet, update `selectedWeek`, clear `expandedReleaseId`, re-render the weekly list, and reset the scroll container to top without touching **Active Release** playback state or queue progression.
- On tapping the already-selected **ISO Week**, backdrop scrim, or close button, close the sheet without re-rendering or altering scroll position.
- When opening the picker sheet, center the active week row inside the scrollable sheet list.
- Change the `顯示已聽` toggle handler to always attempt preserving `selectedWeek` across filter switches, falling back to the initial-week heuristic only when the previously selected week is absent from the refreshed list.
- Update the existing mobile companion architectural decision record's line describing Bottom Sheet usage so it reflects both **Playlist** curation and **ISO Week** selection.
- Keep the domain glossary unchanged because all concepts reuse existing canonical terms (**ISO Week**, **Weekly Digest**, **Evergreen Vault**, **Mobile Companion**, **Desktop Studio**, **Release**, **Listened**, **Active Release**).
- Sync user-facing documentation per repository conventions when UI controls change (`README.md`, `CHANGELOG.md`, `docs/UPGRADE.md`, and the desktop help modal if it documents mobile navigation controls).

## Testing Decisions

- **Highest existing seam**: Reuse the existing **Mobile Companion** behavior test suite that runs the shared UMD core module in Node.js (and performs lightweight template/script/CSS wiring contract assertions) rather than introducing a new browser test framework or mocking layer.
- **What makes a good test**: Assert observable inputs/outputs and contracts only—never internal CSS details beyond required interactive hooks.
- **Test coverage**:
  - ISO week date-range formatting across standard weeks, year-boundary weeks (e.g., weeks spanning December/January), and malformed inputs.
  - Picker model computation for:
    - Single loaded week with no remaining weeks → trigger disabled, chevron hidden.
    - Single loaded week with remaining unloaded weeks → trigger enabled, load-more shown with exact remaining count.
    - Unlistened filter vs. `顯示已聽` filter count labels (`N 未聽` vs. `N 張`).
    - Highlighting the selected week and marking a separate playing week (`isPlayingWeek`) while not falsely marking unrelated weeks.
  - Pagination step calculation (`16 → 32 → ...`) and hiding load-more once `displayedWeeks >= totalWeeks`.
  - Wiring contract checks confirming:
    - The week bar trigger and picker Bottom Sheet markup/handlers exist.
    - `loadWeekly` uses session `limitWeeks` (default `16`) and stores `totalWeeks` / `displayedWeeks`.
    - `顯示已聽` toggle preserves the currently selected **ISO Week** when still present.
    - Loading failure preserves existing week data and surfaces an error toast.
    - Switching weeks clears `expandedReleaseId` and scrolls content back to top without stopping playback.
    - Existing mobile behavior tests remain green alongside repo hygiene checks.

## Out of Scope

- Backend API changes or new endpoints (e.g., single-week fetch endpoint or lightweight week-summary endpoint).
- Showing `unlistened / total` denominators while `顯示已聽` is off (since the backend filters out **Listened** **Releases** in that mode).
- Date-range text or extra metadata inside the compact `.m-week-bar` header itself.
- Multi-week range selection, year grouping headers, or text search inside the picker.
- Changes to **Desktop Studio**'s sidebar timeline or week navigation.
- Persisting the expanded `limitWeeks` value across full page reloads or app restarts (`localStorage`).
- Changes to `CONTEXT.md` or creation of a new ADR (the change is low-risk, reversible, and reuses existing endpoints).

## Further Notes

- Related ADR: **ADR-0010** (`Mobile Companion PWA via Tailscale Serve`) currently states that the Bottom Sheet is used *solely* for **Starred** toggling and **Playlist** assignment; update that sentence alongside implementation so the ADR stays accurate.
- This feature intentionally requires zero backend modifications, making it a single self-contained mobile vertical slice.
- Follow repository pre-commit conventions when implementing: run targeted mobile tests plus repo hygiene checks during iteration, and let the pre-commit hook run the full suite once.
