# Spec: Personal Bandcamp Feed Integration, Dual-Source Deduplication, and Release Source Curation

Status: ready-for-agent

## Problem Statement

目前 **Bandcamp Hub** 僅能透過 Gmail 增量同步（**Sync Watermark**，見 **ADR-0003**）擷取 Bandcamp 新發行通知信件，在實際 DJ 淘歌與音樂探索流程中面臨五項核心痛點：

1. **電子郵件漏信與通知延遲導致遺漏新發行**：Bandcamp 追蹤藝人或廠牌的新作品通知信偶爾會遭信箱延遲投遞、歸入促銷／垃圾郵件，或因廠牌未觸發郵件推播而完全缺席，使用者仍須手動打開 Bandcamp 網頁巡視個人動態牆才能補齊遺漏的 **Release**。
2. **強制依賴 Google Cloud OAuth 門檻過高**：尚未申請 Google Cloud OAuth 桌面憑證的使用者無法獨立透過個人 Bandcamp 帳號動態牆開始使用 **Bandcamp Hub**；而 Bandcamp 登入頁面受圖形驗證碼（CAPTCHA）與雙重驗證（2FA）保護且無官方公開 OAuth API，若在本機以明文存放帳密或 Session 憑證，更會帶來嚴重的帳號外洩風險。
3. **跨管道重複作品缺乏統一去重、來源優先級與無損狀態合併**：同一張 **Release** 常同時出現在個人動態牆與電子郵件通知中，且兩邊網址常帶有不同的追蹤查詢參數、錨點，甚至分別指向 `*.bandcamp.com` 子網域與廠牌獨立網域（Custom Domain）。若缺乏標準化與跨網域實體識別，會產生重複卡片，甚至在重新同步時覆寫掉使用者已累積的 **Listened** 狀態、單曲級 **Starred**（**ADR-0005**）、手動鎖定的 **Base BPM**／**Dual Key (`K1` / `K2`)**、三頻段波形快取與前端 **Audition History**。
4. **動態牆雜訊與游標分頁容易引發誤判斷頭或 HTTP 429 封鎖**：Bandcamp 個人動態牆採用由新到舊的游標分頁（Cursor Pagination），且混合了其他樂迷購買多年前舊專輯的動態、樂迷推薦、自身購買紀錄、純周邊商品與純文字貼文。若誤用「專輯原始發行日」作為分頁終止條件，第 1 頁出現任何一筆「樂迷今天購買舊專輯」的動態就會導致分頁提早斷頭而漏抓本週新發行；反之，若無回溯深度、區間寬度、翻頁上限與差異化爬蟲節流保護，重疊掃描極易觸發記憶體膨脹與 Bandcamp HTTP 429 速率限制。
5. **缺少來源辨識徽章、來源篩選與匯出追溯能力**：使用者在 **Release Card View**、**Release List View** 與離線 **Starred Export** 清單中，無法一眼辨識某張 **Release** 的 **Release Source**（究竟來自 `Bandcamp Feed` 還是 `Mail`），也無法按來源快速篩選檢視。

## Solution

依循本機優先架構（**ADR-0001**）、`TralbumData` 反向解析管線（**ADR-0002**）、Gmail 水位線增量同步（**ADR-0003**）、單曲層級收藏狀態機（**ADR-0005**）以及作業系統憑證管理員 Session Cookie 驗證決策（**ADR-0006**），在不新增額外業務資料表的前提下，將個人 Bandcamp 動態牆整合進 **Evergreen Vault** 與雙瀏覽版面：

