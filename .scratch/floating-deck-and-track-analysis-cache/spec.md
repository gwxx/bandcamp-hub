# Spec: Floating Deck Player & Per-Track Audio Analysis Cache

Status: implemented

## Problem Statement

在目前的 **BANDCAMP HUB** 每週淘歌與 DJ 選曲流程中，音樂快速試聽與資料庫整理存在四個核心痛點：

1. **版面佔用與資訊密度不足**：現有滿版貼底播放器佔據整個視窗底部寬度，卻缺少視覺化的音樂結構資訊（如音頻波形與調性），難以在幾秒內判斷曲目段落（前奏、Drop、Breakdown）與和聲相容性，也無法快速對照一張多軌 **Release**（特別是 VA 合輯）中各 **Track** 的節奏與調性差異。
2. **分析流程手動且阻塞操作**：目前 BPM 分析僅支援手動點擊單次觸發，且在瀏覽器主執行緒執行解碼與運算，容易造成畫面卡頓；此外分析請求會先嘗試直連容易觸發 CORS 失敗的外部串流網址，平白增加延遲，也尚未支援調性（Key）與波形分析。
3. **重複載入緩慢且缺乏限速保護與透明度**：參考 Bandcamp Deck 的使用經驗，當快速切歌或預載多軌時，經常遇到載入過久或失敗，使用者無法分辨瓶頸是「Bandcamp 網路限速／串流連結過期」還是「本機音訊分析耗時」；同時代理端點遇到過期串流連結尚未自動修復，也缺乏限速退避與可觀測的狀態回饋。
4. **缺少單曲層級的持久快取與完整度識別**：目前分析結果僅於手動儲存時寫入單一 **Release** 層級的 **Base BPM**，未保留各 **Track** 的 BPM、雙調性與波形快取，也無法在主頁清單或曲目列一眼辨識某張 **Release** 或某首 **Track** 是否已完成完整分析。

## Solution

在**不重做主頁整體版面**且**不更動 SQLite 資料表 Schema** 的前提下，參考 Bandcamp Deck 的設計理念並結合 **BANDCAMP HUB** 的 Local-First 架構優勢，推出「半透明浮動 Deck 播放器＋Per-Track 本機永久分析快取系統」：

1. **半透明浮動 Deck 取代滿版底欄**：提供預設停靠右下角、支援自由拖曳與記憶位置、具「完整展開／精簡卡片／迷你膠囊」三段收合模式的磨砂玻璃浮動視窗，預設採深色 Studio 磨砂玻璃並於設定提供淺色 Bandcamp Deck 玻璃主題一鍵切換。
2. **播放與分析解耦的高效架構**：音訊播放維持原生 HTML audio 元素搭配可切換之 `Key Lock`（零起播延遲、低資源消耗）；BPM、雙調性（主調性 K1＋次調性 K2）與三頻段色彩波形（Low／Mid／High）全數交由獨立 Web Worker 執行本機託管的 `Essentia.js` WASM（並保留純 JS BPM 演算法作保底回退），分析前波形區即提供可立即拖曳的線性進度條。
3. **點開即預載＋單線節流＋Evergreen Vault 永久快取**：點播某張 **Release** 時，立即優先分析當前 **Track**，並以單線節流佇列背景預載同 **Release** 其餘 **Track**；所有單曲分析成果自動寫入既有 `tracks_json` 永久快取於本機 **Evergreen Vault**，再次開啟毫秒級秒開。代理層遇到串流過期自動刷新連結，遇到 Bandcamp 限速（HTTP 429）自動暫停預載並指數退避倒數，全程清楚區分「下載音訊中」與「分析運算中」且不中斷當前播放。
4. **顏色區分分析完整度與既有流程無縫整合**：分析結果自動同步代表曲目之 BPM 與主調性 K1 至 **Release** 層級欄位（尊重手動上鎖覆寫）以即時回饋至主頁與 CSV 匯出，並於主頁卡片與 Deck 曲目列以明確顏色標示區分「完整分析／部分分析（未完整）／尚未分析／分析失敗」；浮動 Deck 完整保留既有 DJ 快捷鍵、Tempo Adjust（`±20%`＋`±8%` 精細模式）、`1/3` `1/2` `2/3` 跳轉、表頭排序（`#`／`BPM`／`K1`）與 **Audition History** 全曲試聽閘門邏輯。

