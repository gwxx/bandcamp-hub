# Spec: Browse Views (Card & List), Track-Level Starred CSV Export, and Mini Pill Drag

Status: ready-for-agent

## Problem Statement

在目前的 **Bandcamp Hub** 淘歌與 DJ 選曲流程中，存在四個影響操作流暢度與資訊密度的痛點：

1. **Floating Deck 縮小至 Mini Pill 後無法拖曳**：**Floating Deck** 在 `Full Deck` 與 `Compact Deck` 模式下可透過標頭拖曳移動，但切換為 `Mini Pill` 膠囊模式後失去拖曳能力，容易遮擋主畫面角落的操作控制項；此外，在視窗邊緣從 `Mini Pill` 展開回完整播放器時，若僅依賴固定預設高度計算邊界，可能導致播放器超出可視視窗範圍。
2. **缺少高密度、可橫向掃描曲目與波形的清單檢視**：目前僅提供網格狀的 **Release Card View**。當 DJ 需要快速橫向比對多張 **Release** 內各首 **Track** 的 **Base BPM**、**Dual Key (`K1` / `K2`)**、時長與 3 頻段波形時，必須逐張點開播放才能在 **Floating Deck** 中檢視細節，且在收合或關閉 **Floating Deck** 時無法從主畫面察覺 Bandcamp HTTP 429 限速狀態。
3. **Starred Export 僅停留於 Release 層級且缺少快捷入口**：既有的 CSV 匯出僅輸出每張 **Release** 一列的摘要資訊，缺少單曲層級的曲序、曲名、**Base BPM**、**Dual Key (`K1` / `K2`)** 與時長，也未跟隨使用者當下的調性記譜偏好（Camelot / Musical）；同時在切換至 **Starred** 篩選檢視時，主畫面缺少直接匯出的快捷按鈕。
4. **Release Card View 曲目資訊不足與寬螢幕空間未充分利用**：主工作台容器寬度上限較窄，在大尺寸螢幕上左右留白過多，而現有 4 欄網格斷點過早觸發導致單張卡片偏窄；同時卡片內嵌曲目列尚未呈現已分析曲目的 **Base BPM** 與主調 `K1`。

## Solution

在不更動既有 SQLite 資料表結構、不引入額外試算表套件依賴、且完整保留 **Release** 層級 **Starred**／**Listened** 單向升遷狀態機（ADR-0004）的前提下，進行四項體驗與架構升級：

1. **Floating Deck Mini Pill 自由拖曳與真實尺寸邊界夾制（Viewport Clamping）**：讓 `Mini Pill` 整個膠囊的非按鈕區域皆支援拖曳移動，與 `Full Deck` / `Compact Deck` 共用同一組座標記憶，並在拖曳、視窗縮放與模式展開時依據實際渲染尺寸將播放器夾在可視視窗範圍內。
2. **雙瀏覽版面切換與 Rekordbox 風格 Release List View**：於頂部工具列新增全域版面切換器，支援在 **Release Card View**（預設）與 **Release List View** 間即時切換並記憶偏好；兩種版面共用現有 3 種篩選狀態、**ISO Week** 分組與補齊 `↑↓` 的鍵盤導覽。**Release List View** 支援多張 **Release** 同時展開、每週分組「全部展開／收合」、3 頻段迷你波形延遲繪製與點擊跳轉（seek）、按需觸發單曲分析，以及主畫面頂部統一的非侵入式 HTTP 429 限速倒數與重試橫幅。
3. **升級為 Track 層級的 Starred Export（UTF-8 BOM CSV）**：將既有 **Starred** CSV 匯出升級為每首 **Track** 一列的明細格式（對無試聽軌的 **Degraded Release** 保留單列標註），支援依使用者當下 **Floating Deck** 記譜設定輸出 Camelot 或 Musical 調性，並於 **Starred** 篩選檢視頂部提供一鍵匯出按鈕（同時保留設定視窗內的匯出入口）。
4. **Release Card View 曲目資訊補強與寬螢幕版面比例優化**：放寬主工作台容器上限至 `1920px`、適度縮窄左側時間軸欄寬並延後 4 欄網格斷點，讓每張 **Release** 卡片內的已分析 **Track** 列右側能清楚呈現 **Base BPM**、`K1` 與時長，未分析曲目則維持精簡不擁擠。

