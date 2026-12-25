# Spec: Sync Watermark 舊版資料庫自動遷移與同步錯誤邊界隔離

Status: ready-for-agent

## Problem Statement

從早期版本沿用本機 SQLite 資料庫（**Evergreen Vault**）升級至新版 **Bandcamp Hub** 的使用者，在執行 Gmail（`Mail` **Release Source**）發行通知同步時，遭遇以下三項連動缺陷：

1. **舊版 `sync_watermark` 資料表缺少欄位自動遷移，導致增量同步永久失效**：
   - 早期版本的 `sync_watermark` 資料表結構存在兩種歷史變體（其一包含 `id`、`last_successful_sync`、`last_sync_count`、`sync_status` 但缺少 `updated_at`；另一更早期變體僅包含 `id` 與 `last_synced_timestamp`，同時缺少 `last_successful_sync` 與 `updated_at`）。
   - 資料庫啟動初始化流程雖以 `CREATE TABLE IF NOT EXISTS` 宣告新版三欄結構（`id`、`last_successful_sync`、`updated_at`），並針對 **Release** 與 **Playlist** 資料表實作了欄位自動補齊，卻遺漏了對既有 `sync_watermark` 資料表的結構檢查與欄位補齊。
   - 因此，沿用舊版資料庫的使用者在每次完成信件擷取並準備寫入最新 **Sync Watermark** 時，皆會觸發 `table sync_watermark has no column named updated_at` 例外，導致水位線永遠無法寫入、每次同步皆被迫退回掃描過去 30 天（`newer_than:30d`）的信件，重複耗用配額與同步時間。
2. **本機 SQLite 水位線讀寫異常遭外層捕捉器誤標為「Gmail API 查詢異常」**：
   - 同步管線的 `Mail` 階段將「本機 **Sync Watermark** 讀取」、「遠端 Gmail API 查詢與信件解析」及「本機 **Sync Watermark** 寫入」包裹於同一個巨型例外處理區塊中。
   - 當本機 SQLite 讀寫 **Sync Watermark** 發生結構或 I/O 錯誤時，系統不僅在日誌中錯誤輸出 `Gmail API 查詢異常`，向前端回報 `gmail_sync_error`（`Gmail 同步失敗`）誤導使用者以為 Google 連線或 API 故障；更嚴重的是，外層字串比對若在任何非 API 例外訊息中碰巧命中 `401`，還會誤觸帳號斷開流程並刪除有效 OAuth 憑證。
3. **單一 `Mail` 來源同步在寫入水位線失敗時，會丟棄已成功入庫的發行統計**：
   - 信件迴圈中擷取到的每筆新 **Release** 其實已逐筆提交寫入本機資料庫，但若最後一步寫入 **Sync Watermark** 失敗且使用者未同時連結 **Bandcamp Feed**（或指定僅同步 `Mail`），外層例外處理會直接提前回傳 `error` 終止事件並跳過最終 `complete` 摘要與單次上限提醒（`gmail_hit_cap`），使前端無法得知本次實際已新增或更新的 **Release** 數量。

## Solution

在不破壞任何歷史淘歌紀錄、**Listened**／**Starred**／**Playlist** 狀態與雙來源授權憑證的前提下，遵循 **ADR-0001** 與 **ADR-0003** 進行結構自癒與錯誤邊界隔離：

1. **啟動期與執行期冪等 `sync_watermark` 結構自動遷移**：
   - 將 **Sync Watermark** 資料表納入資料庫初始化的自動結構檢查與平滑遷移範圍，自動偵測並補齊缺漏的 `last_successful_sync` 與 `updated_at` 欄位。
   - 若偵測到舊版 `last_synced_timestamp` 欄位且 `last_successful_sync` 為空，自動無損回填既有時間戳；若舊版欄位存放了 ISO 日期時間字串而非 Unix 秒數，自動正規化為標準 Unix 時間戳字串（空值或無效值則安全退回 `newer_than:30d` 視窗），完整保留既有資料列與額外歷史欄位。
   - 於同步管線寫入 **Sync Watermark** 時提供執行期自癒防線：萬一執行環境未先經過啟動初始化即開啟舊版資料庫並遭遇缺欄錯誤，自動執行一次結構補齊後重試寫入。
