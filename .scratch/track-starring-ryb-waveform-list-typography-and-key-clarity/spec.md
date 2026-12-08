# Spec: Track-Level Starring, Studio RYB 3-Band Waveform, List View Typography, Album View Label, and Dual Key Clarity

Status: ready-for-agent

## Problem Statement

Users auditing their **Weekly Digest** and curating DJ sets in **Bandcamp Hub** currently face five workflow and visual clarity issues across browse views, the **Floating Deck**, and **Starred Export**:

1. **Whole-Release starring pollutes curation and exports**: **Starred** is currently recorded at the **Release** level rather than per **Track**. On multi-track EPs and compilations, users typically want only 1 or 2 standout **Tracks**, yet starring the **Release** marks every **Track** as favored in **Starred Export** and—under the retired Release-level promotion rule—immediately flags the entire **Release** as **Listened**, removing it from the Unlistened queue before the user finishes auditioning the remaining **Tracks**.
2. **Low-contrast waveform colors obscure frequency bands**: The 3-band waveform currently renders in monochrome-leaning cyan/indigo tones (dark mode) and muted purple tones (light mode), and flattens played bars to solid gray. Low, Mid, and High frequency energy are hard to separate at a glance—especially in the compact **Release List View** mini waveforms—and rhythmic structure disappears once playback passes a section.
3. **Small KEY and BPM typography in Release List View**: Inside expanded **Release List View** rows, **Base BPM** (`12px`) and primary key (`11px`) are too small for rapid DJ scanning across wide desktop viewports.
4. **Unintuitive view-mode label**: The top view-mode switcher labels **Release Card View** as「卡片」, which describes a generic UI component rather than the vinyl-cover / album-oriented browsing experience contrasted against「清單」.
5. **Ambiguous `K1` & `K2` presentation**: Placing `K1` and `K2` side by side with twin confidence dots in the **Floating Deck** summary, twin `K1` / `K2` columns in the Deck track table, and twin inline pills in **Release List View** makes it unclear which key is the authoritative tonal center—and continues showing the algorithmic guess even after the user has manually confirmed and locked the true key.

## Solution

Following the updated **Bandcamp Hub** glossary and **ADR-0005** (Track-Level Starring and Selective Listened Promotion), this specification delivers five coordinated improvements without adding new SQLite tables:

1. **Move Starred from Release-level to Track-level**: Persist `is_starred` on each individual **Track** (including named unplayable **Tracks**, excluding trackless **Degraded Releases**), maintain `releases.is_starred` as a derived summary flag, migrate existing starred **Releases** idempotently on startup, and preserve per-**Track** star state across stream refreshes and incremental Gmail syncs. Apply selective **Listened** promotion (single-track **Release** starring promotes **Listened**; multi-track **Release** starring does not), replace whole-**Release** star buttons with per-**Track** star toggles plus read-only **Release** star-count badges, filter the `⭐` view to show only starred **Tracks** within matching **Releases**, and restrict **Starred Export** (CSV) to starred **Tracks** only.
2. **Adopt Studio RYB three-primary-color waveforms**: Recolor the shared 3-band waveform renderer to high-contrast primary tones anchored to the site's visual palette (warm rose red for Low, amber gold for Mid, electric cyan for High, with high-contrast dark counterparts in Light theme), retain translucent primary colors in played regions instead of solid gray, rebalance vertical band proportions to `46% / 32% / 22%`, and add a hover frequency legend on the **Floating Deck** waveform.
3. **Enlarge KEY and BPM typography in Release List View**: Scale **Base BPM** and primary key up two steps to `16px` bold monospace in expanded **Release List View** track rows, reorganizing the track grid into a balanced 6-column layout that cleanly accommodates enlarged text, single-key badges, and the new per-**Track** star button.
4. **Relabel Card View as「專輯版面」in the view switcher**: Rename the view-mode toggle button to `⊞ 專輯` (`專輯版面`) alongside `☰ 清單` (`清單版面`) while retaining **Release** as the canonical underlying domain entity across data models and non-switcher copy.
5. **Eliminate Dual Key (`K1` / `K2`) ambiguity**: Surface only a single prominent primary `KEY` (with a `🔒` indicator when manually locked) across **Release List View** and the **Floating Deck** track table—relegating the alternate candidate to hover tooltips—while showing a clearly labeled, dot-free muted `次選 <KEY> ↗` promote chip in the **Floating Deck** summary only while unlocked. Provide an always-accessible algorithmic alternate suggestion row inside the manual Key editor panel, and rename **Starred Export** key headers to `Primary Key` and `Alt Key` (leaving `Alt Key` blank when locked).

