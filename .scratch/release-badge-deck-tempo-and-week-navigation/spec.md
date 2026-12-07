# Spec: Release Header Cleanup, Floating Deck Mini Pill Scrubber & Unified Tempo/BPM Panel, and ISO Week Navigation

Status: ready-for-agent

## Problem Statement

Users curating their **Weekly Digest** and auditioning music in **Bandcamp Hub** currently run into five usability and clarity defects across browse views, the **Floating Deck**, and the **ISO Week** timeline:

1. **Misleading representative BPM and Key on Release headers (BUG)**: In both **Release Card View** and **Release List View**, the **Analysis Completeness** badge next to each **Release** title displays the representative **Track**'s (typically Track 1's) **Base BPM** and primary key. For multi-track **Releases**, individual **Tracks** often have different tempos and keys, making a **Release**-level BPM/Key readout useless and misleading—especially since every **Track** row already displays its own **Base BPM** and key. Furthermore, when auditing an unanalyzed **Track** on a multi-track **Release**, parts of the **Floating Deck** still fall back to the parent **Release**'s cached BPM, leaking Track 1's tempo onto later unanalyzed **Tracks**.
2. **No playback seeking when Floating Deck is collapsed to Mini Pill**: While `Full Deck` and `Compact Deck` expose the interactive 3-band waveform and progress scrubber, shrinking the **Floating Deck** into `Mini Pill` mode leaves only a static progress indicator inside a container whose entire body acts as a window drag handle. Users cannot scrub or jump to another point in a **Track** without expanding the deck, and the `Mini Pill` time display omits total track duration.
3. **Confusing duplication between TEMPO ADJUST and the BPM calibration panel**: The **Floating Deck** exposes two separate buttons (`🎛️` in the transport bar and the BPM readout row) that open two stackable inline drawers—one labeled `TEMPO ADJUST` and the other labeled `🎛️ DJ TEMPO & BPM`—both containing `-1` and `+1` BPM buttons. In reality, they control two distinct DJ concepts: temporary real-time playback speed (**Effective BPM** / pitch multiplier, not persisted) versus persistent **Base BPM** calibration (saved to the database). Worse, inside the calibration panel, `-1`/`+1` saves and locks immediately while `-2`/`+2` stages an unsaved draft requiring a separate confirmation click.
4. **No indicator of the currently viewed ISO Week**: While scrolling through long **Weekly Digests** or jumping across weeks, neither the left `ISO WEEKS` sidebar nor the main content column indicates which **ISO Week** the user is currently viewing, making orientation difficult in deep lists and on narrower viewports where the sidebar is hidden.
5. **Truncated ISO Week date ranges**: In the compact left `ISO WEEKS` sidebar, each row crams the week code, compact date range, and unlistened/total badge onto a single truncated line, clipping the end date with an ellipsis. In the main workspace, **ISO Week** headers also lack responsive wrapping protection when paired with action buttons on narrower viewports.

## Solution

Without altering the SQLite database schema, preserving backward compatibility for **Degraded Release** **Starred Export** fallback and the one-way curation state machine (ADR-0004), this specification delivers five coordinated fixes and UX refinements:

1. **Purify Release headers to Analysis Completeness only**: Remove representative **Track** BPM and Key text from **Release** headers across both **Release Card View** and **Release List View** for all **Releases** (including single-track **Releases**). Keep the four-state **Analysis Completeness** badge showing the colored status dot and analyzed **Track** count (`completed/total`, or dot-only for unanalyzed and **Degraded Releases**), matching the **Floating Deck** summary badge, and prevent unanalyzed **Tracks** on multi-track **Releases** from inheriting Track 1's BPM.
2. **Make the Mini Pill progress bar an interactive time scrubber**: Upgrade the `Mini Pill` progress bar into a click-and-drag scrubber isolated from window dragging, with an enlarged vertical hit zone, hover/drag thumb, viewport-aware hover time preview tooltip, and `elapsed / duration` readout—keeping the rest of the `Mini Pill` freely draggable and visually compact.
3. **Unify TEMPO ADJUST and Base BPM Calibration into one tabbed panel**: Remove the duplicate standalone `🎛️` button and make the BPM summary row the sole toggle for a single **Tempo & BPM** panel with two clearly labeled tabs: **播放變速 (Tempo)** for temporary **Effective BPM** playback pitch and **基準校正 (Base BPM)** for persistent track tempo calibration. Standardize the **Base BPM** save model by removing redundant staged `-2`/`+2` controls and the two-step save button, and simplify the deck BPM readout to stay clean at native `1.00x` speed while clearly highlighting pitched playback.
4. **Add dual active ISO Week indicators**: Highlight the currently visible **ISO Week** continuously in the left `ISO WEEKS` sidebar via Scroll-Spy (with sidebar auto-scroll follow, anti-flicker click locking, bottom-of-page handling, and keyboard-navigation sync), and make each main-content **ISO Week** header sticky beneath the top navigation bar at a z-index safely below top notification banners and the **Floating Deck**.
5. **Display complete ISO Week date ranges without widening the sidebar**: Convert each left-sidebar `ISO WEEKS` item into a clean two-line layout (bold `YYYY-Www` above full `MM/DD ~ MM/DD` with no ellipsis truncation, alongside the vertically centered count badge) while keeping the compact sidebar width intact, and add responsive wrapping protection to main-content **ISO Week** headers.

## User Stories

