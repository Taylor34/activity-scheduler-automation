# Claude Code 插件市集範例（遊戲開發團隊）

[← 回到總覽](../README.md)

> 範例專案：示範一個遊戲開發團隊怎麼把 Claude Code 的工作方式，做成**可版本控管、一鍵安裝的插件市集**（plugin marketplace）。
> 範例裡的專案代號（`proja`／`projb`）、主機、網址與帳號都是虛構或佔位值。

## 快速開始

需要 [Claude Code](https://docs.claude.com/en/docs/claude-code) 與 git。部分插件另需 Python 3、WSL／Linux，見下方各插件說明。

**1. 取得 repo 並加入市集**

```bash
git clone <本 repo 網址> claude-code-plugin-marketplace
```

在 Claude Code 對話裡執行（填本機路徑，或直接填 repo 的 git 網址）：

```
/plugin marketplace add ./claude-code-plugin-marketplace
```

加入後，市集名稱是 `team-marketplace`（定義在 `.claude-plugin/marketplace.json`）。

**2. 安裝插件**

| 想要的 | 指令 | 安裝範圍 |
|---|---|---|
| 共用工具一次裝好（asana-tools、doc-format-tools、python-mcp、coding-style-checker、bluestacks-tools） | `/plugin install team-common-bundle@team-marketplace` | 選 **Install for you**（全域） |
| 只裝單一插件 | `/plugin install <插件名>@team-marketplace`，或執行 `/plugin` → `Install a plugin` 瀏覽 | 依需要 |
| 某個遊戲專案的專用工具 | 在該專案目錄裡執行 `/plugin install proja-bundle@team-marketplace` 或 `projb-project-bundle@team-marketplace` | 選 **Install for all collaborators on this repository**（專案） |

bundle 本身沒有功能，只是一張相依清單，選好範圍後會把清單上的插件一起裝好並啟用。

**3. 首次設定（依插件而定）**

| 插件 | 首次要做的事 |
|---|---|
| asana-tools | `/asana-oauth-init`，設定 Asana MCP 的 OAuth（需要自己的 Asana OAuth app） |
| python-mcp | 不用設定：第一次啟動會在背景自動安裝 uv 與環境，裝好工具自動出現 |
| protobuftester-mcp | `/protobuftester-setup`，選安裝位置、proto 來源與要連的伺服器 |
| telegram-bridge | `/telegram-bridge-setup`（僅 Linux／WSL2），白名單必填 |
| bluestacks-tools | `/bluestacks-doctor` 檢查模擬器與 ADB 環境 |

**4. 確認與更新**

```
/plugin list                                  # 看已安裝的插件
/plugin marketplace update team-marketplace   # 市集有新版時更新
/reload-plugins                               # 更新後重新載入
```

**移除**：`/plugin uninstall <插件名>`；整個市集用 `/plugin marketplace remove team-marketplace`。

## 這個範例在示範什麼

團隊導入 Claude Code 後常遇到的問題：每個人自己裝 MCP、自己寫提示詞，品質不一；專案專用的測試工具（送封包、GM 指令）每次都要重講一遍怎麼用；
讓 AI 從 Telegram、排程或 `claude -p` 在測試機上執行時，沒有人在旁邊按確認，風險很高。

做法是把團隊的 AI 工作方式**做成可版本控管的插件**，用一個 git 倉庫發布：

- **一鍵安裝**：bundle 插件只負責帶入相依，共用的裝全域、專案專用的裝在該專案（project scope），新成員裝一個就好。
- **版本號驅動更新**：改插件必須升 `plugin.json` 與 `marketplace.json` 的版本號，Claude Code 才偵測得到，避免有人用舊版。
- **規範寫進 CLAUDE.md**：禁止改本機快取、專案專用插件要在描述加 `[<專案> 專用]`、分類靠 bundle 不靠資料夾。

## 主要插件

| 插件 | 做什麼 | 重點 |
|---|---|---|
| **projb-noncli-guard** | 測試機的 AI 安全防線：session 不是人在終端機開的（Telegram、`claude -p`、SDK、排程）時，限制只能讀寫專案目錄、Bash 只接受白名單指令 | 白名單而非黑名單（擋得住萬用字元、編碼、變數拼接的改寫）；任何出錯都當拒絕；附規則測試與 21 條來源判定測試 |
| **telegram-bridge** | 從 Telegram 遠端操作機器上的 Claude Code：安裝、設定、啟停、升級 bot | 白名單必填、限定專案目錄、Bash／Write／Edit 要在 Telegram 按允許；從 Telegram 進來的 session 不能管理 bot 自己；98 條 guard 測試 |
| **asana-tools** | Asana 任務自動化：OAuth 安裝、任務分析與處理、獨立驗證 | Handler／Verifier 兩個角色彼此沒有共用上下文，只透過 Asana 評論溝通，確保驗證公平 |
| **python-mcp** | Python 執行、Excel／Word／PDF 處理的 MCP Server | 首次啟動背景自動安裝 uv，裝好即用、不用重開 |
| **protobuftester-mcp** | 讓 AI 透過 MCP 對遊戲伺服器送收 ProtoBuf 封包、下 GM 指令、收推播 | 動態組裝任意訊息、多 session 並行、可切換 proto 來源與伺服器 |
| **projb-verify** | 照「測試流程」文件驗證遊戲功能或上線活動 | 流程是一功能一份 .md、用到才讀；範例只保留共用規則與一份活動流程 |
| **doc-format-tools** | 技術文件輸出規範（HTML dark mode、Markdown 規格書） | 讓 AI 產出的文件格式一致 |
| **bluestacks-tools** | Android 模擬器自動化：ADB 安裝 APK、啟動 app、截圖視覺點擊 + uiautomator 元件定位 | 附環境診斷與排查手冊 |
| **coding-style-checker** | Unity C# 程式風格：寫 .cs 時自動套用規範，Edit／Write 後由 hook 檢查 | 違規直接回給 Claude 修正 |
| **各 bundle** | `team-common-bundle`、`proja-bundle`、`projb-project-bundle`、`projb-bundle` | 只有相依清單，負責一鍵安裝 |

## 對應的能力

- **MCP 整合**：python-mcp、protobuftester-mcp 把工具包成 MCP，讓 AI 能直接送遊戲封包、處理文件。
- **Agentic Workflow**：asana-tools 的 Handler／Verifier 管線、projb-verify 的「讀測試流程 → 執行 → 回報」。
- **AI 治理**：非 CLI 來源的白名單防護、Telegram 端的人工確認、驗證與執行角色分離、插件版本控管。
- **團隊推廣**：把個人用法整理成團隊共用的插件與規範，降低新成員導入成本。

## 範例資料說明

- 專案代號 `proja`／`projb`、主機名稱、網址（`git.example.com`、`203.0.113.x`）、帳號與信箱都是虛構或佔位值。
- 遊戲相關內容（GM 指令、活動驗證流程）只保留結構與少量範例，具體數值與伺服器細節已省略。

---

# 團隊使用手冊（正式部署時的完整說明）

以下是市集在團隊自架 GitLab 上使用時的完整安裝與操作說明。

## 重要須知

> **Marketplace 預設抓取 git `main` 分支的內容。**
> 所有要發布給團隊使用的插件變更，必須合併到 `main` 分支後才會生效。
> 在 `Dev` 或其他分支上的修改，不會被 `/plugin marketplace add` 抓到。

## 安裝步驟

### 1. 設定 Git SSL 後端

團隊 GitLab 為自架伺服器，Windows 預設的 SSL 後端 (`schannel`) 可能無法正確處理憑證。需切換為 `openssl`：

```powershell
git config --global http.sslBackend openssl
```

### 2. 新增 Marketplace

在 Claude Code 中執行：

```
/plugin marketplace add https://git.example.com/team/team_marketplace.git
```

### 3. 安裝插件

**一鍵裝好全部，分兩步。** 共用的裝全域，專案專用的裝在專案裡。

第一步，在任何地方執行，裝共用的。範圍選 **Install for you**（user scope，全域）：

```
/plugin install team-common-bundle@team-marketplace
```

第二步，做專案的人，在該專案目錄裡執行，裝專案專用的。範圍選 **Install for all collaborators on this repository**（project scope）。做 proja 專案的裝 proja-bundle，做 projb 專案的裝 projb-project-bundle：

```
/plugin install proja-bundle@team-marketplace
/plugin install projb-project-bundle@team-marketplace
```

PROJB 測試機另外裝一個（只在主機上裝，開發機不用）。在主機的 shell 執行，裝全域：

```
claude plugin install projb-bundle@team-marketplace --scope user
```

> `team-marketplace` 是 marketplace.json 裡登記的名稱。若你的機器是較早加入的，`/plugin marketplace list` 可能顯示成 `team_marketplace`，指令裡就改用你看到的那個名稱。

每個指令會先打開該 bundle 的說明頁，選好範圍後，Claude Code 會把它列的全部 plugin 一起裝好並啟用，範圍跟 bundle 一樣。bundle 本身沒有功能，只是一張清單（清單見下方「專案 Bundle」）。選 project scope 會把清單寫進 proja 專案的 `.claude/settings.json`；commit 後，同事開專案時 Claude Code 會提示這些 plugin 尚未安裝，跑同一行指令即可（shell 版：`claude plugin install proja-bundle@team-marketplace --scope project`）。

**只想裝單一插件**：執行 `/plugin`，選擇 `Install a plugin`，即可從已設定的 marketplace 中瀏覽並安裝可用的插件。

### 4. 插件後續設定（依插件而定）

部分插件安裝後需執行一次性設定，目前包括：

#### asana-tools

Asana V2 MCP server 採 OAuth 2.0（pre-registered confidential client）。由於 Claude Code plugin 機制目前不支援在 plugin `.mcp.json` 內提供 `client_secret`（[anthropics/claude-code#26675](https://github.com/anthropics/claude-code/issues/26675)），改以 user-level CLI 註冊。Plugin 提供 `/asana-oauth-init` 指令包裝整個流程：

```
/asana-oauth-init <client_secret>
```

- **client_secret 來源**：團隊密碼管理員「團隊 Asana MCP - Client Secret」條目
- **執行後**：
  1. **完整重啟 Claude Code**（user-scope MCP 變動不會被 `/reload-plugins` 刷新）
  2. 重啟後跑 `/mcp` → 找到 `asana` → 點 **Authenticate** 完成瀏覽器 OAuth 授權
- **每台機器只需執行一次**：secret 進入系統 keychain 後，後續啟動 Claude Code 自動帶入
- **Asana 帳號**：授權時請使用 `team.ai-bot`（AI 機器人專用帳戶）

#### protobuftester-mcp

對遊戲伺服器做 ProtoBuf 協議測試/驗證。使用 `/protobuf-test`，或**直接用自然說法**講協議相關的事即可自動觸發（不必指名工具）。

**前置**：團隊 GitLab 存取權（SSH key 或 HTTPS+PAT，setup 要 clone protobuftester）。uv 不必先裝，plugin 自帶。

**首次啟用**：

1. 安裝 plugin 後跑 **`/protobuftester-setup`**，它一次做完：
   - 確認共用的 uv 已就緒（裝在 `~/.claude/team-uv/bin`，所有 Team plugin 共用一份，不動 PATH、不寫 shell rc；缺的話 MCP 啟動時就會在背景自動下載）
   - **問你要把 protobuftester 裝到哪**（預設 `~/.protobuftester`），clone 後把位置記在 `~/.protobuftester-home`（不再要求設 `PROTOBUFTESTER_HOME`，環境變數僅供臨時覆寫）
   - **問你要連哪台 server**（遠端測試機／本地開發 server／自訂），記在 `<安裝位置>/.pbt_local.json`
   - 預先下載相依套件並寫下就緒標記
2. **不用重開。** MCP 從 session 一開始就由「接線員」腳本代為回應，每秒檢查環境；setup 跑完那一刻它就把真正的 server 接上，工具直接出現在同一個對話裡。跑 `/mcp` 應看到 `protobuftester` 已連線。
3. 開發機想與 GUI 共用同一份 checkout，跑 `/protobuftester-setup` 時指定該路徑即可（注意 `rebuild_protos` 會覆寫該處的 `proto/` 與 `generated/`）。

**常用（自然說法即可）**：

- **查協議**：「列出跟夥伴有關的協議」「看 `LoginReq` 的欄位」
- **測 API**：「連測試帳號，送某個 Req 看回應」「驗證登入後金幣有沒有正確發放」
- **GM**：「幫我加滿資源／加所有夥伴」
- **切換 server**：「改連本地 server」「現在連的是哪台」——免重啟、下次 `connect` 生效，不必重跑 setup
- **更新 proto**：拿到新 proto 就說「幫我更新協議定義」——AI 會**問你 proto 來源在哪**（proja client / server / 本機新 proto 目錄皆可），記住它、比對差異，**你同意才 rebuild**（自動熱重載、同一對話立即生效、不需重連）。

#### projb-verify

照「測試流程」驗證 projb 遊戲的某個功能或某個上線活動。用**自然說法**觸發即可（例如「驗一下 37001 活動」「測登入正不正常」），不必指名工具。

**流程由企劃維護、依功能分、一個功能一份 `.md`**，放在 plugin 的 `skills/projb-verify/flows/`（git 追蹤）。AI 認出要驗哪個，讀對應流程，照步驟執行：

- **功能驗證**（proto）→ 用 `protobuftester` 連 server、送收封包、查欄位、下 GM。
- **活動上線驗證** → 驅動 `verify-claude` 容器（調時間→玩→收排行獎結算信→改回）。容器跟 plugin 同一台（開發人員本機，或企劃的 Telegram 機器人在 projb 測試機上），打 `127.0.0.1`。

**前置**：驗活動要先有跑起來的 `verify-claude` 容器、且容器裡的 Claude 已登入（`docker exec -it verify-claude claude`，一次就好）。純功能驗證只要 `protobuftester` 連得到 server。

**新增／調整流程（開發者、企劃）**：直接用聊天說「修正 37001 的驗證流程，改成…」「新增 XX 流程」，AI 在 team_marketplace checkout 的 `flows/` 改好後跑 `scripts/publish-flow.sh`：只收 `flows/` 的變更 → commit → push main → 在 projb 測試機上用 `/opt/verify-claude/sync-guide.sh` 把 `flows/activity/` 組成容器的玩法說明、驗格式、以唯讀掛載套用（不用重包映像、不用重啟容器，下一次驗活動就生效）。projb 測試機的可修改 checkout 在 `/srv/projb-src/.team-marketplace`（TG 機器人只能改 `/srv/projb-src` 底下）。只改 `flows/` 內容不用升版號。

#### telegram-bridge

讓人從 Telegram 遠端操作這台機器上的 Claude Code。bot 程式來自團隊自架 GitLab 審查過的 fork（`team/claude-code-telegram`，固定 tag），相依套件版本也鎖定。

**僅支援 Linux／WSL2**：Windows 上 Claude Code 的 PowerShell 工具不受 bot 的目錄限制，腳本會直接拒絕執行。

**前置**：
- 團隊 GitLab SSH 存取權（先手動 `ssh git@git.example.com` 一次接受主機金鑰）
- 在這台機器（WSL 的話是 WSL 裡面）安裝並登入 Claude Code
- 在 Telegram 找 @BotFather 用 `/newbot` 建一個 bot，取得帳號與 token
- uv 不必先裝，plugin 自帶（共用 `~/.claude/team-uv`）

**首次啟用**：跑 **`/telegram-bridge-setup`**，它會：
1. 檢查環境並安裝 bot 到 `~/.team-telegram-bridge/app`
2. 問你 bot 帳號、允許的 Telegram 數字 ID（白名單，必填）、開放給 Claude 的專案目錄（不可是家目錄）
3. 產生 `~/.team-telegram-bridge/.env`（權限 600），套用安全預設值：`ENVIRONMENT=production`、Bash/Write/Edit 需在 Telegram 按允許、關閉語音與 webhook
4. 請你在**自己的終端機**執行 `~/.team-telegram-bridge/ctl/bot-ctl.sh set-token` 輸入 token（不要貼到對話裡）
5. 檢查設定並啟動（有 systemd user service 就用 systemd 並自動開啟「開機自動啟動」，重開機／WSL 重啟後 bot 自己起來；沒有 systemd 則用背景看門狗，需每次手動 `start`）

**日常管理**：在終端機的 Claude Code 用自然說法即可（「telegram bot 狀態」「停掉 telegram bot」「把 123456789 加進 telegram 白名單」），或直接用 `~/.team-telegram-bridge/ctl/bot-ctl.sh <status|start|stop|restart|logs|check|set|autostart|uninstall>`。

**從 Telegram 不能管理 bot 自己**：能改白名單就等於能決定誰可以操作這台機器，所以由 bot 叫出的 session 只能查 `status`（不顯示 log），按不按「允許」都一樣。終端機的 session（含 SSH 登入後開的 Claude Code）不受影響。
- `bot-ctl.sh` 在 bot 底下只接受 `status`，其餘指令直接拒絕。
- PreToolUse hook 拒絕任何碰到以下對象的工具呼叫（Bash、檔案工具、MCP 工具）：`~/.team-telegram-bridge/`（含讀取 `.env`、資料庫、log）、bot 的 systemd unit 與程序、user 與專案的 `.claude/settings.json`／`settings.local.json`、`installed_plugins.json`、telegram-bridge plugin 的檔案、`claude plugin` 指令。
- bot 本身（`team-1.8.0.4` 起）在跳「允許／拒絕」之前用同一套規則再擋一次；這層在 bot 程序裡，不會因為 Claude 設定檔被改而失效。
- 被擋下的嘗試記在 `~/.team-telegram-bridge/logs/guard.log`（JSONL）。bot 會把發問者的 Telegram ID 放在 claude 的環境變數 `TG_USER_ID`（`team-1.8.0.4` 起），紀錄與其他 hook 可以用它分辨是誰在問。
- hook 要在 bot 的 session 裡生效，telegram-bridge 必須裝在 user 層級（全域）；裝在別的專案的 project scope 時，只剩 `bot-ctl.sh` 與 bot 本身那兩層。
- 會誤擋的情況：bot session 裡 Bash 指令只要提到 `telegram-bridge` 或 `.claude/settings` 就會被拒（例如 `git add .claude/settings.json`），這類操作請在終端機做。
- 這是軟防線：擋得住直接下的指令與誤操作，擋不住刻意改寫的指令（萬用字元、編碼、先寫腳本再執行）。要作業系統層級的保證，bot 得改用權限受限的帳號執行。
- 改規則後跑 `bash plugins/telegram-bridge/tests/test-guard.sh`（Linux／WSL）。

**升級**：全自動。plugin 更新生效後（拉到更新的下一個 Claude Code session），SessionStart hook 會同步管理腳本、補開自動啟動，bot 版本有變就在背景升級並重啟（log：`~/.team-telegram-bridge/logs/upgrade.log`），不用再跑任何指令，既有 `.env` 不會被覆蓋。
- `/reload-plugins` 不會觸發升級。要確認 bot 有沒有跟上，執行 `~/.team-telegram-bridge/ctl/bot-ctl.sh status`：有落差會印 `[WARN] plugin 要求 X、已安裝 Y` 與升級指令（`bot-ctl.sh install`，bot 會重啟）。
- `ctl/bot-ctl.sh` 是唯一的管理入口，每次執行都轉給目前安裝的 plugin 的腳本，不會有「跑到舊副本」的問題；plugin 已移除時才用 `ctl/lib/` 的備用副本並印出警告。
- bot token 不會寫進 log（`team-1.8.0.3` 起），log 權限為 600。從 `team-1.8.0.1`／`team-1.8.0.2` 升級上來時會刪除一次舊的 `bot.log`，因為那兩版會把 token 寫進去。

**讀取的 Claude 設定**：bot 裡的 Claude 會讀這台機器的 user 層級（`~/.claude` 的 `CLAUDE.md`、skills、plugins、`settings.json`）與專案目錄自己的 `.claude/`，所以全域安裝的 plugin（例如 `team-common-bundle`）從 Telegram 也能用。user 層級的設定不會放寬 bot 的限制：
- `settings.json` 的 `permissions.allow` 規則不生效，該跳「允許／拒絕」的照跳，目錄邊界檢查也照做
- `permissions.defaultMode`（`acceptEdits`、`bypassPermissions` 等）不生效
- 設了 `permissions.additionalDirectories` 時，所有 Bash 都會跳確認（含平常不用確認的 `ls`、`git status`）
- **MCP 工具每次呼叫都要在 Telegram 按允許**（plugin 帶進來的 MCP server 與 claude.ai 連接器都算；例如 Asana、python-mcp）
- Claude 不能讀寫 `~/.claude/settings.json`；skill 本文與 MCP 工具可以用，但 skill 放在 `~/.claude` 底下的附帶腳本／參考檔在專案目錄之外，目錄邊界檢查不會因此放行

**注意**：
- production 模式固定限制：每人每日 $5、單次請求 $2、每分鐘 5 次（bot 內建，無法用 `.env` 調整）
- WSL 在所有終端機關閉後可能自動關機，bot 會跟著停止
- 移除：`bot-ctl.sh uninstall`（保留設定）或 `uninstall --purge`（全部刪除），之後記得到 @BotFather `/revoke` 撤銷 token

**多台機器：一台一個 bot，不可共用 token**：
- 在 Telegram 對話的對象是「bot 帳號」，不是 plugin。訊息會送到正在用該 token 向 Telegram 拉訊息（long polling）的那台機器。
- **各台用不同 token（建議）**：在 @BotFather 為每台各建一個 bot，帳號名稱標示所在位置（例如 `xxx_office_bot`、`xxx_home_bot`）。私訊哪個 bot 就是操作哪一台，session、資料庫、專案目錄、Claude 帳號各自獨立。
- **多台共用同一 token（不可）**：Telegram 同一 token 同時只允許一個 `getUpdates` 連線，兩台會互相踢線（log 持續出現 `409 Conflict: terminated by other getUpdates request`），造成：
  - 訊息隨機分到兩台，兩台各有自己的 session 與資料庫，對話上下文斷裂，可能在錯的機器上改檔
  - Allow／Deny、Stop 按鈕可能被另一台收走：原機器等不到回應，60 秒後自動拒絕
  - 任一台啟動時會丟棄尚未取走的訊息（`drop_pending_updates`）
- 檢查方式：`bot-ctl.sh logs 100` 出現 `Conflict` 就代表別處也在用這組 token。換新 token 後，舊 token 要到 @BotFather `/revoke`，避免舊機器繼續搶訊息。

#### projb-noncli-guard

PROJB 測試機的非 CLI 防護。工程師本來就能登入主機，所以邊界不看「誰在問」，只看「從哪裡來」：人在終端機互動開啟的 Claude Code（CLI）不受任何限制；其他來源（Telegram bot、`claude -p`、SDK 程式、排程…）每次工具呼叫前都要過 PreToolUse hook。不需設定，裝了就生效，僅 Linux。

**安裝**：只裝在主機上，而且要裝全域（`claude plugin install projb-bundle@team-marketplace --scope user`）。不要裝進 GameServer 專案：project scope 會把它帶給每個開專案的人，而且蓋不到 cwd 不在專案裡的 session。

**從舊名稱 `projb-guard` 升級**（1.1.0 起更名，功能不變）：在主機的終端機依序執行，先裝新的再移除舊的，中間才不會有沒防護的空檔（兩個同時裝著只是多檢查一次）。
1. `claude plugin marketplace update team-marketplace`
2. `claude plugin update projb-bundle@team-marketplace`，再用 `claude plugin list` 確認 `projb-noncli-guard` 已安裝並啟用
3. `claude plugin uninstall projb-guard@team-marketplace`
4. 已經開著的 session（含 bot 還沒結束的對話）要跑 `/reload-plugins` 或重開，才會換成新的

舊的擋下紀錄留在 `~/.claude/plugins/data/projb-guard-*/guard.log`，不會搬到新的資料目錄。

**怎麼判定 CLI**（正面表列，每一項都符合才算，認不得的來源一律當非 CLI）：
- `CLAUDE_CODE_ENTRYPOINT` 是 `cli`（`claude -p` 是 `sdk-cli`、Python SDK 是 `sdk-py`）
- `CLAUDE_CODE_SESSION_ATTENDED` 是 `1`（`claude -p` 是 `0`）；沒有這個變數的舊版 Claude Code 只看上一項
- 沒有 `TG_USER_ID`，祖先程序裡也沒有 telegram bot

**非 CLI 可以做的事**（沒列到的一律拒絕）：
- 檔案：讀寫專案目錄裡的檔案。專案目錄是 session **啟動目錄**所在的 git 倉庫，不跟著 `cd` 移動；不在 git 倉庫裡啟動（或倉庫就是家目錄）的 session 沒有可讀寫的專案目錄
- Bash 查詢：`ls`／`cat`／`head`／`tail`／`grep`／`find`／`wc`／`sort`／`uniq`／`cut`／`du`／`stat`、`ps`、`df`、`date` 等，路徑限專案目錄
- git（讓企劃能自己管理 csv 資料）：
  - 查詢：`status`／`log`／`diff`／`show`／`blame`／`fetch`／`ls-remote`／`reflog`／`remote -v`／`remote show` 等，`branch`（列出與建立）
  - 切分支與拉更新：`switch`／`checkout <分支>`／`pull`／`merge`／`rebase`／`cherry-pick`／`revert`／`stash`
  - 提交：`add`／`commit`／`push`（不含強制推送、刪除遠端分支，也不能推到 `main`）
  - submodule：`git -C <專案裡的目錄> …`（例如 `git -C csvdata branch -a`）、`git submodule status`／`update`／`init`／`sync`
  - 會改到倉庫的操作只能在專案（含它的 submodule）裡做
- docker：`ps`／`logs`／`images`／`stats --no-stream`、`compose ps`／`logs`
- `systemctl status`／`is-active`、`journalctl`（查詢）
- 腳本（只有這幾支）：`projb-deploy status|deploy|rollback`、`status-stack.sh`、`stop-stack.sh`、`deploy.sh`、`backup-db.sh`、`redeploy-from-csvdata.sh`、`sync-data-from-csvdata.sh`、`fresh-redeploy.sh check`、telegram-bridge 的 `bot-ctl.sh status`
- protobuftester 的 GM 指令、Asana 等一般 MCP 工具

**非 CLI 不能做的事**與提示：
- 清資料庫或直接操作資料庫（`FLUSHALL`、`drop`、`TRUNCATE`、`redis-cli`、`mysql`…）→「請程式人員協助處理」
- 執行不在清單上的 bash 檔（含 `clean-player-data.sh`、`restore-db.sh`、`build-*.sh`、`fresh-redeploy.sh` 的其他階段）→「請程式人員調整限制」
- 建立、修改、刪除 bash 檔，以及 `docker-compose*.yml`、`makefile`、`Dockerfile`、`.gitlab-ci.yml`、`.gitmodules`、`gen_csv_struct.py`（`redeploy-from-csvdata.sh` 會執行它）→「請透過程式人員處理」
- 刪檔與丟棄修改（`rm`、`git reset`、`git clean`、`git restore`、`git checkout <路徑>`、`git stash drop`、`git switch -f`、`git rebase -i`／`--exec`、`git reflog expire`）
- 會換掉 git 設定或來源的寫法（`git -c`、`--git-dir`、`git config`、`git remote add`／`set-url`、`git submodule foreach`／`add`）
- 推送到受保護的分支（`rules.json` 的 `protected_branches`，目前是 `main`）→「請推到功能分支後走 MR」
- 直接下 `docker rm`／`down`／`exec`／`run`／`inspect`、主機層級操作（`reboot`、`systemctl stop`、`apt`、`kill`…）
- 讀取密鑰（prod-stack 的 `.env`、`pay-keys`、`~/.ssh`、gitlab token）、讀寫專案目錄以外的檔案
- 另開 session 或執行任意程式（`claude`、`script`、`tmux`、`env`、`bash -c`、`python`、`node`、`go`、`make`、`curl`、`ssh`、`sudo`…），可執行任意程式的 MCP 工具（python-mcp 的 `python_execute` 等）
- 無法逐段檢查的寫法：`$` 變數、`$( )`、反引號、寫檔的重導向、子 shell、背景執行、指令前加環境變數
- 防護本身：projb-noncli-guard 的檔案、`.claude/` 底下的檔案（設定、hook、agents、commands；`~/.claude/plans`、`todos` 除外）、`.git/` 內部檔案

**調整限制**：腳本清單、密鑰路徑、受保護的檔名在 `plugins/projb-noncli-guard/hooks/rules.json`；一般指令與各自的限制在 `hooks/projb_noncli_guard.py`。改完跑 `bash plugins/projb-noncli-guard/tests/run.sh`（Linux／WSL），升版本號後推送。

**紀錄**：被擋下的嘗試記在 plugin 的資料目錄（`~/.claude/plugins/data/projb-noncli-guard-*/guard.log`，JSONL：時間、來源、Telegram ID、工具、類別、指令摘要）。

**已知限制**：
- 這是軟防線。白名單擋得住改寫過的指令，但允許清單上的佈署流程會建置並執行倉庫裡的程式碼，而非 CLI 來源可以改程式碼：改 Go 檔 → commit → push 到新分支 → `projb-deploy deploy <分支> --yes`，就會建置並執行那份程式碼；`redeploy-from-csvdata.sh` 同樣會建置工作目錄裡的程式碼。這是刻意保留的（要能從 Telegram 佈署功能分支、測試 csv 更新）。要作業系統層級的保證，bot 得改用權限受限的帳號執行。
- 終端機開的 session 之後被手機或網頁遠端接手，hook 看到的環境不變，仍算 CLI，偵測不到。
- 在主機上用 IDE 擴充套件或桌面版開的 session 不是 `cli`，會被當成非 CLI。
- 判定依賴 Claude Code 的環境變數（在 2.1.290 實測）。Claude Code 升級後若互動 session 被誤判成非 CLI，在主機的 shell 執行 `claude plugin disable projb-noncli-guard@team-marketplace` 即可先停用。

#### python-mcp

不需任何手動設定，也不用重開。安裝 plugin 後啟動 Claude Code，MCP 先由「接線員」腳本回應（工具清單暫時是空的），同時在背景把 uv 裝進 `~/.claude/team-uv/bin`（所有 Team plugin 共用一份，不動 PATH、不寫 shell rc）並建好 Python 環境，約 1–2 分鐘、需網路；裝好的那一刻工具就出現在同一個對話裡。之後每次啟動都直接連上。這份 uv 不隨 plugin 解除安裝而刪除，要清就刪掉 `~/.claude/team-uv`。

#### coding-style-checker

不需設定。裝了之後，在有 .cs 檔的專案裡會自動生效，分三層：

1. **session 開始**：專案有 .cs 檔時，hook 會在對話裡提醒 AI 先載入 `coding-style-checker:csharp-coding-style` 技能，並列出最常違反的規則。沒有 .cs 的專案不會出現。
2. **寫 code 前**：`csharp-coding-style` 技能的觸發條件是「寫或改任何 C#」，AI 會自己載入完整規範。
3. **寫完之後**：每次 Edit／Write 到 .cs 檔，hook 會做機械式檢查（Tab 縮排、超過 160 字元、const 與私有欄位命名、基本型別用 var、宣告的大括號位置、Attribute 併行、enum 沒寫值），違規會直接回給 AI 要求修正。語意層面的規則（成員排序、參數驗證等）靠技能，hook 不檢查。

`/check-style` 仍可手動對指定檔案、git 變更或整個專案做全面檢查。

## 可用插件

| 插件名稱 | 說明 | 版本 |
|---------|------|------|
| team-common-bundle | **[共用一鍵安裝]** 本身沒有功能，只是一張清單：裝它會自動裝好共用的 plugin（asana-tools、doc-format-tools、python-mcp、coding-style-checker、bluestacks-tools）。裝全域。 | 1.0.0 |
| proja-bundle | **[proja 專案一鍵安裝]** 本身沒有功能，只是一張清單：裝它會自動裝好 proja 專用的 plugin（protobuftester-mcp）。在 proja 專案裡裝。 | 1.0.0 |
| projb-bundle | **[projb 主機一鍵安裝]** 本身沒有功能，只是一張清單：裝它會自動裝好 PROJB 測試機專用的 plugin（projb-noncli-guard）。只在主機上裝，裝全域。 | 1.1.0 |
| projb-project-bundle | **[projb 專案一鍵安裝]** 本身沒有功能，只是一張清單：裝它會自動裝好 projb 專案的測試流程（protobuftester-mcp、projb-verify）。在 projb 專案裡裝。 | 1.0.0 |
| asana-tools | Asana 任務處理工具集，整合 [Asana V2 MCP Server](https://developers.asana.com/docs/using-asanas-mcp-server)（透過 `/asana-oauth-init` 指令安裝，詳見下方說明）、任務分析、附件處理、工作流程自動化、任務驗證（Review）、任務管線（Pipeline：自動串接處理與驗證，一次跑完不詢問用戶，驗證不通過時修正一次後結束；驗證 Agent 獨立運作確保公平性）。Auth 登入請使用 `team.ai-bot` 帳號（AI 機器人專用帳戶）。 | 1.12.0 |
| coding-style-checker | Unity C# Coding Style。寫 .cs 時自動套用團隊規範：session 開始（專案有 .cs 才觸發）提醒先載入 `csharp-coding-style` 技能；每次 Edit／Write .cs 後由 hook 做機械式檢查，違規直接回給 AI 修正；另有 `/check-style` 手動全面檢查。 | 1.1.0 |
| doc-format-tools | 文件輸出格式管理工具集，支援 HTML (dark mode) 與 Markdown 技術規格文件的標準化輸出。包含 `/html-export` 和 `/markdown-export` 兩個 skill。 | 1.0.1 |
| python-mcp | Python MCP Server - 提供 Python 程式碼執行、Excel/Word 文件處理等功能。安裝即用、不用重開：首次啟動在背景自動下載 [uv](https://docs.astral.sh/uv/) 與 Python 環境（約 1–2 分鐘、需網路），裝好工具就自動出現；不需預裝 uv 或 Python。 | 1.2.2 |
| protobuftester-mcp | ProtoBufTester MCP Server - 讓 AI 透過 MCP 對遊戲伺服器進行 ProtoBuf 網路測試與驗證：動態組裝/解析任意訊息、送收封包、GM 指令、多重並行 session、切換要連的 server、從 server 端 proto 來源 copy+build 更新協議定義，適合 server 功能開發後的驗證。使用 `/protobuf-test` 或自然說法觸發。uv 由 plugin 自帶、不動 PATH（跨 Windows/WSL）；**首次用 `/protobuftester-setup` 安裝**（會問你裝到哪、要連哪台 server，並 clone、暖快取，跑完不用重開）。需團隊 GitLab 存取權。 | 1.7.0 |
| projb-verify | **[projb 專用]** 照「測試流程」驗證 projb 遊戲的某個功能或某個上線活動。流程依功能分、一個功能一份 `.md` 放在 `flows/`（git 追蹤、要用才讀）。AI 認出要驗哪個，讀對應流程，照步驟用 `protobuftester`（送收封包、GM）或 `verify-claude` 容器（活動調時間→玩→收結算信→改回）執行，結果回在對話。活動每種玩法說明也在 plugin 內（`flows/activity/`）；用聊天修正流程會自動 commit、push 並套用到 projb 測試機的 verify-claude 容器（不用重包映像）。用自然說法觸發（例如「驗一下 37001 活動」「修正 37001 的驗證流程」「測登入」）。 | 1.1.0 |
| bluestacks-tools | BlueStacks 5 Android 模擬器自動化工具集，透過 ADB 進行 APK 安裝、app 啟動與 UI 自動化（截圖視覺點擊 + uiautomator 原生元件定位）。含 `/bluestacks-adb` skill 與 `/bluestacks-doctor` 環境健檢指令。需 BlueStacks 5（Windows）與一支較新的 adb（1.0.41+）。 | 1.0.1 |
| telegram-bridge | 透過 Telegram 遠端操作這台機器上的 Claude Code：安裝、設定與管理團隊審查過的 claude-code-telegram bot（GitLab fork，固定 tag 與相依版本）。**僅支援 Linux／WSL2**。首次用 `/telegram-bridge-setup` 安裝（白名單必填、限定專案目錄、Bash/Write/Edit 需在 Telegram 按允許），之後可用自然說法啟停、查狀態、改權限、升級或移除；從 Telegram 進來的 session 不能管理 bot 自己（只能查狀態）。需團隊 GitLab SSH 存取權。 | 1.4.0 |
| projb-noncli-guard | **[projb 專用]** PROJB 測試機的非 CLI 防護：session 不是人在終端機互動開啟的（Telegram bot、`claude -p`、SDK 程式、排程…）時，只能讀寫專案目錄、Bash 只接受允許清單上的查詢指令與腳本，不能清資料庫、刪檔、建立或修改 bash 檔。終端機的 session 不受影響。**只在主機上裝全域，僅 Linux 生效**。 | 1.1.0 |

## 專案 Bundle（一鍵安裝清單）

bundle 是「只有一個 `plugin.json`」的 plugin，靠 `dependencies` 列出一組 plugin；裝它就等於一次裝完整組，而且整組都裝在你選的同一個範圍。所以共用的和專案專用的拆成不同 bundle，各自裝在該去的地方：

| Bundle | 內容 | 裝在哪 |
|--------|------|--------|
| `team-common-bundle` | asana-tools、doc-format-tools、python-mcp、coding-style-checker、bluestacks-tools | 全域（user scope），每個人都裝 |
| `proja-bundle` | protobuftester-mcp | proja 專案（project scope），只有做 proja 的人裝 |
| `projb-bundle` | projb-noncli-guard | PROJB 測試機，全域（user scope）；開發機不裝，也不要裝進 GameServer 專案 |
| `projb-project-bundle` | protobuftester-mcp、projb-verify | projb 專案（project scope），只有做 projb 的人裝 |

**維護規則**：

- **新 plugin 要進哪個 bundle**：內容不綁特定專案（共通工具、文件格式、Unity 風格檢查等）→ `team-common-bundle`；寫死了某專案的伺服器、GM 指令、資料 ID 或路徑 → 該專案的 bundle，且 `description` 開頭加 `[<專案代號> 專用]`（例如 `[proja 專用]`），在 `/plugin` 安裝畫面就看得出來。
- **bundle 清單有增減**：改 `plugins/<bundle>/.claude-plugin/plugin.json` 的 `dependencies`，並同步升 `plugin.json` 與 `marketplace.json` 裡該 bundle 的版本號。已裝的人跑 `claude plugin update <bundle>@team-marketplace`，再在對話裡跑 `/reload-plugins`，新加的 plugin 就會補裝。
- **新專案**：複製 `plugins/proja-bundle/` 改名成 `plugins/<專案代號>-bundle/`，改 `name`、`description`、`dependencies`（只放該專案專用的，共用的不要重複列），再加進 `marketplace.json` 與上面的表格。
- **解除安裝 bundle** 不會連帶移除它帶進來的 plugin，要清就在 shell 跑 `claude plugin prune`。

## 常用指令

| 指令 | 說明 |
|------|------|
| `/plugin install team-common-bundle@team-marketplace` | 一鍵安裝共用插件（選 user scope，全域） |
| `/plugin install proja-bundle@team-marketplace` | 在 proja 專案裡一鍵安裝 proja 專用插件（選 project scope） |
| `/plugin install projb-project-bundle@team-marketplace` | 在 projb 專案裡一鍵安裝 projb 測試流程插件（選 project scope） |
| `claude plugin install projb-bundle@team-marketplace --scope user` | （shell）在 PROJB 測試機上安裝主機專用插件（全域） |
| `claude plugin update <bundle>@team-marketplace` | （shell）更新 bundle，補裝清單新加的插件；之後在對話裡跑 `/reload-plugins` |
| `/plugin marketplace list` | 列出已設定的 marketplace |
| `/plugin list` | 列出已安裝的插件 |
| `/plugin list --available --json` | 列出所有可安裝的插件 |
| `/plugin marketplace update team-marketplace` | 更新 marketplace（拉取最新 main 分支） |
| `/plugin uninstall <plugin>` | 解除安裝插件 |
| `/plugin marketplace remove team-marketplace` | 移除 marketplace |

## 專案結構

```
team_marketplace/
├── .claude-plugin/
│   └── marketplace.json        # Marketplace 定義檔
├── plugins/
│   ├── team-common-bundle/       # 共用插件一鍵安裝清單：只有 plugin.json，靠 dependencies 帶入其他 plugin
│   │   └── .claude-plugin/
│   │       └── plugin.json
│   │
│   ├── proja-bundle/              # proja 專用插件一鍵安裝清單：只放 proja 專用的，共用的在 team-common-bundle
│   │   └── .claude-plugin/
│   │       └── plugin.json
│   │
│   ├── projb-bundle/              # PROJB 測試機專用插件一鍵安裝清單：只在主機上裝全域
│   │   └── .claude-plugin/
│   │       └── plugin.json
│   │
│   ├── projb-noncli-guard/        # PROJB 測試機的非 CLI 防護（PreToolUse hook，僅 Linux）
│   │   ├── .claude-plugin/
│   │   │   └── plugin.json
│   │   ├── .gitattributes      # .sh、.py、.json 一律 LF
│   │   ├── hooks/
│   │   │   ├── hooks.json
│   │   │   ├── guard.sh        # 判斷 session 是不是終端機互動開啟的；不是的話交給 projb_noncli_guard.py
│   │   │   ├── projb_noncli_guard.py  # 規則：Bash 白名單、檔案與 MCP 工具的限制、拒絕訊息與紀錄
│   │   │   └── rules.json      # 可調整的清單：允許的腳本、密鑰路徑、受保護的檔名
│   │   └── tests/
│   │       ├── run.sh          # 跑全部測試（Linux／WSL 執行）
│   │       └── test_rules.py   # 規則的「應放／應攔」樣本
│   │
│   ├── projb-project-bundle/         # projb 專案測試流程一鍵安裝清單：protobuftester-mcp、projb-verify
│   │   └── .claude-plugin/
│   │       └── plugin.json
│   │
│   ├── projb-verify/              # [projb 專用] 照測試流程驗功能或活動
│   │   ├── .claude-plugin/
│   │   │   └── plugin.json
│   │   ├── scripts/
│   │   │   └── verify-receiver.py   # 活動回報接收端：收容器回報、抹掉帳密、寫 JSONL
│   │   └── skills/
│   │       └── projb-verify/
│   │           ├── SKILL.md         # 執行器：找對應流程 → 照著跑 → 回報
│   │           └── flows/           # 測試流程（依功能分，git 追蹤，要用才讀）
│   │               ├── _template.md # 企劃寫新流程的範本
│   │               ├── activity.md  # 活動驗證的容器流程（送 job／收結果）
│   │               └── activity/    # 每種活動怎麼玩的說明（_common、_main、每類型一份）
│   │
│   ├── asana-tools/            # Asana 任務處理插件
│   │   ├── .claude-plugin/
│   │   │   └── plugin.json
│   │   ├── agents/
│   │   │   ├── asana-task-handler.md   # 任務處理 Agent（載入 asana-task-handling + doc-format-tools:html-export）
│   │   │   └── asana-task-verifier.md  # 任務驗證 Agent（載入 asana-task-verification，獨立運作確保公平性）
│   │   ├── commands/
│   │   │   └── asana-oauth-init.md     # Asana V2 MCP OAuth 一次性安裝指令
│   │   └── skills/
│   │       ├── asana-task-handling/
│   │       │   ├── SKILL.md
│   │       │   └── references/
│   │       │       └── attachment-guide.md
│   │       ├── asana-task-pipeline/    # Pipeline 編排器（串接 Handler → Verifier，驗證不通過時修正一次）
│   │       │   └── SKILL.md
│   │       └── asana-task-verification/
│   │           ├── SKILL.md
│   │           └── references/
│   │               └── verification-guide.md
│   │
│   ├── coding-style-checker/   # Unity C# Coding Style：寫 code 時自動套用規範 + 手動全面檢查
│   │   ├── .claude-plugin/
│   │   │   └── plugin.json
│   │   ├── .gitattributes      # .sh 一律 LF
│   │   ├── hooks/
│   │   │   ├── hooks.json      # SessionStart 提醒 + PostToolUse（Edit／Write）檢查
│   │   │   ├── session-start.sh # 專案有 .cs 才提醒先載入規範技能
│   │   │   └── check-cs.sh     # 寫完 .cs 後的機械式規範檢查，違規回給 AI 修正
│   │   └── skills/
│   │       ├── csharp-coding-style/    # 寫或改 C# 前自動載入的規範摘要
│   │       │   └── SKILL.md
│   │       └── check-style/            # /check-style 手動全面檢查
│   │           ├── SKILL.md
│   │           └── references/
│   │               ├── .editorconfig
│   │               └── CodingStyleGuide.md
│   │
│   ├── doc-format-tools/       # 文件輸出格式管理插件
│   │   ├── .claude-plugin/
│   │   │   └── plugin.json
│   │   ├── skills/
│   │   │   ├── html-export/
│   │   │   │   ├── SKILL.md
│   │   │   │   └── references/
│   │   │   │       ├── html-dark-theme.css
│   │   │   │       ├── html-template.html
│   │   │   │       └── html-guidelines.md
│   │   │   └── markdown-export/
│   │   │       ├── SKILL.md
│   │   │       └── references/
│   │   │           └── markdown-template.md
│   │   └── shared/
│   │       └── common-variables.md
│   │
│   ├── python-mcp/             # Python MCP Server 插件
│   │   ├── .claude-plugin/
│   │   │   └── plugin.json
│   │   ├── .mcp.json           # 以 git 別名叫起 hooks/launch.sh（uv 還沒裝也能啟動）
│   │   ├── hooks/
│   │   │   ├── launch.sh       # MCP 啟動器（接線員）：就緒就直接跑 server；否則先代答、背景安裝、裝好再接上
│   │   │   ├── ensure-uv.sh    # 安裝共用的 uv（~/.claude/team-uv）、預熱環境、寫就緒標記
│   │   │   ├── hooks.json      # SessionStart hook
│   │   │   └── session-start.sh # 還沒就緒時在對話裡提醒「工具稍後自動出現」
│   │   ├── server.py
│   │   └── skills/
│   │       └── python-mcp-install/
│   │           └── SKILL.md
│   │
│   ├── protobuftester-mcp/     # ProtoBufTester MCP Server 插件
│   │   ├── .claude-plugin/
│   │   │   └── plugin.json
│   │   ├── .mcp.json           # 以 git 別名叫起 hooks/launch.sh（uv 還沒裝也能啟動）
│   │   ├── bootstrap.py        # 定位 protobuftester（找不到→提示跑 /protobuftester-setup）→ 以共用的 uv 啟動 server
│   │   ├── hooks/
│   │   │   ├── launch.sh       # MCP 啟動器（接線員）：就緒就跑 bootstrap；否則先代答，setup 跑完那一刻自動接上
│   │   │   ├── ensure-uv.sh    # 安裝共用的 uv；有 checkout 時預熱相依、寫就緒標記（setup 步驟 6 也呼叫它）
│   │   │   ├── hooks.json      # SessionStart hook
│   │   │   └── session-start.sh # 還沒就緒時在對話裡提醒（尚未 setup／正在安裝）
│   │   ├── commands/
│   │   │   └── protobuftester-setup.md   # /protobuftester-setup 一次性設定
│   │   └── skills/
│   │       └── protobuf-test/
│   │           └── SKILL.md
│   │
│   ├── bluestacks-tools/       # BlueStacks 5 模擬器 ADB 自動化插件
│   │   ├── .claude-plugin/
│   │   │   └── plugin.json
│   │   ├── commands/
│   │   │   └── bluestacks-doctor.md          # /bluestacks-doctor 環境健檢指令
│   │   └── skills/
│   │       ├── bluestacks-adb/               # 主自動化：APK 安裝→啟動→UI 操作
│   │       │   ├── SKILL.md
│   │       │   └── references/
│   │       │       ├── environment.md                  # 路徑/實例/埠等環境參考
│   │       │       ├── troubleshooting.md              # error: closed 決策樹等疑難排解
│   │       │       └── example-proja-register-login.md    # PROJA 安裝→註冊→登入實測樣板
│   │       └── bluestacks-doctor/            # 環境健檢與修復（診斷→確認→修復）
│   │           └── SKILL.md
│   │
│   └── telegram-bridge/        # Telegram 遠端操作 Claude Code（claude-code-telegram bot 管理，僅 Linux/WSL2）
│       ├── .claude-plugin/
│       │   └── plugin.json
│       ├── .gitattributes      # .sh、.py 一律 LF
│       ├── commands/
│       │   └── telegram-bridge-setup.md      # /telegram-bridge-setup 一次性安裝與設定
│       ├── hooks/
│       │   ├── hooks.json
│       │   ├── session-start.sh              # plugin 更新後自動套用（同步 ctl、補開自動啟動、背景升級 bot）
│       │   ├── pre-tool-use.sh               # 判斷 session 是否由 bot 叫出；是的話交給 bot_guard.py，終端機直接放行
│       │   └── bot_guard.py                  # 規則：bot 來源不能管理 bot 自己（拒絕並記到 logs/guard.log）
│       ├── scripts/
│       │   ├── bot-ctl.sh      # 安裝／設定檢查／啟停／移除
│       │   ├── ctl-launcher.sh # 安裝後放在 ~/.team-telegram-bridge/ctl/bot-ctl.sh 的入口，轉給目前安裝的 plugin 的 bot-ctl.sh
│       │   ├── ensure-uv.sh    # 安裝共用的 uv（~/.claude/team-uv）
│       │   └── constraints.txt # 從 fork 的 poetry.lock 匯出，鎖定相依版本
│       ├── skills/
│       │   └── telegram-bridge/              # 日常管理：狀態、啟停、白名單、目錄、升級、移除
│       │       └── SKILL.md
│       └── tests/
│           └── test-guard.sh   # 防護的「應攔／應放」樣本（Linux／WSL 執行）
├── docs/                       # 規劃與設計文件（不隨 plugin 發佈）
│   └── telegram-bridge-improvement-plan.html   # telegram-bridge 升級流程改善計畫
├── CLAUDE.md
└── README.md
```