1. **高安全且零門檻的 Bandcamp Session Cookie 智慧連結（ADR-0006）**：於系統設定視窗提供密碼遮罩輸入框與 3 步驟摺疊教學，支援「直接貼上 `identity` 純值」、「貼上 `Cookie:` Header」或瀏覽器 Network 右鍵「Copy as cURL」三種寬容貼法。後端僅萃取單一 `identity` Token（絕不記錄於日誌或落地於本機檔案），即時向 Bandcamp 驗證並自動解析使用者的 `fan_id` 與帳號顯示名稱後，統一存入作業系統憑證管理員（Windows Credential Manager / macOS Keychain）；清空重設資料庫（`RESET`）時保留系統憑證，並提供獨立的「中斷連結」功能。
2. **依動態事件時間驅動、具三層防呆與雜訊過濾的 Feed 擷取管線**：以動態事件時間（Story Timestamp）比對 `[start_date, end_date]` 並於 `< start_date` 時立即終止游標分頁；內容過濾僅納入追蹤藝人／廠牌的新發行（新專輯、新單曲）與含有效可播放作品網址的藝人／廠牌發行公告，排除其他樂迷購買／推薦動態、自身購買紀錄、純周邊與純文字貼文。前後端同步強制執行單次區間寬度上限 `30 天`、最大回溯深度 `90 天`、單次最多 `25 頁` 游標翻頁上限，以及翻頁間 `1.5 秒 ~ 3.5 秒` 隨機延遲與 HTTP 429／驗證失效優雅中止。
3. **雙層跨網域去重、單向優先級升格與無損原地合併**：結合「標準化最終 URL（強制 `https`、小寫網域、剝除查詢參數／錨點／結尾斜線，並跟隨 HTTP 轉址）」與「同型態 Bandcamp `(entity_type, entity_id)` 實體配對」進行雙層去重。確立 **Release Source** 優先級 `Bandcamp Feed > Mail`（單向升格、反向掃描永不降級），並以原地更新完整保留既有 `Release` 主鍵 ID、首次入庫之 **ISO Week** 與時間戳、**Listened** 狀態、單曲級 **Starred**、所有音訊分析與手動鎖定欄位及前端 **Audition History**；日常重疊區間掃描時，對已標記為 `Bandcamp Feed` 且具可播放試聽軌的既有作品跳過重複爬取專輯 HTML 頁面。
4. **雙源錯誤隔離、單源獨立運作與非阻斷通知體驗**：支援使用者僅連結 `Bandcamp Feed`、僅連結 `Mail`（Gmail）或雙源並用。點擊頂部「立即同步」自動依序執行所有已連結來源（Feed 預設掃描最近 7 天），設定視窗另提供 Feed 自訂日期區間掃描；任一來源發生網路、驗證過期、2FA／CAPTCHA 或 HTTP 429 錯誤時，絕不阻斷另一來源入庫與畫面刷新，並改由頂部非阻斷通知橫幅呈現異常摘要與設定修復入口。
5. **雙版面 Release Source 徽章、頂部來源篩選與 Starred Export 欄位擴充**：既有歷史 **Releases** 平滑遷移預設標記為 `Mail`；於 **Release Card View** 與 **Release List View** 同步顯示差異化色調的 **Release Source** 徽章（`Bandcamp Feed` 與 `Mail`），於頂部工具列新增來源快速篩選器（`全部來源` / `Bandcamp Feed` / `Mail`），並於 **Starred Export** CSV 新增 `Source` 欄位。

## User Stories

