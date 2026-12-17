# 啟動流程對照：正式部署 vs demo

這份文件說明三件事：正式部署時怎麼把整套系統跑起來、範例的 demo 怎麼跑、兩者差在哪裡。
最後一節說明 demo 用的「假 n8n」模擬了什麼、沒模擬什麼。

---

## 1. 正式部署的啟動流程

正式部署有四個角色，分散在不同機器上：

```mermaid
flowchart LR
    subgraph DEV[開發機（Windows + WSL）]
        G[gen-activity-form.py<br/>讀遊戲 repo 的 const.go 與 csvdata/]
    end
    subgraph VM[雲端機器（Ubuntu，無 docker）]
        S[activity-form-server.py<br/>systemd 服務，埠 8890<br/>data.db]
    end
    subgraph N8N[n8n 主機]
        W[workflow：活動匯入<br/>Data table：後台清單與帳密]
    end
    subgraph BK[遊戲後台（各環境）]
        B[(後台 API<br/>本地／測試機／正式機)]
    end
    G -- "scp index.html" --> S
    S -- "POST webhook<br/>X-Form-Token" --> W
    W -- "登入、回查、寫入、上線" --> B
    W -- "回寫進度<br/>X-Job-Token" --> S
```

### 第一次建置（一次性）

| 步驟 | 在哪做 | 做什麼 |
|---|---|---|
| 1 | n8n | 匯入 `activity-import-noverify.workflow.json`、`activity-targets.workflow.json` |
| 2 | n8n | 建 Header Auth 憑證（`X-Form-Token`），兩個 workflow 的 Webhook 節點都選它 |
| 3 | n8n | 建 Data table，放各環境的後台網址、機器專用帳密、`allow_verify`、`is_prod`；在 Webhook 與 Code 節點中間插 Data table 節點 |
| 4 | n8n | 兩個 workflow 都 Publish |
| 5 | 雲端機器 | 建資料夾、建不能登入的專用帳號 `actform`（不用 root 跑） |
| 6 | 開發機 | 在 WSL 跑產生器，讀**遊戲 repo** 的 `const.go` 與企劃維護的 `csvdata/`，產出 `/tmp/activity-form/index.html` |
| 7 | 開發機 → 雲端 | `scp` 傳 `index.html` 與 `activity-form-server.py` |
| 8 | 雲端機器 | 寫 n8n 憑證值到檔案（權限 600） |
| 9 | 雲端機器 | 建 systemd 服務：`--port 8890 --n8n-url <n8n>/webhook --n8n-token-file <檔> --public-url <n8n 連得到的位址>`，`enable --now` |
| 10 | 雲端主控台 | 安全組／Security Group 開 TCP 8890，只開放辦公室或 VPN 網段（由 IT 處理） |
| 11 | 瀏覽器 | 表單勾「只測連線」送一次，確認表單 ↔ n8n ↔ 後台三段都通 |

驗證功能（調時間＋Claude Code）另外需要：n8n 開放 Execute Command 節點、n8n 主機裝 Claude Code 與 protobuftester MCP、設定 `ACT_VERIFY_SCRIPT`、排程每 10 分鐘跑 `verify/sweep-restore.sh`。目前的 n8n 停用了 Execute Command，所以這段沒有啟用。

### 日常更新

| 改了什麼 | 怎麼做 | 要不要重啟 |
|---|---|---|
| 設定表或常數有新 ID／type、改了 css／js | 重跑產生器 → `scp` 蓋掉 `index.html`（或雙擊 `deploy.cmd`） | 不用，下一個開網頁的人就是新版 |
| `activity-form-server.py` | `scp` 傳檔 → `systemctl restart activity-form`（或 `deploy.ps1 -Server`） | 要，資料庫不受影響 |
| n8n 的 Code 節點 | 改 `n8n/src/*.js` → `build-workflows.py` 重產 → n8n 刪舊的、重新匯入、接回 Data table → Publish | n8n 端重新 Publish |
| 配套矩陣、跨服分組表 | 企劃直接在表單「設定」頁改 | 不用 |

---

## 2. demo 的啟動流程

全部在同一台電腦、一個指令完成：

```mermaid
flowchart LR
    subgraph PC[你的電腦]
        G[gen-activity-form.py<br/>讀 demo-repo/ 虛構資料]
        S[activity-form-server.py<br/>埠 8891，只聽 127.0.0.1<br/>.demo/data.db]
        F[fake-n8n.py<br/>埠 8898]
    end
    G -- "寫 .demo/index.html<br/>加上 Demo 橫幅" --> S
    S -- "POST /webhook/act-import" --> F
    F -- "回寫進度<br/>X-Job-Token" --> S
```

