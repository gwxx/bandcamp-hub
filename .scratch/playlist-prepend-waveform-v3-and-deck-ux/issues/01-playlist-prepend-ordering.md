# 01: 新建自訂 Playlist 置頂排序與全介面一致呈現

**What to build:** 讓每次新建立的自訂 **Playlist**（含透過 API 或 Floating Popover 行內建立）自動排在系統預設 **Uncategorized Playlist**（「未分類」）正下方的第一個自訂位置（`position = 0`），其餘既有自訂清單順位整體順移並完整保留相對順序與手動拖曳重排能力。所有檢視與選單（收藏左側導覽列、窄螢幕切換列、Floating Popover 與 **Starred Export** 匯出選單）皆同步反映此最新順序。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 連續建立兩份合法自訂 **Playlist** 後，查詢清單回傳順序為「未分類」、最新建立清單、較早建立清單（`position` 依序為 `-1, 0, 1`）
- [ ] **Uncategorized Playlist** 固定維持於最上方（`is_system = 1`、`position = -1`），不受新建自訂清單影響
- [ ] 名稱驗證失敗（空白、超長、保留名稱或大小寫重複）時，回傳既有錯誤狀態碼且既有自訂 **Playlist** 的順序不受任何偏移
- [ ] 收藏左側導覽列、窄螢幕切換列與 **Starred Export** 匯出選單皆與 API 順序完全一致
- [ ] 手動拖曳重排自訂 **Playlist** 後，新順序仍可正確持久化並反映於各介面
