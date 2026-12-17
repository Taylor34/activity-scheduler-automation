# 共服活動排程表單

企劃用下拉選單排活動、多人即時協作、直接匯出後台可匯入的 `act_import.json`。取代 Google 試算表加反推的舊流程。

住在這裡的原因：產生器要讀同一個 repo 的 `gameserver/common/actty/const.go` 和 `csvdata/`。

## 檔案

| 檔 | 是什麼 |
|---|---|
| `gen-activity-form.py` | 產生器。讀 const.go 和 csvdata，把 css、js、資料塞進骨架，組成單一檔 `index.html`，放 WSL 的 `/tmp/activity-form/`。 |
| `activity-form.template.html` | 網頁骨架。留 `__CSS__`、`__JS__`、`__DATA__` 三個占位。 |
| `activity-form.css` | 樣式。 |
| `form/01-base.js` … `11-dispatch.js` | 網頁的 JS。依檔名順序串起來、包成一個 IIFE，共用同一個作用域。08 是記錄與撤銷，11 是「送到後台」和「送出」頁。 |
| `activity-bundles.json` | 配套矩陣的內建快照（主遊戲 → 老服配套、抽卡套組 → 配套）。 |
| `activity-server-groups.json` | 跨服分組表的內建快照（開始日 → 分組）。 |
| `activity-form-server.py` | 放在機器上跑的小後台。送網頁、存讀資料（SQLite），只用 Python 內建模組。也負責「送到後台」：把表單的活動轉給 n8n、收 n8n 回報的結果。 |
| `n8n/` | n8n workflow（回查 → 建活動＋寫內容 → 上線；另有含驗證版）、Code 節點原始碼、後台清單範本。裝法看 `n8n/README.md`。`fake-n8n.py` 是本地試玩用的假 n8n，不碰真後台。 |
| `try-local.sh` | 在自己機器上試玩「送到後台」：獨立埠、獨立 data.db，不會動到已經部署出去的那份。 |
| `check-n8n-link.sh` | 本地接真 n8n 前的連通性檢查：這台打不打得到 n8n、n8n 打不打得到後台，並印出要在 n8n 那台貼的檢查指令。只讀。 |
| `n8n/tunnel-proxy.py`、`n8n/start-tunnel.sh`、`n8n/stop-tunnel.sh` | 本地測試用：n8n 在外面、後台在自己電腦上時開的通道。正式環境 n8n 直接連後台，用不到。 |
| `verify/` | 驗證那段：叫起 Claude Code 用 protobuftester 試跑活動，跑完把時間改回去。`act-backend.py` 也可以自己手動用。 |
| `/tmp/activity-form/index.html`（WSL） | 產生器做出來的成品，放暫存區、不在這個資料夾也不進 git。scp 上機器的就是它。Windows 這邊的路徑是 `\\wsl.localhost\Ubuntu-22.04\tmp\activity-form\index.html`。 |
| `gen-activity-import.py`、`act-import-to-xlsx.py`、`config.json` | 舊流程：讀 Google 試算表產 json、轉 xlsx 搬到 csvdata/Backend。與表單無關。 |

兩個 json 只在後台是空的時候當起點。真正在用的版本在網頁「設定」頁，存在後台的 `data.db`。

## 重新產出網頁

在 WSL，遊戲 repo 根目錄：

```
python3 -X utf8 devenv/scripts/gen-activity-import/gen-activity-form.py
```

從 Windows 的 PowerShell 也可以：

```
wsl -d Ubuntu-22.04 -- python3 -X utf8 /home/<you>/game-repo/devenv/scripts/gen-activity-import/gen-activity-form.py
```

什麼時候要重跑：csvdata 有新功能ID、const.go 有新活動 type、或想更新內建快照。跑完把 `/tmp/activity-form/index.html` 再傳一次到機器，不用重啟後台。

## 部署到機器

機器：Ubuntu，有 python3，沒有 docker。`<IP>`、`<鑰匙檔>`、`<DIR>` 換成自己的：

- `<DIR>` 是程式放的資料夾。機器有 `/data` 就用 `/data/activity-form`（測試機），沒有就用 `/opt/activity-form`（B 雲）。連上去打 `ls /` 看。
- A 雲那台用 root 登入。B 雲那台預設是 `ubuntu`，不給 root 直接登入：連上後先打 `sudo -i` 變成 root，之後的指令一樣。