## User Stories

1. As a DJ user curating a multi-track **Release** in **Release Card View** (labeled「專輯版面」), I want a dedicated `☆ / ⭐` button on the right side of each inline **Track** row, so that I can star individual standout **Tracks** without starring the entire **Release**.
2. As a DJ user curating a multi-track **Release** in **Release List View**, I want a dedicated `☆ / ⭐` button on the right side of each expanded **Track** row, so that I can star or unstar any **Track** directly from the table without triggering playback switching.
3. As a DJ user auditing **Tracks** inside the **Floating Deck**, I want both the Deck header star button (targeting the currently loaded **Track**) and per-**Track** `☆ / ⭐` buttons on the right side of every row in the Deck track table, so that I can favorite the active **Track** or any sibling **Track** immediately.
4. As a DJ user starring one **Track** inside a multi-track **Release**, I want the parent **Release** to remain unlisted as **Listened** (`is_listened = 0`), so that it stays in my Unlistened queue until I finish auditioning the remaining **Tracks**.
5. As a DJ user starring the sole **Track** of a single-track **Release**, I want the parent **Release** to automatically promote to **Listened** (`is_listened = 1`) per ADR-0005, so that single-track triage remains fast and frictionless.
6. As a DJ user starring the sole **Track** of a single-track **Release** while that **Release** is currently playing (`Active Release`) in the Unlistened view, I want the **Release** to stay anchored on screen until I switch **Releases** or close the **Floating Deck**, so that the card does not vanish under my cursor mid-listen.
7. As a DJ user unstarring any **Track**, I want the parent **Release**'s **Listened** state to remain preserved, so that removing a favorite never re-queues an already audited **Release** as unlistened.
8. As a DJ user resetting a **Release** from **Listened** back to unlistened, I want all **Starred** **Tracks** inside that **Release** to remain starred, so that re-auditioning never erases my picks.
9. As a DJ user browsing「未聽優先」or「全部發行」, I want whole-**Release** star toggle buttons removed from **Release** footers and headers and replaced by a read-only star count badge (`⭐` for 1 starred **Track**, `⭐ N` for multiple, hidden for 0), so that I can see at a glance how many **Tracks** I favored in each **Release**.
10. As a DJ user using the keyboard shortcut `S` while the **Floating Deck** has a **Track** loaded, I want `S` to toggle **Starred** on the currently loaded **Track** and display a clear HUD confirmation, so that keyboard curation works seamlessly at the **Track** level.
11. As a DJ user pressing `S` when the **Floating Deck** is closed and a single-track **Release** is selected by the browsing cursor, I want `S` to directly toggle **Starred** on that sole **Track**, so that quick keyboard triage still works for singles.
12. As a DJ user pressing `S` when the **Floating Deck** is closed and a multi-track **Release** is selected, I want the app to show an informative HUD hint (`⭐ 請先播放或點選單曲進行收藏`) rather than silently starring Track 1, so that I never star the wrong **Track** by mistake.
13. As a DJ user browsing a **Release** that contains named unplayable **Tracks** (`無試聽 🔒`), I want to still be able to star those unplayable **Tracks** from the tracklist, so that I can include them in my purchase/reference list and **Starred Export**.
14. As a DJ user encountering a trackless **Degraded Release** (zero listed **Tracks**), I want starring to be disabled (and rejected safely by the backend), so that trackless placeholders cannot enter a Track-level favorites model inconsistently.
15. As a DJ user switching to the `⭐` (**Starred**) filter view, I want to see only **Releases** containing at least one **Starred** **Track**, and inside each **Release** (in both「專輯版面」and「清單版面」) see only its **Starred** **Tracks** by default, so that unstarred filler tracks do not clutter my shortlist.
16. As a DJ user clicking a **Release** card or List View cover play button inside the `⭐` filter view, I want playback to begin directly from the first **Starred** playable **Track** of that **Release** (or show a helpful notice if all starred **Tracks** in that **Release** are unplayable), so that I immediately hear what I saved.
17. As a DJ user who opened the **Floating Deck** from the `⭐` filter view, I want the Deck's internal track table to still display the full parent **Release** tracklist with starred **Tracks** highlighted (`⭐`), so that I can inspect or sample sibling **Tracks** when needed.
18. As a DJ user unstarring the last **Starred** **Track** of a **Release** while viewing the `⭐` filter, I want that **Release** to vanish immediately if it is not playing—or remain anchored until playback switches/closes if it is the `Active Release`—so that the `⭐` view stays accurate without jarring mid-playback jumps.
19. As an existing **Bandcamp Hub** user upgrading with previously starred **Releases** in my local SQLite database, I want startup migration to automatically promote all listed **Tracks** of previously starred **Releases** to `is_starred = true` once without overwriting future unstarring changes on later restarts, so that my existing favorites are preserved cleanly.
20. As a user triggering stream metadata refresh or incremental Gmail sync, I want existing per-**Track** `is_starred` flags inside a **Release** to be preserved alongside cached analysis fields, so that re-fetching metadata never wipes out my favorites.
21. As a DJ user running **Starred Export** (CSV), I want the exported file to contain only **Starred** **Tracks** (one row per **Starred** **Track**, omitting unstarred sibling **Tracks** and trackless **Degraded Releases**), so that my offline set-prep spreadsheet contains strictly the songs I picked.
22. As a DJ user viewing the **Floating Deck** main waveform or **Release List View** mini waveforms in Dark theme, I want Low frequencies in warm rose red (`#f43f5e`), Mid frequencies in amber gold (`#fbbf24`), and High frequencies in electric cyan (`#22d3ee`), so that kick/bass, vocals/melody, and hi-hats stand out unmistakably while matching the site's Studio color system.
23. As a DJ user switching the **Floating Deck** to Light frosted-glass theme, I want the 3-band waveform to render with high-contrast deeper RYB counterparts (`#e11d48`, `#d97706`, `#0891b2`), so that all three primary colors remain sharp and legible against the light backdrop.
24. As a DJ user scrubbing or listening through a **Track**, I want already-played waveform bars to retain their three primary colors at reduced opacity (~32%–38%) instead of turning monochrome gray, so that I can still read past drops and drum sections when seeking backward.
25. As a DJ user scanning compact `28px` mini waveforms in **Release List View**, I want the stacked frequency proportions rebalanced to `46% / 32% / 22%` (Low / Mid / High) and an explanatory hover tooltip (`低頻=紅 · 中頻=黃 · 高頻=青`) on the **Floating Deck** waveform, so that every frequency band is visible and self-explanatory.
26. As a DJ user scanning expanded rows in **Release List View**, I want **Base BPM** and primary **Key** rendered in `16px` bold monospace (`text-base font-bold`) inside widened, non-wrapping columns aligned across a 6-column layout, so that I can read tempo and harmonic key effortlessly from a distance.
27. As a user switching browse layouts in the top navigation bar, I want the card-grid mode button labeled `⊞ 專輯` (`專輯版面`) alongside `☰ 清單` (`清單版面`), so that the visual browse modes contrast naturally in everyday music terminology while keeping **Release** intact in domain documentation.
28. As a DJ user scanning **Release List View** or the **Floating Deck** track table, I want to see only a single clear `KEY` column displaying the primary key (with `🔒` when manually locked, and optional alternate key info tucked into the hover tooltip when unlocked), so that I am never confused by two keys side by side.
29. As a DJ user reading the **Floating Deck** summary bar for an unlocked **Track** with a secondary estimate, I want the primary key highlighted as a prominent pill (`[● 8A]`) and the secondary candidate shown to its right as a clearly labeled, dot-free muted chip (`次選 8B ↗`) that promotes to primary and locks on click, so that the hierarchy between primary and alternate is immediately obvious.
30. As a DJ user who has manually confirmed and locked a **Track**'s primary key (`key_locked = true`), I want the muted `次選` chip in the **Floating Deck** summary bar to hide automatically and the CSV `Alt Key` column to export blank, so that rejected algorithmic guesses never reappear to create doubt.
31. As a DJ user opening the **Floating Deck** manual Key editor panel, I want an inline **"演算法次選建議: `<K2>`（一鍵套用）"** banner above the manual dropdown whenever `key2` exists (even if currently locked), so that I can still inspect or adopt the secondary estimate on demand without cluttering the main display.
32. As a DJ user opening a **Starred Export** CSV in a spreadsheet or DJ prep workflow, I want the key column headers named `Primary Key` and `Alt Key` (rather than cryptic `Key (K1)` and `Key (K2)`), so that every column's meaning is immediately clear.