## User Stories

### 浮動視窗佈局、收合與視覺主題
1. As a DJ browsing a **Weekly Digest**, I want the full-width bottom player dock replaced by a compact translucent floating Deck anchored at the bottom-right by default, so that more of my **Release** timeline remains visible while auditioning music.
2. As a listener with a custom screen layout, I want to drag the floating Deck by its header to any position on the screen and have that position remembered across reloads, so that the player stays out of my way.
3. As a listener resizing my browser window, I want the floating Deck position to automatically clamp back inside the visible viewport, so that the player never gets lost off-screen.
4. As a listener who wants to inspect the full **Track** list of an EP, I want the Full Deck mode to show release metadata, 3-band waveform, transport controls, BPM/Key readout, and a scrollable sortable **Track** table, so that I can navigate multi-track **Releases** effortlessly.
5. As a listener focusing on a single **Track** or wanting a smaller footprint, I want to click the bottom chevron toggle to fold the **Track** table into a Compact Deck state, so that only the header, waveform, transport, and BPM/Key remain visible.
6. As a listener browsing the timeline without needing waveform or **Track** list details, I want to minimize the floating Deck into a slim corner Mini Pill showing cover art, play/pause, title, BPM/Key, slim progress bar, and an expand button, so that background playback barely covers the page.
7. As a listener ending a listening session, I want clicking the close button on the floating Deck to stop playback, trigger any deferred **Listened** commit, and hide the Deck cleanly.
8. As a listener using **BANDCAMP HUB**'s dark studio interface, I want the floating Deck to default to a dark frosted-glass aesthetic with high text legibility, so that it blends seamlessly with the existing workspace.
9. As a listener who loves Bandcamp Deck's original bright frosted-glass look, I want a Dark/Light glass theme toggle inside the Deck settings menu persisted across sessions, so that I can choose whichever translucent look I prefer.

### 三頻段波形與即時互動播放
10. As a DJ quickly scanning **Track** structure, I want the waveform rendered as three stacked frequency bands (low, mid, high) with played audio rendered in desaturated grayscale behind a crisp vertical playhead, so that I can spot intros, drops, and breakdowns at a glance.
11. As a DJ auditioning a **Track**, I want to click or drag anywhere along the waveform with a hover timestamp tooltip and subtle `1/3`, `1/2`, and `2/3` reference markers, so that I can seek precisely without hunting for controls.
12. As a listener starting a newly synced **Track** that has not been analyzed yet, I want audio playback and progress-bar seeking to work immediately via the native audio stream while the waveform area shows a shimmer loading state, so that analysis never delays listening.
13. As a listener whose **Track** finishes analyzing while playing, I want the 3-band waveform to fade smoothly into place synced to my current playback position without interrupting or restarting audio.

### Tempo Adjust、Key Lock 與既有 DJ 快捷流
14. As a DJ testing whether a **Track** fits my target set tempo, I want a collapsible Tempo Adjust drawer toggled from a turntable icon inside the floating Deck, so that speed controls stay tidy until needed.
15. As a DJ pitching a **Track** up or down, I want a `Key Lock` toggle (defaulting to on) inside Tempo Adjust, so that I can choose whether pitch stays locked or shifts naturally with speed.
16. As a DJ performing both broad tempo exploration and fine beatmatching previews, I want the Tempo Adjust slider to support the existing `±20%` (`0.80x–1.20x`) range plus a switchable `±8%` fine-control range, alongside `-1 BPM`, `+1 BPM`, and `1.0x` reset buttons.
17. As a DJ rapidly auditioning consecutive **Tracks** at an adjusted tempo, I want my current pitch multiplier preserved across **Track** switches just as before, with **Effective BPM** recalculated live against each **Track**'s **Base BPM**.
18. As a keyboard-first curator, I want all existing shortcuts (`Space`, `←/→`, `1/2/3`, `[/]`, `J/K`, `S`, `L`, `O`, `T`, `M`, `Esc`) and `1/3`, `1/2`, `2/3`, shuffle, loop, volume, **Starred**, **Listened**, and Bandcamp external link controls to remain fully functional inside the floating Deck workflow.

