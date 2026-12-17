# n8n：表單送出 → 後台匯入／上線

表單按「送到後台」後，表單後台會把活動切成小批，**每批呼叫一次**這裡的 workflow。
設計理由、n8n 的限制與排查見 [`docs/activity-dispatch-n8n-pipeline.html`](../docs/activity-dispatch-n8n-pipeline.html)。

| 檔 | 是什麼 |
|---|---|
| `activity-import-noverify.workflow.json` | **主流程（建議用這個）**：讀後台清單 → 登入 → 回查 → 建活動＋寫內容 → 上線 → 回寫表單。不含驗證步驟 |
| `activity-import.workflow.json` | 同上，外加「上線後調時間驗證」（用 Execute Command 叫 `claude -p`）。n8n 停用 Execute Command 時匯入會 publish 失敗：`Unrecognized node type: n8n-nodes-base.executeCommand` |
| `activity-targets.workflow.json` | 表單開頁時問「可以送去哪些後台」，只回代號、名字、能不能驗證（不含網址帳密） |
| `targets.example.csv` | 後台清單範本，匯入 Data table 用 |
| `targets.example.json` | 同上的 JSON 版（放環境變數 `ACT_TARGETS` 用） |
| `src/*.js` | Code 節點的程式碼。**要改就改這裡**，改完 `python3 build-workflows.py` 重產，再到 n8n 重新匯入 |
| `build-workflows.py` | 產生器。每次產出會蓋一個版本號（例如 `0914-1030`），n8n 執行時會回報給表單 |
| `fake-n8n.py` | 本地試玩用的假 n8n，不碰真後台 |
| `tunnel-proxy.py`、`start-tunnel.sh`、`stop-tunnel.sh` | 本地測試用（n8n 在外面、後台在自己電腦上時）。正式環境 n8n 直接連後台，用不到 |

## 裝起來

**1. 匯入 workflow**：n8n → Import from File，匯入 `activity-import-noverify.workflow.json` 和
`activity-targets.workflow.json`。**重新匯入前先刪掉舊的**，不然兩份會搶同一個 webhook 路徑。

**2. 建 Header Auth 憑證**：Credentials → New → Header Auth，Name 隨意（例如 `activity-form token`），
Header Name 填 `X-Form-Token`、Value 自己想一組長字串。兩個 workflow 的 Webhook 節點都要選這個憑證
（匯入後那格是紅的，點開選一下）。表單後台要用同一組值（`--n8n-token-file`）。

**3. 建後台清單（Data table）**

n8n 的 Code 節點讀不到 Credentials、Variables 是企業版功能、有些部署還會擋 Code 節點讀環境變數——
所以後台清單放 **Data table**：兩個 workflow 共用一張表，改設定不必動程式碼，匯出 workflow 也不含密碼。

1. 左側 **Data tables** → 新增，從 CSV 匯入 `targets.example.csv`（或照下表自己建欄位），再把列改成你的後台：

   | 欄位 | 型別 | 說明 |
   |---|---|---|
   | `code` | String | 代號，表單送出時帶的值 |
   | `name` | String | 顯示名 |
   | `base_url` | String | 後台網址，例如 `http://10.0.0.10:8088`（n8n 要連得到） |
   | `account` / `password` | String | 後台帳密。建議另開一個給機器用的帳號，後台的操作紀錄才分得出人和機器 |
   | `allow_verify` | Boolean | 能不能做調時間驗證。正式機一定 `false` |
   | `is_prod` | Boolean | 正式機填 `true`（填了就一定不驗證，`allow_verify` 寫什麼都一樣） |
   | `tunnel_token` | String | 本地測試用，正式留空 |
   | `gateway_url` | String | 選填，驗證時用來確認 logic 收到活動 |

   CSV 匯入後 `allow_verify`／`is_prod` 可能被推成文字，不影響運作（`true`／`"true"`／`1` 程式都認得），
   順手改回 Boolean 比較清楚。

