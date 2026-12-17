---
name: python-mcp-install
description: "Python MCP Server（python-mcp plugin）的安裝、工具總覽、使用限制與更新流程。當使用者問 python-mcp 怎麼裝或怎麼用、MCP 連不上或起不來、想知道有哪些 Python/Excel/Word 工具、read_excel 回 oversized、或改了 server.py 要更新 plugin 時觸發。例如「python-mcp 怎麼安裝」「python mcp 起不來」「有哪些 Excel 工具可以用」「read_excel 說檔案太大怎麼辦」「更新 python-mcp 之後要做什麼」。含自動安裝機制（plugin 自帶 uv）、Excel/Word 處理的 token 上限注意事項與 Python 2.x fallback 說明。"
---

# Python MCP Server 安裝指南

## 概述

Python MCP Server 提供 Python 程式碼執行、Excel/Word 文件處理、語法分析等功能。安裝即用，不需預裝 uv 或 Python：plugin 自帶安裝機制，見下節。

## 安裝與啟動（全自動）

### 自動安裝機制

plugin 不依賴系統 PATH 上的 uv，而是自己帶一份：

| 項目 | 位置 / 行為 |
|------|------------|
| uv 執行檔 | `~/.claude/team-uv/bin/uv`（Claude Code 設定目錄下的 `team-uv/`，**所有 Team plugin 共用一份**；hook 由 `${CLAUDE_PLUGIN_DATA}` 往上三層推得位置，不依賴 HOME。跨 plugin 版本保留，解除安裝 plugin 不會刪除，要清就整個目錄刪掉） |
| 安裝方式 | MCP 啟動器 `hooks/launch.sh` 發現還沒就緒時，在背景跑 `hooks/ensure-uv.sh`，用官方安裝器的 `UV_UNMANAGED_INSTALL` 裝進上述目錄，不動 PATH、不寫 shell rc；多個 plugin 同時安裝時以鎖互斥，只下載一次 |
| 啟動方式 | `.mcp.json` 透過 git 別名叫起 `hooks/launch.sh`（uv 還沒裝時，Windows 與 WSL 都保證有的只有 git）。就緒時它直接 exec 共用的 uv 跑 server.py；未就緒時它先代替 server 回應 Claude Code（工具清單暫時為空），裝好後把真正的 server 接上並送 `tools/list_changed`，工具就出現在同一個對話裡。不依賴 PATH 或 shell rc |
| Python 與相依 | hook 用 `uv sync --script server.py` 預先建好（依 server.py 開頭的 inline metadata），存於 uv 全域快取；plugin 更新後會自動為新版本重新預熱 |

### 首次安裝流程

1. 安裝 plugin 後啟動 Claude Code（裝 plugin 本來就要重開一次，之後都不用）。
2. MCP 啟動時 `hooks/launch.sh` 發現還沒就緒：先代替 server 回應 Claude Code，並在背景下載 uv、建好 Python 環境，約 1–2 分鐘、需網路。SessionStart hook 會在對話裡提醒「工具稍後會自動出現」。
3. 裝好的那一刻，啟動器把真正的 server 接上並通知 Claude Code 更新工具清單，**不用重開**。之後每次啟動都直接連上。

> protobuftester-mcp 用的是同一份 uv，先裝好哪一個都行。

## 可用工具

### Python 執行工具

| 工具名稱 | 說明 |
|---------|------|
| `python_execute` | 執行 Python 檔案或程式碼（支援 auto/file/code 模式） |
| `python_eval` | 快速評估 Python 表達式（適合簡單計算） |
| `python_analyze` | 分析 Python 檔案結構（函數、類別、import） |
| `python_check_syntax` | 檢查 Python 程式碼語法 |
| `python_info` | 顯示 Python 環境資訊 |
| `list_python_files` | 列出指定目錄下的 Python 檔案 |

### Word 文件工具

| 工具名稱 | 說明 |
|---------|------|
| `read_word_document` | 讀取 Word 文件內容（含段落和表格） |
| `extract_word_text` | 提取 Word 文件純文字（精簡版） |
| `analyze_word_document` | 分析 Word 文件結構 |
| `list_word_images` | 列出 Word 文件中的圖片資訊 |
| `get_word_images_info` | 獲取 Word 圖片詳細資訊（含 base64） |

### Excel 文件工具

| 工具名稱 | 說明 |
|---------|------|
| `read_excel` | 讀取 Excel 檔案內容 |
| `extract_excel_data` | 提取 Excel 純資料文字（精簡版） |
| `analyze_excel` | 分析 Excel 檔案結構 |
| `list_excel_sheets` | 列出 Excel 工作表資訊 |
| `create_excel` | 建立新 Excel（支援 CSV/JSON/List，返回 base64） |
| `write_excel_data` | 寫入資料到工作表（返回 base64） |
| `modify_excel` | 修改現有 Excel（返回 base64） |

## 使用限制與最佳實踐

### read_excel 大小保護

`read_excel` 對預估回傳 > 500KB 的查詢會回傳 `oversized=true` 並附 `suggested_action`（MCP transport token 上限約 800-900KB，500KB 為留 buffer 的安全值）。**不要**對 oversized 結果進行 chunk 讀取——應改用 `python_execute` 自行處理：