## User Stories

1. As a DJ user, I want to drag the **Floating Deck** by any non-button area when it is collapsed into `Mini Pill` mode, so that I can move it away from timeline rows or action buttons without expanding it first.
2. As a DJ user, I want clicking the play/pause, expand, or close buttons on the `Mini Pill` to execute only those button actions without initiating a drag gesture, so that transport and window controls remain reliable and free of accidental movement.
3. As a DJ user, I want `Mini Pill`, `Compact Deck`, and `Full Deck` to share a single persisted window position in browser storage, so that the player stays where I placed it across mode switches and page reloads.
4. As a DJ user, I want the **Floating Deck** to automatically clamp within the visible viewport based on its actual rendered dimensions whenever I drag it, resize the browser window, or expand from `Mini Pill` to `Compact Deck` or `Full Deck`, so that no part of the player becomes unreachable off-screen.
5. As a DJ user, I want a layout switcher in the top toolbar to toggle instantaneously between **Release Card View** (default) and **Release List View**, so that I can choose between visual cover browsing and high-density tracklist scanning at any time.
6. As a DJ user, I want my chosen browse layout to persist in browser storage and apply consistently across all three existing filter tabs (`未聽優先`, `全部發行`, and `⭐ 收藏`) as well as search results, so that my preferred view does not reset during curation.
7. As a keyboard-driven curator, I want `ArrowUp` and `ArrowDown` (alongside existing `J` and `K`) to move the **Selected Release** cursor and scroll it smoothly into view in both **Release Card View** and **Release List View**, so that I can navigate the **Weekly Digest** intuitively with arrow keys.
8. As a keyboard-driven curator, I want `Space` (play/pause), `L` (toggle **Listened**), `S` (toggle **Starred**), and `O` (open Bandcamp page) to behave identically across **Release Card View** and **Release List View**, so that my curation muscle memory transfers seamlessly between layouts.
9. As a keyboard-driven curator, I want pressing `Enter` on a **Selected Release** in **Release Card View** to keep playing that **Release**, while pressing `Enter` on a **Selected Release** in **Release List View** expands or collapses its tracklist, so that each layout maps `Enter` to its primary row action.
10. As a DJ user in **Release List View**, I want each collapsed **Release** header row to display an expand/collapse indicator (`▸`/`▾`), cover thumbnail, **Release** title, artist, track count, **Analysis Completeness** dot, representative **Base BPM** and primary key, and quick action buttons for **Listened**, **Starred**, and the external Bandcamp URL, so that I can triage a **Release** from a single compact line.
11. As a DJ user in **Release List View**, I want **Degraded Releases** (with no playable preview streams) to render as non-expandable rows without an expand chevron and clearly indicate the absence of preview audio alongside the external Bandcamp link, so that I do not waste clicks expanding empty rows.
12. As a DJ user in **Release List View**, I want to expand multiple **Releases** simultaneously and use an "Expand All / Collapse All" control next to each **ISO Week** heading, so that I can compare all **Tracks** within a **Weekly Digest** side by side.
13. As a DJ user in **Release List View**, I want the set of expanded **Releases** to live only in current-tab memory—resetting to all collapsed on page reload and never force-expanding when continuous playback advances to the next **Active Release**—so that initial page loads remain fast and my scroll position never jumps unexpectedly.
14. As a DJ user in **Release List View**, I want expanded **Track** rows to appear in canonical `track_num` order and omit a redundant **Release** title column in favor of showing track number & title, **Base BPM**, interactive 3-band mini waveform, **Dual Key (`K1` / `K2`)**, and duration, so that horizontal space is maximized for track titles and waveform scrubbing.
15. As a DJ user, I want the key display in both **Release List View** (`K1` primary badge plus muted secondary `K2` badge when space permits) and **Release Card View** (`K1`) to synchronize live with the global **Floating Deck** key notation setting (`Camelot` vs `Musical`), so that harmonic mixing labels stay consistent across the entire app.
16. As a DJ user in **Release List View**, I want analyzed **Tracks** to render a static 3-band frequency mini waveform from cached analysis data, allow clicking anywhere on the waveform to immediately play that **Track** and seek to the clicked position, and show a live progress playhead while that **Track** is playing, so that I can needle-drop through previews directly in the list.
17. As a DJ user in **Release List View**, I want unanalyzed **Tracks** to display a lightweight placeholder bar with a "click to play / analyze" prompt—without triggering background batch audio downloads merely from expanding **Releases**—so that browsing and expanding whole weeks never causes Bandcamp rate limiting.
18. As a DJ user in **Release List View**, I want clicking an unanalyzed **Track** (or its placeholder bar) to start playback immediately and trigger analysis according to my existing `Auto-Preload` preference, so that on-demand audio analysis respects my configured workflow.
19. As a DJ user, I want any Bandcamp HTTP 429 rate-limit event to surface in a single, unified, non-intrusive banner at the top of the main workspace (replacing the duplicate banner inside **Floating Deck**) with a live backoff countdown and an "Immediate Retry" button that works for both queue-driven and manually triggered analyses, so that rate-limit status and recovery remain visible even when **Floating Deck** is in `Mini Pill` mode or closed.
20. As a DJ user expanding 20 or more **Releases** at once in **Release List View**, I want mini waveform canvases to draw lazily only when entering (or near) the viewport and throttle playhead/resize redraws, so that scrolling and interaction remain smooth at 60fps.
21. As a DJ user viewing the `⭐ 收藏` (**Starred**) filter, I want a prominent "📥 匯出 CSV" button at the top of the content area (in addition to the export button inside the Settings modal), so that I can export my curated picks in one click without opening Settings.
22. As a DJ user executing **Starred Export**, I want the downloaded UTF-8 (with BOM) CSV file to flatten every **Starred** **Release** into one row per **Track** (`ISO Week`, `Artist`, `Release`, `Track #`, `Track Title`, `BPM`, `Key (K1)`, `Key (K2)`, `Duration`, `Listened`, `Bandcamp URL`, `First Synced At`) using my active key notation (`Camelot` or `Musical`), so that I can open the file directly in Excel or Rekordbox prep sheets without garbled CJK text or missing track metadata.
23. As a DJ user executing **Starred Export**, I want any **Starred** **Degraded Release** that has no playable preview tracks to still emit one row in the CSV with `(No preview tracks)` as `Track Title`, so that vinyl-only or restricted **Releases** I starred for purchase are never silently dropped from my export.
24. As a DJ user in **Release Card View**, I want each analyzed **Track** row inside a **Release** card to concisely display **Base BPM**, `K1`, and duration on the right—while unanalyzed **Tracks** display only duration and play affordance without noisy placeholder badges—so that cards stay clean yet informative.
25. As a DJ user on a widescreen monitor, I want the main workspace container widened to `1920px`, the left **ISO Week** timeline sidebar slightly narrowed, and the 4-column card breakpoint deferred to ultra-wide viewports (`1720px+`), so that each **Release** card has comfortable horizontal room for inline **Track** metadata.

