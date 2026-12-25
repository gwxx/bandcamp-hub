# Spec: 新建播放清單置頂排序、三頻段堆疊波形 v3 與 Floating Deck 標頭精修

Status: ready-for-agent

## Problem Statement

在日常使用 **Bandcamp Hub** 整理 **Playlist**（播放清單）與透過 **Floating Deck** 審聽 **Release**（發行）時，目前存在四項具體的使用體驗問題：

1. **新建立的自訂 Playlist 排在清單最末端**：每次建立新的自訂 **Playlist** 後，系統會把它附加到所有自訂清單的最後一筆，使用者在左側導覽列、加入清單的 Floating Popover 與匯出視窗中，都必須往下捲動才能找到剛建立的新清單。
2. **三頻段波形過度壓縮且不易辨識能量起伏**：比對參考工具（Bandcamp Desk）與同一首曲目（*Powerful Speakers*）的截圖後，**Bandcamp Hub** 現行的 `v2` 波形對低／中／高三個頻段各自獨立做 P98 正規化並套用較強的壓縮曲線（`gamma = 0.65`），再以底對齊重疊方式繪製，導致前奏、安靜段落與高能量段落幾乎被拉成同高的紅色方塊，難以一眼讀出音樂能量上升、breakdown 與 drop 的結構變化。
3. **Floating Deck 曲目表標題頭圖示與 Release List View 不一致**：**Release List View** 的收藏欄位標題頭顯示 `⭐`、下方各列 **Track** 按鈕顯示 `+` / `✓`；但 **Floating Deck** 曲目表的收藏欄位標題頭卻顯示文字 `＋/✓`，造成跨介面視覺規則不一致。
4. **Floating Deck 標頭點擊導向分散且混雜站內／站外行為**：目前 **Floating Deck** 標頭中，點選藝人名稱與黑膠封面會外開 Bandcamp 頁面，點選曲目／發行名稱則是捲動回 **Bandcamp Hub** 內的對應 **Release** 卡片，使用者容易誤觸跳出應用程式；外開 Bandcamp 應該集中由 Bandcamp Logo 圖示負責。

## Solution

本規格整合四項最小且精準的修正，在不變動既有 **ADR-0005**、**ADR-0008** 與 **ADR-0009** 核心資料不變量的前提下改善操作流暢度與波形可讀性：

1. **新建自訂 Playlist 置頂（緊接於 Uncategorized Playlist 之後）**：建立新自訂 **Playlist** 時，在單一交易內將既有自訂清單順位整體後移 `+1`，並將新清單寫入第一個自訂順位（`position = 0`），讓系統管理的 **Uncategorized Playlist**（「未分類」）維持固定置頂，同時保留既有手動拖曳排序能力。
2. **升級三頻段波形至 `v3` 全曲共用正規化與累積堆疊繪製**：
   - 以三頻段總能量的全曲 P98 作為共用正規化基準，改用線性動態比例（`gamma = 1.0`）與偏重 RMS 的能量估算，保留低／中／高頻的真實相對比例與安靜段落／高能量段落之間的對比，並持續將純靜音門檻歸零。
   - 保留 **Bandcamp Hub** 既有的 RGB 三色語意（低頻紅、中頻綠、高頻青藍），在 **Floating Deck** 主波形與 **Release List View** 迷你波形中，對 `v >= 3` 波形改採底對齊累積堆疊繪製（紅底 → 綠中 → 青藍頂），使外輪廓直接對應全曲能量曲線。
   - 既有 `v1`／`v2` 快取波形仍維持相容繪製，播放時會自動觸發僅更新波形的背景升版至 `v3`（保留手動鎖定的 **Base BPM** 與主調性 `K1`），亦可透過既有「重算本曲／重算整張」操作即時更新。
3. **統一 Floating Deck 曲目表收藏欄標題頭為 `⭐`**：僅將 **Floating Deck** 曲目表的收藏欄標題頭由 `＋/✓` 改為 `⭐`，與 **Release List View** 一致；所有單曲列按鈕與 **Floating Deck** 標頭整張批次按鈕維持 `+` / `✓`（部分收藏狀態維持 `−`）。
4. **統一 Floating Deck 標頭定位回 Bandcamp Hub**：將 **Floating Deck** 標頭的藝人名稱、曲目／發行名稱與黑膠封面統一改為定位回 **Bandcamp Hub** 內的對應 **Active Release** 卡片／列位置（展開全曲目清單並捲動定位），僅保留標頭操作列的 Bandcamp Logo 圖示作為外開 Bandcamp 專輯頁面的唯一入口。