### 單曲級 BPM、雙調性（K1/K2）、信心度與手動覆寫
19. As a DJ auditing a multi-track **Release** or VA compilation, I want each **Track** to display its own analyzed BPM, primary key (`K1`), and secondary key (`K2`), so that individual **Tracks** with different tempos or keys are accurately represented.
20. As a DJ mixing harmonically, I want `K1` and `K2` displayed in Camelot notation (e.g., `8A`, `10B`) by default with musical key names (e.g., `A minor`, `D major`) shown in hover tooltips, plus a Deck setting to switch display notation to musical key names.
21. As a DJ evaluating ambiguous or percussive electronic **Tracks**, I want colored confidence dots next to BPM, `K1`, and `K2` (green for high confidence, amber for medium/ambiguous, gray for unavailable/pending), so that I know when to trust the reading versus verify by ear.
22. As a curator who does not want repetitive save clicks, I want auto-analyzed per-track BPM, `K1`, `K2`, confidence metadata, and compact waveform peaks automatically persisted into the local **Evergreen Vault**, so that revisiting any **Release** loads instantaneously with zero network traffic.
23. As a DJ correcting a half-time/double-time or slightly off BPM reading, I want to click the BPM readout to adjust via `÷2`, `×2`, `-1/+1`, manual numeric entry, or Tap Tempo (`T`), and have my manually edited BPM locked so future re-analysis never overwrites it.
24. As a DJ who hears the secondary key as the true tonal center, I want to click `K2` to promote it to primary key `K1` (or manually edit the key), and have manually overridden keys locked against automatic re-analysis overwrites.

### 主頁連動、CSV 匯出與「未分析完整」顏色標示
25. As a curator viewing the **Weekly Digest** timeline or exporting **Starred** **Releases** to CSV, I want the representative **Track**'s analyzed BPM and primary key `K1` automatically synced to the **Release**'s `bpm` and `key` fields (when not manually locked), so that **Release** cards and CSV exports automatically populate both BPM and Key without schema changes.
26. As a curator glancing at **Release** cards on the timeline, I want a color-coded analysis completeness indicator distinguishing fully analyzed **Releases** (green: all playable **Tracks** analyzed), partially analyzed / incomplete **Releases** (amber: some **Tracks** analyzed or incomplete fields, with hover detail such as `2/5 已分析`), unanalyzed **Releases** (gray), and failed **Releases** (red), so that I immediately know whether a **Release**'s metadata is complete.
27. As a DJ inspecting individual **Tracks** inside the floating Deck, I want each **Track** row to also distinguish complete analysis (green: BPM + Key + waveform present) from incomplete analysis (amber: partial fields such as BPM-only fallback or missing waveform/key), pending/queued (gray), and failed (red), so that partial data is never mistaken for a finished analysis.