Windows 的 scp 可以直接讀 `\\wsl.localhost\...` 路徑，不用先複製。

鑰匙檔第一次用之前，要先改成只有自己能讀，不然 ssh 會拒絕用它（錯誤是 `UNPROTECTED PRIVATE KEY FILE`）。Windows PowerShell：

```
icacls "<鑰匙檔>" /inheritance:r
icacls "<鑰匙檔>" /grant:r "$($env:USERNAME):R"
```

第一行拿掉繼承來的「所有人都能讀」，第二行只給自己讀。

### 第一次

**1. 機器上：建資料夾和專用帳號**

```
ssh -i "<鑰匙檔>" root@<IP>
mkdir -p <DIR>
useradd -r -s /usr/sbin/nologin actform
chown actform:actform <DIR>
exit
```

`useradd` 建一個只能跑程式、不能登入的帳號，後台用它跑，不用 root。說已存在就跳過。

**2. Windows PowerShell：傳兩個檔**

先照上面「重新產出網頁」跑一次產生器，才有 index.html。

```
$S = '\\wsl.localhost\Ubuntu-22.04\home\<you>\game-repo\devenv\scripts\gen-activity-import'
$H = '\\wsl.localhost\Ubuntu-22.04\tmp\activity-form\index.html'
scp -i "<鑰匙檔>" "$H" "$S\activity-form-server.py" root@<IP>:<DIR>/
```

B 雲用 ubuntu 登入時，ubuntu 沒權限直接寫 `<DIR>`。先傳到它的家目錄，再進機器搬過去：

```
scp -i "<鑰匙檔>" "$H" "$S\activity-form-server.py" ubuntu@<IP>:~/
ssh -i "<鑰匙檔>" ubuntu@<IP>
sudo -i
mv /home/ubuntu/index.html /home/ubuntu/activity-form-server.py <DIR>/
```

**3. 機器上：交給 actform，用 actform 手動跑一次確認**

```
ssh -i "<鑰匙檔>" root@<IP>
chown -R actform:actform <DIR>
sudo -u actform python3 <DIR>/activity-form-server.py --dir <DIR> --port 8890
```

一定要用 `sudo -u actform` 跑，不要直接用 root 跑。root 跑會建出 root 擁有的 data.db，之後服務用 actform 跑就寫不進去，一開就掛。
看到 `activity-form-server 啟動 http://0.0.0.0:8890/` 就對了。Ctrl+C 停掉。

**4. 機器上：做成常駐服務**

先把下面的 `<DIR>` 三處換成實際路徑，再整段貼上：

```
cat > /etc/systemd/system/activity-form.service <<'EOF'
[Unit]
Description=Activity form (web + sqlite api)
After=network.target

[Service]
User=actform
WorkingDirectory=<DIR>
ExecStart=/usr/bin/python3 <DIR>/activity-form-server.py --dir <DIR> --port 8890
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
```

然後：

```
systemctl daemon-reload
systemctl enable --now activity-form
systemctl status activity-form --no-pager
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8890/
curl -s http://127.0.0.1:8890/api/all
```

status 要 `active (running)`。第一個 curl 要 `200`，第二個要 `{"seq": 0, "docs": []}`。

**5. 開埠**

機器外面還有雲端的防火牆，各家雲端叫法不同（安全組／Security Group），同一個東西。加一條入站規則：TCP 8890，來源只填辦公室或 VPN 網段。這段由 IT 做。

**6. Windows 測**

```
Test-NetConnection <IP> -Port 8890
```

True 就開 `http://<IP>:8890/`。第一次會問名字。後台空的會自動放進 30 個活動當起點。

### 之後：一鍵部署（建議）

第一次先建設定檔：把 `deploy.local.json.example` 複製成 `deploy.local.json`，填機器 IP、鑰匙檔路徑、`remoteDir` 填 `<DIR>`。這個檔不進 git。
腳本用 root 登入做 scp 和重啟，B 雲那種只給 ubuntu 登入的機器目前不能用它，照下面兩段手動做。

之後在檔案總管雙擊 `deploy.cmd`，它會：