1. As a Bandcamp Hub user setting up personal feed sync, I want to paste either a raw `identity` cookie value, a full `Cookie:` request header, or a browser "Copy as cURL" snippet into a password-masked field in Settings with a concise 3-step guide, so that connecting my Bandcamp account requires minimal technical effort without ever typing my Bandcamp password.
2. As a security-conscious user pasting a "Copy as cURL" or full `Cookie:` header string, I want the backend to extract strictly the `identity` token, immediately discard all other headers and cookies, and never write the token to application logs, SQLite, or local configuration folders, so that leaking my project directory or log files never compromises my Bandcamp account.
3. As a user saving my Bandcamp session token in Settings, I want the app to immediately verify the token against Bandcamp, automatically resolve my `fan_id` and account handle, store the credential in my operating system credential manager, and display my connected account status, so that I know right away my session is valid without manually hunting for a numeric `fan_id`.
4. As a user running Bandcamp Hub in an environment where the operating system credential manager is unavailable or locked, I want credential saving to fail closed with a clear error message rather than falling back to plaintext file storage, so that the security guarantee of **ADR-0006** is never silently violated.
5. As a connected Bandcamp Feed user opening Settings, I want a clear "Disconnect" action that deletes my Bandcamp session credential from the operating system credential manager and updates the UI status immediately, so that I can revoke local access at any time.
6. As a user performing a Danger Zone database `RESET`, I want my Bandcamp credential in the operating system credential manager to remain intact alongside my Gmail authorization state, so that clearing historical **Releases** does not force me to re-authenticate my accounts.
7. As a user upgrading Bandcamp Hub on the same computer using the side-by-side folder migration workflow, I want the new version to automatically recognize my existing Bandcamp credential from the operating system credential manager—and see clear documentation that migrating to a brand-new computer requires pasting a fresh Cookie once—so that upgrades stay predictable and safe.
8. As a user who has connected only `Bandcamp Feed` (without configuring Gmail OAuth), I want clicking the top "Immediate Sync" button to run my Bandcamp Feed scan cleanly without complaining about missing Gmail credentials, so that either discovery channel works standalone.
9. As a user who has connected only Gmail (without configuring `Bandcamp Feed`), I want clicking "Immediate Sync" to run my incremental Gmail sync cleanly without errors, so that existing Gmail-only workflows remain completely unbroken.
10. As a user who has connected neither Gmail nor `Bandcamp Feed`, I want clicking "Immediate Sync" to display a clear non-crashing prompt and open Settings, so that I am guided to connect at least one discovery source.
11. As a user with both Gmail and `Bandcamp Feed` connected, I want clicking the top "Immediate Sync" button to run incremental Gmail sync and a default last-7-days (`today - 7 days` through `today`) Bandcamp Feed scan in one unified streaming progress flow, so that my **Weekly Digest** updates from both channels in a single click.
12. As a user opening Settings, I want a dedicated Bandcamp Feed date-range scanner with `start_date` and `end_date` pickers (defaulting to the last 7 days), so that I can backfill a specific window of recent feed activity on demand.
13. As a user selecting a custom scan range for Bandcamp Feed, I want both the UI date controls and the backend API to enforce `start_date <= end_date <= today` and a maximum window width of `30 days`, so that an oversized range cannot trigger memory exhaustion or immediate Bandcamp rate limiting.
14. As a user selecting a custom historical `start_date` for Bandcamp Feed, I want both the UI and backend to restrict `start_date` to at most `90 days` before today and enforce a hard ceiling of `25` cursor pagination requests per scan (gracefully committing already-fetched **Releases** and notifying me if the page cap is reached), so that cursor pagination never scrolls endlessly through years of history.
15. As a DJ curator scanning my Bandcamp Feed, I want the scanner to include new album and track releases from artists and labels I follow as well as artist/label announcements containing valid playable Bandcamp album or track URLs—while filtering out other fans' purchases, fan picks, my own purchase receipts, merch-only notices, and plain-text comments—so that my **Weekly Digest** stays focused purely on new music discovery.
16. As a user scanning a `[start_date, end_date]` window on Bandcamp Feed, I want pagination boundary checks and date filtering to compare each feed entry's **Story Timestamp** (stopping cursor pagination immediately when `story_timestamp < start_date` and skipping entries newer than `end_date` without scraping their release pages), so that an older album mentioned or purchased today never causes the pagination loop to terminate prematurely on page 1.
17. As a user running a Bandcamp Feed scan, I want the backend to wait a randomized `1.5s–3.5s` delay between cursor pagination requests and stop further pagination immediately if Bandcamp returns HTTP 429, so that my IP and account are protected from aggressive scraping blocks.
18. As a user whose Bandcamp session expires or hits a 2FA/CAPTCHA challenge mid-sync while Gmail sync is healthy, I want the Bandcamp Feed module to abort gracefully, log a sanitized error, commit all **Releases** fetched from Gmail, refresh my library view, and surface a non-blocking top toast banner with a shortcut to Settings—without popping up a blocking browser `alert()` that interrupts audio playback in the **Floating Deck**.
19. As a user whose Gmail token expires or encounters a network error while `Bandcamp Feed` is healthy, I want the `Bandcamp Feed` scan to still execute and persist its **Releases** normally while surfacing the Gmail warning in the top non-blocking toast banner, so that failures in one module never break the other.
20. As a user receiving the same **Release** URL with tracking parameters (`?from=...`, `?utm_source=...`), URL fragments (`#t2`), mixed-case hostnames, `http://` scheme, or trailing slashes across Mail and Feed, I want URLs normalized to a canonical `https://` lowercase-host form stripped of query strings, fragments, and trailing slashes (following HTTP redirects), so that duplicate rows are never created due to URL formatting noise.
21. As a user following a label that uses a custom domain (for example `music.label.com`) in one channel while `label.bandcamp.com` appears in the other channel, I want deduplication to also match non-empty Bandcamp `(entity_type, entity_id)` pairs within the same entity type (`album` with `album`, `track` with `track`), so that cross-domain links to the exact same **Release** merge cleanly into one record without conflating standalone single tracks with full albums.
22. As a user upgrading an existing **Bandcamp Hub** database, I want all previously stored **Releases** to automatically receive `Release Source = "Mail"` during startup schema migration, so that historical data displays accurately with zero manual intervention.
23. As a user discovering a **Release** exclusively via Gmail or exclusively via Bandcamp Feed, I want its **Release Source** set to `"Mail"` or `"Bandcamp Feed"` respectively, so that I always know which channel surfaced it.
24. As a user whose **Release** was first ingested from Gmail (`Source = "Mail"`) and is later encountered in a Bandcamp Feed scan, I want the record merged in place and its **Release Source** promoted to `"Bandcamp Feed"`, reflecting the `Bandcamp Feed > Mail` priority rule.
25. As a user whose **Release** was first ingested from Bandcamp Feed (`Source = "Bandcamp Feed"`) and later arrives in a delayed Gmail notification, I want the Gmail scanner to preserve `Source = "Bandcamp Feed"` without overwriting it back to `"Mail"`, so that source priority holds regardless of arrival order.
26. As a DJ curator who has already audited tracks, marked a **Release** as **Listened**, starred standout **Tracks**, or calibrated and locked **Base BPM** and **Dual Key (`K1` / `K2`)** with cached 3-band waveforms, I want any cross-source merge or overlapping date-range rescan to update metadata and **Release Source** in place while preserving 100% of my `Release` primary key ID, initial **ISO Week**, `first_synced_at`, **Listened** flag, per-**Track** **Starred** picks, analysis/lock metadata, and client **Audition History**.
27. As a user backfilling the past 30 days of Bandcamp Feed, I want newly inserted Feed **Releases** assigned to the **ISO Week** (`YYYY-Www` in UTC) of their **Story Timestamp**—and kept in their original initial **ISO Week** on any subsequent cross-source merge—so that historical releases land in the week they actually appeared and never jump across weeks mid-curation.
28. As a user clicking "Immediate Sync" daily (where consecutive 7-day Feed windows overlap heavily), I want the sync pipeline to skip re-scraping full album HTML pages for **Releases** already stored as `"Bandcamp Feed"` with playable **Tracks** (scraping `TralbumData` only for brand-new items, **Degraded Releases** lacking playable streams, first-time `"Mail" -> "Bandcamp Feed"` promotions, or explicit force-rescans), so that routine sync finishes rapidly and avoids HTTP 429 rate limits.
29. As a user browsing **Release Card View** (專輯版面) and **Release List View** (清單版面), I want every **Release** to display a compact, visually distinct **Release Source** badge (`Bandcamp Feed` vs `Mail`) that does not crowd out **Analysis Completeness**, **Base BPM**, or primary key readouts, so that I can identify provenance at a glance in either layout.
30. As a user triaging my **Weekly Digest**, I want a lightweight **Release Source** filter control in the top toolbar (`全部來源` / `Bandcamp Feed` / `Mail`) that composes seamlessly with `未聽優先`, `全部發行`, `⭐`, and keyword search, so that I can isolate Feed-discovered or Mail-only **Releases** whenever needed.
31. As a DJ user running **Starred Export** (CSV), I want each exported **Track** row to include its parent **Release**'s `Source` (`Bandcamp Feed` or `Mail`), so that my offline DJ set-prep spreadsheet retains discovery provenance.