1. As a DJ user browsing **Release Card View**, I want **Release** headers to never display a representative **Track**'s BPM or Key, so that I do not mistake Track 1's tempo or key for the entire **Release**.
2. As a DJ user browsing **Release List View**, I want collapsed and expanded **Release** summary rows to omit representative **Track** BPM and Key, so that BPM and Key remain strictly associated with individual **Track** rows.
3. As a DJ user viewing a single-track **Release**, I want its **Release** header to follow the exact same rule (no BPM/Key on the header), because its **Track** row inside the card tracklist or expanded list row already presents its **Base BPM** and key.
4. As a DJ user scanning analysis progress across my **Weekly Digest**, I want each **Release** header in both **Release Card View** and **Release List View** to keep its four-state **Analysis Completeness** badge showing the colored dot plus `completed/total` for `Complete`, `Partial`, and `Failed` states—matching the **Floating Deck** header—so that I can tell at a glance how many playable **Tracks** have been analyzed.
5. As a DJ user viewing an unanalyzed **Release** or a **Degraded Release** (zero playable preview **Tracks**), I want its **Analysis Completeness** badge to render only the gray status dot without noisy `0/N` or `0/0` text while retaining the hover tooltip, so that headers stay clean and accurate.
6. As a DJ user switching key notation between `Camelot` and `Musical`, I want per-**Track** inline keys in **Release Card View** (`K1`) and expanded **Release List View** (`K1` / `K2`) to keep updating live while **Release** headers remain unaffected.
7. As a DJ user auditing a multi-track **Release** where Track 1 is analyzed and Track 2 is still unanalyzed, I want Track 2 to display `-- BPM` and an "Analyze current track" prompt without inheriting Track 1's cached BPM into readouts, inputs, or nudge controls, so that each **Track**'s tempo state stays independent.
8. As a DJ user exporting **Starred** **Degraded Releases**, I want existing database compatibility and **Starred Export** fallback behavior to remain intact without destructive migrations, so that historical records never break.
9. As a user with **Floating Deck** collapsed into `Mini Pill` mode, I want to click anywhere along the `Mini Pill` progress bar to jump playback immediately to that timestamp, so that I can audition different sections of a **Track** without expanding the player.
10. As a user with **Floating Deck** in `Mini Pill` mode, I want to press and drag smoothly across the `Mini Pill` progress bar to scrub audio time continuously with a visible thumb and updated progress fill, so that fine positioning feels as responsive as the full deck.
11. As a user scrubbing the `Mini Pill` progress bar, I want the scrubber hit area to be tall enough to grab easily and completely isolated from window dragging, so that dragging playback time never accidentally moves the `Mini Pill` across the screen while dragging the cover, title, or blank header area still moves it freely.
12. As a user hovering over the `Mini Pill` progress bar, I want a time preview tooltip showing the target timestamp—and automatically flipping below the bar when the `Mini Pill` is positioned near the top edge of the viewport—so that the preview is never clipped off-screen.
13. As a user viewing the `Mini Pill`, I want the time readout to show `elapsed / duration` (for example `1:23 / 4:50`) synchronized on track load, metadata load, playback updates, and seeking—without cluttering the capsule with extra `±10s` seek buttons—so that I know my exact position in the **Track** at a glance.
14. As a user scrubbing the `Mini Pill` while audio is paused, I want playback to remain paused at the newly selected timestamp rather than auto-playing, matching the `Full Deck` scrubber behavior.
15. As a user interacting with the `Mini Pill` before audio metadata finishes loading (invalid or unknown duration), I want clicks, drags, and hover tooltips on the progress bar to be ignored gracefully without errors or bogus `0:00` previews.
16. As a user in `Mini Pill` mode using keyboard seek shortcuts (`ArrowLeft`/`ArrowRight` ±10s and `1`/`2`/`3` fractional jumps), I want the `Mini Pill` progress bar and `elapsed / duration` readout to update immediately in sync with the audio position.
17. As a DJ user operating **Floating Deck**, I want the duplicate standalone `🎛️` Tempo button removed from the transport bar and consolidated into the BPM summary row (with a clear `🎛️` icon and expand/collapse chevron) as the single entry point, so that I am never confused by two separate BPM/Tempo triggers.
18. As a DJ user opening the unified **Tempo & BPM** panel, I want two clearly labeled tabs—**播放變速 (Tempo)** for temporary real-time playback speed (**Effective BPM**) and **基準校正 (Base BPM)** for persistent database tempo calibration—so that the boundary between temporary audition pitch and saved track metadata is unmistakable.
19. As a DJ user toggling the unified **Tempo & BPM** panel from closed, I want it to open automatically on **播放變速 (Tempo)** when the active **Track** already has a **Base BPM**, and automatically on **基準校正 (Base BPM)** when the active **Track** is unanalyzed, so that the most immediately useful tool is one click away.
20. As a DJ user opening the unified **Tempo & BPM** panel while the manual Key editor is open (or vice versa), I want the other inline panel to close automatically, and pressing `Esc` to dismiss the active inline panel before closing the **Floating Deck**, so that the floating card never stacks awkwardly tall.
21. As a DJ user glancing at the **Floating Deck** BPM summary row (and `Mini Pill` metadata line), I want native `1.00x` playback to display concisely as `124 BPM` (or `-- BPM` when unanalyzed), and pitched playback (`Pitch !== 1.00x`) to display `128.5 BPM (1.04x)` with an accented highlight and informative hover tooltip, so that active tempo shifts stand out immediately.
22. As a DJ user on the **播放變速 (Tempo)** tab, I want to adjust `Key Lock`, switch between `±20%` and `±8%` pitch ranges (persisted across reloads), drag the pitch slider, nudge `-1 BPM` / `+1 BPM`, and reset to `原速 (1.0x)` strictly affecting real-time playback rate without issuing any database write requests.
23. As a DJ user on the **基準校正 (Base BPM)** tab, I want to see the **Track**'s lock/cache status, trigger automatic analysis or re-analysis, unlock a locked **Base BPM**, and click `÷2`, `-1`, `+1`, or `×2` to persist and lock the updated **Base BPM** immediately without navigating inconsistent staged drafts.
24. As a DJ user calibrating **Base BPM** manually or by ear on the **基準校正 (Base BPM)** tab, I want the numeric input (`40–300`, step `0.5`) and `🥁 Tap (T)` button immediately accessible inside the tab (without an extra edit-mode toggle, and without redundant `-2`/`+2` staged buttons or a separate two-step save button), where tapping updates the preview input and clicking `套用` (or pressing `Enter`) validates, saves, and locks the **Base BPM** in one step.
25. As a curator scrolling through multiple weeks in the **Weekly Digest**, I want the left `ISO WEEKS` sidebar to highlight the **ISO Week** currently at the top of my reading area—and automatically scroll the sidebar list when the highlighted week moves out of the sidebar viewport—so that I always know where I am in the timeline.
26. As a curator clicking a week entry in the left `ISO WEEKS` sidebar, I want that week to highlight immediately and smooth-scroll into view without flickering through intermediate weeks during the scroll animation, so that navigation feels crisp and intentional.
27. As a curator scrolling all the way to the bottom of the page, I want the final visible **ISO Week** to become highlighted even when its section is shorter than the viewport height, so that the bottom week is never unreachable in Scroll-Spy.
28. As a curator browsing a long **ISO Week** or viewing on a narrower screen where the left sidebar is hidden, I want each main-content **ISO Week** header bar to stick cleanly beneath the top navigation bar—staying underneath top toast/rate-limit banners and the **Floating Deck**—so that the current week remains visible without obscuring alerts or playback controls.
29. As a curator switching curation filters, searching, toggling between **Release Card View** and **Release List View**, expanding/collapsing list rows, navigating by keyboard (`ArrowUp`/`ArrowDown`/`J`/`K`), or loading more historical weeks, I want the active **ISO Week** highlight to recompute accurately right away (and clear cleanly when results are empty).
30. As a curator reading the left `ISO WEEKS` sidebar, I want each week item to display `YYYY-Www` on the first line and the complete `MM/DD ~ MM/DD` start-to-end date range on the second line without ellipsis truncation—preserving the slim sidebar width and accommodating 3-digit counts without crowding—and I want main-content **ISO Week** headers to wrap cleanly on narrower viewports without clipping or splitting dates mid-range.