1. 在 WSL 重跑產生器，做出新的 index.html（放 WSL 的 `/tmp/activity-form/`，不進 repo）。
2. scp 傳上機器。
3. 從 Windows 敲一次 `/api/all`，印出後台的活動數。

改了後台程式 `activity-form-server.py` 的話，在 PowerShell 打 `.\deploy.ps1 -Server`，會多傳那個檔並重啟服務。
只想看它會做什麼不真的做：`.\deploy.ps1 -DryRun`。

下面兩段是手動做法，一鍵腳本做的就是這些。

### 之後：改了網頁

例如 csvdata 加了新功能ID、或改了 css／js。後台程式沒動。

1. WSL 重跑產生器，做出新的 `/tmp/activity-form/index.html`：

```
python3 -X utf8 devenv/scripts/gen-activity-import/gen-activity-form.py
```

2. Windows PowerShell，只傳這一個檔，蓋掉機器上的舊檔：

```
scp -i "<鑰匙檔>" '\\wsl.localhost\Ubuntu-22.04\tmp\activity-form\index.html' root@<IP>:<DIR>/
```

3. 結束，不用重啟。後台每次有人開網頁才去硬碟讀 index.html，換了檔下一個人開就是新的。

### 之後：改了後台程式

例如改了 `activity-form-server.py`。網頁沒動。

1. Windows PowerShell，傳 py 檔：

```
$S = '\\wsl.localhost\Ubuntu-22.04\home\<you>\game-repo\devenv\scripts\gen-activity-import'
scp -i "<鑰匙檔>" "$S\activity-form-server.py" root@<IP>:<DIR>/
```

2. 登入機器重啟：

```
ssh -i "<鑰匙檔>" root@<IP>
systemctl restart activity-form
systemctl status activity-form --no-pager
exit
```

要重啟的原因：程式啟動時把 py 檔讀進記憶體，之後不看硬碟。資料庫 data.db 不受影響，重啟不掉資料。

兩個都改了就先做網頁那段，再做後台這段。

### 壞了怎麼看

`systemctl status activity-form` 裡 `since` 的秒數很小、又有 `restart counter is at` 一個大數字，代表程式一起來就掛、一直重啟。看原因：

```
journalctl -u activity-form -n 30 --no-pager
```

| log 裡看到 | 原因 | 修法 |
|---|---|---|
| `unable to open database file`、`Permission denied` | 資料夾或 data.db 不是 actform 的 | `chown -R actform:actform <DIR>`，再 `systemctl restart activity-form` |
| `Address already in use` | 有另一個在聽 8890，通常是手動跑的沒關 | `ss -tlnp \| grep 8890` 找到 pid，`kill <pid>`，再 restart |
| 找不到 index.html 之類 | 檔沒傳到 | 重做第 2 步 |

### 其他

| 要做什麼 | 在機器上打 |
|---|---|
| 看 log | `journalctl -u activity-form -n 50 --no-pager` |
| 備份資料庫 | `cp <DIR>/data.db <DIR>/backup-$(date +%F).db` |
| 整個重來 | `systemctl stop activity-form`，刪 `data.db`、`data.db-wal`、`data.db-shm`，再 `systemctl start activity-form`。 |

## 送到後台（n8n）

排完活動不用再自己開後台按「導入」。表單「匯出」對話框選一個環境按「送到後台」，剩下的交給 n8n：

```
表單（瀏覽器）
  │ 選環境、按送出（一次送全部）
  ▼
activity-form-server.py   ← 網頁不直接打 n8n（免 CORS、n8n 網址與密鑰不外流）
  │ 切成小批，一批跑完才送下一批；網頁關掉也會跑完
  ▼
n8n workflow（每批一次執行）
  ├ 從 Data table 讀後台清單（網址、帳密只放在這裡）
  ├ 登入後台 → 查後台有哪些區服 → 回查哪些活動 ID 已存在（已存在就跳過，不覆蓋也不刪）
  ├ 沒有的：建活動 → 逐筆寫內容（跨服分組只留後台真的有的區服）→ 回查確認
  ├ 上線（status=1）
  └ 每一步回寫表單
  ▼
表單「送出」頁：進度條，以及每一筆是上線、已存在跳過、還是失敗
```