### 預載佇列、防限速退避與清晰狀態回饋
28. As a DJ opening a multi-track **Release**, I want the currently playing **Track** analyzed immediately with highest priority, followed by serial throttled background preloading of the remaining playable **Tracks** in that same **Release**, so that the **Track** table populates progressively without overwhelming Bandcamp.
29. As a DJ clicking a queued **Track** inside the current **Release**, I want that **Track** to jump immediately to the front of the analysis queue, so that I never wait behind unplayed **Tracks**.
30. As a DJ rapidly flipping from **Release A** to **Release B**, I want all unstarted background preload tasks for **Release A** canceled immediately so network budget goes solely to **Release B**.
31. As a listener wondering why analysis is taking a few seconds, I want the Deck to clearly separate the "downloading audio" stage (showing a gentle slow-response hint if Bandcamp takes over 4 seconds) from the "analyzing BPM / Key / waveform" stage, so that I always know whether network latency or local computation is the cause.
32. As a listener playing an older synced **Release** whose Bandcamp signed stream URL has expired, I want the backend stream proxy to transparently refresh the **Release** stream URL once on upstream 403/410 and retry, so that expired links rarely interrupt analysis.
33. As a listener who triggers Bandcamp rate limiting (HTTP 429), I want background preloading to pause automatically with exponential backoff countdown (`15s → 30s → 60s`) and show a non-blocking amber banner inside the Deck with `[立即重試]` and `[關閉預載]` controls, so that playback continues smoothly without intrusive popups.
34. As a listener on a restricted or slow network, I want a Deck setting toggle to disable background preloading of other **Tracks** (analyzing only the actively playing **Track**), plus manual actions to re-analyze the current **Track** or entire **Release** (respecting locked manual edits unless explicitly cleared).

### 曲目清單排序與既有狀態機保護
35. As a DJ digging through a 10-track VA **Release**, I want to click **Track** table headers to sort by `#` (original order), `BPM`, or `K1` (Camelot clockwise order) with unanalyzed **Tracks** placed at the bottom, so that I can audition tempo- or key-matched **Tracks** together.
36. As a DJ using sorted **Track** view, I want previous/next **Track** navigation to follow my current visible order while underlying **Audition History** dimming and the full-release **Listened** gate continue tracking each **Track** by its true original index, so that sorting never corrupts curation state.
37. As a local-first user who may browse previously cached **Releases** offline, I want `Essentia.js` WASM assets hosted locally by the app server (with zero runtime external CDN dependency for analysis) and a pure-JS BPM fallback if WASM fails to initialize, so that analysis remains reliable offline and cross-platform.

## Implementation Decisions

### 1. Floating Deck Layout, Dragging & Three-Stage Collapse
- Replace the existing full-width bottom docked player and its upward popovers (multi-track drawer and BPM popover) with a single floating translucent Deck container anchored to bottom-right by default (`~380–420px` wide, max-height bounded with internal **Track** list scroll).
- Support pointer dragging from the Deck header to reposition freely across the viewport, persisting coordinates and collapse state in client storage and clamping coordinates within the active viewport on mount and window resize.
- Implement three collapse stages:
  - **Full Deck**: header (artist, **Release** title, active **Track** title, **Starred**, **Listened**, external Bandcamp link, settings, minimize, close) + interactive 3-band waveform + transport & `1/3` `1/2` `2/3` cues + collapsible Tempo Adjust + BPM/Key readout bar + sortable **Track** table (`#`, `TITLE`, `K1`, `K2`, `BPM`, `T`, completeness/status indicator).
  - **Compact Deck**: toggled via bottom chevron; collapses the **Track** table while keeping header, waveform, transport, and BPM/Key visible.
  - **Mini Pill**: toggled via header minimize button; renders a slim translucent corner capsule with cover/play-pause, title, active BPM/Key, slim progress bar, and one-click restore button.
- Retain `Active Release` and `Selected Release` identity anchoring, deferred **Listened** commits on close/unload/transition, and BroadcastChannel cross-tab playback coordination.

### 2. Dual Frosted-Glass Theme System
- Default the floating Deck to a Dark Studio Frosted Glass visual style matching the existing dark theme (`backdrop-filter: blur`, subtle translucent dark fill, crisp hairline border, high-contrast typography).
- Provide a Dark / Light Frosted Glass toggle inside the Deck settings menu (`🔧`) persisted in client storage, where Light mode renders a warm translucent light frosted-glass surface inspired by Bandcamp Deck.