## Implementation Decisions

### 1. Track-Level Starred Data Model, Migration & Sync Preservation (ADR-0005)

- **Track Persistence & Derived Release Flag**:
  - Store `is_starred` (`true` / `false`) on each **Track** object serialized inside the release's `tracks_json` payload.
  - Keep the existing `releases.is_starred` integer column (`0` / `1`) strictly as a derived summary flag (`1` when at least one **Track** in `tracks_json` has `is_starred === true`, otherwise `0`) so `WHERE is_starred = 1` queries remain fast and schema-compatible without adding new tables.
  - Expose computed `starred_track_count` (or derive consistently across API responses and client state) alongside each **Release**'s parsed `tracks` list.
- **Idempotent Startup Migration**:
  - During database initialization, scan for legacy **Releases** where `releases.is_starred = 1` and none of their serialized **Track** objects yet carry an explicit `is_starred` property.
  - For each such **Release** with one or more listed **Tracks**, set `is_starred = true` on every listed **Track** and persist the updated `tracks_json`. If a legacy starred **Release** has zero listed **Tracks** (**Degraded Release**), leave `tracks_json` empty and reset `releases.is_starred = 0` so no ghost un-unstarrable entry remains.
  - Because migrated **Tracks** explicitly record `is_starred` (`true` or `false`), subsequent server restarts never re-migrate or revert later user unstarring actions.