## Implementation Decisions

### 1. Release Header Purification & Multi-Track Base BPM Isolation

- **Header Badge Contract**: Update the **Release**-level **Analysis Completeness** badge rendering module shared by **Release Card View** and **Release List View** so that it never appends representative `Release`-level BPM or Key values, regardless of whether a **Release** has one or many **Tracks**.
  - `Complete` (`total >= 1`): green dot + `completed/total` count.
  - `Partial` (`total >= 1`): amber dot + `completed/total` count.
  - `Failed` (`total >= 1`): red dot + `completed/total` count.
  - `Unanalyzed` (`total >= 1`): gray dot only (no count text).
  - **Degraded Release** (`total === 0`): gray dot only (never renders `0/0`).
  - Preserve full descriptive hover tooltips for every state and keep per-**Track** inline BPM and key metadata unchanged in both browse views.
- **Multi-Track Fallback Cleanup**: Restrict frontend fallbacks that read parent **Release**-level BPM (used in summary readouts, analyze button label state, manual calibration defaults, and nudge baselines) strictly to single-track **Releases**, preventing unanalyzed **Tracks** on multi-track **Releases** from inheriting Track 1's BPM.
- **Backend & Schema Stability**: Make zero SQLite schema changes and preserve existing backend **Release** columns, **Analysis Completeness** calculation, and **Degraded Release** **Starred Export** CSV fallback intact.

### 2. Floating Deck — Mini Pill Interactive Scrubber

- **Time Readout Upgrade**: Update `Mini Pill` time display formatting to render `elapsed / duration` (e.g., `0:00 / 3:45`), synchronized on track start, `loadedmetadata`, `timeupdate`, seek interactions, and keyboard jumps. Keep the capsule compact without adding extra seek buttons or a mini waveform.
- **No-Drag Scrubber Architecture**:
  - Replace the static `Mini Pill` progress bar with an interactive scrubber container marked with a `data-no-drag` attribute, and extend the **Floating Deck** drag gesture exclusion filter to ignore any pointer event originating inside `[data-no-drag]` (alongside `button`, `a`, `input`, and `select`).
  - Provide a generous vertical clickable hit zone (minimum `16px` height via padding) around a slim visual track (`4px` resting, thickening subtly on hover/drag) paired with a visible thumb on hover/drag and pointer cursor. Non-button chrome outside the scrubber retains full window-dragging support.
- **Scrubbing & Edge-Case Behavior**:
  - Support both single-click jump and continuous drag (`mousedown` on the scrubber followed by window-level `mousemove` and `mouseup`), updating `audio.currentTime` and delegating visual sync to the shared progress update routine so `Full Deck`, `Compact Deck`, `Mini Pill`, and active **Release List View** mini waveforms remain consistent.
  - Preserve pause state: clicking or dragging while paused updates the timestamp and visuals without calling playback start.
  - Guard unloaded metadata: ignore click, drag, and hover tooltip events whenever `audio.duration` is `NaN` or `<= 0`.
  - Viewport-aware hover tooltip: position the preview timestamp above the scrubber by default, and flip it below the scrubber whenever the scrubber's top coordinate has insufficient viewport clearance (e.g., `< 36px` from the top edge).

