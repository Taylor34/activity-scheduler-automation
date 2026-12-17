---
name: telegram-bridge
description: "管理這台機器上的 telegram-bridge（claude-code-telegram bot，讓人從 Telegram 遠端操作 Claude Code）。當使用者要啟動、停止、重啟 telegram bot，查它的狀態或 log，把人加入或移出白名單，更換開放給 Claude 的專案目錄，開關 Telegram 上的允許／拒絕確認，更換 bot token，設定開機自動啟動，升級或移除 bot 時觸發。例如「telegram bot 還活著嗎」「停掉 telegram bot」「把 123456789 加進 telegram 白名單」「telegram bot 改開放 ~/work」「telegram bot 沒回應」「升級 telegram-bridge」「移除 telegram bot」。尚未安裝時引導使用 /telegram-bridge-setup。"
---

# telegram-bridge 日常管理

## 管理腳本位置

安裝後所有操作都經由：

```bash
~/.team-telegram-bridge/ctl/bot-ctl.sh <指令>
```

檔案不存在代表尚未安裝，請使用者執行 `/telegram-bridge-setup`。

這是唯一的入口，不要改去執行 plugin cache 裡的 `scripts/bot-ctl.sh`。它每次執行都會轉給目前安裝的 plugin 的腳本，所以 plugin 一更新（即使只跑了 `/reload-plugins`、還沒開新 session），它認得的 bot 版本就是新的。plugin 已移除時才改用 `ctl/lib/` 裡上次同步的副本，並印出 `[WARN]`。

## 從 Telegram 進來的 session：只能查狀態

這個 skill 在 bot 叫出的 session 裡也會載入。session 開始時若出現「telegram-bridge：這個 session 是 Telegram bot 叫出的」，代表使用者是從 Telegram 發問，這時：

- **只能執行 `status`**（不顯示 log）。下面「指令對照」的其他指令都不要執行。
- 使用者要求改白名單、換 token、改設定、啟停、升級、移除，或要看 `.env`、log、資料庫時：說明這類操作只能由工程師在這台機器的終端機處理，請他聯絡工程師，並整理他原本想做的事方便轉交。
- **不要換寫法或換工具再試。** 能改白名單就等於能決定誰可以操作這台機器，不能由使用 bot 的人透過 bot 自己決定，按不按「允許」都一樣。

這不只是約定，有三層檢查會擋下：

1. `bot-ctl.sh` 在 bot 底下只接受 `status`，其餘直接拒絕。
2. PreToolUse hook（`hooks/pre-tool-use.sh`）拒絕任何碰到以下對象的工具呼叫（Bash、檔案工具、MCP 工具都算）：`~/.team-telegram-bridge/`、bot 的 systemd unit 與程序、`bot-ctl.sh`、user 與專案的 `.claude/settings.json`／`settings.local.json`、`installed_plugins.json`、telegram-bridge plugin 的檔案、`claude plugin` 指令。
3. bot 本身（`team-1.8.0.4` 起）在跳「允許／拒絕」之前用同一套規則再擋一次；這層在 bot 程序裡，不會因為 Claude 設定檔被改而失效。

被擋下的嘗試記在 `~/.team-telegram-bridge/logs/guard.log`（JSONL：時間、Telegram ID、工具、原因、指令摘要），工程師可以在終端機查看。終端機的 session（含 SSH 登入後開的 Claude Code）不受這些限制。

bot 會把發問者的 Telegram ID 放在 claude 的環境變數 `TG_USER_ID`（`team-1.8.0.4` 起），其他 hook 可以用它分辨是誰在問。

規則會誤擋的情況：bot session 裡 Bash 指令只要提到 `telegram-bridge` 或 `.claude/settings` 就會被拒（例如 `git add .claude/settings.json`、`cat .claude/settings.json`）。遇到時請使用者改在終端機做，不要想辦法繞過。

## 指令對照

以下是終端機 session 的用法。

| 使用者想做的事 | 指令 |
|---|---|
| 看狀態、版本、最近 log | `status`（bot 版本落後 plugin 時會印 `[WARN] plugin 要求 X、已安裝 Y` 與升級指令） |
| 立刻把 bot 升級到 plugin 要求的版本 | `install`（**bot 會重啟**，進行中的 Telegram 請求會中斷；共用機先確認沒有人在用） |
| 看更多 log／查為什麼沒回應 | `logs 100` |
| 全面健檢 | `doctor` |
| 啟動／停止／重啟 | `start`／`stop`／`restart` |
| 檢查設定 | `check` |
| 修改白名單 | `set ALLOWED_USERS <id,id>`（**整份取代**：先用 `check` 看目前名單，合併後再寫入） |
| 更換專案目錄 | `set APPROVED_DIRECTORY <絕對路徑>` |
| 開關 Telegram 允許／拒絕確認 | `set INTERACTIVE_TOOL_APPROVAL true\|false` |
| 哪些工具要確認 | `set INTERACTIVE_TOOL_APPROVAL_TOOLS Bash,Write,Edit` |
| 更換 bot token | 請使用者在自己的終端機執行 `~/.team-telegram-bridge/ctl/bot-ctl.sh set-token` |
| 開機（登入）自動啟動 | `autostart on`／`autostart off`（僅 systemd 模式；`start` 預設會開啟，使用者 `off` 過就不再自動開） |
| 移除程式（保留設定） | `uninstall` |
| 全部刪除 | `uninstall --purge`（**先向使用者確認**，會刪掉 .env 與資料庫） |

`set` 修改後需要 `restart` 才會生效。修改白名單或目錄前，先跟使用者確認內容。

## 升級