- **Metadata Merge & Sync Preservation**:
  - Extend the track metadata preservation field set used during stream refresh merges and Gmail incremental sync conflict upserts so existing per-**Track** `is_starred` values (matched by `track_num` or title fallback) are preserved whenever fresh Bandcamp metadata is written.
  - Recompute derived `releases.is_starred` whenever a merge/upsert alters `tracks_json`.
- **Track Star API Contract**:
  - Add a Track-level toggle endpoint (`PATCH /api/releases/{release_id}/tracks/{track_index}/star`) accepting an optional explicit boolean body or toggling the target **Track**'s current `is_starred` state.
  - Validate that the **Release** exists (`404` if missing), contains listed **Tracks** (`400` if zero tracks / **Degraded Release**), and `track_index` is within bounds (`404` if out of range). Permit starring named **Tracks** regardless of whether `stream_url` is present.
  - Apply **ADR-0005** selective **Listened** promotion:
    - If `len(tracks) == 1` and the sole **Track** transitions `false -> true`: promote `releases.is_listened = 1`.
    - If `len(tracks) > 1`: leave `releases.is_listened` unchanged on both star and unstar.
    - Unstarring (`true -> false`) never clears `releases.is_listened`.
  - Recalculate derived `releases.is_starred` (`1` if any track has `is_starred == true`, else `0`) and return `{ status: "ok", release_id, track_index, track_is_starred, is_starred, starred_track_count, is_listened, tracks }`.
  - Keep `PATCH /api/releases/{release_id}/listened` untouched in its core rule: resetting `is_listened` to `0` preserves all per-**Track** `is_starred` values and derived `releases.is_starred`.
  - Update or constrain the legacy `PATCH /api/releases/{release_id}/star` endpoint so it cannot bypass Track-level state (either delegating single-track releases to Track 0 or rejecting multi-track whole-release starring with a clear `400` directing clients to the per-track endpoint—ensuring `releases.is_starred` can never drift from `tracks_json`).

### 2. Track-Level Starred UI, Shortcuts, `⭐` View & Anchoring