### 3. Floating Deck — Unified Tempo & BPM Panel

- **Single Entry Point & Mutual Exclusion**:
  - Remove the standalone `🎛️` Tempo toggle button from the transport bar.
  - Promote the BPM summary row to the sole toggle for one unified inline panel, augmenting the button with a `🎛️` icon and an open/closed chevron indicator (`▾` / `▴`).
  - Enforce mutual exclusion between the unified **Tempo & BPM** panel and the manual Key editor panel (opening either closes the other).
  - Preserve the tiered `Esc` keyboard dismissal hierarchy: top modals (Settings / Help) → open inline deck panel (unified **Tempo & BPM** panel or manual Key editor) → close **Floating Deck**.
- **Summary Readout Format**:
  - Native speed (`|currentPitch - 1.0| < 0.001`): display `124 BPM` when a **Base BPM** exists, or `-- BPM` when unanalyzed (omitting `(1.00x)`).
  - Pitched playback (`Pitch !== 1.00x`): display `128.5 BPM (1.04x)` when **Base BPM** exists, or `-- BPM (1.04x)` when unanalyzed, applying an accented active-pitch visual style and an explanatory hover tooltip showing **Base BPM**, multiplier, and BPM delta.
  - Mirror this exact BPM string inside the `Mini Pill` metadata summary (`124 BPM · 8A` vs `128.5 BPM (1.04x) · 8A`).
- **Two-Tab Panel Structure & Smart Default Selection**:
  - Provide two top tabs inside the unified panel: **播放變速 (Tempo)** and **基準校正 (Base BPM)**.
  - When transitioning the panel from closed to open, select **播放變速 (Tempo)** by default if the active **Track** has a valid **Base BPM**, or **基準校正 (Base BPM)** if the active **Track** is unanalyzed. Retain the user's manually chosen tab while the panel stays open.
- **Tab 1 — 播放變速 (Tempo / Effective BPM)**:
  - Include a clear subtitle stating that adjustments change real-time playback speed only and do not modify saved **Base BPM**.
  - Retain all existing pitch capabilities: persisted `Key Lock` (`preservesPitch`), persisted `±20%` (`0.80x–1.20x`) / `±8%` (`0.92x–1.08x`) range selector, speed delta and real-time **Effective BPM** readout (noting `120` fallback when unanalyzed), pitch slider with dynamic min/max BPM labels, and `-1 BPM` / `原速 (1.0x)` / `+1 BPM` controls.
- **Tab 2 — 基準校正 (Base BPM Calibration)**:
  - Include a clear subtitle stating that changes calibrate and save the **Track**'s canonical **Base BPM**, paired with the lock/cache status tag (`未設定` / `已自動快取` / `已手動鎖定`).
  - Retain track analysis / re-analysis triggering (routed through the existing Web Worker analysis queue and global HTTP 429 retry banner) and conditional `🔓 解鎖 BPM` control when manually locked.
  - Quick calibration row (`÷2`, `-1`, current **Base BPM** readout, `+1`, `×2`): each click computes the clamped value within `40.0–300.0`, immediately persists to the track analysis endpoint with `bpm_locked: true`, and refreshes deck, browse view, and pitch slider references.
  - Direct inline custom input & Tap Tempo row (always visible inside the tab without a nested edit toggle): numeric input (`40–300`, step `0.5`, submitting on `Enter`), `🥁 Tap (T)` button (preserving 2000ms reset, up to 10-tap averaging, `T` key shortcut whenever the calibration tab is active, and `T`-key interception inside the numeric input; populates the input preview only without auto-persisting), and a single `套用` button that validates `40.0–300.0` and persists + locks in one request.
  - Remove legacy staged `-2` / `+2` buttons and the two-step database save confirmation button so every **Base BPM** write path is consistent.