## User Stories

### 新建 Playlist 置頂排序
1. 身為經常建立主題歌單的 DJ 使用者，我希望剛建立的自訂 **Playlist** 立即出現在「未分類」正下方的第一個位置，以便不必捲動清單即可立即檢視或操作。
2. 身為擁有多份既有自訂 **Playlist** 的使用者，我希望新建一份 **Playlist** 時，其餘所有既有自訂清單原本的相對順序完整保留，僅整體往後順移一位。
3. 身為使用 **Uncategorized Playlist** 暫存待整理曲目的使用者，我希望新建自訂 **Playlist** 不會擠下系統預設的「未分類」，確保「未分類」永遠固定置頂於最上方。
4. 身為跨介面作業的使用者，我希望「新建清單排在最前」的順序一致性反映在所有清單呈現位置（包括收藏檢視左側導覽列、窄螢幕切換列、加入清單的 Floating Popover 與 **Starred Export** 匯出選單），以便每次打開都能在相同位置找到新清單。
5. 身為喜歡依場次調整歌單順序的使用者，我希望新建清單自動置頂後，仍可透過既有拖曳功能自由重排所有自訂 **Playlist**，且重排結果會持久化保存。
6. 身為在 Floating Popover 內行內建立新 **Playlist** 的使用者，我希望透過 `Enter` 新建的清單同樣置頂於第一個自訂位置（緊接「未分類」之後），以便立刻確認並勾選該清單。
7. 身為使用者，我希望名稱驗證失敗（例如空白、超長或大小寫重複）時，既有自訂 **Playlist** 的排序不會受到任何更動或偏移。

### 三頻段堆疊波形 v3 可讀性升級
8. 身為試聽長篇電子音樂（如 Psytrance / Techno）的使用者，我希望波形能清楚呈現安靜前奏、能量拉升、無低頻 breakdown 與高能量 drop 的高低差異，以便快速拖曳至關鍵段落進行審聽。
9. 身為熟悉 DJ 頻段視覺化的使用者，我希望新版波形保留 **Bandcamp Hub** 既有的 RGB 三色語意（低頻紅、中頻綠、高頻青藍），但能以累積堆疊方式清楚看見各頻段層次與整體輪廓，不會因低頻獨立拉滿而掩蓋中、高頻變化。
10. 身為審聽無低頻 breakdown 段落的使用者，我希望低頻能量下降時紅色區塊同步大幅縮減，同時中頻與高頻維持可閱讀的真實相對高度，以便分辨段落編曲變化。
11. 身為審聽含前導／尾奏靜音曲目的使用者，我希望純靜音段落維持被門檻歸零，不會產生雜訊底噪凸起。
12. 身為已在舊版快取分析資料的使用者，我希望升級後既有的 `v1`／`v2` 波形仍能正常顯示且不會報錯或空白，並在播放該 **Track** 時自動於背景升級為 `v3` 波形。
13. 身為曾手動校正並鎖定 **Base BPM** 或主調性 `K1` 的使用者，我希望 `v1`／`v2` 自動升級為 `v3` 波形時，只更新波形資料本身，絕不覆蓋我已鎖定的 **Base BPM**、主調性或 **Listened**／**Starred** 狀態。
14. 身為在 **Release List View** 瀏覽曲目的使用者，我希望展開列內的迷你三頻段波形也採用相同的 `v3` 堆疊繪製規則，確保清單檢視與 **Floating Deck** 的波形判讀一致。
15. 身為切換 **Floating Deck** 深色／淺色玻璃主題的使用者，我希望 `v3` 堆疊波形在深色與淺色主題下皆維持清楚對比與明確的播放頭可辨識度。
16. 身為想立即看到特定舊曲目新版波形的使用者，我希望仍可透過 **Floating Deck** 設定選單的「重算本曲／重算整張」主動取得 `v3` 波形。