```bash
python start-demo.py     # 背景啟動
python stop-demo.py      # 關閉
```

`start-demo.py` 依序做：

1. 檢查 demo 是否已在跑、8891／8898 埠是否被占用。
2. 用 `demo-repo/` 的虛構資料跑產生器，輸出 `.demo/index.html`，並在頁首插入黃色「Demo 模式」橫幅。
3. 在背景啟動 `n8n/fake-n8n.py`（埠 8898）。
4. 在背景啟動 `activity-form-server.py`：`--port 8891 --host 127.0.0.1 --n8n-url http://127.0.0.1:8898/webhook --n8n-token demo-token --public-url http://127.0.0.1:8891 --sheet-dir demo-repo/sheet`。最後一個參數讓工具列出現「從試算表匯入」，來源是 `demo-repo/sheet/` 的兩版假試算表。
5. 把兩個程序編號寫進 `.demo/demo.pid`，等兩個埠都可以連線後開瀏覽器。

---

## 3. 差異對照

| 項目 | 正式部署 | demo |
|---|---|---|
| 機器 | 開發機、雲端機器、n8n 主機、各環境後台，共四類 | 一台電腦 |
| 產生器的資料來源 | 遊戲 repo 的 `const.go`、企劃維護的 `csvdata/`；內建快照原本取自企劃的 Google 試算表 | `demo-repo/` 與兩個 `activity-*.json`，全部虛構 |
| 網頁怎麼上線 | `scp` 到雲端機器 | 直接寫到 `.demo/` |
| 表單後台怎麼跑 | systemd 常駐、專用帳號 `actform`、`Restart=always` | `start-demo.py` 背景啟動，`stop-demo.py` 關閉 |
| 埠與網路 | 8890，聽 `0.0.0.0`，靠雲端安全組限制來源 | 8891，只聽 `127.0.0.1` |
| 資料庫 | 雲端機器上的 `data.db`（企劃共用） | `.demo/data.db`（自己用，`--fresh` 可清掉） |
| n8n | 真的 n8n workflow | `fake-n8n.py`（見第 4 節） |
| 從試算表匯入 | 原版沒有按鈕：工程在命令列跑 `gen-activity-import.py` 抓 Google 試算表，再把 json 貼進表單 | 工具列按鈕，表單後台用 `--sheet-dir demo-repo/sheet` 讀兩版假試算表；接真試算表改用 `--sheet-google` |
| n8n 憑證 | 檔案（權限 600）傳入，n8n 端 Header Auth 檢查 | 命令列固定值 `demo-token`，假 n8n 不檢查 |
| 後台網址與帳密 | 只放在 n8n 的 Data table | 沒有，假 n8n 不連任何後台 |
| 回寫位址 `--public-url` | 必須是 n8n 連得到的位址，填錯會一直停在「進行中」 | `127.0.0.1:8891` |
| 驗證（調時間＋Claude Code） | 設計完成但未啟用（n8n 停用 Execute Command） | 假 n8n 直接回傳驗證結果，示範畫面 |
| 建置工作 | 第一次要設定 n8n、雲端機器、雲端防火牆三處，開埠需 IT 協助 | 一個指令，約 1 分鐘 |

**兩邊完全相同的部分**：表單前端、`activity-form-server.py` 的程式碼都一樣，所以下面這些在 demo 裡都是真的在運作：

- 多人協作的版本號與 409 衝突、異動歷史與撤銷
- 分批（每批最多 5 個活動、25 筆內容）、60 秒逾時、沒回報重試 2 次、重試後仍失敗明確列出
- 同一環境同時只能跑一包（409）、5 分鐘沒動靜自動收掉
- 回寫用每個 job 一次性的 `X-Job-Token`，帶錯回 403
- 正式機不准驗證：表單後台這一層的 400 檢查

---

## 4. 假 n8n 模擬說明

`n8n/fake-n8n.py` 是一支約 170 行、只用 Python 內建模組的小伺服器。它**照真 workflow 的介面**回應表單後台，所以表單後台完全不知道對面是假的；但它**不連任何後台**，結果是照固定規則演出來的。

### 模擬了什麼：介面完全相同

