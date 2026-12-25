# 🔄 Bandcamp Hub 版本更新指南（Upgrade Guide · 圖文教學）

> **適用對象**：已於本機安裝舊版 Bandcamp Hub（例如 v1.x / v2.x / v3.0.0 / v3.1.0 / v3.2.0），欲安全升級至最新版本（目前為 **Studio Edition v3.3.0**）並 **100% 完整保留歷史淘歌紀錄、分析快取與雙來源授權憑證** 的 Windows／macOS 使用者。

---

## 💡 快速結論：直接從 GitHub 下載即可嗎？

**可以從 GitHub 下載新版壓縮檔（ZIP），但「不能只解壓縮就直接開啟」**。

Bandcamp Hub 採用**本機優先（Local-First）**架構，您的個人資料與授權資訊都保存在專案目錄內的兩個資料夾中（並未包含在 GitHub 程式碼內）：

| 資料夾 | 內容說明 | 升級時是否需要複製 |
| :--- | :--- | :---: |
| **`data/`** | 本機資料庫 `bandcamp.db`（**Evergreen Vault**，含所有歷史 **發行（Release）**、**Release Date**、**Release Source**、**已聽（Listened）** 狀態、**單曲級收藏（Starred）**、系統預設「未分類」與自訂**播放清單（Playlist，ADR 0008 / ADR 0009）**、基準 BPM、雙調性、三頻段 RGB 波形快取與 Sync Watermark） | ✅ **必須複製** |
| **`.auth/`** | Gmail OAuth 桌面憑證（`credentials.json`）與登入授權檔（`token.json`） | ✅ **必須複製** |
| **系統憑證管理員** | **Bandcamp Feed**（介面顯示為 **Feed**）個人動態 `identity` Session Cookie（依 **ADR 0006** 加密保存於 Windows Credential Manager／macOS Keychain，不落地於專案資料夾） | ❌ **同機升級自動保留**（換新電腦才需重貼一次） |
| **`.venv/`** | Python 虛擬環境（綁定舊資料夾路徑） | ❌ **不需複製**（新版啟動會自動重建） |

> [!TIP]
> **強烈建議採用「並存遷移法」**：將新版解壓縮到**全新的資料夾**，再從舊資料夾**複製** `data/` 與 `.auth/` 進去，確認新版運作完全正常後再刪除舊資料夾。  
> 這種做法不會殘留舊版已移除的程式碼檔案，若升級途中發生任何狀況，隨時可回頭啟動舊資料夾，保障資料零風險。

---

## 📖 目錄導覽

