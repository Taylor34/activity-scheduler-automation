---
description: 一次性設定 protobuftester MCP（選安裝位置、clone、選要連的 server、暖快取），每台機器/WSL 各跑一次，跑完不用重開
argument-hint: [protobuftester 目錄，選填]
---

# protobuftester MCP 一次性設定

為 `protobuftester-mcp` plugin 準備本機環境。**目標是跑完這一次就能直接連線測試，不用重開 Claude Code**，也不該讓使用者事後還要自己改 shell 設定或 plugin cache。

`$ARGUMENTS`（選填）＝要放 protobuftester 的目錄；留空則依步驟 2 詢問。

## 設計前提（先讀，這決定了下面每一步為什麼這樣做）

- **uv 由 plugin 自帶，不碰 PATH、不寫 shell rc。** MCP 是由 `hooks/launch.sh`（接線員）啟動，它用的是 Claude Code 設定目錄下的 `team-uv/bin/uv`（預設 `~/.claude/team-uv/bin/uv`，**整個 marketplace 共用一份**）；缺的話它會在背景用 `hooks/ensure-uv.sh`（官方安裝器的 `UV_UNMANAGED_INSTALL`）補裝。本指令只確認它在，缺就呼叫同一支腳本補裝。**不要**裝系統 uv、改 `~/.bashrc`、symlink 進 `/usr/local/bin`——那些都不再需要，也正是過去「setup 報成功、實際卻連不上」的來源。
- **MCP 要「讀到」的設定（安裝位置、server_url）一律寫檔，不靠環境變數或 shell rc。** MCP server 由 Claude Code 以非互動情境啟動、不 source 任何 rc，你在本指令裡 `export` 的變數也進不到它。所以寫 `~/.protobuftester-home` 與 `<安裝位置>/.pbt_local.json`（步驟 4、5）。
- **跑完不用重開。** 接線員從 session 一開始就已回應 Claude Code（工具清單暫時為空），每秒重新檢查「uv、checkout、就緒標記」；本指令在步驟 6 寫下就緒標記的那一刻，它就會把真正的 server 接上，工具直接出現在這個對話裡。
- **絕不要**叫使用者去改 plugin cache 的 `.mcp.json`（改版即被覆蓋）。

本指令中的 `${CLAUDE_PLUGIN_DATA}` 與 `${CLAUDE_PLUGIN_ROOT}` 會由 Claude Code 展開成實際路徑，直接照抄進 Bash 指令即可。

## 步驟

### 1. 偵測環境，確認 Team plugin 共用的 uv 已就緒

用 **Bash 工具**執行：

```bash
uname -a 2>/dev/null || echo "windows"
UV="${CLAUDE_PLUGIN_DATA}/../../../team-uv/bin/uv"; [ -x "$UV" ] || UV="$UV.exe"
"$UV" --version 2>&1 || echo "UV_MISSING"
```

依 `uname` 判斷是 **WSL/Linux**（有 Linux 字樣）還是 **Windows**（Git Bash / 無 uname）。

若顯示 `UV_MISSING`，用 plugin 自己的安裝腳本補裝（只裝 uv、不動 PATH；此時還沒有 checkout，所以它不會暖快取，那是步驟 6 的事）：

```bash
sh "${CLAUDE_PLUGIN_ROOT}/hooks/ensure-uv.sh" "${CLAUDE_PLUGIN_DATA}" "${CLAUDE_PLUGIN_ROOT}"
UV="${CLAUDE_PLUGIN_DATA}/../../../team-uv/bin/uv"; [ -x "$UV" ] || UV="$UV.exe"
"$UV" --version || echo "UV_STILL_MISSING"
```

若仍 `UV_STILL_MISSING`：多半是網路或代理擋住 `astral.sh`。回報錯誤並停止，不要嘗試繞過。後續步驟一律用 `"$UV"`，不要用裸 `uv`。

### 2. 決定安裝位置（**一定要問使用者，不可自行決定**）