| 介面 | 真 n8n | 假 n8n |
|---|---|---|
| `GET /webhook/act-targets`（列出可送的環境） | 從 Data table 讀後台清單，濾掉網址與帳密後回傳 | 回傳寫死的三個環境：本地、測試機（可驗證）、正式機（`is_prod`，不可驗證） |
| `POST /webhook/act-import`（收一批活動） | 收 `job_id`、`target`、`acts`、`options`、`callback`、`callback_token` | 收相同欄位，馬上回 200，在背景執行緒跑 |
| 回寫進度 | 每一步 `POST <callback>`，header 帶 `X-Job-Token`，body 有 `event`、`result`、`status` | 相同格式、相同 header |
| 事件階段 | `login` → `check` → `import` → `online` →（`verify`）→ `done` | 相同順序 |
| 每筆結果 | `skipped`／`ready`／`imported`／`online`／`verified`／`failed`，驗證結果含 `time_restored` 等欄位 | 相同的狀態值與欄位 |
| 只測連線 | 只登入、回查，回報哪些已存在、哪些可以匯入 | 相同：回 `skipped` 或 `ready`，不寫任何東西 |

### 每一步真的做什麼、假的怎麼演

| 階段 | 真 n8n 實際做的事 | 假 n8n |
|---|---|---|
| login | `POST /loginJson`，只認 `code === "0"` | 等一下，回報「登入（假的）」 |
| check | `GET /serverList` 查有哪些區服、`GET /activityList` 一次抓回比對已存在的 ID | 依情境決定哪筆算已存在 |
| import | 每個新活動 `POST /activityAdd`（status=0）→ `POST /actContentSet` 逐筆寫內容（跨服分組只留後台有的區服）→ `GET /activityList` 回查筆數對得上才算成功 | 全部標成匯入成功 |
| online | `POST /activityEdit` status=1，五欄全帶，只上線這次自己建的 | 全部標成已上線 |
| verify | Execute Command 叫起 `claude -p`：調時間 → 確認伺服器收到 → protobuftester 從玩家端確認 → 改回原排程 | 依情境直接回傳驗證結果 |
| done | 「收尾」節點彙整結果回寫 | 回寫最終狀態 |

### 情境規則

| 情境 | 規則 |
|---|---|
| `mixed`（預設） | 每一批的**第 1 筆**當作後台已存在而跳過（該批只有 1 筆時不跳過）；有勾驗證時，每一批的**第 3 筆**驗證失敗而且時間沒改回去，整包標成「要處理」並出現紅框；其餘上線並驗證通過 |
| `ok` | 全部匯入、上線、驗證通過 |

每一步之間固定等 1.5 秒（`--step-sec` 可調），讓「送出」頁的進度條看得出變化。

> 規則是「每一批」套用一次。demo 的 3 筆範例剛好是一批；如果自己新增活動到 6 筆以上，會切成多批，每批都會各有一筆被跳過。

### 沒有模擬的部分

| 真 n8n 有、假 n8n 沒有 | 影響 |
|---|---|
| Header Auth 檢查 `X-Form-Token` | 假 n8n 不驗憑證，token 填什麼都會過 |
| Data table 讀取後台清單 | 環境清單寫死在程式裡 |
| 真的呼叫後台 API，以及後台 API 的各種陷阱（重複 ID 靜默不覆蓋、session 過期回 HTML、缺欄位 panic 卻回 200…） | demo 看不到這些錯誤；對策寫在 `docs/activity-dispatch-n8n-pipeline.html` §7 |
| 跨服分組修剪：後台沒有的區服會被拿掉並標黃字警告，整組都沒有則該筆失敗 | demo 不會出現區服警告 |
| 回報 workflow 版本號（`WF_VERSION`，送出頁第一行） | demo 看不到版本號事件 |
| n8n 的平台限制（沙箱沒有 `URLSearchParams`、可能擋讀環境變數…） | 只在真 n8n 上才會遇到，見 `n8n/README.md` |
| 驗證的四層還原保證與掃尾排程 | 假 n8n 只回傳結果；掃尾回報的流程要靠真的 `verify/` 腳本 |

### 換成真 n8n

demo 的表單後台可以直接接真 n8n，不用改程式：照 `n8n/README.md` 裝好 workflow、憑證與 Data table，再用 `bash try-local.sh --n8n-url <你的 n8n>/webhook --n8n-token <憑證值>` 啟動（需 Linux／WSL／macOS），頁首會變成紅色橫幅提醒「會真的寫入後台」。n8n 在外網、後台在自己電腦時，另外用 `n8n/start-tunnel.sh` 開本地測試通道。
