---
description: 設定 Asana MCP OAuth 憑證（每台機器一次性）
argument-hint: <client_secret>
---

# Asana OAuth 初始化

本指令用於設定 asana-tools plugin 對應的 Asana V2 MCP server，將 OAuth 憑證寫入 Claude Code 使用者層級設定。

## 任務

`$ARGUMENTS` 是使用者從密碼管理員複製貼入的 client_secret。

### 步驟 1：驗證輸入

若 `$ARGUMENTS` 為空字串，輸出用法說明後**停止**：

> **用法**：`/asana-oauth-init <client_secret>`
>
> Secret 請從團隊密碼管理員「團隊 Asana MCP - Client Secret」取得。

### 步驟 2：執行註冊

使用 **Bash 工具** 執行下列命令，將 `<secret>` 替換為 `$ARGUMENTS` 的實際值，並用**單引號**包住避免 shell 解析特殊字元：

```bash
MCP_CLIENT_SECRET='<secret>' claude mcp add --scope user --transport http \
  --client-id <ASANA_CLIENT_ID> \
  --client-secret \
  --callback-port 53682 \
  asana https://mcp.asana.com/v2/mcp
```

> `--scope user` 將 server 註冊到使用者層級設定，所有 project 都可使用（非僅當前目錄）。

若 secret 內含單引號，改用雙引號並對內部的 `$`、`` ` ``、`"`、`\` 進行轉義。

#### 跨平台執行說明

上方命令為 **POSIX shell（bash）語法**——使用 inline 環境變數前綴（`VAR='...' command`）與行尾 `\` 續行，**不可直接貼到 PowerShell 或 cmd.exe**。

| 平台 | 執行方式 |
|------|---------|
| **macOS / Linux** | 原生 bash，Bash 工具直接可用 |
| **Windows** | Claude Code 的 Bash 工具透過 **Git Bash（MSYS2）** 執行，需先安裝 [Git for Windows](https://git-scm.com/download/win)。若要手動在終端機執行，請開 **Git Bash**，勿用 PowerShell/cmd |

**Windows PowerShell 手動執行版本**（環境變數語法不同、移除續行符，需寫成單行）：

```powershell
$env:MCP_CLIENT_SECRET='<secret>'; claude mcp add --scope user --transport http --client-id <ASANA_CLIENT_ID> --client-secret --callback-port 53682 asana https://mcp.asana.com/v2/mcp
```

### 步驟 3：回報結果

- **成功**：告知使用者
  > ✅ Asana MCP server 已註冊為 `asana`（user scope，全 project 通用）。
  >
  > ⚠️ **必須完整重啟 Claude Code** 才能讓當前 session 載入新的 user-level MCP server。
  > `/reload-plugins` 只刷新 plugin MCP，**不會刷新** user-scope 設定。
  >
  > **下一步**：
  > 1. **完整關閉並重新啟動 Claude Code**
  > 2. 啟動後執行 `/mcp` → 找到 `asana` → 點 **Authenticate**
  > 3. 瀏覽器自動開啟 Asana 授權頁，用 `team.ai-bot` 登入 → 點「同意」
  > 4. 跳轉回 `localhost:53682/callback` 顯示授權成功
  > 5. 完成後 plugin 內的 skill / agent 即可使用 Asana 工具

- **失敗**：分析錯誤訊息回報根因，常見原因：
  - `already exists` → 已註冊過，告知使用者可直接執行 `/mcp` 授權；若要重設，先 `claude mcp remove asana`
  - `command not found: claude` → claude CLI 不在 PATH，請檢查 Claude Code 安裝
  - `bash: command not found` / Bash 工具無法啟動（**Windows**）→ 未安裝 Git for Windows，請先安裝後完整重啟 Claude Code
  - `EADDRINUSE` / `port 53682` → callback port 被佔用，需協調更換 port（同時要在 Asana developer console 加對應 redirect URL）
  - 其它 → 直接顯示原始錯誤訊息給使用者

## 規範

- **執行成功後不要回顯 secret 內容**（即使是部分遮罩也不要）
- Client ID `<ASANA_CLIENT_ID>` 與 callback port `53682` 是 plugin 預設值，對應 Asana developer console 中「團隊 Asana tool MCP」app 的設定，**請勿更動**
- 本指令每台機器執行一次即可。Secret 進入系統 keychain 後，後續啟動 Claude Code 不需重跑
