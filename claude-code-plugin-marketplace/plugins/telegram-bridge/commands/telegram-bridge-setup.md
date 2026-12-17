---
description: 一次性安裝並設定 telegram-bridge（安裝 bot、產生安全的 .env、寫入 token、啟動），每台 Linux／WSL 機器各跑一次
---

# telegram-bridge 一次性設定

為這台機器安裝 claude-code-telegram bot，讓使用者能從 Telegram 遠端操作 Claude Code。

## 設計前提（先讀）

- **只支援 Linux（含 WSL2）。** Windows 上 Claude Code 的 PowerShell 工具不受 bot 的目錄邊界檢查。`bot-ctl.sh` 在非 Linux 會直接拒絕；遇到時照實告訴使用者改到 WSL 或 Linux，**不要**嘗試繞過。
- **只能在終端機的 session 執行。** 這個 session 若是 Telegram bot 叫出的（session 開始時有「telegram-bridge：這個 session 是 Telegram bot 叫出的」），不要執行任何步驟：`bot-ctl.sh` 與 PreToolUse hook 都會拒絕。告訴使用者安裝與設定要請工程師在這台機器的終端機處理。
- **所有東西都經由 `bot-ctl.sh`。** 它負責安裝、產生 `.env`、檢查安全規則、啟停。不要自己手寫 `.env`、不要直接呼叫 `uv tool install`、不要改 systemd unit。
- **狀態放在 `~/.team-telegram-bridge/`**，不在 plugin cache，plugin 升級不會影響設定與資料庫。
- **本指令只需首次安裝跑一次。** 之後 plugin 更新由 SessionStart hook 自動套用（同步腳本、補開自動啟動、背景升級 bot），使用者不用再跑。
- **bot token 是機密。** 不要要求使用者把 token 貼到對話裡。請使用者在**自己的終端機**執行 `set-token`（輸入時不會顯示）。使用者如果已經主動貼在對話裡，就用 stdin 寫入（見步驟 5），並建議他之後到 BotFather 換一組 token。
- **絕不**幫使用者開啟 `DISABLE_TOOL_VALIDATION`、`DISABLE_SECURITY_PATTERNS`，或把 `APPROVED_DIRECTORY` 設成家目錄或根目錄。

本指令中的 `${CLAUDE_PLUGIN_ROOT}` 與 `${CLAUDE_PLUGIN_DATA}` 會由 Claude Code 展開成實際路徑，直接照抄進 Bash 指令即可。以下用 `CTL` 代表：

```bash
CLAUDE_PLUGIN_DATA="${CLAUDE_PLUGIN_DATA}" bash "${CLAUDE_PLUGIN_ROOT}/scripts/bot-ctl.sh"
```

## 步驟

### 1. 檢查環境

```bash
CLAUDE_PLUGIN_DATA="${CLAUDE_PLUGIN_DATA}" bash "${CLAUDE_PLUGIN_ROOT}/scripts/bot-ctl.sh" doctor
```

- 不是 Linux → 停止，說明原因。
- `GitLab 存取` 失敗 → 請使用者確認 SSH key 已加入團隊 GitLab，並在終端機手動執行一次 `ssh git@git.example.com` 接受主機金鑰，然後重跑本步驟。
- `claude CLI` 失敗 → 請使用者先在這台機器（WSL 的話是 WSL 裡面）安裝並登入 Claude Code。Windows 版的 `claude`（`/mnt/c/...`）不能用。
- 沒有 systemd 只是警告，可以繼續（會改用背景看門狗）。WSL 使用者可以順便告知：在 `/etc/wsl.conf` 加 `[boot]` `systemd=true` 後 `wsl --shutdown` 重開，就能用 systemd。

### 2. 安裝 bot

```bash
CLAUDE_PLUGIN_DATA="${CLAUDE_PLUGIN_DATA}" bash "${CLAUDE_PLUGIN_ROOT}/scripts/bot-ctl.sh" install
```

首次會下載 uv（若尚未安裝）、Python 與相依套件，約 1–3 分鐘。失敗就把錯誤訊息轉述給使用者，不要改用其他安裝方式。

### 3. 收集設定