**本指令的預設行為是「clone 一份到本機」**，不是去沿用別處已經存在的 checkout。

依序：
1. 若 `$ARGUMENTS` 有給目錄 → 用它（使用者已明示位置）。
2. 否則**一定要用 AskUserQuestion 問使用者「要 clone 到哪」**，預設選項給 `~/.protobuftester`（跨 Windows/WSL 皆同）。

**嚴禁下列行為**：

- ❌ **自己去搜尋別處的 checkout**（例如 `/mnt/c/...`、其他磁碟、proja 專案旁邊）然後「不用 clone，直接指過去」。**即使找到了也不可以自作主張**——那是使用者的決定，不是你的。
- ❌ 沒問就用預設路徑。
- ❌ 把「偵測到既有 checkout」當成跳過詢問的理由。

若你確實發現別處有 checkout，**只能當成選項之一列給使用者選**：指向共用的開發 checkout 時，GUI 與 MCP 會共用同一份設定（`.pbt_local.json`）。除非使用者明確選擇，否則一律 clone 新的一份。（註：proto 來源是另外用 `set_proto_source` 指到各專案的 proto 目錄，本工具只讀取、不會寫入或覆寫那些目錄。）

```bash
TARGET="<上面決定的目錄>"
[ -f "$TARGET/mcp_server.py" ] && echo "EXISTS" || echo "NEED_CLONE"
```

### 3. 若需要則 clone

若上一步為 `NEED_CLONE`：

```bash
git clone --branch Dev ssh://git@git.example.com/team/protobuftester.git "$TARGET"
```

- **MCP 程式在 `Dev` 分支**（若團隊改放別的分支，改 `--branch`）。
- **clone 失敗多半是認證問題**（乾淨環境沒有 SSH key／PAT）。此時停下來告訴使用者要先備妥團隊 GitLab 存取權（SSH key，或改用 HTTPS+PAT），不要嘗試繞過。

### 4. 記住安裝位置（**寫檔，不寫 shell rc**）

讓 `bootstrap.py` 與 hook 在任何啟動情境都找得到——寫入位置設定檔。**Windows 要寫成 Python 讀得懂的 `C:/...` 形式**，Git Bash 的 `/c/...` 形式 bootstrap 認不得：

```bash
case "$(uname -s 2>/dev/null)" in MINGW*|MSYS*|CYGWIN*) TARGET=$(cygpath -m "$TARGET");; esac
printf '%s\n' "$TARGET" > "$HOME/.protobuftester-home"
cat "$HOME/.protobuftester-home"
```

> 為什麼不用 `setx` / `~/.bashrc`：那正是「登入 shell 不 source rc」會失效的路徑。`bootstrap.py` 的解析順序是 `PROTOBUFTESTER_HOME` ＞ `~/.protobuftester-home` ＞ 預設 `~/.protobuftester`，寫檔最可靠。環境變數仍可用於臨時覆寫。

### 5. 詢問要連哪個 server（**一定要問**）並記住

**用 AskUserQuestion 問使用者要連哪個伺服器**，選項：

- **遠端測試機**：`http://203.0.113.20:18090`（protobuftester 內建預設）
- **本地開發 server**：`http://127.0.0.1:8090`
- **自訂**：請他給完整位址（如 `http://192.168.x.x:8090`）

把答案寫進 `$TARGET/.pbt_local.json` 的 `server_url`（此檔每機獨立、不進版控，與 proto 來源共用同一份）：

```bash
"$UV" run --no-project python - "$TARGET" "<使用者選的 URL>" <<'PYEOF'
import json, os, sys
target, url = sys.argv[1], sys.argv[2]
url = url.strip().rstrip("/")
if url and "://" not in url:
    url = "http://" + url
p = os.path.join(target, ".pbt_local.json")
try:
    with open(p, encoding="utf-8") as f:
        d = json.load(f)
    if not isinstance(d, dict):
        d = {}
except (OSError, ValueError):
    d = {}
d["server_url"] = url
with open(p, "w", encoding="utf-8") as f:
    json.dump(d, f, ensure_ascii=False, indent=2)
print("已寫入", p, "→ server_url =", url)
PYEOF
```

