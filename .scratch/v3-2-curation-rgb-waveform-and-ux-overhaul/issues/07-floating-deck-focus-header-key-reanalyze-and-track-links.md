# 07: Floating Deck 專注狀態外框、標頭精簡、Key 詳細彈窗獨立重算與曲目列 Bandcamp 單曲外連

**What to build:** 全面打磨迷你播放器（**Floating Deck**）的操作焦點辨識與單曲處理效率：點選或操作 **Floating Deck** 任意處（含 Full Deck、Compact Deck、Mini Pill 與深淺玻璃主題下的按鈕、波形／進度條、曲目列與背景）即呈現明顯高亮專注外框與外光暈、點擊外部區域時解除；移除收藏按鈕旁重複顯示的「創作者 - 歌名」文字；於 Key 詳細彈窗新增「重新判斷 Key」功能（繞過快取並解除調性鎖定重新分析寫回，絕不覆寫既有 **Base BPM**）；並由爬蟲補抓每首單曲的 Bandcamp 專屬網址 `track_url`，於播放器展開曲目列尾端新增不誤觸切歌的 Bandcamp 單曲外連圖示（舊資料缺單曲網址時退回連向父 **Release** 頁面）。

**Blocked by:** 04（單一 + / ✓ 收藏切換、實體化系統預設「未分類」清單（ADR-0008）、舊資料遷移與雙向多選清單指派）

**Status:** resolved

- [x] **Floating Deck** 專注狀態外框：點選或操作播放器內任何控制按鈕、波形／進度條、曲目列、內嵌面板或背景區域時，為目前可見的 Deck 外框（Full／Compact 卡片或 Mini Pill）套用明顯且符合 Studio 風格的高亮邊框與外光暈（自動適配深色與淺色玻璃主題）；僅滑鼠懸停（hover）不觸發，點擊播放器外部區域時立即解除專注高亮。
- [x] 移除 **Floating Deck** 第二列操作列中位於收藏圖示左側、與上方標頭重複的「創作者 - 歌名」文字節點，確保左側分析完整度徽章與右側操作按鈕組間距與對齊整潔。
- [x] Key 詳細彈窗內新增「重新判斷 Key」按鈕：點擊後繞過既有快取重新下載並分析目前播放曲目，僅更新並寫回新計算之 `Dual Key (K1 / K2)`（若原本 `key_locked = true` 則一併解除鎖定更新為新值），嚴格保留該曲既有的 **Base BPM** 與 `bpm_locked` 不受影響。
- [x] 「重新判斷 Key」執行期間按鈕顯示 Loading 狀態並防重複點擊；遇網路／解碼錯誤或 HTTP `429` 限速時於彈窗內顯示清楚錯誤訊息且絕不覆蓋舊調性值；成功後即時同步更新 Key 彈窗、**Floating Deck** 及所有列表／收藏表格上的調性顯示並持久化至資料庫。
- [x] Bandcamp 擷取服務自 `TralbumData.trackinfo[].title_link` 解析並正規化完整單曲網址 `track_url` 寫入 `tracks_json`（納入曲目合併保留清單不於刷新時遺失；單軌 `/track/` 作品預設沿用發行網址）。
- [x] **Floating Deck** 展開的曲目清單（涵蓋一般發行模式與播放清單佇列模式）每列最尾端新增 Bandcamp Logo 外連圖示（`target="_blank" rel="noopener noreferrer"`），點擊時阻止事件冒泡（`stopPropagation`）不誤觸發播放或切歌；若歷史曲目缺少 `track_url` 則自動退回連向所屬 **Release** 網址（透過 Tooltip 區分單曲頁／發行頁），上方標頭既有 Bandcamp 外連圖示亦同步優先指向當前播放單曲之 `track_url`。
- [x] 以既有全端 Node VM 瀏覽器測試座與爬蟲／API 測試驗證專注外框點選與外部點擊失焦、重複標題移除、Key 獨立重算（含鎖定覆寫、BPM 保護、Loading 防連點與失敗保留舊值）以及單曲外連解析與退回機制全數通過。