## Implementation Decisions

### 1. Floating Deck — Mini Pill Dragging & Viewport Clamping
- **Shared Drag Gesture**: Attach pointer/mouse drag handling to the `Mini Pill` container in addition to the existing full/compact header handle. Any `mousedown` originating inside interactive child controls (`button`, `a`, `input`, or `[data-no-drag]`) must bail out immediately without starting a drag. Apply a small movement threshold (e.g., 3–4px) before entering active drag state so clicks never register as micro-drags.
- **Shared Persistence**: Persist coordinates under the existing `bc_hub_deck_pos` (`{ left, top }`) storage key across `Full Deck`, `Compact Deck`, and `Mini Pill`.
- **Measured Viewport Clamping**: When clamping position—especially upon transitioning from `Mini Pill` to `Compact Deck` or `Full Deck`, unhiding the dock, or resizing the window—measure the visible player element's actual rendered bounding box (with a small viewport safety margin, rather than relying solely on a static height fallback that underestimates tall `Full Deck` states) so the entire player stays within `[margin, viewport - dimension - margin]`.

### 2. Browse View Switcher & Keyboard Navigation
- **View Mode State**: Introduce a browse view state (`card` | `list`, defaulting to `card`) persisted in `localStorage` (e.g., `bc_hub_view_mode`). Render a segmented toggle control in the top sticky toolbar.
- **Filter Scope**: Keep the existing 3 curation filters unchanged (`unlistened`, `all`, `starred`); do not add a separate `listened` tab. Both views group **Releases** by **ISO Week** in descending order and preserve pagination ("Load More") and search filtering.
- **Keyboard Bindings**:
  - Bind `ArrowUp` and `ArrowDown` (preventing default page scroll when handled outside text inputs/modals) alongside `J` and `K` to step the **Selected Release** backward/forward across visible **Releases** and scroll the newly selected element into view.
  - Keep `Space`, `L`, `S`, `O`, `M`, `[` / `]`, `ArrowLeft` / `ArrowRight`, `1`/`2`/`3` unchanged across both views.
  - Branch `Enter` by active browse view: in **Release Card View**, `Enter` plays the **Selected Release**; in **Release List View**, `Enter` toggles expand/collapse on the **Selected Release** (no-op if the **Selected Release** is a **Degraded Release**).

