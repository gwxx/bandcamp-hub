# 01: Release Date 擷取與溫和回填、每週內由新到舊排序、展開熱區放大與 HTTP 404/410 異常空殼清理防護

**What to build:** 讓使用者在「未聽優先」與「全部發行」中能看見每筆 **Release**（發行）於 Bandcamp 的官方 **Release Date**（`YYYY-MM-DD`，缺漏顯示 `—`），並讓每週群組（**ISO Week**）內部的發行改為統一依 **Release Date** 由新到舊排列（展開後內部 **Track** 維持原始曲序）；同時於設定頁提供節流背景「補齊歷史發行日期」工具補抓既有館藏日期，將 **Release List View**（清單版面）左側展開／收起圖示與點擊熱區放大至 `32×32px` 而不破壞行高，強化爬蟲在目標頁面明確回傳 HTTP `404` 或 `410` 時直接略過不寫入 `Bandcamp Release` 空殼佔位紀錄，並安全清理本機資料庫中既有已確認無歌單外鍵關聯的 `2026-W51`（`id = 2125`）與 `2026-W48`（`id = 1916`）異常空殼紀錄。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 資料庫初始化以冪等方式為 `releases` 資料表補齊 `release_date` 欄位（儲存正規化 `YYYY-MM-DD` 字串，舊版資料庫自動升級不影響既有資料）。
- [x] Bandcamp 擷取服務自內嵌發行中繼資料（依序讀取 `current.release_date`、`album_release_date`、`current.publish_date` 與頁面結構化日期備援）解析並正規化為 `YYYY-MM-DD`；新同步與串流刷新時自動寫入有效 `release_date`，若該次未擷取到日期則保留既有已存值不覆寫清空。
- [x] 發行查詢 API 維持 **ISO Week** 由新到舊分組，且在「未聽優先」與「全部發行」中，每週群組內部統一依 `release_date` 由新到舊（DESC）為第一優先排序（不再將未聽置頂於已聽上方），缺少 `release_date` 者排於該週最後方，同日或同為空值者以 `id` 由大到小穩定次排序；展開後的曲目清單維持原始曲號順序不倒序。
- [x] 「未聽優先」與「全部發行」介面於 **Release Card View**（專輯版面，藝人下方資訊列）與 **Release List View**（清單版面，右側來源徽章旁）清楚顯示 `YYYY-MM-DD` 發行日期；當欄位缺漏或無效時統一顯示 `—`，絕不出現 `Invalid Date` 或 `undefined`。
- [x] **Release List View** 每列左側展開／收起按鈕升級為至少 `32×32px` 可點擊熱區與清晰放大的箭頭圖示，與封面縮圖垂直置中對齊且不撐高或破壞列表行高，點擊行為與展開狀態同步正常。
- [x] 新增溫和背景歷史日期回填串流端點並於「設定 › 資料維護」新增「補齊歷史發行日期」按鈕：逐筆為缺漏 `release_date` 的非空殼 **Release** 補抓日期（每筆隨機間隔 `1.5 ~ 2.5 秒`）、即時顯示進度並保留既有收藏／已聽／鎖定分析狀態；遇 HTTP `429` 限速立即優雅暫停並提示已補齊筆數，遇 HTTP `404 / 410` 計入略過不覆寫原紀錄。
- [x] Bandcamp 擷取服務遇到明確 HTTP `404` 或 `410` 回應時直接回傳空結果並略過入庫，不再建立標題為 `Bandcamp Release` 的降級佔位紀錄；對於資料庫既有的有效 **Release** 仍維持非破壞性合併保護。
- [x] 確認外鍵關聯為 0 後，安全刪除本機資料庫中 `2026-W51`（`id = 2125`，`seeds-of-tomorrow-part-2`）與 `2026-W48`（`id = 1916`，`sea-level`）兩筆 `Bandcamp Release` 異常空殼紀錄。
- [x] 以既有全端 Node VM 瀏覽器測試座、FastAPI 契約測試與爬蟲／SQLite 測試驗證日期解析、週內排序、空值退回、背景回填與 `429`／`404` 防護及展開熱區行為全數通過。


## 本機資料庫清理與遷移驗證紀錄（2026-12-22）
- 參數化維護腳本：`scripts/cleanup_404_shells.py`（預設 `--dry-run`，需確認 `playlist_tracks` 關聯數為 0 且符合 `Bandcamp Release` 空殼特徵始可 `--execute` 刪除）。
- 本機 `data/bandcamp.db` 實測確認：已刪除 `2026-W51`（`id = 2125`，`seeds-of-tomorrow-part-2`）與 `2026-W48`（`id = 1916`，`sea-level`）兩筆異常空殼紀錄，後續複查 `SELECT id FROM releases WHERE id IN (2125, 1916)` 筆數為 `0`。
