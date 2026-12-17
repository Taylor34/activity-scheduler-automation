# 遊戲營運活動排程自動化：表單 × n8n × Claude Code

[← 回到總覽](../README.md)

> 範例專案：以一款虛構的線上遊戲為例，示範「營運排活動 → 自動送進遊戲後台 → AI 上線驗證」整條流程怎麼設計與實作。
> 附完整的虛構資料（`demo-repo/`）與假的 n8n，**下載後一個指令就能在自己電腦上跑起來**。

## 快速開始

```bash
python start-demo.py     # 背景啟動並開瀏覽器 http://127.0.0.1:8891/（macOS／Linux 用 python3）
python stop-demo.py      # 關閉
```

只需要 Python 3.8 以上，不用裝任何套件。完整操作與試玩步驟見[第 5 節](#5-自己跑跑看約-1-分鐘)。

| | |
|---|---|
| **問題** | 企劃排一檔共服活動，要在試算表查三張表、手填十幾個 ID，再匯成檔案、登入後台手動導入、逐筆上線；填錯 ID 後台不會擋，常要等玩家回報才發現 |
| **做法** | 把「排活動」做成只能選、不能填錯的網頁表單，排完一鍵交給 n8n 寫進後台並上線，每一筆的結果回寫表單；另設計由 Claude Code（`claude -p` + MCP）上線後從玩家端驗證的流程 |
| **工具** | Python（只用內建模組：`http.server`、`sqlite3`）、原生 JavaScript、n8n（Webhook／Data table／Code 節點）、Claude Code、MCP、Git |
| **規模** | Python 約 2,900 行、JavaScript 約 2,000 行、Shell／PowerShell 約 540 行 |
| **實測** | 接上真實 n8n 與遊戲後台時，一次送出 30 個活動、204 筆活動內容，全部上線，遊戲伺服器 30/30 收到 |

---

## 1. 問題：痛點在哪

舊流程（`gen-activity-import.py` 是那時期的工具，仍保留在這裡做對照）：

```
企劃在 Google 試算表排期 → 試算表公式（INDEX／MATCH、XLOOKUP）查配套與跨服分組
  → 工程跑腳本「反推」每列的活動 type → 轉成 json／xlsx → 企劃登入後台按「導入」→ 逐筆按上線
```

訪談企劃與自己追資料後，整理出的問題：

| 痛點 | 原因 | 影響 |
|---|---|---|
| ID 容易填錯 | 一個活動要填 type、功能 ID、獎勵群組、榜單類型、跨服分組，散在多張設定表 | 後台不檢查，錯了照樣上線，玩家端才看得到問題 |
| type 要靠反推 | 試算表沒有 type 欄，腳本用規則猜 | 規則一改就猜錯 |
| 多人同時排會互蓋 | 試算表沒有「這一列被誰改了」的保護 | 檔期前大家一起改最容易出事 |
| 後台「成功」不可信 | 後台 API 有十幾個坑（重複 ID 靜默不覆蓋、缺欄位 panic 卻回 200、session 過期回 HTML…） | 按了導入以為好了，其實沒寫進去 |
| 上線後沒人確認玩家看得到 | 驗證要改活動時間、登遊戲帳號看，費工 | 通常跳過 |

## 2. 解決方案架構

```mermaid
flowchart TD
    U[企劃<br/>瀏覽器表單] -- "選 type → 功能ID 下拉只列該 type 的表<br/>配套、跨服分組自動帶出" --> F
    F[表單後台<br/>activity-form-server.py<br/>SQLite：版本號 + 異動歷史] -- "切小批<br/>逾時重試、每筆必有交代" --> N
    N[n8n workflow] -- "Data table 讀後台位址／帳密<br/>（只存在 n8n）" --> B[(遊戲後台 API)]
    N -- "登入 → 回查已存在 → 建活動 → 逐筆寫內容<br/>→ 回查確認 → 上線" --> B
    N -- "每一步回寫進度（一次性 token）" --> F
    N -. "含驗證版：Execute Command" .-> C[Claude Code<br/>claude -p + protobuftester MCP]
    C -. "調時間 → 玩家端送封包確認 → 改回排程" .-> B
```

三段式的分工，和每段為什麼放在那裡：

| 元件 | 負責 | 為什麼不放別處 |
|---|---|---|
| **表單**（`form/*.js`） | 讓錯誤在填的當下就擋掉：下拉選單只列合法的 ID、18 條即時檢查規則、多人協作 | 錯誤越早擋越便宜 |
| **表單後台**（`activity-form-server.py`） | 存資料（樂觀鎖＋歷史）、把活動切批交給 n8n、收 n8n 回報 | 瀏覽器直接打 n8n 會有 CORS，n8n 網址和憑證也會外流給每個開網頁的人；分批放瀏覽器的話網頁一關就停 |
| **n8n** | 唯一碰後台的地方：登入、寫入、上線、回報 | 後台帳密只放 n8n 的 Data table，不進表單、不進資料庫、不進 git；營運同仁也看得懂流程圖 |
| **Claude Code**（`verify/`） | 上線後從玩家端確認活動真的開得起來 | 每種活動要送的協議不同，用固定腳本寫不完；交給 Agent 依 `type-checks.json` 與協議清單自己判斷 |

## 3. 幾個關鍵設計決策

**① 選項全部從程式碼和設定表產生，不手寫**
`gen-activity-form.py` 讀伺服器常數檔（`const.go`）與企劃的設定表，產出單一 HTML。新增活動 type 或改表後重跑就好，表單不會和伺服器不同步。產生器跑完會自我檢查：範例資料裡有幾筆 ID 對不上現行設定表，理想是 0。

**② 多人協作：每個活動一筆、各自版本號**
改動 0.5 秒後自動存，每 3 秒拉別人的改動。兩人同時改同一筆時，晚存的拿到 409、畫面換成對方版本並提示，不會互蓋；改不同筆互不影響。每次寫入都留歷史，「記錄」頁可以看誰改了什麼、撤銷。

**③ 不相信後台說的「成功」**
後台 API 的坑逐一列出對策（見 `docs/activity-dispatch-n8n-pipeline.html` §7），原則是**以回查為準**：寫完重新查一次，活動存在、而且內容筆數等於送出的，才算成功。已存在的 ID 一律跳過，不覆蓋、不刪。

**④ 每一筆都要有交代**
一批最多 5 個活動或 25 筆內容；60 秒沒結束就判失敗；沒有回報的批次等 20 秒重試，最多 2 次；重試後還沒進去的明確列成失敗，整包不會顯示「完成」。同一個後台同時只能跑一包（回 409），超過 5 分鐘沒動靜自動收掉。

**⑤ 先用「只測連線」確認，再真的寫**
接新環境時勾「只測連線」：n8n 只登入、回查，不寫任何東西。一次驗掉三件事：表單連得到 n8n、n8n 連得到後台且帳密對、n8n 回寫得到表單。

**⑥ 把平台限制寫進文件**
導入 n8n 時實際踩到 7 個限制（Code 節點不支援 multipart、沙箱沒有 `URLSearchParams`、可能擋讀環境變數、讀不到 Credentials、可能停用 Execute Command、Cloudflare 擋預設 User-Agent…），每一個都記錄了「踩到時的樣子」和做法（`n8n/README.md`）。workflow 由 `build-workflows.py` 從 `n8n/src/*.js` 產生並蓋版本號，執行時回報給表單，避免對著舊版除錯。

## 4. AI 應用治理：讓 Agent 改正式資料，怎麼確保安全

上線後驗證需要**暫時改活動時間**（改成「5 分鐘前～30 分鐘後」讓伺服器算成進行中），這是會影響玩家的寫入動作，所以設計了多層防護：

| 風險 | 防護 |
|---|---|
| 驗證誤跑在正式機 | 三層擋：網頁把勾選變灰 → 表單後台檢查 `allow_verify` 回 400 → n8n 把 `is_prod` 的環境強制關掉驗證 |
| 時間改了沒改回去 | 四層保證：① Agent 每驗完一筆自己還原 ② 腳本收尾不看 Agent 結果一律再還原、失敗重試 ③ 沒還原乾淨的留狀態檔，排程每 10 分鐘掃尾 ④ 是否已還原以實際回查後台為準 |
| Agent 亂改後台 | 提示詞規定所有寫入一律透過 `act-backend.py`（它知道後台 API 少帶一欄會清資料），不准自己組 curl；一次只動一筆 |
| Agent 卡住或工具不在 | 非互動執行（`claude -p`），不准發問；MCP 叫不動時降級為只確認伺服器層，結果標 `degraded`，不假裝驗過 |
| 憑證外流 | 後台帳密只在 n8n Data table；表單只知道環境代號和名字；n8n 回寫用每個 job 一次性的 token |
| 誤判成功 | 「成功」一律以回查為準，不信任後台或 Agent 的自我回報 |

> 現況：驗證那段的設計與程式都完成，但目前使用的 n8n 停用了 Execute Command 節點，所以正式採用的是不含驗證的 workflow（`activity-import-noverify.workflow.json`）。這也是取捨：沒有安全的觸發方式之前，寧可先不開。

## 5. 自己跑跑看（約 1 分鐘）

需要 Python 3.8 以上，不用裝任何套件。macOS／Linux 把下面的 `python` 換成 `python3`。

### 啟動與關閉

```bash
python start-demo.py      # 在背景啟動，自動開瀏覽器到 http://127.0.0.1:8891/
python stop-demo.py       # 關閉
```

| 指令 | 用途 |
|---|---|
| `python start-demo.py` | 背景啟動表單後台（8891）和假 n8n（8898），啟動後馬上回到命令列 |
| `python start-demo.py --scenario ok` | 改看全部順利的情境（預設 `mixed` 會演出跳過、時間沒改回去等狀況） |
| `python start-demo.py --fresh` | 清掉上次的試玩資料再開 |
| `python start-demo.py --no-browser` | 不自動開瀏覽器 |
| `python start-demo.py --port 9001 --fake-port 9002` | 預設埠被占用時換埠 |
| `python stop-demo.py` | 關閉 demo，試玩資料保留，下次啟動接著用 |
| `python run-demo.py` | 前景執行，關掉終端機或按 Ctrl+C 就結束，不需要另外關閉 |

- **換情境要先關再開**：demo 在跑時再執行 `start-demo.py` 會被擋下並提示網址。
- **試玩資料與 log** 都在 `.demo/`（不進 git）：`data.db` 是資料庫，`form-server.log`、`fake-n8n.log` 是兩個服務的輸出，啟動失敗時先看這兩個檔。

### 試玩步驟

開 <http://127.0.0.1:8891/>：

1. 第一次會問名字（多人協作時用來記「誰改的」）。
2. 左邊是 3 筆範例活動。點一筆，試著換 type，看功能 ID 下拉怎麼跟著變、配套怎麼自動帶出。
3. 右上「匯出 act_import.json」→ 對話框下方選環境 →「送到後台」。
4. 自動跳到「送出」頁：看分批進度，以及每一筆的結果。預設的 `mixed` 情境會刻意演出各種狀況：一筆「已存在，跳過」；勾了「上線後驗證」時，還會有一筆「時間沒改回去」，整包標成「要處理」並顯示紅框，示範掃尾還原前的樣子。

5. 開兩個瀏覽器分頁、輸入不同名字，同時改同一筆，可以看到衝突處理：晚存的那邊會被擋下並換成對方的版本。
6. **從試算表匯入**（模擬企劃在試算表排好、整批帶進表單）：
   1. 按工具列「從試算表匯入」→ 選「demo 試算表：初版」→「抓取」。下方會列出轉出 4 個活動、1 筆「這期無直播活動」被略過，活動 JSON 也會填進文字框。
   2. 匯入方式選「取代目前全部」→「匯入」。表單換成試算表上的 4 個活動。
   3. 再按一次「從試算表匯入」→ 選「demo 試算表：更新版」→「抓取」。這版企劃改了三處、加了一期：轉出 6 個活動，其中 4 個 ID 表單已經有，另有 1 項「8009 的功能 ID 需人工填」。
   4. 保留預設的「依活動 ID 合併」→「匯入」。提示「更新 4 個、新增 2 個」；同 ID 的活動記成新版本，到「記錄」頁看得到每一筆改了什麼。內容沒變的那筆（抽卡活動）不會多記一版。
   5. 8009 那筆的功能 ID 是 0，表單檢查會標成錯誤，提醒在送後台前補上。

> demo 用的是 `n8n/fake-n8n.py`，照真 workflow 的介面回報進度，但不連任何真後台。
> 正式部署與 demo 的啟動流程差異、假 n8n 模擬了什麼和沒模擬什麼，見 [`docs/startup-comparison.md`](docs/startup-comparison.md)；真 n8n 的安裝見 `n8n/README.md`。

## 6. 資料來源：正式環境與 demo

### 正式環境的資料從哪來

表單本身不存任何設定，所有下拉選項都由產生器從原始來源組出來。原本的來源有三種：

| 資料 | 正式來源 | 維護者 | 說明 |
|---|---|---|---|
| 活動排程（哪天開什麼活動） | **企劃在 Google Drive 上的 Google 試算表**「共服活動排程」分頁 | 企劃 | 舊流程的起點：`gen-activity-import.py` 以 CSV export 讀取，再反推 type。改用表單後，企劃直接在表單排期，不再經過試算表 |
| 功能 ID → 活動 type 對照 | 同一份試算表的對照分頁 | 企劃 | 只有舊流程用；表單改成「先選 type 再選 ID」，不必反推 |
| 配套矩陣（主活動 → 配套的任務／儲值／禮包） | 同一份試算表的「活動排名群組整理」分頁，原本用 INDEX／MATCH 公式查 | 企劃 | 已搬進表單「設定」頁維護，存在表單後台的 `data.db`。試算表只在第一次搬家時用 `gen-activity-form.py --sync-sheet` 抓過一次 |
| 跨服分組表（開始日 → 哪些區服一組） | 同一份試算表的「活動排程老服分組」分頁，原本用 XLOOKUP 查 | 企劃 | 同上，已搬進「設定」頁 |
| 活動 type、榜單類型、跨服範圍 | 遊戲伺服器原始碼的常數檔 `const.go` | 工程 | 以程式碼為準，表單和伺服器不會不同步 |
| 功能 ID、獎勵群組、名稱翻譯、範例匯入檔 | 企劃維護的設定表 CSV（與遊戲 client 共用的 git 倉庫 `csvdata/`） | 企劃 | 下拉只列該 type 對應表裡真的存在的 ID |

把 Google 試算表的部分搬進表單，是這次改善的重點之一：試算表裡的公式查表容易被改壞，而且看不出誰在什麼時候改了什麼。
搬進表單後，每次修改都有版本號和異動歷史，兩人同時改也會被擋下。

### demo 用的假資料

範例裡沒有真的 Google 試算表、遊戲伺服器和設定表，所以三種來源都換成**格式相同、內容虛構**的檔案：

| 正式來源 | demo 替代品 | 內容 |
|---|---|---|
| Google 試算表的配套矩陣分頁 | `activity-bundles.json` | 2 個主活動、2 套抽卡配套、1 套直播配套 |
| Google 試算表的跨服分組分頁 | `activity-server-groups.json` | 14 個虛構區服，2026-12-28 起每週一、四各一筆，共 32 天 |
| 伺服器的 `const.go` | `demo-repo/gameserver/common/actty/const.go` | 11 個活動 type，涵蓋四種填法（有對照表、必須查表、鎖 0、自由填） |
| 設定表 CSV（`csvdata/`） | `demo-repo/csvdata/` | 7 張對照表、7 個獎勵群組，獎勵群組照真實規則編號 |
| 範例匯入檔 | `demo-repo/csvdata/Backend/act_import.json` | 一般、抽卡、直播活動各一筆，產生器自我檢查「範例對不上」為 0 筆 |
| Google 試算表的「共服活動排程」與功能 ID 對照分頁 | `demo-repo/sheet/`：`v1/schedule.csv`（初版）、`v2/schedule.csv`（更新版）、`map.csv`、`sources.json` | 照原試算表的版面：每期一個區塊，一般／直播／抽卡三欄並排。更新版改了三處（衝榜換成 8009、第 2 期配套換老服配套、直播換第二檔）並新增第 3 期，用來示範「試算表更新後再匯入一次」 |

所有活動名、角色名、ID 都是編的。詳細欄位說明見 [`demo-repo/README.md`](demo-repo/README.md)。

### 從試算表匯入：原本與現在

原版本要從 Google 試算表帶資料，得由工程在命令列跑 `gen-activity-import.py` 產出 `act_import.json`，再把內容貼進表單的「匯入 JSON」。
這個範例把這段串成一個按鈕：

```
「從試算表匯入」按鈕 → 表單後台 POST /api/sheet/import
  → 載入同目錄的 gen-activity-import.py，用它的轉換邏輯（不另寫一套）把試算表轉成活動 JSON
  → 回給網頁預覽：轉出幾筆、略過哪些、哪些要人工處理
  → 使用者選「取代／加在後面／依活動 ID 合併」後按「匯入」，才會進表單、照一般流程存檔
```

| 項目 | 做法 |
|---|---|
| 來源 | 啟動表單後台時用 `--sheet-dir <資料夾>` 指定本地 CSV（demo 用 `demo-repo/sheet`），或加 `--sheet-google` 線上抓 Google 試算表 |
| 安全 | 網頁只能送來源代號，不能送路徑；`sources.json` 裡的路徑也不能跑出 `--sheet-dir`。轉換只讀不寫，存檔仍走原本有版本號的流程 |
| type 字典 | 表單後台的機器通常沒有遊戲伺服器，所以不打 gateway，直接用內建快照 |
| 為什麼要先預覽 | 試算表沒有 type 欄，轉換時仍要「反推」type。先讓人看過、再由表單的即時檢查標出錯誤，比直接寫進去安全 |

**接真的 Google 試算表**：把 `gen-activity-import.py` 的 `SHEET_ID`、`SCHEDULE_GID`、`MAP_GID` 換成自己的，試算表設為「知道連結的人可檢視」，表單後台加 `--sheet-google` 啟動，而且那台要連得到 `docs.google.com`。範例沒有真的試算表，所以這個來源只保留程式碼。

命令列也照樣可以用本地 CSV 跑舊流程：

```bash
python gen-activity-import.py --schedule demo-repo/sheet/v2/schedule.csv --map demo-repo/sheet/map.csv --no-gateway
```

`gen-activity-form.py --sync-sheet`（從試算表重抓配套矩陣與跨服分組表，需要 openpyxl）只支援線上試算表，在範例裡跑不起來，只保留程式碼。

## 7. 檔案導覽

| 路徑 | 內容 |
|---|---|
| `gen-activity-form.py` | 產生器：讀常數檔與設定表 → 組出單一 HTML |
| `activity-form.template.html`、`activity-form.css`、`form/01～11-*.js` | 表單前端（原生 JS，依序串成一個 IIFE） |
| `activity-form-server.py` | 表單後台：SQLite、樂觀鎖、歷史、分批派送、n8n 回報 API |
| `n8n/` | workflow JSON、Code 節點原始碼（`src/`）、產生器、假 n8n、安裝說明 |
| `verify/` | 上線後驗證：給 Claude Code 的提示詞（`verify-activities.md`）、後台操作工具、還原與掃尾腳本 |
| `demo-repo/` | 自製的虛構示範資料 |
| `start-demo.py`、`stop-demo.py`、`run-demo.py` | demo 的背景啟動、關閉、前景執行（見第 5 節） |
| `form/12-sheet.js`、`demo-repo/sheet/` | 「從試算表匯入」按鈕與 demo 用的兩版假試算表 |
| `docs/startup-comparison.md` | 正式部署與 demo 的啟動流程對照、假 n8n 模擬說明 |
| `docs/activity-dispatch-n8n-pipeline.html` | **設計文件**：資料流、n8n 限制、後台 API 坑的對策、排查表 |
| `docs/operations-manual.md` | 原始的操作手冊：部署、systemd、排查 |
| `gen-activity-import.py`、`act-import-to-xlsx.py` | 舊流程工具（試算表 → json → xlsx），保留做前後對照 |
| `deploy.*`、`try-local.sh`、`check-n8n-link.sh`、`n8n/*tunnel*` | 正式部署用的部署與連線工具，主機與路徑為佔位值 |

## 8. 範例資料說明

- 遊戲、活動名、角色名、區服、各種 ID 都是虛構的，只照真實營運會遇到的規則編排（例如獎勵群組編號規則、跨服分組），讓程式的檢查邏輯有東西可驗。
- 主機 IP、試算表 ID、帳密等一律是佔位值（例如 `203.0.113.10`、`YOUR_GOOGLE_SHEET_ID`），換成自己的就能接真環境。
- 遊戲後台 API 不在範例內，由假的 n8n 模擬它的回應；後台 API 的行為與陷阱整理在 `docs/activity-dispatch-n8n-pipeline.html`。