### Floating Deck 曲目表標題頭圖示一致化
17. 身為在 **Release List View** 與 **Floating Deck** 之間切換的使用者，我希望 **Floating Deck** 曲目表的收藏欄位標題頭顯示 `⭐`，與 **Release List View** 的欄位標題完全一致，以便直覺辨識該欄為收藏／播放清單操作欄。
18. 身為已習慣現行 **ADR-0008**／**ADR-0009** 互動的使用者，我希望變更標題頭圖示時，所有單曲列按鈕與 **Floating Deck** 標頭整張批次按鈕仍維持 `+` / `✓`（標頭部分收藏維持 `−`），既有左鍵開啟 Floating Popover 的行為完全不變。
19. 身為使用滑鼠懸停查看提示的使用者，我希望 `⭐` 標題頭仍保留明確的輔助提示文字（`title` 說明點擊可加入或管理播放清單）。

### Floating Deck 標頭連結導向統一
20. 身為在瀏覽時間軸時一邊使用 **Floating Deck** 聽歌的使用者，我希望點擊 **Floating Deck** 標頭的藝人名稱、曲目／發行名稱或黑膠封面，都能統一帶我捲動定位回 **Bandcamp Hub** 內的對應 **Active Release** 位置（並展開曲目清單），不再不小心跳出至外部網頁。
21. 身為需要前往原始發行頁面的使用者，我希望 **Floating Deck** 標頭第二列的 Bandcamp Logo 圖示仍是唯一外開 Bandcamp 專輯頁面的入口，且維持另開新分頁與既有安全性屬性。
22. 身為透過滑鼠懸停檢視互動預期的使用者，我希望 **Floating Deck** 標頭的藝人名稱、曲目／發行名稱與黑膠封面在懸停時，皆顯示完整名稱與「點擊展開全曲目清單並捲動至卡片」的提示文字，而 Bandcamp Logo 圖示維持「開啟此發行 Bandcamp 頁面」。
23. 身為在窄寬度下檢視長藝人名或長發行標題的使用者，我希望改為按鈕元件後的藝人名稱維持原有的單行截斷（truncate）與彈性防擠壓樣式，不破壞 **Floating Deck** 標頭排版。
24. 身為處於 **Floating Deck** 拖曳操作中的使用者，我希望標頭各定位按鈕維持清晰的點擊與拖曳區辨，且鍵盤可正常聚焦並透過按鈕語意操作。

## Implementation Decisions

### 1. 新建自訂 Playlist 置頂排序（後端 API 層）
- 調整建立 **Playlist** 的 API 處理流程：在確認名稱合法且未重複（包含排除系統保留名稱與大小寫重複）之後、同一資料庫交易內，先將所有既有自訂 **Playlist**（`is_system = 0`）的 `position` 統一加 `1`，再以 `position = 0` 插入新建的 **Playlist**。
- 系統管理的 **Uncategorized Playlist**（`is_system = 1`、`position = -1`）保持不受影響；查詢介面維持既有 `is_system DESC, position ASC, id ASC` 排序契約，因此前端無需各自實作兩套排序邏輯，所有清單呈現位置自然一致。
- 驗證失敗（HTTP `400` / `409`）與資料庫完整性衝突時必須在更新或提交前終止，不留下部分偏移。
- 不變更資料庫 Schema 與既有手動拖曳重排 API 契約。

### 2. 三頻段波形 `v3` 演算法與累積堆疊繪製（音訊分析 Worker 與前端渲染層）
- **版本契約**：波形結構版本號由 `v: 2` 升為 `v: 3`，保留既有三陣列形狀與欄位限制（預設 `256` 個 bucket；後端對 `v >= 3` 嚴格要求 `0..255` **整數**並拒絕 `bool`／`float` 回傳 HTTP `400`，舊版 `v1`／`v2` 相容接受數值型別）。
- **共用能量正規化（`v3`）**：
  - 各頻段沿用既有 2 階 12 dB/oct Butterworth 分頻（Low `< 250 Hz`、Mid `250–2500 Hz`、High `> 2500 Hz`），將單桶能量估算微調為 `0.65 * RMS + 0.35 * Peak` 以更忠實呈現持續能量抬升。
  - 新增全曲共用總能量正規化：先計算每個 bucket 的總能量 `total = rawLow + rawMid + rawHigh`，取全曲總能量的 P98（並受 `noiseFloor` 下限保護）作為唯一共用參考值 `ref`；總能量低於 `gateThreshold` 時三頻段一律歸零。
  - 套用 `gamma = 1.0` 線性比例將 `total / ref` 映至 `0..255`，並以**最大餘數法（largest-remainder）**整數分配至 `low`、`mid`、`high`，確保 `low + mid + high === totalInt <= 255` 無四捨五入飄移。