## Implementation Decisions

### 1. Bandcamp Session Authentication & OS Credential Storage (ADR-0006)

- **Smart Paste Token Extraction**:
  - Accept user input in any of three formats: (a) raw `identity` cookie value, (b) HTTP `Cookie:` header line containing `identity=<value>`, or (c) multi-line browser "Copy as cURL" command containing `-b` / `--cookie` or `-H 'Cookie: ...'`.
  - Parse and extract strictly the `identity` cookie token (preserving URL-encoded delimiters required by Bandcamp), discarding all other cookies, headers, and shell arguments in memory. Never log raw input or extracted token values at any log level.
- **Live Verification & Account Resolution**:
  - Before persisting, validate the extracted `identity` cookie by querying Bandcamp's authenticated fan summary endpoint (`collection_summary` and/or authenticated fan dashboard bootstrap payload) with browser-aligned headers.
  - Extract the authenticated user's numeric `fan_id` and display username/handle. Reject invalid, expired, or anonymous responses with HTTP `400`/`401` and a clear user-facing message without writing to credential storage.
- **OS Credential Manager Persistence (`keyring`)**:
  - Add `keyring` to the Python runtime dependencies and encapsulate secret access behind a dedicated Bandcamp credential service interface (e.g., load, save, delete, and connection status check).
  - Store the authenticated Bandcamp session payload (`identity` token plus resolved `fan_id` and account handle) under a dedicated service/account namespace in the OS credential store (Windows Credential Manager / macOS Keychain).
  - **Fail-Closed Guarantee**: If the active `keyring` backend is missing, fail/null, or raises a backend storage error, return an explicit error response and refuse to fall back to plaintext SQLite or filesystem files.
  - **Lifecycle Isolation**: Database backup-and-reset (`RESET`) leaves the OS keychain credential untouched (matching Gmail OAuth retention). Explicit disconnection (`POST /api/auth/bandcamp/disconnect`) removes the entry from the OS keychain.
