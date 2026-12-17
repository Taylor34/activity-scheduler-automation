# Asana 附件處理指南

處理 Asana Task 附件的詳細步驟與注意事項。

## Asana 附件下載

### 步驟

1. **取得附件資訊** — 從 Task 中取得附件的 `download_url`
2. **重新請求 URL** — 下載前先請求最新的 `download_url`（S3 連結僅 30 分鐘有效）
3. **下載檔案** — 使用 `curl -o` 下載到 `.local/` 目錄
4. **驗證檔案** — 檢查檔案是否完整，若損壞則刪除重新下載

### 下載指令範例

```bash
# 下載附件（下載圖片本身，不是 HTML）
curl -o .local/filename.png "download_url"
```

> **跨平台注意**：此 `curl` 命令必須透過 **Bash 工具** 執行。
> - **macOS / Linux**：原生 curl，直接可用。
> - **Windows**：Bash 工具走 Git Bash 內建的真 curl。**切勿在 PowerShell 執行**——PowerShell 的 `curl` 是 `Invoke-WebRequest` 別名，`-o` 參數語意不同會失敗。
>
> 若必須在 Windows PowerShell 手動下載，改用真 curl（`curl.exe -o .local\filename.png "download_url"`）或原生 cmdlet（`Invoke-WebRequest -Uri "download_url" -OutFile .local\filename.png`）。

### 常見錯誤

| 問題 | 原因 | 解決方式 |
|-----|------|---------|
| 下載到 HTML 檔案 | URL 過期或錯誤 | 重新請求最新 download_url |
| 檔案大小為 0 | 下載中斷 | 刪除後重新下載 |
| API 400 錯誤 | 用程式碼方式讀取圖片 | 圖片檔案應直接檢視，不要用讀取程式碼的方式處理 |

## Google Drive 檔案處理

### 步驟

1. **判斷檔案類型** — 檢查是 Google Doc、試算表或其他類型
2. **下載為對應格式**：
   - Google Doc → 下載為 `.docx`
   - Google 試算表 → 下載為 `.xlsx`
3. **使用 Python MCP Server 讀取** — 透過 python-tools MCP Server 解讀 docx/xlsx 內容

## 檔案類型處理規則

| 檔案類型 | 處理方式 |
|---------|---------|
| `.png` / `.jpg` / `.gif` | 用 Read 工具直接檢視 |
| `.pdf` | 可用 Python 套件解析 |
| `.docx` / `.xlsx` | 用 Python MCP Server 讀取 |
| `.txt` / `.md` | 直接讀取內容 |

## 清理規則

任務完成並經用戶確認後，刪除 `.local/` 目錄中的所有下載檔案。