後台的網址和帳密**只放在 n8n**（Data table），不在表單、不在 `data.db`、不在 git。表單只知道有哪些環境、叫什麼名字。

設計理由、n8n 的限制與完整排查表：[`docs/activity-dispatch-n8n-pipeline.html`](activity-dispatch-n8n-pipeline.html)。

### 怎麼開起來

1. n8n 那邊照 [`n8n/README.md`](../n8n/README.md)：匯入 workflow、建 Header Auth 憑證、用 Data table 放後台清單。
2. 表單這台啟動時多給參數（systemd 的 `ExecStart` 也要改）：

```
ExecStart=/usr/bin/python3 <DIR>/activity-form-server.py --dir <DIR> --port 8890 \
  --n8n-url https://你的n8n/webhook \
  --n8n-token-file <DIR>/n8n-form-token \
  --public-url http://<這台，n8n 連得到的位址>:8890
```

| 參數 | 說明 |
|---|---|
| `--n8n-url` | n8n webhook 前綴，填到 `/webhook` 為止（不是 `/webhook-test`） |
| `--n8n-token-file` | 放 Header Auth 憑證值的檔案（一行，權限 600）。也可以用 `--n8n-token` 直接給值，但命令列參數 `ps` 看得到、shell 歷史也會留 |
| `--public-url` | n8n 回寫進度時打的位址。n8n 連不到它，送出頁就會一直停在「進行中」 |
| `--sheet-dir` | （選用）本地試算表 CSV 的資料夾，內含 `sources.json`；給了工具列才會出現「從試算表匯入」。demo 用 `demo-repo/sheet` |
| `--sheet-google` | （選用）另外提供「線上 Google 試算表」來源，用 `gen-activity-import.py` 的 `SHEET_ID`；那支腳本要和表單後台放在同一個資料夾，機器要連得到 `docs.google.com` |

也可以用環境變數 `ACTFORM_N8N_URL`／`ACTFORM_N8N_TOKEN_FILE`／`ACTFORM_PUBLIC_URL`。
改完 `systemctl daemon-reload && systemctl restart activity-form`。

沒給 `--n8n-url` 的話一切照舊：匯出對話框只會有「複製」和「下載」，不會有送出鈕。

確認有通（要回後台清單，`error` 是 `null`）：

```
curl -s http://127.0.0.1:8890/api/targets
```

### 接新環境時先「只測連線」

匯出對話框有一個 **「只測連線」** 勾選：勾了之後 n8n 只會做「登入 → 回查」，
**不匯入、不上線、不改任何東西**，跑完告訴你哪幾筆後台已經有了、哪幾筆可以匯入。

接一個新後台（新的測試機、換帳號、改了 Data table）第一件事就是勾這個送一次。它一次驗掉三件事：

1. 表單那台連得到 n8n（送得出去）；
2. n8n 連得到那個後台、而且帳密是對的（後台回得了資料）；
3. n8n 回寫得到表單（「送出」頁看得到結果，代表 `--public-url` 填對了）。

順便看第一行事件的 `workflow 版本`，確認 n8n 上跑的是最新的那份。

### 企劃怎麼用

按「匯出 act_import.json」→ 對話框下面選環境 →（第一次先勾「只測連線」）→ 按「送到後台」。送完自動跳到「送出」頁。

- **分批跑、網頁可以關**：30 筆大約分成 10 批，一批跑完才送下一批，狀態會寫「第 4/10 批完成（累計 online 12）」。
- **已經在後台的活動 ID 一律跳過**，不覆蓋、不刪。要改已存在的活動去後台改，或先刪再送。
- **同一個後台一次只跑一包**：還有一包在跑時送出鈕會變灰，並寫出是誰、什麼時候送的、跑到哪。
- **中斷**：進行中的那列有「中斷」鈕。按了之後表單不再等、後面的批次不再送，可以重新送；
  已經交給 n8n 的那一批停不掉，跑完仍會回寫。超過 5 分鐘沒有任何回報的也會自動收掉。
- **每一筆都有交代**：某批沒回報會自動重試（最多 2 次）。重試後還是沒進去的，會明確列成「失敗」，
  整包不會顯示完成——再送一次就好，已經進去的會被跳過。