- **Auth API Contracts**:
  - Extend `GET /api/auth/status` (or pair with Bandcamp auth fields) so the frontend retrieves both Gmail connection status and Bandcamp Feed connection status (`bandcamp_connected: bool`, `bandcamp_username: str | None`, `bandcamp_keyring_available: bool`) in one round-trip without ever returning the raw `identity` secret to the browser.
  - `POST /api/auth/bandcamp/connect`: accepts `{ raw_input: str }`, runs Smart Paste extraction, verifies with Bandcamp, persists to `keyring`, and returns `{ status: "ok", username, fan_id }`.
  - `POST /api/auth/bandcamp/disconnect`: deletes the stored credential from `keyring` and returns `{ status: "ok" }`.

### 2. Feed Cursor Pagination, Content Filtering & Rate-Limit Guardrails

- **Date Window Validation & Guardrails**:
  - Parameters: `start_date` (`YYYY-MM-DD`) and `end_date` (`YYYY-MM-DD`), defaulting to `[today - 7 days, today]` in local calendar dates converted to UTC epoch boundaries (`start_ts` at `00:00:00`, `end_ts` at `23:59:59.999`).
  - Enforce three server-side and client-side invariants (returning HTTP `400` / SSE validation error on violation):
    1. `start_date <= end_date <= today`
    2. `(end_date - start_date).days <= 30` (30-day maximum range width)
    3. `(today - start_date).days <= 90` (90-day maximum lookback depth)
  - Enforce a per-run pagination hard cap of `25` cursor pages. If page `25` completes before reaching `start_ts`, stop paging gracefully, commit all collected items, and attach a partial-cap notice to the completion message.
- **Cursor Loop & Story Timestamp Boundary**:
  - Query Bandcamp's authenticated fan feed endpoint from newest to oldest using `fan_id` and cursor timestamp `older_than` (starting from `now` / initial dashboard feed page).
  - Between consecutive paginated feed requests, sleep a randomized `1.5s ~ 3.5s` delay.
  - Evaluate each story by its **Story Timestamp** (`story_date` UTC epoch):
    - If `story_ts > end_ts`: skip album scraping for this entry and continue scanning older entries.
    - If `start_ts <= story_ts <= end_ts`: evaluate content filter rules for candidate ingestion.
    - If `story_ts < start_ts`: immediately terminate the pagination loop (since feed stories are ordered descending by `story_ts`).
- **Noise Filtering Rules**:
  - Accept feed stories representing followed artist/label new releases (`story_type` in `nr`, `np`) as well as artist/label community or release announcement stories that carry a valid Bandcamp `/album/` or `/track/` URL (excluding `/merch`, `/community`, `/feed`, `/subscribe`).
  - Explicitly exclude fan purchase stories (`p`), fan pick stories (`fp`), stories authored by the authenticated user's own `fan_id` purchases, pure merch items without album/track release URLs, and plain-text fan comments.
- **Authentication Expiry, CAPTCHA & HTTP 429 Handling**:
  - If Bandcamp responds with HTTP `401`/`403`, redirects to a login/CAPTCHA/challenge page, or returns an unauthenticated payload, immediately abort the Bandcamp Feed phase, log a token-free warning, and emit/record a source-scoped `bandcamp_auth_expired` warning without clearing healthy database records.
  - If Bandcamp responds with HTTP `429` during either feed pagination or release metadata scraping in the Feed phase, immediately stop all remaining Feed pagination and scraping requests for that run and report a source-scoped rate-limit warning.