1. [標準更新流程（GitHub 下載 ZIP · 免裝 Git）](#1-標準更新流程github-下載-zip--免裝-git)
   - [步驟 1：從 GitHub 下載最新版 ZIP 並解壓縮](#步驟-1從-github-下載最新版-zip-並解壓縮)
   - [步驟 2：關閉正在執行中的舊版伺服器（極重要）](#步驟-2關閉正在執行中的舊版伺服器極重要)
   - [步驟 3：複製 `data/` 與 `.auth/` 到新版資料夾（Windows / macOS）](#步驟-3複製-data-與-auth-到新版資料夾windows--macos)
   - [步驟 4：啟動新版 Bandcamp Hub（自動升級環境與資料庫）](#步驟-4啟動新版-bandcamp-hub自動升級環境與資料庫)
   - [步驟 5：確認 3 大升級檢查點並清理舊資料夾](#步驟-5確認-3-大升級檢查點並清理舊資料夾)
2. [升級注意事項與常見疑難排解（Upgrade FAQ）](#2-升級注意事項與常見疑難排解upgrade-faq)
3. [附錄：進階使用者 `git pull` 一行快速更新](#3-附錄進階使用者-git-pull-一行快速更新)
4. [選用：啟用手機外出聆聽（Mobile Companion `/m` · Tailscale Serve）](#4-選用啟用手機外出聆聽mobile-companion-m--tailscale-serve)

---

## 1. 標準更新流程（GitHub 下載 ZIP · 免裝 Git）

### 步驟 1：從 GitHub 下載最新版 ZIP 並解壓縮

1. 開啟瀏覽器前往 Bandcamp Hub GitHub 專案頁面：[https://github.com/gwxx/bandcamp-hub](https://github.com/gwxx/bandcamp-hub)。
2. 點擊畫面中的綠色 **`<> Code`** 按鈕（圖中紅框 **①**）。
3. 在展開選單最下方點擊 **`Download ZIP`**（圖中紅框 **②**），即可下載最新 `main` 分支壓縮檔（`bandcamp-hub-main.zip`）。
   - *關於 `Releases` 區塊*：若右側公開 Release tag 尚未推進至最新版（例如目前仍標示 `v3.0.0 - Studio Edition`），請以上述 **`<> Code` → `Download ZIP`**（或 `git pull origin main`）取得最新 `v3.3.0` 程式碼。
4. 將下載好的 ZIP 檔解壓縮到一個**新的資料夾**（例如 `bandcamp-hub-main`），**切勿**直接覆蓋尚未關閉的舊版資料夾。

![步驟 1：從 GitHub 下載最新版本壓縮檔（ZIP）](images/upgrade/01-github-download-zip.png)

---

### 步驟 2：關閉正在執行中的舊版伺服器（極重要）

> [!WARNING]
> **複製資料庫前務必先停止舊版伺服器！**  
> 本機資料庫採用 SQLite WAL（Write-Ahead Logging）模式，程式執行中會有尚未合併的 `-wal` 暫存檔。先正常關閉舊版伺服器，才能確保所有已聽標記、單曲收藏與分析快取 100% 完整寫回 `bandcamp.db`。

1. 切換至舊版 Bandcamp Hub 開啟中的終端機視窗：
   - **Windows**：找到標題為 `Bandcamp Hub Launcher` 的黑色終端機視窗，按下 **`Ctrl + C`**（或直接點擊右上角 **`✕`** 關閉視窗）。
   - **macOS**：找到執行 `start_hub.command` 的「終端機」視窗，按下 **`Ctrl + C`** 看到 `[行程已完成]`（或點擊左上角紅色關閉按鈕）。
2. 確認舊版網頁（`http://127.0.0.1:8000`）已無法重新整理，即可安心進行下一步複製。

![步驟 2：複製資料前務必先關閉舊版伺服器](images/upgrade/02-stop-old-server.png)

---

### 步驟 3：複製 `data/` 與 `.auth/` 到新版資料夾（Windows / macOS）

請依您使用的作業系統選擇對應操作；建議使用**複製（Copy）**而非剪下（Cut），讓舊資料夾暫時保留作為完整備份。

#### 🪟 Windows 使用者
1. 開啟檔案總管，同時打開**舊版資料夾**與**新版解壓資料夾**。
2. 在舊版資料夾中選取 **`data`** 與 **`.auth`** 兩個資料夾，按 **`Ctrl + C`** 複製。
3. 切換到新版解壓資料夾根目錄，按 **`Ctrl + V`** 貼上。
4. **不要複製 `.venv` 資料夾**：Python 虛擬環境綁定舊路徑，複製過去會失效；下一步啟動時腳本會自動重建乾淨環境。

![步驟 3（Windows）：將舊版 data 與 .auth 複製到新版資料夾](images/upgrade/03-windows-copy-data-auth.png)

#### 🍎 macOS 使用者
1. 在 Finder 開啟**舊版資料夾**。
2. 由於 macOS 預設隱藏以小數點（`.`）開頭的資料夾，請先按快捷鍵 **`⌘ Command + ⇧ Shift + .`（句點）**，此時 **`.auth`** 資料夾會以半透明狀態顯示出來。
3. 同時選取 **`.auth`** 與 **`data`** 兩個資料夾，按 **`⌘ Command + C`** 複製，再貼到**新版解壓資料夾**根目錄（**`⌘ Command + V`**）。
4. 複製完成後，可再按一次 **`⌘ Command + ⇧ Shift + .`** 恢復隱藏系統檔。
   - *終端機替代指令（免開隱藏檔，一行完成）*：
     ```bash
     cp -R /path/to/舊版資料夾/data /path/to/舊版資料夾/.auth /path/to/新版資料夾/
     ```

![步驟 3（macOS）：顯示隱藏資料夾 .auth 並與 data 一起複製](images/upgrade/04-macos-copy-data-auth.png)

---

### 步驟 4：啟動新版 Bandcamp Hub（自動升級環境與資料庫）

- **🪟 Windows**：直接在新版資料夾內滑鼠雙擊 **`start_hub.bat`**（不需開啟 PowerShell；建議可右鍵建立桌面捷徑並將「執行方式」設為「最小化」）。
- **🍎 macOS**：
  1. 由於新版資料夾的腳本尚未有執行權限，首次使用請先開啟「終端機」賦權：
     ```bash
     cd /path/to/bandcamp-hub-main
     chmod +x start_hub.command
     ```
  2. 回到 Finder 雙擊 **`start_hub.command`**（建議右鍵「製作替身」拖到桌面；若出現 macOS「未識別的開發者」阻擋提示，請前往「系統設定」›「隱私權與安全性」點擊「強制打開 (Open Anyway)」）。

> [!NOTE]
> **首次啟動需等待約 1～2 分鐘，請勿中途關閉終端機視窗**：  
> 新資料夾首次啟動時，腳本會自動建立全新的 `.venv` 虛擬環境並安裝新版 `requirements.txt` 相依套件（並寫入 `.venv/.requirements.sha256` 紀錄；後續日常啟動只要 `requirements.txt` 未變動就會自動跳過 `pip` 檢查，啟動更快且支援離線秒開）。隨後程式會自動執行資料庫結構平滑升級，完成後即自動於預設瀏覽器開啟畫面。

![步驟 4：啟動新版 Bandcamp Hub（自動重建環境與升級資料庫）](images/upgrade/05-launch-new-version.png)

---

### 步驟 5：確認 3 大升級檢查點並清理舊資料夾

瀏覽器自動開啟 Bandcamp Hub 後，請依序核對以下 **3 大檢查點**：

- [ ] **① 新版介面就緒**：左上角 `BANDCAMP HUB` 旁已顯示 **`v3.3.0`** 版本標籤，頂部導航列出現 **`⊞ 專輯`／`☰ 清單`** 雙瀏覽版面切換鈕、**`全部來源 ▾`** 來源篩選器與 **`🔄 同步 ▾`** 整合式同步面板。
- [ ] **② 歷史資料完整保留**：左側 **`ISO WEEKS`** 時間軸完整保留您原本的歷史發行、已聽狀態與收藏紀錄（既有未指派清單之收藏單曲已自動歸入系統預設「未分類」清單）。
- [ ] **③ 來源帳號憑證狀態正常**：點擊右上角 **`⚙️ 設定`**，確認已設定的 Gmail 連線按鈕為紅色的 **`中斷連結`**（若先前於同機連結過 **Feed** 個人動態，亦會透過系統憑證管理員自動維持 **`已連結`** 狀態）。

![步驟 5：升級完成 3 大檢查點](images/upgrade/06-verify-upgrade-ui.png)

確認上述 3 點皆正常運作後，您就可以安心**刪除舊版資料夾**（或移至資源回收筒），並將新版資料夾改名為原本習慣的名稱（如 `bandcamp-hub`）！

> [!TIP]
> **注意改名時機**：若要重新命名新版資料夾，請**先關閉伺服器**再改名，且改名後若 `.venv` 無法啟動，只需刪除新版資料夾內的 `.venv` 後重新雙擊啟動腳本即可自動重建。

---

## 2. 升級注意事項與常見疑難排解（Upgrade FAQ）

### Q1：從舊版（v2.x / v3.0.0 / v3.1.0 / v3.2.0）升級至 v3.3.0，原本的收藏、BPM 紀錄與來源標籤會遺失嗎？
- **不會遺失，全程自動無痛升級**。
- `v3.3.0` 與既有 SQLite 資料庫完全相容（無需手動重建，既有清單與單曲直接對應 **ADR 0009** 浮動視窗操作）；若自更早版本升級，首次啟動時 `init_db()` 會自動補齊資料庫欄位（包含 `releases.release_date`、`playlists.is_system / position` 與 `sync_watermark.last_successful_sync / updated_at` 增量同步水位線欄位；並會自動將舊版時間戳正規化為 Unix 秒數且隔離本機水位線異常與 Gmail API 授權錯誤；舊版歷史發行預設標記為 `Mail` **Release Source**，日後若於 **Feed** 掃描到同一發行會自動無損升級為 `Feed` 標籤）與 **ADR 0008** 系統預設「未分類」清單遷移（既有已打星號但無清單之單曲一次性歸入「未分類」，不影響既有自訂清單），並依 **ADR 0005** 維持單曲級收藏平滑遷移：
  - 舊版已收藏的**含曲目發行**，其旗下曲目會自動升級為**單曲級收藏（Starred）**，完整保留您的收藏清單；日後您可自由取消不需要的單曲星號，重啟不會覆蓋回原狀。
  - 舊版僅含單一串流網址、無曲目清單的發行，系統會自動補建單曲資料並保留收藏與既有 BPM。
  - 完全無曲目與串流資料的 **Degraded Release（降級發行）** 會自動清除舊版發行星號，但發行紀錄與已聽狀態完整保留。
  - 既有 `v1`／`v2` 三頻段波形快取升級後仍會正常顯示，並在播放該曲目時自動於背景升級為新版 `v3` 累積堆疊波形（不覆蓋已手動鎖定的 BPM／調性）。

### Q2：複製 `.auth/` 後，點擊「🔄 同步 › 進行同步」卻提示「Gmail 尚未授權或授權已過期」？
- **原因**：Google 針對「測試中 (Testing)」狀態的個人 OAuth 應用程式，Refresh Token 預設會在 **7 天後過期**，與升級本身無關。
- **解法**：**不需要**重新申請 Google Cloud 憑證，也**不需要**重新上傳 `credentials.json`。直接點擊右上角 **`⚙️ 設定`** → 點擊紅色的 **`中斷連結`** → 再點 **`連結帳號`** 重新登入授權即可在 10 秒內恢復。

### Q3：首次雙擊 `start_hub.bat` / `start_hub.command` 畫面停住很久沒開瀏覽器？
- **原因**：新資料夾尚未建立 `.venv`，第一次啟動需要從網路下載並安裝所有 Python 相依套件（依網速通常需 **1～2 分鐘**）。
- **解法**：請保持終端機視窗開啟，待畫面出現 `Uvicorn running on http://127.0.0.1:8000` 即代表啟動成功；之後日常每次啟動皆會在數秒內秒開。

### Q4：如果升級後發現任何問題，可以回復到舊版嗎？
- **可以！這正是我們採用「並存遷移法」的最大優點**：
  1. 先關閉新版伺服器。
  2. 因為步驟 3 使用的是「複製」，您的**舊版資料夾（含舊版 `data/bandcamp.db` 與 `.auth/`）完全沒被動過**。
  3. 直接回到舊版資料夾雙擊 `start_hub.bat` / `start_hub.command` 即可立即回復原狀。

### Q5：升級或更換電腦時，Bandcamp Feed 個人動態連結需要重新設定嗎？
- **同一台電腦升級（並存遷移法或 `git pull`）**：**完全不需重新設定**。依 **ADR 0006**，您的 Bandcamp `identity` Session Cookie 安全儲存在作業系統層級憑證管理員（Windows Credential Manager／macOS Keychain）中，新版啟動後會自動讀取並維持已連結狀態。
- **跨電腦搬遷（換新電腦）**：基於防外流安全設計，系統憑證管理員內的金鑰不會隨資料夾複製匯出；搬移 `data/` 與 `.auth/` 到新電腦後，只需開啟 **`⚙️ 設定`** 重新貼上一次最新 Bandcamp Cookie 即可恢復個人動態同步。

---

## 3. 附錄：進階使用者 `git pull` 一行快速更新

如果您當初是透過 `git clone https://github.com/gwxx/bandcamp-hub.git` 安裝，因為 `data/`、`.auth/` 與 `.venv/` 皆已列入 `.gitignore`，更新更加快速：

1. **先關閉執行中的 Bandcamp Hub 伺服器**（終端機按 `Ctrl + C`）。
2. 在原專案目錄下執行拉取最新程式碼：
   ```bash
   git pull origin main
   ```
3. 重新雙擊 **`start_hub.bat`**（Windows）或 **`start_hub.command`**（macOS）：
   - 啟動腳本會透過 `run.py --ensure-deps` 比對 `requirements.txt` 雜湊值；僅在套件清單有更新時才自動補齊新版相依套件，其餘日常啟動皆直接略過 `pip`。
   - 程式啟動時會自動完成 SQLite 資料庫欄位補齊與 ADR 0005 收藏平滑遷移，無需手動複製任何檔案。

---

## 4. 選用：啟用手機外出聆聽（Mobile Companion `/m` · Tailscale Serve）

依 **ADR 0010**，Bandcamp Hub 繼續維持 `127.0.0.1:8000` 本機綁定（**不開放區網或公網**，也不提供 App Store / Google Play 上架或系統開機自啟腳本）。若想在外面用手機聆聽，只需完成以下一次性設定：

1. **電腦端安裝並登入 Tailscale**，確認本機 Bandcamp Hub 已啟動於 `http://127.0.0.1:8000`。
2. **設定一次性私人 HTTPS 轉發**：
   ```bash
   tailscale serve --bg http://127.0.0.1:8000
   ```
   *(執行後會顯示您的專屬私有網址 `https://<主機名>.ts.net`；僅您自己的 Tailscale 裝置可連線。)*
3. **手機端安裝 Tailscale App 並登入同一帳號**，打開瀏覽器前往 `https://<主機名>.ts.net`（手機會自動導向 **Mobile Companion `/m`**；若想切回 **Desktop Studio 桌面版** 可於 **Playlists** 底部點擊連結或前往 `/?desktop=1`）：
   - **Android Chrome**：點擊右上角選單 → **「安裝應用程式」**／**「加到主畫面」**。
   - **iPhone（建議用 Safari）**：點擊分享按鈕 → **「加入主畫面」**（鎖屏與背景播放支援最完整）。
4. **外出防休眠提醒**：請保持家裡電腦開機不進入休眠，並確認 Bandcamp Hub 終端機仍在執行。
5. **版本更新辨識與歷史週次跳轉**：每次於電腦端更新並重啟 Bandcamp Hub 後，手機重開或點擊右上角 **`↻`** 重新整理 `/m` 即可取得最新版，可從頂部版本標籤（例如 `v3.3.0`）確認是否已同步更新；在 Weekly 視圖有多於一週（或尚有更早週次）時，點擊頂部 **`YYYY-Www <數量> ▾`** 標籤即可開啟 **ISO Week** 選擇器直接跳週，必要時可點 **「載入更早週次（尚有 X 週）」** 瀏覽更多歷史發行。

![Mobile Companion PWA（/m）：Weekly Digest、ISO Week 選擇器與 Now Playing 波形](images/guide/04-mobile-companion-pwa.png)