- **Release Chrome & Per-Track Star Controls**:
  - Remove whole-**Release** `☆ / ⭐` toggle buttons from **Release Card View** footers and **Release List View** headers.
  - Replace the **Release** star badge on card covers and list headers with a read-only count indicator displaying `⭐` when `starredCount === 1`, `⭐ N` when `starredCount > 1`, and hidden when `starredCount === 0`.
  - Render an interactive `☆ / ⭐` button at the right end of every **Track** row across:
    1. **Release Card View** inline tracklist (both playable and `無試聽 🔒` rows),
    2. **Release List View** expanded track rows (6th column, both playable and `無試聽 🔒` rows),
    3. **Floating Deck** track table (rightmost column, both playable and `無試聽 🔒` rows).
  - Stop click event propagation on every per-**Track** star button so toggling a star never triggers playback or row expansion.
  - Update the **Floating Deck** header star button (`#dock-btn-star`) to reflect and toggle `is_starred` on the currently loaded **Track** (`activeRelease.tracks[activeTrackIndex]`), immediately synchronizing card/list track rows, **Release** star count badges, and the Deck track table in place.
- **Keyboard Shortcut `S`**:
  - When `activeRelease` is loaded in the **Floating Deck**, pressing `S` toggles **Starred** on `activeTrackIndex`.
  - When no **Release** is active in the Deck and a **Selected Release** exists via cursor navigation:
    - If `tracks.length === 1`, toggle **Starred** on Track `0`.
    - If `tracks.length > 1`, display HUD notice `⭐ 請先播放或點選單曲進行收藏` without mutating state.
    - If `tracks.length === 0` (**Degraded Release**), display HUD notice `⚠️ 此發行無曲目資料，無法單曲收藏`.
- **`⭐` Filter View & Playback/Anchoring Semantics**:
  - In `starred` filter mode, render only **Starred** **Tracks** inside each **Release**'s inline card tracklist and expanded list rows (preserving original `track_num` and `origIdx` indices so playback and star toggles target the exact underlying track).
  - Clicking a **Release** card body or **Release List View** cover play button while in `starred` filter mode locates the first **Starred** playable **Track** (`is_starred && stream_url`) and starts playback there; if all starred **Tracks** in that **Release** are unplayable (`無試聽 🔒`), display an informative HUD warning instead of playing an unstarred **Track**.
  - Inside the **Floating Deck**, always render the full parent **Release** tracklist with each **Track**'s live `☆ / ⭐` state so users can see starred picks in context and optionally sample sibling **Tracks**.
  - **Active Release Anchoring**:
    - Unstarring the last **Starred** **Track** of a **Release** while in `starred` filter view: if that **Release** is the `Active Release`, mark `pendingTimelineRefresh = true` and keep it visible until track/release transition or player close; otherwise refresh the timeline immediately so the empty **Release** disappears.
    - Starring the sole **Track** of a single-track **Release** while in `unlistened` filter view (promoting `is_listened = 1`): apply the exact same `Active Release` anchoring rule—keep anchored if currently playing, or remove immediately if not playing.
- **Starred Export (CSV)**:
  - For `filter=starred`, iterate only over **Tracks** where `track.is_starred` is truthy across matching **Releases**, emitting one CSV row per **Starred** **Track** (including starred unplayable **Tracks**, omitting unstarred sibling **Tracks** and trackless **Degraded Releases**).
  - Preserve full-catalog export behavior for `filter=all` (including **Degraded Release** placeholder rows).

### 3. Studio RYB Three-Primary-Color Waveform

- **Color System**:
  - Update the shared 3-band Canvas waveform renderer palette:
    - **Dark Theme**: `low: '#f43f5e'` (warm rose red), `mid: '#fbbf24'` (amber gold), `high: '#22d3ee'` (electric cyan), `playhead: '#f4f4f5'`.
    - **Light Theme**: `low: '#e11d48'` (crimson rose), `mid: '#d97706'` (deep amber), `high: '#0891b2'` (deep cyan), `playhead: '#18181b'`.
  - **Played Region Styling**: Replace solid gray played colors with translucent variants of the exact same three primary colors (approximately 35% opacity—e.g. `rgba(244, 63, 94, 0.35)`, `rgba(251, 191, 36, 0.35)`, `rgba(34, 211, 238, 0.35)` in Dark theme, and matching ~32%–38% alpha in Light theme) so played segments dim clearly behind the playhead while preserving frequency readability.
- **Stacking Proportion & Legend**:
  - Keep bottom-aligned stacked bars (Low at base, Mid in middle, High at top) and rebalance max height weights from `0.55 / 0.28 / 0.17` to `0.46 / 0.32 / 0.22` so all three bands read distinctly on both the `64px` **Floating Deck** waveform and `28px` **Release List View** mini waveforms.
  - Add a descriptive hover tooltip (`低頻=紅 · 中頻=黃 · 高頻=青`) on the **Floating Deck** waveform container.