### 3. Schema Migration, Dual-Layer Deduplication & Lossless Upsert

- **Schema & Startup Migration**:
  - Add `source TEXT NOT NULL DEFAULT 'Mail'` to the `releases` table schema and the idempotent startup `ALTER TABLE` column check so all existing historical **Releases** automatically default to `'Mail'`.
  - Allowed persisted values for `releases.source`: `'Mail'` and `'Bandcamp Feed'`.
- **Canonical URL Normalization**:
  - Introduce a shared URL canonicalizer applied across both the Mail scanner and the Bandcamp Feed scanner (both pre-request unwrap and post-HTTP-redirect final URL):
    - Unwrap Bandcamp redirect wrappers;
    - Force `https://` scheme and lowercase hostname;
    - Strip all `?query` parameters, `#fragment` anchors, surrounding whitespace, and trailing `/`.
- **Dual-Layer Deduplication & Monotonic Priority (`Bandcamp Feed > Mail`)**:
  - Lookup order before writing a **Release**:
    1. Match by canonical `url` (`WHERE url = ?`).
    2. If no URL match exists and scraped `(entity_type, entity_id)` are both non-empty, match strictly within the same `entity_type` (`WHERE entity_type = ? AND entity_id = ?`, keeping `album` and `track` entities distinct).
  - **In-Place Merge Invariants** (when an existing row matches by URL or same-type `(entity_type, entity_id)`):
    - Update the existing row in place (`WHERE id = existing.id`) rather than deleting/replacing it, guaranteeing `releases.id`, `releases.iso_week`, and `releases.first_synced_at` never change.
    - Compute merged `source` monotonically: `'Bandcamp Feed'` if `existing.source == 'Bandcamp Feed'` or `incoming_source == 'Bandcamp Feed'`, else `'Mail'`. Mail sync must never downgrade `'Bandcamp Feed'` back to `'Mail'`.
    - Preserve `releases.is_listened`, legacy `releases.bpm` / `releases.key`, and merge `tracks_json` through the existing track metadata preservation helper so per-**Track** `is_starred` (plus derived `releases.is_starred`), `bpm`, `bpm_confidence`, `bpm_locked`, `key1`, `key1_confidence`, `key2`, `key2_confidence`, `key_locked`, `waveform`, `analysis_status`, `analysis_error`, and `analyzed_at` remain 100% intact.
    - When matched via `(entity_type, entity_id)` across a custom domain and a `*.bandcamp.com` subdomain, update `url` to the newly verified canonical URL only if no other row already owns that `url`.
  - **New Row Insertion**:
    - For a brand-new Feed **Release**, compute `iso_week` from the entry's UTC **Story Timestamp** via the shared UTC ISO week helper (`YYYY-Www`), set `source = 'Bandcamp Feed'`, and populate `first_synced_at` and `updated_at`.
- **Differential Album Scraping Optimization**:
  - Before fetching an album/track HTML page during a Bandcamp Feed scan, check the pre-normalized candidate URL (and feed-supplied `(tralbum_type, tralbum_id)` if present) against `releases`:
    - If a matching row already exists with `source == 'Bandcamp Feed'`, contains at least one playable **Track** (`stream_url` non-empty), and `force_rescan` is false: skip `scrape_bandcamp_metadata` HTML fetching (updating `updated_at` only if needed).
    - Otherwise (brand-new **Release**, existing **Degraded Release** with no playable stream, existing row with `source == 'Mail'` upgrading to `'Bandcamp Feed'`, or `force_rescan == true`): scrape `TralbumData` metadata and merge losslessly.

### 4. Dual-Source Sync Orchestration, Isolation & UI Integration