### 3. Decoupled Audio Playback & Local Web Worker Analysis Engine
- Keep native HTML audio element playback (`preservesPitch` dynamically controlled by the `Key Lock` toggle) so **Track** playback and seeking start immediately with minimal CPU overhead.
- Offload all audio feature extraction to a dedicated browser Web Worker executing locally hosted `Essentia.js` WASM assets served from the app's static asset route (no external CDN requirement for analysis).
- Decode fetched stream bytes cleanly without blocking the UI thread, computing in a single analysis pass:
  1. **BPM** (normalized within `40.0–300.0`, plus confidence score).
  2. **Dual Key (`key1`, `key2`)** with primary/secondary tonal candidates and per-key confidence scores, mapped to both Camelot (`1A–12B`) and musical notation (`C major`, `A minor`, etc.).
  3. **3-Band Waveform Peaks**: downsampled fixed-length envelope arrays (e.g., 160–240 buckets of `0–255` uint8 values for Low `<250 Hz`, Mid `250–2500 Hz`, High `>2500 Hz`, ~600–900 bytes per **Track** when compactly encoded).
- Retain the existing pure-JS autocorrelation BPM estimator as a graceful fallback if WASM fails to load or throws on malformed audio; fallback results are marked as partial/incomplete (missing key/waveform).

### 4. Per-Track Storage Inside `tracks_json` & Release-Level Sync (Zero DB Schema Change)
- Do not add new tables or alter SQLite table definitions. Extend each **Track** object inside `releases.tracks_json` with optional backwards-compatible analysis fields:
  - `bpm` (number | null)
  - `bpm_confidence` (`high` | `medium` | `low` | null)
  - `bpm_locked` (boolean, true when manually overridden)
  - `key1` (canonical Camelot code e.g. `"8A"`, or null)
  - `key1_confidence` (`high` | `medium` | `low` | null)
  - `key2` (canonical Camelot code e.g. `"10B"`, or null)
  - `key2_confidence` (`high` | `medium` | `low` | null)
  - `key_locked` (boolean, true when manually overridden/promoted)
  - `waveform` (compact 3-band peak representation, or null)
  - `analysis_status` (`complete` | `partial` | `failed` | `pending`)
  - `analysis_error` (short reason code such as `rate_limited`, `stream_unavailable`, `decode_failed`, or null)
  - `analyzed_at` (ISO-8601 UTC timestamp, or null)
- Keep **Starred** strictly at the **Release** level per ADR-0004.
- When persisting per-track analysis or manual overrides on a **Release**, automatically synchronize the representative **Track**'s `bpm` and `key1` (defaulting to the first playable **Track** with valid data, or the last manually edited **Track**) into `releases.bpm` and `releases.key` whenever the corresponding **Release**-level value is not manually locked, ensuring existing timeline cards and `GET /api/export/csv` immediately reflect analyzed BPM and Key.
- Preserve existing `tracks_json` per-track analysis metadata whenever `refresh-stream` refreshes Bandcamp stream URLs by merging fresh `stream_url`/`duration` into matching tracks (by `entity_id` or `track_num`) instead of wiping cached analysis fields.