2. **本機 SQLite 水位線讀寫與遠端 Gmail API 錯誤邊界徹底分離**：
   - 將「讀取 **Sync Watermark**」、「呼叫 Gmail API 查詢信件」與「寫入 **Sync Watermark**」拆分為獨立錯誤邊界。
   - 僅針對真正的遠端 Gmail API 呼叫例外輸出 `Gmail API 查詢異常` 並在確認為 OAuth 授權失效（`invalid_grant` 或 HTTP `401`）時才執行憑證斷開。
   - 若讀取本機 **Sync Watermark** 發生資料庫錯誤，記錄明確的本機水位線讀取錯誤日誌與 `sync_watermark_error` 警告代碼，並優雅降級為 `newer_than:30d` 繼續執行信件同步，不中斷當次淘歌流程。
   - 若寫入本機 **Sync Watermark** 發生資料庫錯誤（且自癒重試後仍失敗），記錄明確的本機水位線寫入錯誤日誌與 `sync_watermark_error` 警告訊息，保留當次已成功入庫的 `added`／`updated` **Release** 計數與單次上限提醒，並透過最終 `complete` 事件與頂部橫幅如實呈現結果與警告。

## User Stories

1. 身為從早期版本升級並沿用既有本機資料庫的使用者，我希望系統啟動時自動為舊版 `sync_watermark` 資料表補齊 `updated_at` 與 `last_successful_sync` 欄位，以便不必手動刪除或重建資料庫即可恢復正常增量同步。
2. 身為舊版資料庫中仍保留 `last_sync_count`、`sync_status` 等額外歷史欄位的使用者，我希望自動遷移僅以非破壞性方式新增缺漏欄位而不清空或重建資料表，以便符合無痛升級與向下相容承諾。
3. 身為早期資料庫中以 `last_synced_timestamp` 欄位記錄上次同步時間的使用者，我希望升級時系統能自動將既有有效時間戳回填至 `last_successful_sync`，以便升級後首次同步即可延續既有增量邊界而不必重新掃描整整 30 天的歷史信件。
4. 身為舊版資料庫中 `last_successful_sync` 可能為空字串、`NULL` 或舊式 ISO 日期時間格式的使用者，我希望系統在讀取 **Sync Watermark** 時能將有效日期時間正規化為 Unix 秒數、並將空值或不可解析值安全視為無水位線（退回 `newer_than:30d`），以便絕不產生畸形的 `after:` Gmail 查詢語法。
5. 身為日常點擊「進行同步」淘歌的 DJ 使用者，我希望舊庫完成遷移並跑完一次 `Mail` 同步後，`sync_watermark` 能確實寫入最新 `last_successful_sync` 與 `updated_at`，使下一次同步自動帶入 `after:<watermark>` 僅抓取新信件，大幅縮短等待時間並節省 API 配額。
6. 身為使用「強制重掃（30 天）」功能的使用者，我希望在 `force_rescan=true` 時系統依然忽略既有 **Sync Watermark** 改採 `newer_than:30d` 查詢，並在完成後將最新同步時間更新回 `sync_watermark`，以便補齊漏信後恢復正常增量節奏。
7. 身為檢視系統日誌排錯的使用者或維護者，我希望本機 SQLite 讀寫 **Sync Watermark** 失敗時，日誌明確標示為本機 `Sync Watermark` 資料庫讀寫異常，而不再誤印為 `Gmail API 查詢異常`，以便第一時間精準定位問題根源。
8. 身為已連結 Gmail 帳號的使用者，我希望本機 SQLite 發生任何資料庫例外時，系統絕不會誤判為 Google OAuth `401` 授權過期而自動清除我的登入憑證，以便保障帳號連結穩定性。
9. 身為僅連結 Gmail 單一來源（未連結 **Bandcamp Feed**）的使用者，我希望當信件內的 **Release** 已成功入庫、僅最後一步寫入 **Sync Watermark** 發生資料庫異常時，系統仍能回傳 `complete` 事件並正確顯示已收錄的 **Release** 數量與水位線警告，而非直接回報整個同步失敗並隱沒已入庫成果。
10. 身為同時連結 Gmail 與 **Bandcamp Feed** 雙來源的使用者，我希望當本機讀取 **Sync Watermark** 發生非預期異常時，`Mail` 階段能自動降級採用 30 天查詢視窗並附上 `sync_watermark_error` 提示，同時不阻斷後續 **Bandcamp Feed** 階段掃描。
11. 身為設定單次信件抓取上限（例如 20 或 50 封）的使用者，我希望即使寫入 **Sync Watermark** 時發生資料庫警告，只要當次抓取信件數達到單次上限，完成訊息依然保留上限提醒文案，以便知曉信箱中可能還有更早的通知信件。
12. 身為閱讀專案架構規格與升級指南的使用者與開發者，我希望 **ADR-0003** 與升級指南清楚記載 `sync_watermark` 的自動欄位遷移與錯誤隔離契約，以便文件與實際系統行為保持一致。