### 4. Release List View Typography Scaling & 6-Column Layout

- **Typography Scale**:
  - Enlarge `.list-track-bpm` and primary `.list-track-k1` inside **Release List View** expanded rows two steps to `16px` bold monospace (`text-base font-bold`).
  - Leave **Floating Deck** track table (`11px`) and **Release Card View** inline track metadata compact as-is.
- **6-Column Grid Contract**:
  - Update the **Release List View** column header row and both playable and unplayable (`無試聽 🔒`) track rows to a consistent 6-column grid: `[Track Title (minmax 180px, 1.5fr) | BPM (76px) | 3-Band Waveform (minmax 140px, 2fr) | KEY (88px) | Duration (56px) | Star (32px)]`.
  - Right-align BPM (`76px`), center-align the single primary KEY badge (`88px`, sufficient for `16px` `12A` or `C#m` plus `🔒` without wrapping), right-align duration (`56px`), and center-align the `☆ / ⭐` button (`32px`).

### 5. Album View Label («專輯版面»)

- Update the browse view-mode switcher button for **Release Card View** to render `⊞ 專輯` with `title="專輯版面"`, pairing with `☰ 清單` (`title="清單版面"`).
- Preserve internal view-mode identifiers (`card` / `list`), `localStorage` persistence key, and **Release** terminology everywhere else in UI copy and domain documentation.

### 6. Dual Key (`K1` / `K2`) Clarity & Anti-Confusion UX

- **Browse Views & Deck Track Table (Single Primary Key)**:
  - **Release List View**: Remove the side-by-side `K2` pill element from track rows; display only the prominent primary key badge (`16px` bold, accented cyan styling, appending `🔒` when `key_locked === true`). Build its hover tooltip to include the primary key notation and—only when unlocked and `key2` exists—the secondary reference (e.g., `主調性: 8A (A minor)｜次選參考: 8B (C major)`).
  - **Floating Deck Track Table**: Merge the separate `K1` and `K2` columns into a single `KEY` sortable column (freeing space for the new rightmost per-**Track** `☆ / ⭐` column and wider track titles). Display only the primary key (with `🔒` when locked) and show any unlocked `key2` reference in the cell tooltip.
- **Floating Deck Summary Bar**:
  - Style the primary key button (`#deck-btn-key1`) as a prominent accented pill (`[● 8A]` or `[● 8A 🔒]` when manually locked), clearly communicating that it is the authoritative key.
  - Render the secondary key action (`#deck-btn-key2`) **only when `!track.key_locked && Boolean(track.key2)`** as a clearly labeled, low-contrast muted chip (`次選 8B ↗`) with no confidence dot; clicking it promotes `key2` to `key1`, sets `key_locked = true`, and automatically hides the chip. When `key_locked` is true or `key2` is absent, hide `#deck-btn-key2` completely.
- **Manual Key Editor Panel**:
  - Inside the inline Key editor panel (opened by clicking the primary key pill), render an algorithmic alternate suggestion row above the dropdown whenever `track.key2` is present—displaying `演算法次選建議: <formatted K2>` with a one-click `採用次選` button—regardless of whether `key_locked` is currently true, so users can always inspect or adopt the secondary estimate intentionally.
- **Starred Export (CSV) Headers & Locked-Key Semantics**:
  - Rename the CSV key column headers from `Key (K1)` / `Key (K2)` to `Primary Key` and `Alt Key`.
  - When a **Track** has `key_locked === true`, emit an empty string for `Alt Key` (exporting only the confirmed `Primary Key`); when unlocked, continue emitting the formatted `key2` candidate.

## Testing Decisions

### Principles of Good Tests

- Verify observable external behavior through public HTTP routes, SQLite database persistence, DOM structure/visibility/text, Canvas 2D draw operations, and keyboard/click interactions—never assert on private helper names or transient internal variables.
- Follow the project's behavioral verification standard: all frontend interaction, rendering, and state synchronization changes must be covered by executable behavioral tests in the shared Node VM harness rather than relying solely on HTML substring checks.

### Test Seams & Coverage Plan