### 4. Active ISO Week Indicator (Scroll-Spy + Sticky Week Headers)

- **Scroll-Spy Engine**:
  - Dynamically determine the active **ISO Week** by inspecting the rendered bounding boxes of all visible `#week-<ISO_WEEK>` sections against a fixed top reading line positioned slightly below the sticky top navigation bar (e.g., `header height + 16px–24px`), throttled via `requestAnimationFrame` on scroll and resize.
  - Apply active visual styling to the matching sidebar link (left cyan accent indicator, tinted background, border accent, highlighted week label) plus semantic state attributes (`aria-current="true"` and `data-active-week="true"`).
  - Auto-scroll the active sidebar entry into the sidebar list's own scroll viewport (`block: 'nearest'`) whenever it falls outside the visible sidebar bounds, without disturbing main document scroll.
  - Click-to-jump anti-flicker lock: when the user clicks a sidebar week link, immediately mark that week active, smooth-scroll to its section, and hold a brief programmatic scroll lock until smooth scroll settles (or user wheel/touch interrupts) so intermediate weeks do not flash active in transit.
  - Bottom-of-page override: when the document scroll reaches near the bottom edge (within `24px` of maximum scroll), mark the last rendered **ISO Week** active even if that final section's height is shorter than the viewport.
  - Re-evaluate active week state immediately after any DOM-altering render or height change: filter switching, search filtering, **Release Card View** ↔ **Release List View** toggling, **Release** expand/collapse in List View, keyboard cursor movement (`ArrowUp`/`ArrowDown`/`J`/`K`), jump-to-active-release, and loading more weeks. Clear active state safely when zero weeks are rendered.
- **Sticky Main-Content Week Headers & Layering Contract**:
  - Make each **ISO Week** section header sticky right below the top navigation bar with a high-opacity frosted backdrop so scrolling cards/rows do not bleed through legibly.
  - Enforce strict z-index layering: **Floating Deck**, keyboard HUD, and Modals (`z-50`) > top navigation bar and stacked top notification banners (`z-40`, sync cap toast & global HTTP 429 banner) > sticky **ISO Week** headers (`z-20`).
  - Retain section top scroll margin so anchor jumps land cleanly below the header, ensuring narrow viewports (`< lg`, where the left sidebar is hidden) always display the active **ISO Week**.

### 5. Complete ISO Week Date Range Layout

- **Two-Line Left Sidebar Week Items**:
  - Preserve the compact desktop sidebar width (`240px` / `w-60`) so horizontal space for **Release Card View** and **Release List View** remains untouched.
  - Remove single-line `truncate` clipping on sidebar week items and stack the left column vertically:
    - Line 1: bold **ISO Week** code (`YYYY-Www`).
    - Line 2: full non-wrapping start–end date range (`MM/DD ~ MM/DD`, including cross-year ranges like `12/29 ~ 01/04`).
    - Tooltip (`title`): full year-qualified date range (e.g., `2026-W49 (2026-11-30 ~ 2026-12-06)`).
  - Keep the right-side `unlistened/total` badge vertically centered and non-shrinking so even 3-digit counts (`100/120`) never compress or truncate the date line.
- **Responsive Main-Content Week Header Wrapping**:
  - Enable flex wrapping with consistent gaps on the main-content **ISO Week** header bar and its title/badge cluster, keeping the date range string non-breaking internally (`whitespace-nowrap`) so narrower viewports or List View's "全部展開／收合" control wrap cleanly onto a second line instead of clipping or splitting dates mid-range.

## Testing Decisions

### What Makes a Good Test

- Tests must verify **observable external behavior and user-facing contracts**—rendered DOM text/attributes, audio `currentTime` / `playbackRate` / `paused` state, persisted `localStorage` preferences, real HTTP API requests and database state, scroll-spy active markers, and viewport/drag coordinate invariants—rather than private helper function names or brittle internal CSS implementation trivia.
- Every subtle boundary condition—such as scrubbing `Mini Pill` without moving the window, ignoring seeks before duration loads, keeping **播放變速** writes strictly out of the database, isolating multi-track unanalyzed **Tracks** from Track 1's BPM, preventing Scroll-Spy flicker on sidebar click, and activating a short final **ISO Week** at scroll bottom—must be asserted end-to-end through the highest existing seam.