- **堆疊渲染與舊版相容**：
  - 抽出共用二次貝茲邊緣追蹤 helper `traceSmoothBandEdge(ctx, vals, stepX, bottomY, maxH, { reverse, minPx })`，同時服務舊版與新版繪圖路徑。
  - 當波形版本 `v >= 3` 時，共享的 Canvas 繪圖函式改以**不相交垂直分層色帶**繪製：低頻紅 `[0..low]`、中頻綠 `[low..low+mid]`、高頻青藍 `[low+mid..total]`（上限截斷於 `1.0`），避免半透明重疊混色；並以 `minPx = 0` 繪製，確保純靜音 bucket 嚴格維持 `0px` 零高度（無 `0.5px` 重疊細線）。
  - 當波形版本 `v < 3`（舊版 `v1`／`v2`）時，維持既有重疊繪製路徑（`minPx = 0.5`）作為升級前過渡顯示，確保既有快取與未升級曲目視覺正常。
  - 自動升版判斷由檢查 `v >= 2` 改為 `v >= 3`；移除已無參考的舊版版本檢查函式與 Worker 死函式以符合 repo hygiene 靜態檢查規則。
  - 既有「僅升級波形、不覆蓋手動鎖定 BPM/Key」背景分析機制沿用不變。

### 3. Floating Deck 曲目表收藏標題頭統一為 `⭐`（前端模板層）
- 僅將 **Floating Deck** 曲目表表頭對應 `+` / `✓` 操作欄的文字 `＋/✓` 置換為 `⭐`，保留既有欄寬網格與 `title` 提示屬性。
- 不變更單曲列按鈕、`#dock-btn-star` 發行層級三態批次按鈕、Floating Popover 或 **ADR-0008** / **ADR-0009** 的任何互動與文字規範。

### 4. Floating Deck 標頭連結統一導回站內（前端模板與播放器狀態層）
- 將 **Floating Deck** 標頭中的黑膠封面包裹元素與藝人名稱元素由外連超連結改為按鈕元件，點擊皆呼叫既有定位函式捲動至 **Active Release** 卡片／列並展開曲目清單；同步移除外連屬性（`href`、`target`、`rel`）。
- 載入曲目時，不再覆寫黑膠封面與藝人名稱的 `href`，並將兩者的動態 `title` 提示對齊為「點擊展開全曲目清單並捲動至卡片」。
- 維持曲目／發行名稱的站內定位行為，並維持標頭操作列 Bandcamp Logo 圖示為唯一外開 Bandcamp 發行頁面的連結。
- 藝人按鈕保留 `truncate` 與靠左文字對齊等排版類別，避免長名稱破壞標頭佈局。

## Testing Decisions

好的測試應驗證可觀察的外部行為與契約（API 回傳順序與狀態碼、Worker 輸出波形的數值不變量與版本號、DOM 結構與互動後狀態），不綁定私有變數或內部實作細節。

