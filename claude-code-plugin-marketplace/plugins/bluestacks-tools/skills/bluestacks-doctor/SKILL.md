---
name: bluestacks-doctor
description: "BlueStacks/Android 模擬器 ADB 環境健檢與修復。當使用者要檢查/診斷模擬器連線環境、確認 adb 裝了沒/版本對不對、排除 error: closed 或 adb server 衝突、或初次設定模擬器自動化環境時觸發。例如「檢查 BlueStacks 環境」「模擬器連不上幫我診斷」「adb 好像有問題」「幫我把模擬器環境弄通」「/bluestacks-doctor」。與 bluestacks-adb skill 分工：先用本 skill 把環境弄到可連線，再交給 bluestacks-adb 做 APK 安裝與 UI 自動化。"
---

# BlueStacks ADB 環境健檢與修復（Doctor）

一鍵把「模擬器 + adb」連線環境檢查到**可用**，並在使用者同意後修復常見問題（adb 未安裝／版本過舊、adb server 衝突、`enable_adb_access` 關閉、實例未啟動等）。

> **固定節奏（重要）：** 先跑完**所有唯讀健檢** → 彙整成**一份診斷報告 + 修復計畫** → **經使用者確認後**才執行修復 → 重新驗證。**不邊查邊改。** 這是本 skill 與 [bluestacks-adb](../bluestacks-adb/SKILL.md) 步驟 1 最大的差異：那裡是「邊做邊排除」，這裡是「先整體診斷、集中確認、再一次修好」。

> **平台：** 以 Windows + PowerShell 為主。流程本身跨平台，僅可執行檔／`bluestacks.conf` 路徑、下載網址因平台而異（見各步驟的 macOS/Linux 註記）。**所有路徑優先自動偵測，勿寫死。**

技術細節與踩雷索引共用主 skill 的 references：
[environment.md](../bluestacks-adb/references/environment.md)（路徑/實例/埠對照）、
[troubleshooting.md](../bluestacks-adb/references/troubleshooting.md)（`error: closed` 決策樹等）。

---

## 運作原則

1. **先診斷、後修復**：階段 A 只讀不寫；所有修復集中到使用者確認後的階段 D。
2. **破壞性／外部動作一律先講清楚再做**：改 `bluestacks.conf`、重啟實例、`kill-server`（會影響其他用到 adb 的工具）、連外下載 adb——這些都列進修復計畫由使用者拍板，不擅自執行。
3. **能不改就不改**：若不改任何設定就能連上（例如 `enable_adb_access` 本來就是 `1`），健檢直接判定綠燈，不要多此一舉去動 conf。
4. **如實回報**：檢查結果照實列，連不上就說連不上、卡在哪一項，不粉飾。

---

## 階段 A：唯讀健檢（全自動，不改任何東西）

逐項執行、記錄結果，**先不要修**。每項標定狀態 ✅ 正常 / ⚠️ 可用但不理想 / ❌ 阻斷。

### A1. BlueStacks 安裝與設定檔

- 找播放器與 conf：
  - 播放器：`C:\Program Files\BlueStacks_nxt\HD-Player.exe`（BlueStacks 5；亦可能 `BlueStacks_bgp64` 等其他目錄名，用 Glob `**/HD-Player.exe` 佐證）。
  - 設定檔：`C:\ProgramData\BlueStacks_nxt\bluestacks.conf`。