> **不要**設 `PBT_SERVER_URL` 環境變數，也不要寫進 shell rc——設定檔才是可靠來源。裝好後使用者隨時可用 `set_server_url` 工具改（免重啟，下次 `connect` 生效），不必重跑本指令。

### 6. 暖相依並寫下就緒標記

呼叫 plugin 的安裝腳本：它會依 `$TARGET/requirements.txt` 預先下載相依（首次約 1–2 分鐘，請等它完成、不要中斷）、寫下就緒標記、順手清掉 Claude Code 的 MCP 失敗快取：

```bash
sh "${CLAUDE_PLUGIN_ROOT}/hooks/ensure-uv.sh" "${CLAUDE_PLUGIN_DATA}" "${CLAUDE_PLUGIN_ROOT}"
```

最後一行必須是「…已就緒…」。若是「尚未安裝 protobuftester」代表步驟 4 的位置檔沒寫對；若是「下載相依失敗」多半是網路，修好後重跑本步驟即可。

### 7. 確認工具已接上（不用重開）

接線員每秒檢查一次，通常步驟 6 結束後幾秒內就會接上真正的 server，並通知 Claude Code 更新工具清單。用 ToolSearch 重新找 `get_server_config`，然後呼叫它：

- 能呼叫，且回傳的 `server_url` 是剛才選的 → **設定成功**，回報使用者：

  > ✅ protobuftester MCP 設定完成，已可直接使用（不用重開）
  > - 安裝位置：`<TARGET>`（記於 `~/.protobuftester-home`）
  > - 連線目標：`<使用者選的 URL>`（記於 `<TARGET>/.pbt_local.json`）
  > - uv：`~/.claude/team-uv/bin`（Team plugin 共用，未動 PATH）

- 等了約 30 秒工具還是沒出現 → 依序查並把實際錯誤回報使用者：
  1. `cat "${CLAUDE_PLUGIN_DATA}/warmed-for"` 應等於 `<plugin 目錄>|<TARGET>`（Windows 兩者都是 `C:/...` 形式）；不符就重跑步驟 6。
  2. `"${CLAUDE_PLUGIN_DATA}/../../../team-uv/bin/uv" --version`（共用的 uv）、`cat ~/.protobuftester-home`（位置）、`ls "<TARGET>/mcp_server.py"`（checkout）。
  3. 都正常但工具仍沒出現：請使用者在 `/mcp` 對 protobuftester 選 reconnect，或重開一次 Claude Code。**不要**叫他去改 plugin cache 或 shell rc。

## 備註

- plugin **不會自動 clone**（MCP 啟動是非互動情境，無法問你要裝哪）：找不到 protobuftester 時，接線員會先代答（工具清單為空），session 開始時的 hook 會在對話裡提醒跑本指令。**本指令是首次安裝的主要入口。**
- 開發機（有自己的 protobuftester checkout、也跑 GUI）可在步驟 2 指定自己的 checkout，讓 GUI 與 MCP 共用同一份設定（`.pbt_local.json`，含連線目標與 proto 來源 profile）。
- 裝好後要改連別台 server：直接用 `set_server_url` 工具（免重啟），不必重跑本指令。
- protobuftester 不用手動更新：每次 MCP 啟動時 plugin 會自動 `git pull --ff-only`（不覆蓋本機改動、失敗照舊啟動；`PBT_NO_AUTO_UPDATE=1` 可關閉）。
- protobuftester 的 `requirements.txt` 變動後（例如 `git pull`），MCP 啟動時 uv 會自動補齊差異；plugin 更新後接線員也會在背景重新預熱再接上。都不必重跑本指令。