1. **End-to-End Behavioral Seam (Node VM Harness bridged to FastAPI TestClient + Temp SQLite)**:
   - Extend the existing harness with minimal per-**Track** star actions (clicking card/list/deck track star buttons and inspecting per-track star states, release star count badges, `⭐` view filtered track lists, waveform Canvas fill styles, List View 6-column typography classes, and Deck/List key presentation), ensuring every new action complies with the automated harness hygiene check.
   - Verify:
     - Per-**Track** starring across Album View, List View, Deck header, and Deck track table without triggering unintended track switching; read-only **Release** star count badges (`⭐` / `⭐ N`).
     - Keyboard shortcut `S` across all 4 states (active Deck **Track**, closed Deck + selected single-track **Release**, closed Deck + selected multi-track **Release** showing HUD hint, closed Deck + selected **Degraded Release**).
     - ADR-0005 selective **Listened** promotion and `Active Release` anchoring (single-track vs multi-track in Unlistened view; unstarring last starred **Track** in `⭐` view while playing vs idle).
     - `⭐` filter view rendering only starred **Tracks**, card/cover play starting on the first starred playable **Track** (and warning gracefully when only unplayable tracks are starred), while the opened **Floating Deck** shows the full **Release** tracklist.
     - Studio RYB waveform Canvas draw operations in Dark and Light themes (both **Floating Deck** and **Release List View** mini waveforms), verifying translucent primary colors in played segments and rebalanced 3-band bar proportions.
     - **Release List View** `16px` bold BPM & KEY classes, 6-column alignment (including `無試聽 🔒` rows), and `⊞ 專輯` view-switcher label.
     - Single-Key clarity across List View and Deck track table (hover tooltip carrying unlocked alternate), Deck summary pill + conditional `次選 <KEY> ↗` chip hiding after lock, and manual Key editor algorithmic alternate suggestion button.
   - Update existing UI refinement static contract checks to accept the intentional `⊞ 專輯` view label while continuing to guard non-view copy (`drawer-album-title`, `ITEM:`, etc.), and update existing browse/deck tests affected by moving star buttons to **Track** rows and removing the Deck `K2` column.

2. **Backend API, Migration & Sync Seam (FastAPI TestClient + Temp SQLite)**:
   - Update and expand the curation state machine tests to validate **ADR-0005** on the Track star endpoint (single-track promotion, multi-track non-promotion, unstar retaining listened, unlisten retaining starred tracks, derived `releases.is_starred` synchronization, named unplayable **Track** starring, and trackless **Degraded Release** rejection).
   - Verify idempotent startup migration in database initialization tests (migrating legacy `releases.is_starred = 1` to per-track `is_starred = true` once without reverting later unstarring on subsequent `init_db()` calls).
   - Verify **Starred Export** CSV tests: `filter=starred` exports strictly starred **Tracks** only, column headers are `Primary Key` and `Alt Key`, and `Alt Key` exports blank when `key_locked` is true.
   - Verify stream refresh and sync pipeline tests preserve existing per-**Track** `is_starred` flags when fresh Bandcamp metadata updates `tracks_json`.

### Prior Art

- End-to-end frontend behavioral suites driven via the shared Node VM harness (`DeckHarnessSession` / `PlayerHarnessSession`) testing **Floating Deck**, **Release List View**, lazy mini waveforms, and **ISO Week** navigation.
- Backend FastAPI `TestClient` + temporary SQLite suites covering curation state transitions, track analysis persistence, CSV export, database initialization, and sync pipeline execution.

## Out of Scope

- Changing the audio analysis algorithm (Essentia `bgate` / `edma` models or BPM estimation logic).
- Adding a bulk "Star all tracks in Release" action or custom multi-playlist / folder collections beyond the single **Starred** list.
- Enlarging **Floating Deck** track table or **Release Card View** inline tracklist font sizes.
- Adding a center-mirrored waveform mode or user-configurable waveform color picker.
- Changing Bandcamp scraping behavior or adding new SQLite tables.

## Further Notes

- Domain terminology and architectural trade-offs for this feature are already recorded in the project glossary (`CONTEXT.md`) and **ADR-0005** (`docs/adr/0005-track-level-starring-and-selective-listened-promotion.md`, superseding the retired ADR-0004).
- Local user database currently holds 2 legacy starred **Releases** (1 single-track, 1 multi-track, 0 **Degraded Releases**), which will be migrated automatically and losslessly upon first startup after deployment.