```python
from openpyxl import load_workbook
from collections import Counter

wb = load_workbook(r"C:\path\to\file.xlsx", read_only=True, data_only=True)
ws = wb.active
header = None
cnt = Counter()
for i, row in enumerate(ws.iter_rows(values_only=True)):
    if i == 0:
        header = list(row)
        continue
    # 自行處理每列
wb.close()
```

性能參考：5800 列 × 21 欄 xlsx 用上述寫法處理時間約 1.1 秒。

### read_excel 回傳格式

`read_excel` 預設使用 `format="compact"`：
- **compact**：`{"columns": [...], "rows": [[...], [...]]}`（list-of-lists，欄名只出現一次，省 30-50% 大小）
- **records**：`[{col1: val1, col2: val2, ...}, ...]`（舊格式，向下相容）

### 路徑用法

- 直接傳 Windows 絕對路徑（如 `C:\Users\...`）
- **不要**使用 Docker 容器路徑（`/app/projects/...`）——server 直接運行於 host 檔案系統

### 各工具回傳大小參考

| 工具 | 大小特性 |
|------|---------|
| `list_excel_sheets`、`analyze_excel` | 摘要文字，瞬間返回 |
| `read_excel` | 受 oversized 保護，> 500KB 不返回 data |
| `extract_excel_data` | 受 `max_length` 截斷，預設 5000 字元 |
| `create_excel`、`write_excel_data`、`modify_excel` | 回傳 base64，視檔案大小 |
| `python_execute` | 受 `max_output` 控制（預設 500 行） |

## Python 2.x 自動 Fallback

當 `python_execute` 執行程式碼遇到 `SyntaxError` 時，Server 會自動偵測是否為 Python 2.x 語法（如 `print "hello"`、`except Exception, e:` 等），若偵測到則自動搜尋本地 Python 2.x 直譯器執行。

**偵測的 Python 2.x 語法特徵：**
- `print "hello"` — 無括號的 print 語句
- `except Exception, e:` — 舊式 except 語法
- `raise Exception, "msg"` — 舊式 raise 語法
- `<>` — 不等於運算子

**前提：** 本地需安裝 Python 2.x 並在 PATH 中可找到（搜尋順序：python2、python2.8、python2.7、python）。

## Plugin 更新流程

當 server.py 或其他 plugin 檔案有修改時，需依序執行以下步驟：

1. **修改原始碼** — 在 `plugins/python-mcp/` 目錄下進行修改
2. **更新版本號** — 同步更新 `plugin.json` 及 `marketplace.json` 的版本號
3. **更新 cache** — 執行 `/plugin` 將新版本同步至本地 cache
4. **重啟 MCP Server** — 執行 `/mcp` 停用再重新啟用 python-mcp server（或重啟 Claude Code session）。更新後第一次啟動，啟動器會先代答、在背景為新版本重新預熱（通常數秒），再自動接上

> **注意：** 第 4 步是關鍵。plugin 更新後若未重啟 MCP server，運行中的 server 進程仍會使用舊版程式碼，可能導致工具呼叫卡住或行為異常。

## 故障排除

### MCP 顯示未連線
依序檢查：
1. **剛裝好 plugin 或剛更新**：`/mcp` 會顯示已連線但工具暫時是空的，等 1–2 分鐘工具會自動出現（見「首次安裝流程」）。
2. **共用的 uv 有沒有裝好**：看 `~/.claude/team-uv/bin/` 是否有 `uv`（Windows 為 `uv.exe`）。沒有代表 hook 沒跑或下載失敗，多半是網路或代理；重啟再試，或手動執行：
   - Windows（PowerShell）：`$env:UV_UNMANAGED_INSTALL='<上述 bin 目錄>'; irm https://astral.sh/uv/install.ps1 | iex`
   - WSL / Linux：`curl -LsSf https://astral.sh/uv/install.sh | env UV_UNMANAGED_INSTALL='<上述 bin 目錄>' sh`
3. **顯示未連線**：代表啟動器本身沒起來。確認 `git` 在 PATH 上（`.mcp.json` 靠 git 叫起啟動器），並看 `/mcp` 裡 python-mcp 的錯誤訊息。Claude Code 對連線失敗的 MCP 有 15 分鐘快取，修好後到 `/mcp` 對 python-mcp 選 reconnect。
4. **手動測試啟動**：`<bin 目錄>/uv run --script <plugin 目錄>/server.py`，看 stderr 有無錯誤。plugin 目錄在 `~/.claude/plugins/cache/<marketplace>/python-mcp/<版本>/`。
5. **Claude Code 太舊**：hook 會回報「不支援 `${CLAUDE_PLUGIN_DATA}`」，請更新 Claude Code。

### 首次啟動慢
首次需下載 uv（約 40MB）、Python 與相依套件，約 1–2 分鐘為正常現象。後續使用快取，秒級完成。

### Python 版本問題
uv 會依 server.py 的 `requires-python` 自動挑選或下載 Python，無需手動安裝。如遇問題可用 plugin 自帶的 uv 檢查：
```bash
<bin 目錄>/uv python list
<bin 目錄>/uv python install 3.12
```