- **Unified & Source-Scoped Sync API (`GET /api/sync/stream`)**:
  - Extend `GET /api/sync/stream` query parameters with optional `source` (`all` | `mail` | `feed`, default `all`), `start_date` (`YYYY-MM-DD`), and `end_date` (`YYYY-MM-DD`), alongside existing `force_rescan` (`bool`) and `limit` (`int` for Mail).
  - Guard execution with the async sync lock so overlapping sync requests return a clean `conflict` SSE event.
  - **Source Selection & Isolation**:
    - When `source=all` ("Immediate Sync" or 30-day Force Rescan): determine which sources are currently connected. If neither Gmail nor Bandcamp Feed is connected, emit `auth_required` prompting Settings setup. Otherwise, execute each connected source in sequence inside independent `try/except` isolation blocks:
      1. Mail phase (if Gmail connected): incremental `Sync Watermark` scan (or 30-day rescan when `force_rescan=true`), updating `sync_watermark` upon Mail phase completion.
      2. Bandcamp Feed phase (if Bandcamp connected): default 7-day window (or 30-day window with full refresh when `force_rescan=true`, or explicit `[start_date, end_date]`).
    - When `source=feed` (Settings custom date-range Feed scan): validate Bandcamp connection and `[start_date, end_date]` guardrails, executing only the Bandcamp Feed phase.
    - Emit structured SSE `progress` events labeling the active source phase and a final `complete` event carrying `added` / `updated` counts plus an array of non-fatal `warnings` (e.g., source-specific auth expiry, CAPTCHA, HTTP 429, or 25-page cap reached).
- **Non-Blocking Partial Failure Toast UX**:
  - Replace blocking browser `alert()` popups during sync error/auth-expiry handling with the top non-blocking workspace toast banner (`#sync-toast-banner`), refreshing `/api/releases` whenever at least one source succeeded and exposing a direct action button to open Settings when re-authentication is required.
- **Settings Modal Additions**:
  - Add a **BANDCAMP FEED 個人動態連結** section displaying connection badge (`未連結` vs `已連結 @username`), collapsible 3-step Cookie copy instructions, password-masked Smart Paste input + `驗證並連結` button (or `中斷連結` button when connected), and inline custom date-range (`start_date` ~ `end_date`, bounded to 30-day span / 90-day lookback) + `掃描指定區間 Feed` trigger button.
- **Browse Views, Source Filter & Starred Export**:
  - Extend `GET /api/releases` with an optional `source` query filter (`all` | `feed` | `mail`, default `all`; mapping `feed -> 'Bandcamp Feed'` and `mail -> 'Mail'`), composing with `filter` (`unlistened` | `all` | `starred`), `q`, and `limit_weeks`.
  - Add a compact **Release Source** filter selector in the top toolbar (`全部來源` / `Bandcamp Feed` / `Mail`).
  - Render a compact **Release Source** badge (`Bandcamp Feed` in studio cyan accent; `Mail` in subtle zinc/slate tone) on every **Release** in both **Release Card View** and **Release List View**.
  - Update `GET /api/export/csv` (**Starred Export** and full export) to include `Source` (`Bandcamp Feed` or `Mail`) in the CSV header and every emitted row.
  - Update the standalone upgrade guide to document that Bandcamp Feed credentials live in the OS credential manager (retained automatically on same-machine folder upgrades; re-pasted once when moving to a new computer).

## Testing Decisions

### Principles of Good Tests

- Test strictly observable external behavior and public contracts—HTTP status codes and JSON/SSE/CSV payloads, SQLite persisted state across migrations and merges, OS credential store calls at the `keyring` boundary, outbound HTTP request counts/headers/delays, and rendered DOM states/interactions—never internal private helper names or implementation trivia.
- Respect the repository's behavioral verification standard: all new frontend controls, badges, source filters, Settings flows, and non-blocking sync banners must be verified through executable actions in the shared Node VM browser harness (keeping its header action index in lockstep with automated repo hygiene checks).

### Test Seams & Modules Under Test

1. **Full-Stack Frontend + Backend Behavioral Seam (Node VM Browser Harness bridged to `FastAPI TestClient` + isolated temp SQLite)**:
   - Mock only external I/O boundaries (in-memory `keyring` stub, mocked Bandcamp `httpx` transport, mocked Gmail API client) while running the real single-page frontend against the real FastAPI router and SQLite database.
   - Verify:
     - Settings modal Bandcamp Smart Paste connect/disconnect UI state transitions and custom date-range Feed scan trigger + client-side `30-day` / `90-day` date validation feedback.
     - **Release Source** badge rendering (`Bandcamp Feed` vs `Mail`) across both **Release Card View** and **Release List View**.
     - Top-toolbar **Release Source** filter (`全部來源` / `Bandcamp Feed` / `Mail`) composed with `未聽優先`, `全部發行`, `⭐`, and keyword search.
     - Standalone single-source sync (Feed-only without Gmail; Gmail-only without Feed) and dual-source partial-failure isolation (e.g., Gmail succeeds while Bandcamp returns 401/429 -> new Gmail **Releases** render in the timeline, **Floating Deck** playback is uninterrupted by `alert()`, and `#sync-toast-banner` surfaces the Bandcamp recovery notice).
     - Preservation of client **Audition History** (`release.id`-keyed played tracks) when an existing `Mail` **Release** upgrades in place to `Bandcamp Feed`.
   - Prior art: existing full-stack `DeckHarnessSession` suites testing **Release Card View**, **Release List View**, **Starred** curation, and **Floating Deck** interactions.