## Implementation Decisions

### 1. 冪等 `sync_watermark` 結構演進與歷史資料正規化
- 在資料庫管理模組中封裝專責且可重複呼叫（Idempotent）的 **Sync Watermark** 結構檢查常式，並於應用程式啟動資料庫初始化流程中固定執行：
  - 檢視 `sync_watermark` 目前欄位清單；若缺少 `last_successful_sync`，新增文字型別欄位（`NOT NULL DEFAULT ''`）；若同時存在舊版 `last_synced_timestamp` 欄位，將非空之舊時間戳轉為字串回填至空白的 `last_successful_sync`。
  - 若缺少 `updated_at`，新增文字型別欄位（`NOT NULL DEFAULT ''`），並對已具備有效 `last_successful_sync` 但 `updated_at` 為空的既有紀錄補上當前 UTC ISO 時間戳。
  - 若既有紀錄的 `last_successful_sync` 為可解析之 ISO 日期時間字串（源自早期 `TIMESTAMP` 欄位定義），將其正規化轉換為 UTC Unix 秒數整數字串；若為空白、`0` 或無法解析之內容則保留空字串，交由查詢階段視為尚未建立水位線。
- 每次新增缺漏欄位時皆輸出與既有資料表一致的結構補齊資訊日誌，重複執行初始化時不產生任何副作用或重複變更。

### 2. 水位線值正規化讀取契約
- 提供純函式正規化讀取到的原始 **Sync Watermark** 值：
  - 正整數或純數字字串（`> 0`）直接轉為標準十進位秒數字串。
  - 合法 ISO 8601 日期時間字串（含空白分隔或 `Z` 時區尾碼；無時區者視為 UTC）轉換為對應 UTC Unix 秒數字串（`> 0`）。
  - `None`、布林值、空字串、`<= 0` 數值或其他非預期型別與不可解析字串一律回傳 `None`。
- 當正規化結果為 `None` 或處於 `force_rescan=true` 模式時，Gmail 查詢條件固定附加 `newer_than:30d`；僅當正規化結果為合法正整數秒數字串且非強制重掃時，才附加 `after:<watermark>`，徹底杜絕空白或含空白字元的查詢參數污染 Gmail 搜尋語法。

### 3. 同步管線三段式錯誤邊界隔離與執行期自癒
- 將同步管線中的 `Mail` 階段明確切分為三個獨立錯誤邊界：
  1. **前置水位線讀取邊界**：僅捕捉本機資料庫讀取例外。若發生錯誤，記錄明確的 `Sync Watermark` 讀取異常日誌，寫入 `sync_watermark_error` 警告代碼與使用者可讀提示，並將當次水位線設為 `None`（自動退回 `newer_than:30d`）繼續執行遠端信件查詢。
  2. **遠端 Gmail API 查詢與信件擷取邊界**：維持單封信件解析失敗不中斷整批信件的既有容錯；僅當遠端列表查詢等 Gmail API 操作拋出例外時，才記錄 `Gmail API 查詢異常` 日誌。授權失效判定（`invalid_grant` 或 HTTP `401` 觸發憑證斷開與 `gmail_auth_expired`）嚴格限縮於此遠端 API 邊界內，絕不擴及本機資料庫操作。
  3. **後置水位線寫入與自癒邊界**：將單次抓取上限判定（`gmail_hit_cap`）置於水位線寫入之前獨立計算。寫入 `sync_watermark` 時若遭遇資料庫操作錯誤（如未經啟動初始化的舊表缺欄），先觸發一次 **Sync Watermark** 結構補齊常式並於同一連線重試寫入；若重試後仍因磁碟唯讀或鎖定等原因失敗，記錄明確的 `Sync Watermark` 寫入異常日誌並附加 `sync_watermark_error` 警告，**不將 `mail_aborted` 設為中止、亦不提前回傳 `error` 事件**，確保已提交的 `added`／`updated` **Release** 計數與上限提示完整送達最終 `complete` 事件。

