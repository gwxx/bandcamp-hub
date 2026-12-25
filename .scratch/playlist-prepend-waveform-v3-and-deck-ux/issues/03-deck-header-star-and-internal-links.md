# 03: Floating Deck 曲目表 ⭐ 標題頭與標頭站內定位連結統一

**What to build:** 將展開態 **Floating Deck** 曲目表的收藏欄標題頭由文字 `＋/✓` 統一改為 `⭐`，與 **Release List View** 的欄位標題規則完全一致（所有單曲列按鈕與標頭發行層級批次按鈕維持 `+` / `✓` / `−`）。同時將 **Floating Deck** 標頭的藝人名稱、曲目／發行名稱與黑膠封面統一改為按鈕定位回 **Bandcamp Hub** 內的對應 **Active Release** 位置並展開曲目清單，僅保留標頭操作列的 Bandcamp Logo 圖示作為外開 Bandcamp 專輯頁面的唯一入口。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] **Floating Deck** 曲目表收藏欄標題頭顯示 `⭐` 且保留點擊加入／管理播放清單的提示文字，下方單曲列與標頭整張批次按鈕仍維持 `+` / `✓`（部分收藏 `−`）與原有 Floating Popover 互動
- [ ] **Floating Deck** 標頭的藝人名稱、曲目／發行名稱與黑膠封面皆以按鈕語意觸發定位回站內對應 **Active Release**，不再外開外部網頁，且不包含 `href`／`target` 外連屬性
- [ ] 載入曲目時動態更新藝人名稱、曲目／發行名稱與黑膠封面的懸停提示（`title`），明確告知點擊展開全曲目清單並捲動至卡片
- [ ] 藝人名稱按鈕保留單行截斷（truncate）與靠左排版，長名稱不破壞 **Floating Deck** 標頭佈局
- [ ] 標頭操作列的 Bandcamp Logo 圖示仍是唯一外開 Bandcamp 專輯頁面的入口並保留既有提示與新分頁安全性屬性