### 3. Starred Export (Track-Level CSV Upgrade)
- **Data Model Preservation**: Keep **Starred** strictly at the **Release** level (no per-**Track** star schema changes) and skip `.xlsx` / `openpyxl` completely.
- **API Contract (`GET /api/export/csv`)**:
  - Query parameters: `filter` (default `starred`) and `key_notation` (`camelot` | `musical`, case-insensitive, defaulting to `camelot`; unsupported values return HTTP 422 or fall back cleanly to `camelot`—enforce `camelot` | `musical` via query validation with default `camelot`).
  - Encoding: UTF-8 with leading BOM (`\ufeff`) so desktop spreadsheet apps render CJK artist/track titles cleanly.
  - Ordering: Ordered by `iso_week DESC, id DESC`, and within each **Release** by `track_num` / track array order.
  - Columns (exact header order):
    `ISO Week`, `Artist`, `Release`, `Track #`, `Track Title`, `BPM`, `Key (K1)`, `Key (K2)`, `Duration`, `Listened`, `Bandcamp URL`, `First Synced At`.
  - Field formatting:
    - `BPM`: rounded/formatted numeric **Base BPM** (e.g., `128` or `127.5`) when available, empty string when unanalyzed.
    - `Key (K1)` / `Key (K2)`: canonical Camelot code (`8A`) when `key_notation=camelot`, or converted musical notation (`A minor`) via a shared/mirrored Camelot-to-Musical lookup map on the backend when `key_notation=musical`; empty string when absent.
    - `Duration`: formatted `M:SS` (from integer/float seconds) when > 0, else empty string.
    - `Listened`: `Yes` when `is_listened == 1`, `No` otherwise.
    - **Degraded Release** boundary: Any **Starred** **Release** that has zero playable **Tracks** (empty track list or no track carrying a non-empty `stream_url`) must still emit exactly 1 row in the CSV with `Track #` = `""`, `Track Title` = `(No preview tracks)`, empty `Duration` / `Key (K2)`, and **Release**-level `BPM` / `Key (K1)` if recorded (otherwise empty), preserving `ISO Week`, `Artist`, `Release`, `Listened`, `Bandcamp URL`, and `First Synced At`.
- **UI Entry Points**:
  - When `currentFilter === 'starred'`, display a contextual header bar / toolbar button `📥 匯出 CSV` at the top of the main content area that triggers download with `?filter=starred&key_notation=<currentDeckKeyNotation>`.
  - Update the Settings modal CSV export trigger to also pass `&key_notation=<currentDeckKeyNotation>`.