### 4. 架構決策紀錄與升級文件同步
- 於 **ADR-0003** 補充紀錄 `sync_watermark` 歷史結構平滑遷移、時間戳正規化與本機資料庫錯誤隔離原則。
- 於升級指南的自動資料庫升級問答說明中，將 `sync_watermark` 欄位自動補齊納入既有 `init_db()` 無痛升級清單，確保使用者文件與系統行為一致。

## Testing Decisions

- **好測試的準則（Testing External Behavior at the Highest Seam）**：
  - 測試應鎖定最高層級的既有外部接縫（資料庫啟動初始化搭配同步管線／SSE 同步串流端點，以及真實暫存 SQLite 檔案），驗證使用者可觀察的行為結果（新 **Release** 成功入庫、第二次同步查詢條件自動轉為 `after:<watermark>`、舊欄位與歷史資料無損保留、SSE 完成事件承載正確統計與警告代碼、OAuth 憑證不被誤刪），而非綁定內部私有輔助函式名稱或 SQL 字串排版細節。
- **預計驗證之模組與情境**：
  - **資料庫初始化與舊版結構遷移模組**：
    - 模擬使用者實機早期結構（含 `id`、`last_successful_sync`、`last_sync_count`、`sync_status`，缺 `updated_at`，包含空表與已存有 ISO 時間字串兩種狀態）執行重複初始化，驗證冪等補齊 `updated_at`、正規化時間戳並保留既有欄位。
    - 模擬更早期結構（含 `id`、`last_synced_timestamp`，同時缺 `last_successful_sync` 與 `updated_at`）執行初始化，驗證自動補齊雙欄並將既有 Unix 時間戳無損回填至 `last_successful_sync`。
  - **同步管線與 SSE 串流整合接縫**：
    - 針對上述舊版 SQLite 資料庫直接執行兩輪 `Mail` 同步：驗證第一輪成功入庫 **Release**、不拋出缺欄錯誤、正確寫入 `sync_watermark`（含 `last_successful_sync` 與非空 `updated_at`），且第二輪自動帶入 `after:<watermark>` 而非 `newer_than:30d`。
    - 驗證即使跳過啟動初始化直接對舊版結構執行同步管線，執行期自癒機制仍能自動補齊欄位並完成水位線寫入。
    - 模擬本機 `sync_watermark` 寫入發生持續性資料庫失敗（例如觸發器或唯讀阻擋）：驗證已擷取的 **Release** 仍完整保留、單一 `Mail` 來源仍收到 `status == "complete"` 與正確 `added` 計數及 `sync_watermark_error` 警告代碼、日誌不出現 `Gmail API 查詢異常`，且即便錯誤訊息包含 `"401"` 字樣也絕不誤觸 Gmail 帳號斷開。
- **既有測試先例（Prior Art）**：
  - 播放清單與舊庫升級整合測試中建立舊版 SQLite 檔案並連續呼叫兩次初始化驗證冪等升級的模式。
  - 同步管線測試與雙來源整合測試中透過真實暫存 SQLite 資料庫搭配模擬 Gmail 服務驗證 SSE 事件串流與資料庫最終狀態的模式。

## Out of Scope

- 變更 **Bandcamp Feed** 動態牆的四閘門雜訊過濾規則或將未公開的 `story_type`（如 `'df'`）列入白名單／排除清單（目前 Fail-Closed 機制已安全過濾並記錄匿名統計，待日後有實際樣本需求再另案評估）。
- 變更爬蟲對遠端 Bandcamp `HTTP 404 / 410` 已下架頁面略過入庫的既有防禦行為。
- 變更前端介面按鈕、快捷鍵、CSS 樣式、CSV 匯出欄位或提升主應用程式版本號。

## Further Notes

- 全篇規格與實作嚴格採用領域詞彙表定義之標準術語（**Sync Watermark**、**Release**、**Track**、**ISO Week**、**Release Source**、**Evergreen Vault**），並與 **ADR-0001** 及 **ADR-0003** 保持完全一致。