`.env` 已存在（doctor 顯示「.env 檢查通過」或「尚未通過檢查」）時，**跳過步驟 3、4**，直接到步驟 5 或 6，不要覆蓋既有設定。

向使用者詢問以下三項（可用 AskUserQuestion，但 ID 與路徑讓使用者自由輸入）：

1. **bot 帳號**：在 Telegram 找 @BotFather 用 `/newbot` 建立 bot，取得帳號（例如 `my_team_claude_bot`，不含 `@`）與 token。token 這一步先不要貼。
2. **允許使用的 Telegram 數字 ID**：可對 @userinfobot 傳任意訊息取得。多人用逗號分隔。這是唯一的存取控制，只放信任的人。
3. **開放給 Claude 的專案目錄**：bot 裡的 Claude 只能讀寫這個目錄底下的檔案。建議 `~/projects` 之類的專屬目錄；不可是家目錄、根目錄、`~/.ssh`、`~/.claude`。WSL 使用者建議用 WSL 內的路徑，不要用 `/mnt/c/...`。目錄不存在時，問使用者要不要建立。

### 4. 產生 .env

```bash
CLAUDE_PLUGIN_DATA="${CLAUDE_PLUGIN_DATA}" bash "${CLAUDE_PLUGIN_ROOT}/scripts/bot-ctl.sh" init-env \
  --username <bot 帳號> --allowed-users <id,id> --approved-dir <絕對路徑>
```

`.env` 會套用安全預設值（`ENVIRONMENT=production`、Bash/Write/Edit 需在 Telegram 按允許、關閉語音與 webhook）。

### 5. 寫入 bot token

請使用者**另外開一個終端機視窗**執行（輸入不會顯示）：

```
~/.team-telegram-bridge/ctl/bot-ctl.sh set-token
```

**不要**建議用 `!` 前綴在 Claude Code 裡執行：`!` 沒有互動式輸入，`read` 會讀到空字串，指令會因格式錯誤失敗。

使用者完成後，執行步驟 6。

若使用者已經把 token 貼在對話裡，改用 stdin 寫入（不要放在指令列參數）：

```bash
CLAUDE_PLUGIN_DATA="${CLAUDE_PLUGIN_DATA}" bash "${CLAUDE_PLUGIN_ROOT}/scripts/bot-ctl.sh" set-token <<'EOF'
<token>
EOF
```

### 6. 檢查並啟動

```bash
CLAUDE_PLUGIN_DATA="${CLAUDE_PLUGIN_DATA}" bash "${CLAUDE_PLUGIN_ROOT}/scripts/bot-ctl.sh" start
```

`start` 會先跑 `check`，未通過就不啟動；把 `[FAIL]` 項目轉述給使用者並協助修正（用 `set`）。啟動失敗時看 `logs 80`。常見原因：token 錯誤（`Unauthorized`）、`claude` CLI 未登入。

### 7. 完成

告訴使用者：

- 到 Telegram 對 bot 傳 `/start`，再傳一句話測試。Claude 要執行 Bash、寫檔、改檔或呼叫 MCP 工具時，Telegram 會跳出「允許／拒絕」按鈕。
- bot 裡的 Claude 會讀這台機器 user 層級（`~/.claude`）的 `CLAUDE.md`、skills 與 plugins，全域安裝的 plugin 從 Telegram 也能用；user 層級的 allow 規則不會讓它跳過確認。
- 目前套用 production 限制：每人每日 $5、單次請求 $2、每分鐘 5 次。這是 bot 的固定設定，無法用 `.env` 調整。
- 之後可以在終端機的 Claude Code 用自然說法管理（「telegram bot 狀態」「停掉 telegram bot」「把某人加進 telegram bot 白名單」），或直接用 `~/.team-telegram-bridge/ctl/bot-ctl.sh`。
- 從 Telegram 不能管理 bot 自己：白名單、token、設定、啟停、升級都會被擋下，只能查 `status`。
- 自動啟動：systemd 模式下 `start` 已自動開啟，重開機或 WSL 重啟後 bot 會自己起來；不要的話用 `bot-ctl.sh autostart off`。背景看門狗模式（沒有 systemd）沒有自動啟動，每次要手動 `start`。
- WSL：所有終端機都關閉後，WSL 可能自動關機，bot 會跟著停止。