### 4. Release List View & Global HTTP 429 Banner
- **Collapse State Lifecycle**: Maintain an in-memory `Set` of expanded **Release** IDs. Default to empty on page load; preserve across filter/view toggles within the same session if the **Release** reappears, reset on full page reload, and never auto-expand a **Release** when playback auto-advances. Provide a per-**ISO Week** "全部展開 / 全部收合" button in each week's header when in **Release List View** (toggling all expandable **Releases** in that week).
- **Release Header Row**:
  - Columns/elements: Expand chevron (`▸`/`▾`, hidden/disabled for **Degraded Releases**), cover thumbnail with hover play/pause overlay, **Release** title + artist, playable track count (or `無試聽軌` badge for **Degraded Releases**), **Analysis Completeness** status dot, representative **Base BPM** + primary key (`K1` in active notation), and right-aligned action buttons (**Listened**, **Starred**, external Bandcamp link).
  - Clicking the header row body or chevron toggles expand/collapse (for non-degraded **Releases**) and sets **Selected Release**; clicking the cover play button or action buttons performs their respective action without toggling collapse.
- **Expanded Track Rows**:
  - Ordered by `track_num` / track index. Omit the redundant **Release** title column.
  - Columns: `Track # + Track Title` (dimmed when in **Audition History**, highlighted when active), `Base BPM`, `3-Band Mini Waveform` (flex-grow column), `Dual Key` (`K1` primary + muted `K2` secondary on sufficient width, synced with global notation), and `Duration`.