### 5. Analysis Completeness Color Indicator Model
- Define a deterministic completeness state at both **Track** and **Release** granularity so users can tell at a glance whether data is complete or partial:
  - **Track level**:
    - **Complete (Green)**: `bpm`, `key1` (or explicit analyzed-no-key result when `analysis_status === 'complete'`), and `waveform` are all present.
    - **Incomplete / Partial (Amber)**: some analysis fields exist (e.g., manual BPM only, or JS fallback BPM without Key/waveform, or interrupted analysis) while required components are missing.
    - **Unanalyzed (Gray)**: no analysis data recorded yet (`pending`).
    - **Failed (Red)**: latest analysis attempt failed (`failed`), paired with a retry action.
  - **Release level** (derived dynamically from playable **Tracks**, ignoring locked unstreamable **Tracks**):
    - **Complete (Green)**: all playable **Tracks** in the **Release** have `analysis_status === 'complete'`.
    - **Incomplete / Partial (Amber)**: at least one playable **Track** has complete or partial analysis data (or legacy `releases.bpm` exists), but fewer than 100% of playable **Tracks** are complete; hover Tooltip displays exact counts (e.g., `已分析 2/5 首`, plus failure count if any).
    - **Unanalyzed (Gray)**: zero playable **Tracks** analyzed and no legacy BPM/Key.
    - **Failed (Red)**: analysis was attempted and all attempted **Tracks** failed with zero completed results.
- Surface this color indicator cleanly on **Release** cards alongside BPM/Key badges and inside the floating Deck's **Track** table and summary readout without redesigning the main timeline layout.

### 6. Preload Queue, Proxy Auto-Refresh & Rate-Limit Backoff Discipline
- **Direct Local Proxy Routing**: Client analysis always fetches via the local backend stream proxy endpoint rather than wasting a failing direct CORS fetch against Bandcamp CDN.
- **Serial Throttled Queue**:
  - Opening or playing a **Release** enqueues the active **Track** at front priority, followed by remaining playable unanalyzed **Tracks** of that same **Release** with concurrency fixed at `1` and an inter-track throttle delay (e.g., `800–1200ms`) between background preloads.
  - Clicking a queued **Track** within the same **Release** immediately promotes it to the head of the queue.
  - Switching to a different **Release** immediately aborts unstarted preload entries for the outgoing **Release** (aborting any in-flight preload fetch that is not the active **Track**) so network budget serves the new **Active Release**.
  - Support a persisted Deck setting toggle to disable background preloading of sibling **Tracks** (active **Track** only mode).
- **Proxy Resilience & Explicit Error Signaling**:
  - Enhance the stream proxy endpoint to detect upstream HTTP `403`/`410` (expired Bandcamp signed stream URL), automatically invoke metadata refresh once, persist refreshed stream URLs while preserving existing per-track analysis cache, and retry the upstream stream fetch transparently.
  - When upstream returns HTTP `429` (rate limited), propagate a distinct HTTP `429` status (and optional `Retry-After` header) cleanly before streaming begins so the client distinguishes rate limits from generic network failures.
- **Two-Stage UI Progress & Backoff Banner**:
  - Display explicit stage labels in the Deck: `下載音訊中...` (upgrading to `Bandcamp 回應較慢...` after 4 seconds) versus `分析 BPM / Key / 波形...`.
  - On HTTP `429`, automatically pause background preloading with exponential backoff (`15s → 30s → 60s`), display a non-blocking amber status bar inside the Deck with live countdown plus `[立即重試]` and `[關閉預載]` buttons, and never interrupt active audio playback.
  - On individual **Track** failure, mark the **Track** row with a red indicator and one-click retry button; provide `重新分析目前曲目` and `重新分析整張 Release` inside the Deck settings menu (preserving manually locked values unless explicitly unlocked).

### 7. Three-Band Waveform Rendering & Playable Fallback
- Render the 3-band waveform on an HTML Canvas supporting HiDPI scaling, stacking Low, Mid, and High amplitude envelopes in three harmonious theme-aware shades (dark cyan/indigo palette in Dark glass mode; purple/lavender palette in Light glass mode).
- Render played audio to the left of the vertical playhead in desaturated grayscale, draw subtle vertical markers at `1/3`, `1/2`, and `2/3`, and support pointer click, drag scrubbing, and hover timestamp tooltips.
- While a **Track** is downloading, analyzing, or failed, render an immediately interactive linear progress bar (with shimmer animation during active download/analysis) in the exact same geometry so playback and seeking are never blocked.