- **跨服分組對不上**：活動寫了後台沒有的區服，只會設定後台有的那些，那一筆標黃字警告；
  整組都對不上的那筆算失敗（寫了也沒有人看得到）。
- **正式機不能勾驗證**：那個勾會自己變灰。

### 驗證（調時間）

「上線後驗證」＝把活動時間暫時調成「5 分鐘前 ~ 30 分鐘後」讓 logic 算成進行中、用 protobuftester 確認玩家端看得到，
再把時間改回原本排程。只准在本地／測試機做。

**目前沒有啟用**：它靠 n8n 的 Execute Command 節點叫起 `claude -p`，現行的 n8n 停用了這個節點，
所以用的是不含驗證的 workflow。程式（`verify/`）和「時間一定改得回來」的四層保證都還在，細節看主文件。

### 想先看看長怎樣（本地試玩）

```
bash try-local.sh
```

重跑產生器、起一個假的 n8n、把表單開在 <http://127.0.0.1:8891/>（正式是 8890，資料庫另外一份，
和部署出去的那份完全不相干），頁面頂端會有黃色「試玩模式」橫幅。左邊點幾個活動 → 「匯出」→ 選環境 →
「送到後台」，「送出」頁會照真流程一步步跑給你看。

預設的 `mixed` 情境會刻意演一遍所有狀態：第 1 筆「已存在，跳過」、第 3 筆「驗證沒過而且時間沒改回去」、
其餘正常。想看全部順利就 `--scenario ok`。Ctrl+C 收工，`--fresh` 清掉試玩資料重來。

要在自己電腦上接真的 n8n：把 n8n 網址與憑證值寫進 `~/.activity-form/.n8n-url`、`~/.activity-form/.n8n-form-token`（都不入版控），
`try-local.sh` 會自己讀，頁面頂端變成紅色橫幅。n8n 在外面連不到你電腦時，先用 `n8n/start-tunnel.sh` 開本地測試通道，
再帶它印出的 `--public-url`（這時會自動開限流）。正式環境 n8n 直接連後台，用不到這些。

### 壞了怎麼看

| 症狀 | 多半是 |
|---|---|
| 對話框沒有「送到後台」，寫「這個網頁沒有連到表單後台」 | 用 `file://` 開的，或表單後台沒起來 |
| 寫「這台沒有設定 n8n」 | 少了 `--n8n-url` |
| `/api/targets` 回 `n8n 回 403：error code: 1010` | n8n 前面的 Cloudflare 擋了 Python 預設 User-Agent。現在的版本會帶自己的 UA，看到這個代表跑的是舊版 |
| 送出回「連不到 n8n」或 403 | n8n 網址錯（`/webhook-test` 是測試用的）、workflow 沒 Publish、Header Auth 憑證沒選或值不對 |
| 送出回 409 | 同一個後台還有一包在跑，等它跑完或按「中斷」 |
| 一直停在「進行中」、沒有任何事件 | n8n 回寫不到表單 → `--public-url` 沒給，或 n8n 連不到那個位址 |
| 某批寫「沒有回報，等 N 秒後重試」 | 看 n8n 的 Executions 那次執行；重試還是不行的那幾筆會列成失敗，再送一次會補上 |
| 那一筆寫「有未开放的服务器」或黃字區服警告 | 活動的跨服分組有後台沒有的 server_id |
| 事件裡的 `workflow 版本` 不是最新 | n8n 上還是舊的 workflow，刪掉重新匯入 |
| 每一筆都「已存在，跳過」 | 這批活動 ID 後台早就有了，正常 |

n8n 的執行紀錄（Executions）看得到每個節點的輸入輸出。

## 注意

- 沒有登入、沒有 HTTPS。同一個網段的人都能開、都能改。**開了「送到後台」就等於同網段的人都能把活動送進去**（正式機那條由 n8n 的 `is_prod` 擋掉驗證，但匯入上線還是做得到）——只放在辦公室網段或 VPN 後面。
- 兩個人同時改同一個活動，晚存的人會被擋、換成對方版本並提示。改不同活動互不影響。
- 網頁用 `file://` 或不帶後台開，會變單機模式，只存在自己瀏覽器。