2. 兩個 workflow 各在 **Webhook 節點和 Code 節點中間插一個 Data table 節點**
   （點 Webhook 右邊的 `+` → 搜 `Data table` → **Get row(s)** → 選那張表），輸出接回原本的 Code 節點：

   ```
   收到表單送出   → Data table(Get rows) → 匯入與上線 → 收尾
   表單問有哪些後台 → Data table(Get rows) → 整理清單 → 回給表單
   ```

**4. 兩個 workflow 都 Publish**（舊版介面叫 Active）。

**5. 表單後台的啟動參數**：見 [`docs/operations-manual.md`](../docs/operations-manual.md)〈送到後台 › 怎麼開起來〉。

### 後台清單的讀取順序

Code 節點依序找，找到就用：

1. 環境變數 `ACT_TARGETS`（JSON 陣列、壓成一行）——n8n 擋讀環境變數時自動跳過
2. **上一個節點傳進來、有 `code` 和 `base_url` 的列——就是 Data table**
3. 節點程式碼裡的 `TARGETS_INLINE`——最後手段，兩個 workflow 要各貼一份、記得同步

送出時找不到 target，錯誤訊息會寫清單讀自哪裡、共幾筆，一看就知道 Data table 有沒有接上。

## 怎麼確認裝好了

表單後台那台：

```
curl -s http://127.0.0.1:8890/api/targets
```

看到 `{"targets": [...], "error": null}` 就對了。接著在表單勾「只測連線」送一次，
「送出」頁第一行事件要寫 `workflow 版本 MMDD-HHMM`，而且對上最近一次 `build-workflows.py` 印的版本——
對不上就是 n8n 上還跑著舊的。

## 寫 Code 節點要注意：n8n 的限制

這些都是實際踩過的，改 `src/*.js` 前先看：

| 限制 | 踩到時的樣子 | 做法 |
|---|---|---|
| `this.helpers.httpRequest` 不支援 multipart | 後台 `/activityProp`（導入）收不到檔案，panic 完照樣回 200，看起來成功其實什麼都沒寫 | 改用 `/activityAdd` 建框架 + `/actContentSet` 逐筆寫內容 |
| 沙箱沒有 `URLSearchParams` 等 Web API | 每一筆都 `URLSearchParams is not defined` | 自己用 `encodeURIComponent` 組表單 |
| 可能擋讀環境變數（`N8N_BLOCK_ENV_ACCESS_IN_NODE`） | 讀 `$env` 那行直接拋錯，節點整個死掉，後面的回報都沒發，送出頁卡在半路 | 所有 `$env` 一律包 try/catch |
| Code 節點讀不到 Credentials；Variables 是企業版 | — | 設定放 Data table |
| 可能停用 Execute Command 節點 | publish 失敗 `Unrecognized node type` | 用 `activity-import-noverify.workflow.json` |
| 程式用節點名稱取資料（`$('收到表單送出')`） | 改了節點名稱就取不到 webhook 的內容 | 不要改節點名稱 |
| n8n 前面可能有 Cloudflare | 表單後台用 Python 預設 User-Agent 打 webhook 被擋：`403 error code: 1010` | 表單後台打 n8n 時帶自己的 User-Agent（已處理） |

## 驗證那段（只有含驗證的 workflow 用得到）

需要 n8n 沒停用 Execute Command，而且 n8n 主機上有：

- **Claude Code**（`claude` 指令，腳本用 `claude -p` 非互動跑）與 **protobuftester MCP**（沒裝會降級成只確認 logic 收到，結果標 `degraded`）。
- 連得到目標後台、gateway `:8092`、遊戲伺服器的連線埠。
- 環境變數 `ACT_VERIFY_SCRIPT` 指到 `verify/run-activity-verify.sh`（不設就不驗證）。
- 掃尾排程（驗證會暫時改活動時間，n8n 被中斷時靠它改回去），每 10 分鐘：

  ```
  */10 * * * * bash <本工具目錄>/verify/sweep-restore.sh --quiet
  ```

## 改了要記得

改 `src/*.js` → `python3 build-workflows.py` → n8n 刪掉舊的 workflow、重新匯入 → 接回 Data table 節點 → Publish。
**不要手改 `*.workflow.json`**，下次重產就被蓋掉。