### 8. Dual-Key Display, Confidence Scoring & Manual Locking
- Display active **Track** metadata as `BPM ● <value>` and `KEY ● <K1> ● <K2>`, defaulting to Camelot notation with musical key tooltips and a Deck settings toggle for Camelot vs. Musical notation.
- Clicking BPM opens inline/compact edit controls supporting `÷2`, `×2`, `-1`, `+1`, numeric input (`40.0–300.0`), and Tap Tempo (`T`), saving directly and setting `bpm_locked = true`.
- Clicking `K2` offers one-click promotion (`K2 → K1`) or manual key selection, saving directly and setting `key_locked = true`.
- Provide an unlock/reset action inside edit controls so a user can clear a manual lock and let automatic analysis run again.

### 9. Tempo Adjust, Tracklist Sorting & Curation State Preservation
- Inside the collapsible Tempo Adjust drawer:
  - Add `Key Lock` switch bound to `audio.preservesPitch` (persisted preference, default `true`).
  - Provide range selector between standard `±20%` (`0.80x–1.20x`) and DJ fine `±8%` (`0.92x–1.08x`), clamping current pitch safely when switching into fine mode if needed, while preserving `-1 BPM`, `+1 BPM`, `1.0x` reset, and pitch persistence across **Track** transitions.
- Support **Track** table column sorting by `#` (original track order), `BPM`, and `K1` (Camelot wheel order `1A, 1B, 2A, 2B ... 12B`), always pinning unanalyzed/null rows to the bottom.
- Maintain a clear separation between visual sorted display order (used for prev/next stepping inside the **Release**) and canonical original `track_index` (used for stream proxy requests, `tracks_json` persistence, **Audition History** tracking, and the full-release **Listened** completeness gate).

### 10. Backend API Contract Extensions
- Add a dedicated endpoint to persist per-track analysis and manual overrides (e.g., `PATCH /api/releases/{release_id}/tracks/{track_index}/analysis`) accepting validated partial updates for `bpm`, `bpm_confidence`, `bpm_locked`, `key1`, `key1_confidence`, `key2`, `key2_confidence`, `key_locked`, `waveform`, `analysis_status`, and `analysis_error`:
  - Validates BPM range (`40.0–300.0`), key format, and waveform payload bounds (preventing oversized writes).
  - Merges into `tracks_json` atomically without clobbering sibling tracks or locked manual edits unless explicitly overridden.
  - Automatically syncs representative `bpm` and `key` to `releases.bpm` / `releases.key` when not locked, and returns updated track data plus computed release completeness summary.
- Keep existing `PATCH /api/releases/{release_id}/bpm` backwards compatible for existing clients/tests while updating lock/completeness metadata coherently.
- Update `POST /api/releases/{release_id}/refresh-stream` and `GET /api/releases/{release_id}/stream-proxy` so stream refreshes preserve cached per-track analysis fields and upstream `403`/`410`/`429` responses are handled deterministically.

## Testing Decisions