### Single Testing Seam & Modules Under Test

1. **Full-Stack Interactive Harness Seam (Node VM Browser/DOM/Audio Host bridged directly to FastAPI `TestClient` + isolated temporary SQLite database)**:
   - Prefer this single existing top-level seam over introducing separate unit seams or adding an external browser automation stack, because all five areas span server-rendered frontend behavior, audio/DOM events, `localStorage`, and live backend analysis endpoints with zero new backend API routes.
   - Extend the existing deterministic Node VM harness host minimally with three capabilities:
     1. **Mini Pill scrubber & hover/top-edge simulation**: dispatch `mousedown`/`mousemove`/`mouseup`/`click`/`mouseleave` against the `Mini Pill` scrubber container alongside configurable vertical bounding-box coordinates to verify timestamp updates, `elapsed / duration` formatting, pause preservation, unloaded-duration guard, top-edge tooltip flip, and zero mutation of `bc_hub_deck_pos` while preserving drag on non-scrubber areas.
     2. **Unified Tempo & BPM panel controls**: support toggling the BPM summary row, switching between **播放變速 (Tempo)** and **基準校正 (Base BPM)** tabs, entering custom BPM values, triggering `Tap (T)` and `套用`, and updating existing test assertions that previously targeted the removed standalone `🎛️` button / separate Tempo drawer.
     3. **Scroll-Spy & section geometry simulation**: expose controllable viewport scroll position (`scrollY`, document scroll height, viewport height), per-**ISO Week** section bounding rectangles, sidebar week click actions, and sidebar `scrollIntoView` logs to verify active week highlighting (`aria-current="true"` / `data-active-week="true"`), sidebar auto-follow, click anti-flicker lock, bottom-of-page activation, keyboard navigation sync, and re-evaluation after filter/search/view/expand/load-more re-renders.
   - Verify **Release** header badges across **Release Card View** and **Release List View** (multi-track, single-track, all four **Analysis Completeness** states, and **Degraded Releases**), multi-track unanalyzed **Track** BPM isolation, two-line non-truncated sidebar week dates (including 3-digit counts), sticky week header layering contract (`z-20` below `z-40` header/banners and `z-50` deck), and responsive header wrapping.
   - **Prior art**: existing `DeckHarnessSession` full-stack suites covering **Floating Deck** shell & Tempo behavior, **Release Card View** / **Release List View** rendering, playback curation anchoring, and UI keyboard/layout contracts, plus existing FastAPI `TestClient` regression tests validating **Degraded Release** **Starred Export** fallback.

## Out of Scope

- SQLite database schema migrations or dropping the legacy `releases.bpm` / `releases.key` columns.
- Modifying **Starred Export** CSV column structure or removing **Degraded Release** fallback behavior.
- Adding `±10s` quick-seek buttons or a 3-band mini waveform canvas inside `Mini Pill` mode.
- Widening the left `ISO WEEKS` desktop sidebar beyond its compact `240px` width or adding a separate active-week pill to the top navigation bar.
- Changing the one-way **Starred** / **Listened** curation state machine (ADR-0004) or adding new curation filter tabs.
- Introducing a new browser E2E testing framework (such as Playwright or Cypress) when the existing deterministic Node VM + FastAPI `TestClient` seam already exercises these flows end-to-end.

## Further Notes

- The project domain glossary has already been updated in sync with this specification (`Base BPM`, `Analysis Completeness`, `Floating Deck`, and `Release Card View`).
- None of the five changes require a new ADR: all are straightforward, easily reversible UI/UX and client-state refinements with no architectural lock-in.
- When implementing this spec, existing frontend tests that assert on the removed standalone Tempo toggle button or separate Tempo drawer must be migrated to exercise the unified **Tempo & BPM** panel while keeping all underlying pitch (`Key Lock`, `±20%`/`±8%`, slider, `±1 BPM`, reset) and `Esc` hierarchy coverage intact.
- Implementation verification must pass both the full automated test suite (Python API + Node VM harness suites) and the repository hygiene check.