- **Mini Waveform Rendering, Seeking & Performance**:
  - Analyzed **Tracks** (`waveform` object with `low`, `mid`, `high` arrays): draw stacked 3-band vertical bars onto a `<canvas>` ONLY when observed near/inside the viewport via `IntersectionObserver` (disconnecting or marking clean once static bars are drawn, and re-rendering on notation/theme/resize or active playhead updates).
  - Active **Track** playhead: draw/update the playhead only on the currently playing **Track**'s visible mini waveform canvas, throttled via `requestAnimationFrame` / `timeupdate` (~15–30fps cap) rather than re-rendering all expanded rows.
  - Clicking on an analyzed **Track**'s mini waveform calculates horizontal click ratio `[0..1]`: if that **Track** is already active and loaded, seeks immediately to `ratio * duration` and ensures playback; if another **Track** (or none) is active, starts playing that **Track** and applies the target seek fraction once metadata/duration is ready.
  - Unanalyzed **Tracks**: render a lightweight DOM placeholder bar with prompt text (`點擊播放／分析`)—no `<canvas>` draw and **zero** automatic Bandcamp stream fetches on expand. Clicking the row or placeholder plays the **Track** immediately and invokes the existing `enqueueReleaseAnalysis` pipeline (honoring the user's `Auto-Preload` toggle).
- **Unified Global HTTP 429 Rate-Limit Banner**:
  - Replace the **Floating Deck**-internal `#deck-ratelimit-banner` with a single sticky/top workspace banner (positioned cleanly below the top header so it is always visible regardless of whether **Floating Deck** is in `Full Deck`, `Compact Deck`, `Mini Pill`, or closed).
  - Display the live stepped backoff countdown (`15s` / `30s` / `60s` or upstream `Retry-After`) and an `立即重試` button.
  - Bugfix: When manual single-track BPM/Key analysis encounters HTTP 429, ensure the rate-limited `(releaseId, trackIdx)` job is enqueued at the head of the analysis queue so clicking `立即重試` (or letting the countdown expire) genuinely retries that track.

### 5. Release Card View & Workspace Proportions
- **Workspace Layout**: Widen the main content container, toast container, and pagination container max-width from `1560px` to `1920px`; narrow the desktop **ISO Week** sidebar from `288px` (`w-72`) to `240px` (`w-60`); adjust **Release Card View** grid breakpoints to `grid-cols-1 sm:grid-cols-2 lg:grid-cols-2 xl:grid-cols-3 min-[1720px]:grid-cols-4` so cards retain generous width on 1440p–1680p screens.
- **Inline Card Track Rows**: On the right side of each **Track** row in **Release Card View**, display compact `Base BPM` + `K1` (formatted in active `Camelot` / `Musical` notation) before the track duration whenever present on that **Track**. Unanalyzed **Tracks** render no placeholder dashes or "unanalyzed" badges—only the existing play indicator and duration.

## Testing Decisions

### What Makes a Good Test
- Tests must verify **observable external behavior and contracts** (HTTP responses, CSV payload rows, rendered DOM state, persisted `localStorage` values, audio seek/play state transitions, and network fetch counts) rather than private helper names or internal CSS implementation trivia.
- Every requirement with a subtle boundary—such as button clicks inside `Mini Pill` not dragging, expanding **Releases** in **Release List View** issuing zero stream-proxy requests, **Degraded Releases** emitting a placeholder CSV row, and manual HTTP 429 retry re-running the failed track—must be asserted end-to-end through existing seams.

### Seams & Modules Under Test
1. **Backend HTTP API Seam (`FastAPI TestClient` + temporary SQLite database)**:
   - Verify `GET /api/export/csv?filter=starred` returns UTF-8 BOM CSV with exact Track-level headers, flattens multi-track **Starred** **Releases** in `ISO Week` descending and `track_num` ascending order, excludes non-starred **Releases**, formats `Key (K1)` and `Key (K2)` accurately for both `key_notation=camelot` and `key_notation=musical`, and outputs a single `(No preview tracks)` row for **Starred** **Degraded Releases**.
   - Prior art: existing API and proxy integration suites driving `TestClient` against isolated temporary SQLite databases.
2. **Full-Stack Frontend + Backend Harness Seam (Node VM player harness bridged to `FastAPI TestClient`)**:
   - Extend the existing lightweight DOM harness minimally with `IntersectionObserver` observation hooks and mouse drag event dispatch (`mousedown` → `mousemove` → `mouseup`) plus configurable element bounding boxes.
   - Verify:
     - `Mini Pill` dragging via non-button area updates and persists `bc_hub_deck_pos`, clicking `Mini Pill` transport/expand/close buttons does not move the player, and expanding from a bottom-right corner clamps coordinates inside the viewport using measured Full/Compact dimensions.
     - View mode switcher toggles between **Release Card View** and **Release List View**, persists `bc_hub_view_mode` across reloads and all 3 filter tabs, and surfaces the contextual `📥 匯出 CSV` button (passing active `key_notation`) on the `starred` filter.
     - Keyboard navigation (`ArrowUp`, `ArrowDown`, `J`, `K`) moves **Selected Release** in both views; `Enter` plays in **Release Card View** and toggles expand/collapse in **Release List View**.
     - **Release List View** supports independent multi-release expand/collapse, per-week "Expand All / Collapse All", non-expandable **Degraded Releases**, zero `/stream-proxy` calls upon bulk expand, click-on-waveform play + fractional seek, live notation switching (`Camelot` ↔ `Musical`) updating both `K1`/`K2` in List View and `K1` in Card View, `IntersectionObserver`-gated canvas drawing so off-screen waveforms in a 20+ expanded-release list are skipped until scrolled into view, and unified top-banner HTTP 429 countdown + retry recovery (including manual analysis 429 retry).
   - Prior art: existing `DeckHarnessSession` suites bridging the server-rendered frontend inside Node's `vm` module directly to `FastAPI TestClient`.

## Out of Scope

- Native Excel (`.xlsx`) generation and introducing `openpyxl` or any spreadsheet library dependency (Track-level UTF-8 BOM CSV covers the offline DJ curation workflow).
- Per-**Track** **Starred** or **Listened** database flags (**Starred** and **Listened** remain **Release**-level states governed by ADR-0004).
- Adding a 4th `已聽 (Listened)` filter tab to the toolbar or backend `GET /api/releases` endpoint.
- Automatic background audio fetching or analysis triggered merely by expanding **Releases** in **Release List View** or scrolling past unanalyzed **Tracks**.
- Persisting expanded **Release** IDs across full page reloads.

## Further Notes

- All domain terminology in UI state, tests, and code comments should stay aligned with the project domain glossary (`Release`, `Track`, `ISO Week`, `Degraded Release`, `Floating Deck`, `Release Card View`, `Release List View`, and `Starred Export`).
- Remember to run both the full automated test suite (Python API tests + Node VM harness tests) and the repository hygiene check when implementing tickets derived from this spec.