- 兩者皆不存在 → ❌ **BlueStacks 未安裝**。這是 GUI 大型程式，**不自動安裝**；於報告中說明並附官方下載指引（[bluestacks.com](https://www.bluestacks.com/)），請使用者手動安裝後重跑。
- _macOS：_ `~/Library/BlueStacks_nxt/` 下的對應檔；_Linux：_ BlueStacks 無原生版，通常改用其他 Android 模擬器（本 skill 的 adb 流程仍適用）。

### A2. adb 可執行檔與版本（頭號踩雷之一）

以此順序蒐集**所有**可用 adb，逐支跑 `adb version` 解析版本號，選出**最新的**：

1. 系統 PATH：`Get-Command adb -ErrorAction SilentlyContinue`
2. Unity / Android SDK：Glob `**/platform-tools/adb.exe`（Unity Hub 內建 Android SDK 常見）
3. BlueStacks 內建：`C:\Program Files\BlueStacks_nxt\HD-Adb.exe`（版本舊，**1.0.36**）

判定：
- 完全找不到任何 adb → ❌ **adb 未安裝**。
- 最新可用者 `< 1.0.41`（例如只有 `HD-Adb.exe` 1.0.36）→ ⚠️ **adb 版本過舊**。
- 有 `>= 1.0.41` → ✅，記下該 adb 絕對路徑供後續使用。

> `❌ 未安裝` 與 `⚠️ 過舊` 的處置都走**階段 C 的 adb 詢問**：說明缺什麼、問是否自動下載官方 platform-tools。

### A3. adb server（5037 埠）佔用與衝突

多個不同版本的 adb.exe 搶 5037 會導致 client 連到「別人的」server、與 guest adbd 協定不合（`error: closed` 成因之一）。

```powershell
Get-NetTCPConnection -LocalPort 5037 -State Listen -ErrorAction SilentlyContinue |
  ForEach-Object { (Get-Process -Id $_.OwningProcess).Path }
```

- 無人監聽 → ✅（稍後由選定 adb `start-server`）。
- 監聽者**就是** A2 選定的那支 adb → ✅。
- 監聽者是**別的** adb（Android Studio / scrcpy / 其他模擬器內建）→ ⚠️ **adb server 衝突**，列入修復（需 `kill-server`，屬破壞性，會影響那些工具）。

### A4. conf 關鍵設定：`enable_adb_access`、埠、實例名

從 `bluestacks.conf` 抓（`Select-String`）：

```powershell
Select-String -Path $conf -Pattern 'enable_adb_access|adb_port|instance\.\w+\.'
```

- `bst.enable_adb_access`：**必須為 `"1"`**。為 `"0"` → ❌ **ADB 存取被關閉**（`error: closed` 的頭號根因，九成問題在此）。列入修復（改 conf 需先關實例、備份，屬破壞性）。
- `bst.instance.<Name>.adb_port`：記下實例名與埠（常見 `Pie64`=Android 9、埠 `5555`；**勿假設一定是這組**，一律讀 conf）。
- 讀不到任何實例 → ⚠️ 尚未建立模擬器實例，於報告提示使用者在 BlueStacks 內建立。

### A5. 實例運行狀態

- `HD-Player` 進程是否在跑對應實例：`Get-Process HD-Player -ErrorAction SilentlyContinue`。
- 未運行 → ⚠️（連線前需啟動 `HD-Player.exe --instance <Name>`，非阻斷，列入修復或連線步驟）。

### A6. 連線實測（在不改任何設定的前提下試連）

只要 A1/A2 具備最低條件（有 conf、有可用 adb），就**用選定 adb 試連一次**觀察真實結果，但**不改設定**：

```powershell
& $adb start-server | Out-Null
& $adb connect 127.0.0.1:<port> | Out-Null
& $adb -s 127.0.0.1:<port> shell id      # 期望 uid=2000(shell)...
```

- 回 `uid=2000(shell)` → ✅ **環境已可用**（可能根本不需修復，直接跳結論）。
- 回 `error: closed` → 對照 A4：多半是 `enable_adb_access="0"`；佐證見 [troubleshooting.md](../bluestacks-adb/references/troubleshooting.md) 決策樹。
- `more than one device` → 提醒後續一律加 `-s 127.0.0.1:<port>`（非阻斷）。

---

## 階段 B：彙整診斷報告 + 修復計畫

把階段 A 結果整理成**一份**報告呈現給使用者（終端 markdown 表格即可，不需另產文件）：

| 項目 | 狀態 | 發現 | 建議修復 | 破壞性 |
|------|:----:|------|----------|:------:|
| BlueStacks 安裝 | ✅/⚠️/❌ | … | … | — |
| adb 版本 | … | 最新可用 1.0.xx @ 路徑 | 下載 platform-tools | 連外 |
| adb server 衝突 | … | 5037 被 <程式> 佔用 | kill-server 後改用選定 adb | 是 |
| enable_adb_access | … | 目前 "0"/"1" | 關實例→備份→改 1→重啟 | 是 |
| 實例運行 | … | 未啟動 / 運行中 | 啟動實例 | 否 |
| 連線實測 | … | shell id 結果 | — | — |

報告後給**整體結論**（一句話：環境是否可用／卡在哪）與一份**依序的修復計畫**（每條標明是否破壞性、預期效果）。若階段 A 全綠 → 直接宣告可用，**不進入修復**，並附上後續 bluestacks-adb 要用的參數（adb 路徑、`-s 127.0.0.1:<port>`）。

---

## 階段 C：徵得使用者確認（修復前的關卡）

用 **AskUserQuestion** 讓使用者拍板：

- **修復範圍**：全部修復 / 只修某幾項 / 都不修（先了解就好）。
- **adb 缺失或過舊時另問**（依既定策略）：說明「缺少的是新版 platform-tools（含 adb >= 1.0.41）」→ 問「是否要我自動從 Google 官方下載安裝？」
  - 同意 → 階段 D 下載安裝。
  - 不同意 → 提供手動安裝步驟與官方連結，請使用者裝好後重跑本指令。

**未得到明確同意前，不執行任何破壞性或連外動作。**

---

## 階段 D：執行修復（僅在確認後）

依修復計畫逐條執行，每條做完即回報結果，失敗就停下說明。

### D1. 下載安裝官方 platform-tools（adb）

官方穩定連結（含最新 adb，跨版本皆 >= 1.0.41）：

```powershell
# Windows
$url  = 'https://dl.google.com/android/repository/platform-tools-latest-windows.zip'
$dest = "$env:LOCALAPPDATA\bluestacks-adb\platform-tools"   # 穩定安裝位置，不污染 plugin 目錄
$zip  = "$env:TEMP\platform-tools.zip"
Invoke-WebRequest -Uri $url -OutFile $zip
Expand-Archive -Path $zip -DestinationPath (Split-Path $dest) -Force
& "$dest\adb.exe" version                                   # 確認 >= 1.0.41
```

- _macOS：_ `...-latest-darwin.zip`；_Linux：_ `...-latest-linux.zip`。
- 安裝後把 `$dest\adb.exe` 設為後續選定 adb；於報告告知安裝路徑。

### D2. 解決 adb server 衝突

```powershell
& $adb kill-server                       # 破壞性：會關掉別的工具正在用的 adb server
Get-Process *adb* -ErrorAction SilentlyContinue | Stop-Process -Force   # 需要時
& $adb start-server                       # 用「選定」那支重起
```

驗證 5037 持有者已是選定 adb（重跑 A3）。

### D3. 啟用 `enable_adb_access`（改 conf，需重啟實例）

**順序很重要——先關實例再改，否則 BlueStacks 結束時會覆寫掉修改：**

1. 關閉實例：`Stop-Process -Name HD-Player -Force`。
2. 備份：複製 `bluestacks.conf` → `bluestacks.conf.bak_claude`。
3. 精準取代 `bst.enable_adb_access="0"` → `"1"`（UTF-8 無 BOM 寫回）。
4. 重啟實例：`& $player --instance <Name>`。
5. **記住此項**：收尾時要提醒使用者可選擇還原為 `"0"`（見階段 E）。

### D4. 啟動實例（若僅未啟動）

```powershell
& $player --instance <Name>
```

---

## 階段 E：重新驗證 + 收尾

- **重跑關鍵檢查**（A2 版本、A3 佔用、A6 連線），確認關鍵項轉綠：`adb -s 127.0.0.1:<port> shell id` 回 `uid=2000(shell)` 才算修復成功。
- **輪詢開機穩定**：`getprop sys.boot_completed=1` 且 `echo READY` 連續成功 3 次，再宣告可用。
- **收尾報告**：列出最終環境參數，交棒給 bluestacks-adb：
  - 選定 adb 絕對路徑
  - 連線目標 `-s 127.0.0.1:<port>`
  - 實例名
- **還原提醒**：若 D3 改過 `enable_adb_access`，主動詢問要保留 `"1"`（利於後續自動化）或還原 `"0"`（可用 `.bak_claude` 還原）。
- 環境就緒後，若使用者接著要安裝 APK / 操作 UI，銜接 [bluestacks-adb](../bluestacks-adb/SKILL.md)。