2. **Backend HTTP API, Persistence & Sync Pipeline Seam (`FastAPI TestClient` + isolated temp SQLite)**:
   - Exercise `/api/auth/status`, `/api/auth/bandcamp/connect`, `/api/auth/bandcamp/disconnect`, `/api/sync/stream`, `/api/releases`, `/api/export/csv`, and `/api/database/reset` end to end.
   - Verify:
     - Smart Paste extraction for raw `identity` tokens, `Cookie:` headers, and multi-line `Copy as cURL` commands; zero secret leakage into log handlers, local configuration/credential directories, or SQLite; fail-closed rejection when `keyring` raises or is unavailable; `RESET` preserving `keyring` state while `disconnect` removes it.
     - Startup `init_db()` migration assigning `source = 'Mail'` to pre-existing **Releases**; `/api/export/csv` emitting accurate `Source` values for both `Bandcamp Feed` and `Mail` rows.
     - Date range validation (`start_date > end_date`, future dates, `> 30` days span, `> 90` days lookback rejected with `400`), `25`-page cursor cap graceful stop, `1.5s–3.5s` sleep jitter arguments, story-timestamp boundary termination (`story_ts < start_ts` stops immediately even when newer stories reference old back-catalog release dates), noise filtering (`nr`/`np` and release-URL announcements ingested; `p`, `fp`, own purchases, merch-only, and text comments excluded), and immediate stop on HTTP 429 or auth/CAPTCHA challenge.
     - Canonical URL normalization (`?from=...`, `?utm_source=...`, `#fragment`, uppercase host, trailing `/`, HTTP redirects) and strict same-type `(entity_type, entity_id)` cross-custom-domain deduplication (`album` never merging with `track`).
     - Monotonic `Bandcamp Feed > Mail` source priority in both arrival orders (`Mail -> Feed` promotes to `Bandcamp Feed`; `Feed -> Mail` stays `Bandcamp Feed`), overlapping date-range scan idempotency (zero duplicate rows or primary-key exceptions), differential scraping skipping redundant album HTML requests for existing playable `Bandcamp Feed` rows, and 100% preservation of `id`, `iso_week`, `first_synced_at`, `is_listened`, Track-level `is_starred`, and locked `bpm` / `key1` / `key2` / `waveform` metadata.
   - Prior art: existing sync pipeline, database migration, curation state machine, and CSV export test suites.

## Out of Scope

- Direct Bandcamp username/password login automation, automated 2FA code submission, or solving/bypassing CAPTCHA challenges.
- Introducing new curation status flags such as `is_downloaded` or `is_ignored` beyond existing **Listened** and Track-level **Starred** states.
- Displaying compound multi-source badges (e.g., showing `"Mail + Bandcamp Feed"` simultaneously); a merged **Release** displays strictly the higher-priority `"Bandcamp Feed"` **Release Source** badge.
- Ingesting other fans' purchase activity (`p`), fan recommendations (`fp`), the user's own purchase collection history, or merch-only posts into the **Weekly Digest**.
- Unbounded historical Bandcamp Feed archiving beyond the 90-day lookback horizon and 30-day per-scan range window.

## Further Notes

- Canonical domain terms (**Release Source**, **ISO Week**, **Release**, **Track**, **Listened**, **Starred**, **Weekly Digest**, **Degraded Release**, **Evergreen Vault**, **Audition History**, **Release Card View**, **Release List View**, and **Starred Export**) are defined in the root domain glossary, and the OS credential manager authentication trade-off is recorded in **ADR-0006**.
- When updating the standalone upgrade documentation for **ADR-0006**, keep all existing required tokens and image links verified by the upgrade guide contract regression suite intact.