- **沿用既有測試接縫（Seams）**：
  1. **後端 REST API Seam（FastAPI `TestClient` + 隔離暫存 SQLite）**：驗證 `POST /api/playlists` 後 `GET /api/playlists` 的順序為「未分類」置頂、最新建立的自訂清單排在首位、既有自訂清單相對順序保留、非法／重複名稱不偏移既有順序；另驗證 `v >= 3` 波形 API 嚴格拒絕浮點數與布林值（HTTP `400`）。
  2. **音訊分析 Worker Seam（Node.js CommonJS 呼叫）**：驗證合成多段音訊（含低＋中＋高頻前奏／drop、無低頻 breakdown、純靜音）輸出 `v: 3`、`256` 個整數 bucket（`0..255` 且每桶總和 `<= 255`），且低＋中＋高總能量在前奏／drop 明顯高於無低頻 breakdown、breakdown 中低頻大幅下降而中／高頻仍可辨識、純靜音歸零。
  3. **前端播放器整合 Harness Seam（`DeckHarnessSession` + `TestClient` + HTML/JS 契約檢查）**：
     - 驗證 `v1`/`v2` 波形曲目於播放時會觸發僅更新波形的背景升級至 `v3`，且不覆蓋手動鎖定之 **Base BPM** 與主調性 `K1`；主波形 Canvas 執行了包含 RGB 三色的填充繪製，並直接驗證 `fillStackedRgbBandRibbon` 的不相交垂直色帶邊界與純靜音 `0px` 零高度。
     - 驗證側邊欄、窄螢幕清單列、匯出彈窗與 Floating Popover 行內 `Enter` 新建皆反映新建清單置頂順序，且手動拖曳重排仍正常持久化。
     - 驗證 **Floating Deck** 標頭藝人名稱、曲目／發行名稱與黑膠封面點擊皆捲動至 **Active Release**、無外開 URL，並維持 `truncate` 與動態 tooltip（`dockArtistTooltip`、`dockVinylTooltip`、`dockTitleTooltip`），僅 Bandcamp Logo 保持外開；曲目表標題頭為 `⭐`。
  4. **共用 fixture 與 Repo Hygiene 靜態守門**：以共用波形 fixture helper 集中管理現行版本號，並透過 repo hygiene 檢查內聯 JS 與音訊 Worker JS 死碼、禁用術語（含主動文件「`專輯頁面`」）、harness 契約與版本一致性。
- **既有參考測試（Prior Art）**：
  - 播放清單排序與匯出測試（`TestPlaylistPersistenceAndApi`、`TestStarredPlaylistNavViewReorderAndFilter`、`TestTargetedPlaylistCsvExportAndSingleEntry`、`TestFavoritesWorkspaceAndMultiExport`）
  - 波形分析與背景升版測試（`TestRgbWaveformAndSleeplessAccuracy`、`TestFloatingDeckShellBehavior`、`TestReleaseBadgeDeckTempoAndWeekNav`、`TestV33FloatingDeckPolish`）
  - 標頭截斷與動態提示測試（`TestUIRefinements`）
  - 靜態品質檢查（`TestRepoHygieneAndMaintenance`）

## Out of Scope

- **BPM 半速判斷修正**：本次確認截圖中 *Powerful Speakers* 的 **73 BPM** 與參考工具 **145 BPM** 有倍半速差異，但已明確排除於本規格範圍外，若需調整應另案處理。
- **資料庫 Schema 遷移或重寫既有 SQLite 資料**：不新增資料表或欄位，亦不對現有資料庫中的舊波形執行一次性離線重算（交由播放時背景升版或手動重算處理）。
- **變更收藏按鈕符號為星號**：**Floating Deck** 曲目列按鈕、`#dock-btn-star` 與卡片／清單版面的單曲按鈕皆維持 `+` / `✓`（標頭半選 `−`），不回退 **ADR-0008** / **ADR-0009** 既定的單一控制設計。
- **變更波形 RGB 色彩配置**：不將波形改為單色或紫藍配色，維持既有低紅／中綠／高青藍語意。
- **Mini Pill 介面改動**：本次標頭連結與 `⭐` 欄位標題頭調整僅針對展開態 **Floating Deck**（Full / Compact），不涉及 Mini Pill 膠囊列佈局或控制項。

## Further Notes

- **目前實作狀態**：本規格所涵蓋的四項核心調整、使用者文件同步（`README.md`、`CHANGELOG.md`、`docs/UPGRADE.md`、`#help-modal`）、code review 修正與 retro 護欄皆已完成並提交至 `main`（`4012b75`、`35c3e09`、`64334e8`、`1335124`，共 `214/214` 測試與 repo hygiene 檢查全數通過）。
- **待人工驗收項目（Ticket 04）**：
  - 於瀏覽器實際開啟並播放參考發行 `https://beatspace-parabola.bandcamp.com/album/powerful-speakers`，確認 `v3` 分層堆疊波形於深／淺主題與 Bandcamp Desk 的能量起伏視覺對比符合預期。
- **ADR 狀態**：本次修改完全相容於 [ADR-0005](../../docs/adr/0005-track-level-starring-and-selective-listened-promotion.md)、[ADR-0008](../../docs/adr/0008-unified-curation-toggle-and-uncategorized-playlist.md) 與 [ADR-0009](../../docs/adr/0009-popover-first-curation-and-release-batch-assignment.md)，無需新增或廢止 ADR。
