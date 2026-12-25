# 02: 三頻段波形 v3 全曲共用正規化、累積堆疊渲染與自動升版

**What to build:** 將三頻段波形分析輸出升版至 `v: 3`，改採以三頻段總能量（低＋中＋高）全曲 P98 為共用基準的線性比例正規化（`gamma = 1.0`）並維持靜音門檻歸零，讓前奏、無低頻 breakdown 與高能量 drop 的強弱起伏清楚可讀。保留 **Bandcamp Hub** 的 RGB 三色語意（低頻紅、中頻綠、高頻青藍），在 **Floating Deck** 主波形與 **Release List View** 迷你波形對 `v >= 3` 波形改採累積堆疊繪製；舊有 `v1`／`v2` 快取仍相容顯示，並於播放時自動觸發僅更新波形的背景升版（絕不覆蓋手動鎖定之 **Base BPM** 與主調性 `K1`）。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 音訊分析產出的波形版本號為 `v: 3`，保留 `256` 個整數 bucket 且數值介於 `0..255`
- [ ] 在含前奏／drop（低＋中＋高）、無低頻 breakdown（中＋高）與純靜音段的測試訊號下，前奏／drop 的總能量明顯高於無低頻 breakdown，breakdown 中低頻明顯下降且中／高頻仍清楚可讀，純靜音段維持歸零
- [ ] `v >= 3` 波形於 **Floating Deck** 主波形與 **Release List View** 迷你波形採紅 → 綠 → 青藍累積堆疊繪製；深色與淺色主題下皆維持清楚對比與播放頭辨識度
- [ ] 既有 `v1`／`v2` 快取波形仍能正常繪製不空白，播放該 **Track** 時會自動於背景升級為 `v3` 波形，且保留已鎖定的 **Base BPM**、主調性 `K1` 與 **Listened**／**Starred** 狀態
- [ ] 移除不再使用的舊版波形版本判斷函式，通過 repo hygiene 內聯 JS 死碼檢查