**全自動，使用者不用做任何事。** plugin 更新生效後（Claude Code 拉到更新後，下一個 session 起），SessionStart hook（`hooks/session-start.sh` → `bot-ctl.sh auto-upgrade`）會：

1. 更新 `ctl/` 的入口與備用副本
2. 補開自動啟動（使用者 `autostart off` 過則不動）
3. bot 版本（`BOT_REF`）有變時，在背景升級並重啟，log 在 `~/.team-telegram-bridge/logs/upgrade.log`。若該 session 是 bot 自己叫出的 claude，不會重啟（會殺掉正在處理的請求），留待下次終端機 session。

`/reload-plugins` 不會觸發這個 hook。plugin 更新後不想等新 session，直接執行 `install`；不確定有沒有落差就看 `status`。

已存在的 `.env` 不會被覆蓋。背景升級失敗時，下次 session 會再試；要立刻看錯誤可手動執行 `/telegram-bridge-setup`。

從 `team-1.8.0.1`／`team-1.8.0.2` 升級上來時，會刪除一次 `bot.log` 與 `bot.log.1`：那兩版會把 bot token 寫進 log。之後的版本不會寫入，log 權限固定為 600。

## bot 讀取的 Claude 設定

bot 裡的 Claude 會讀這台機器的 user 層級（`~/.claude` 的 `CLAUDE.md`、skills、plugins、`settings.json`）與專案目錄自己的 `.claude/`。使用者問「為什麼 Telegram 上用不到某個 skill／plugin」時，先確認它是裝在 user 層級（全域）或該專案目錄。skill 本文與 MCP 工具可以用，但 skill 附帶的腳本／參考檔在 `~/.claude` 底下、`APPROVED_DIRECTORY` 之外，目錄邊界檢查不會因此放行。

user 層級的設定**不會**放寬 bot 的限制，這是刻意的，不要試著繞過：

- `settings.json` 的 `permissions.allow` 規則不生效：該跳「允許／拒絕」的照跳，目錄邊界檢查也照做。
- `permissions.defaultMode`（`acceptEdits`、`bypassPermissions` 等）不生效。
- 設了 `permissions.additionalDirectories` 時，所有 Bash 都會跳確認（含平常不用確認的 `ls`、`git status`）。
- MCP 工具（plugin 帶進來的 MCP server 與 claude.ai 連接器）每次呼叫都要在 Telegram 按允許，不受 `INTERACTIVE_TOOL_APPROVAL_TOOLS` 影響；關掉 `INTERACTIVE_TOOL_APPROVAL` 才不會問。
- Claude 不能讀寫 `~/.claude/settings.json`（bot 會載入它，被改寫等於可以植入 hook）。

## 安全規則（不可違反）

- **不要**開啟 `DISABLE_TOOL_VALIDATION`、`DISABLE_SECURITY_PATTERNS`、`DEBUG`、`DEVELOPMENT_MODE`，也不要把 `ENVIRONMENT` 改成 production 以外的值。使用者要求時，說明風險並拒絕；`check` 也會擋下。
- **不要**把 `APPROVED_DIRECTORY` 設成家目錄、根目錄、`~/.ssh`、`~/.claude`。
- **不要**用 `cat` 顯示整份 `.env`，裡面有 token。要看設定用 `check`（token 會遮蔽）。
- **不要**直接 `cat`／`tail` `logs/bot.log`，一律用 `logs` 或 `status`（輸出時會再遮一次 token）。尚未升級的舊版 bot，log 裡有明文 token。
- **不要**要求使用者把 token 貼到對話裡。
- **不要**直接編輯 systemd unit 或 `.env` 的安全相關欄位；一律透過 `bot-ctl.sh`。
- 只支援 Linux／WSL2。使用者在 Windows 上要求安裝時，說明 PowerShell 工具會繞過目錄限制，請他改用 WSL。

## 常見問題

| 症狀 | 處理 |
|---|---|
| bot 完全沒回應 | `status` → 未執行就 `start`；執行中就看 `logs 100` |
| plugin 更新了但 bot 行為沒變 | `status` 看有沒有 `[WARN] plugin 要求 X、已安裝 Y`；有就 `install`，或開一個新的終端機 session 讓它自動升級 |
| log 出現 `Unauthorized` / `InvalidToken` | token 錯誤或已撤銷，請使用者重新 `set-token` 後 `restart` |
| 回覆「You are not authorized」 | 對方的 ID 不在 `ALLOWED_USERS` |
| 回覆費用或頻率超限 | production 固定限制：每人每日 $5、單次請求 $2、每分鐘 5 次，只能等待重置 |
| Claude 說無法存取某路徑 | 該路徑在 `APPROVED_DIRECTORY` 之外，這是預期行為 |
| 在 Telegram 上要求改白名單／重啟 bot／改 Claude 設定檔被拒絕 | 預期行為，見「從 Telegram 進來的 session」；請工程師在終端機處理，`logs/guard.log` 有被擋下的紀錄 |
| user 層級設了 allow 規則，Telegram 還是跳確認 | 預期行為，見「bot 讀取的 Claude 設定」 |
| 用 Asana 等 MCP 工具每次都跳確認 | 預期行為，MCP 工具一律要確認，見「bot 讀取的 Claude 設定」 |
| 連 `ls`、`git status` 都要按允許 | `~/.claude/settings.json` 設了 `permissions.additionalDirectories`，見「bot 讀取的 Claude 設定」 |
| WSL 關掉終端機後 bot 停了 | WSL 閒置自動關機；systemd 模式有自動啟動，重新開啟 WSL 即自動執行（`status` 看「自動啟動：enabled」，不是就 `autostart on`）；看門狗模式要重新 `start` |