- **Test Philosophy**: Assert user-observable outcomes at the highest practical seams—UI Deck states, preload queue progression, rate-limit backoff UX, persisted `tracks_json` & **Release** sync/completeness indicators, CSV export output, and proxy error handling—without coupling assertions to internal CSS class names or private helper implementations. Prefer existing seams over new ones and minimize seam count.
- **Confirmed Seams (1 Primary Unified Seam + 1 Auxiliary Pure-DSP Seam)**:
  1. **Primary Unified End-to-End Seam (`unittest` + FastAPI `TestClient` + Temp SQLite + Node `vm` Player Harness)**:
     - Reuses and extends the repository's existing highest-level end-to-end harness (injecting controllable Worker results, binary stream payloads, and mocked upstream `httpx` responses) to exercise real client scripts, real FastAPI routes, and real SQLite persistence in a single flow:
       - **Floating Deck UI & Controls**: 3-stage collapse (`Full ↔ Compact ↔ Mini Pill`), header drag & viewport clamping, dark/light frosted-glass theme persistence, Tempo Adjust (`Key Lock`, `±20%` vs `±8%` fine mode, pitch persistence across **Tracks**), and all preserved keyboard shortcuts.
       - **Preload Queue & Proxy Resilience**: active **Track** priority, serial throttled sibling preloading, click-to-cut-in promotion, immediate cancellation on **Release** switch, distinct `Downloading` vs `Analyzing` stages (with >4s slow-network hint), upstream `403`/`410` proxy auto-refresh preserving cached analysis, upstream `429` clean propagation triggering auto-pause exponential backoff (`15s → 30s → 60s`) with `[立即重試]` / `[關閉預載]`, and WASM-failure fallback marking **Track** as `partial` (amber).
       - **Persistence, Sync & Completeness Color Model**: automatic per-track persistence into `tracks_json`, manual BPM / `K2` override locking against re-analysis overwrites, representative `BPM` / `K1` sync into `releases.bpm`, `releases.key`, and CSV export, plus 4-color completeness states (green / amber / gray / red) on both **Release** cards and **Track** rows.
       - **Sorting & Curation Integrity**: **Track** table sorting (`#`, `BPM`, `K1`) stepping cleanly while keeping **Audition History**, the full-release **Listened** gate, **Active Release** / **Selected Release** anchoring, and ADR-0004 one-way promotion intact.
     - Direct API boundary validation tests (out-of-range BPM, oversized waveform payload, unknown `release_id`/`track_index`) run through the same FastAPI `TestClient` seam.
  2. **Auxiliary Pure Analyzer Contract Seam (Node-executed Web Worker / Analyzer Module inside `unittest`)**:
     - Covers the pure DSP and mapping logic that is mocked in the primary harness for speed and determinism, feeding synthetic PCM buffers and fixture cases to verify:
       - Camelot ↔ Musical key conversion, dual-key (`K1`/`K2`) candidate extraction, and confidence tier mapping.
       - 3-band (Low / Mid / High) waveform downsampling bucket length and `0–255` numeric bounds.
       - Graceful fallback from WASM initialization/runtime errors to the pure-JS BPM estimator with `analysis_status = partial`.
- **Prior Art**:
  - Extends the existing `unittest` + FastAPI `TestClient` + Node `vm` client player harness (which verifies playback, curation, and audio resilience end to end) and the existing `TestClient` BPM/proxy validation and UI/domain-glossary regression suites.

## Out of Scope

- Full homepage layout redesign or sidebar/timeline card structural overhaul.
- SQLite schema normalization into a separate `tracks` table or introducing per-track **Starred** curation state (retained for a future database redesign milestone).
- Replacing native HTML audio playback with a full Web Audio / Signalsmith Stretch time-stretching engine.
- Automatic background batch analysis of unplayed **Releases** during Gmail sync (to avoid bulk Bandcamp bandwidth usage and rate limiting).
- Scraping or adding a `release_date` column to the database schema.

## Further Notes

- **ADR & Domain Alignment**:
  - Preserves ADR-0001 (Local-First Web App) by hosting `Essentia.js` WASM assets locally under static files with offline cache resilience.
  - Preserves ADR-0002 (TralbumData scraping) by merging refreshed stream URLs non-destructively into `tracks_json`.
  - Preserves ADR-0004 (One-Way Promotion Curation State Machine) by keeping **Starred** and **Listened** semantics unchanged at the **Release** level.
- **Storage Footprint**: Compact 3-band waveform envelopes (~600–900 bytes per **Track**) plus BPM/Key metadata add roughly `1–2 KB` per **Track** inside `tracks_json`; even 10,000 analyzed **Tracks** remain under ~20 MB in SQLite.
- **Forward Compatibility**: Storing structured per-track analysis fields inside `tracks_json` provides a clean 1:1 migration path if a future milestone normalizes **Tracks** into a dedicated relational table.
