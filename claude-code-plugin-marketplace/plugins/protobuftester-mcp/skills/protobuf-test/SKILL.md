---
name: protobuf-test
description: "對遊戲伺服器（proja_server / gameserver）做任何協議層工作時自動使用，使用者不必指名 protobuftester 或 MCP。涵蓋：查或列出有哪些訊息／協議（某系統的 Req/Ack/Ntf、某訊息的欄位結構）、連線與切換要連的伺服器、送或收 protobuf 封包、測某個 API、下 GM 指令（加資源／道具／角色，設等級／VIP）、收聊天或廣播推播（nchan）與送聊天、切換要測的專案（PROJA / PROJB…）的 proto 來源、以及驗證剛開發或修改的 server 功能。提到 MsgID、GmReq、協議、封包、Ack、Ntf、聊天、頻道、推播、驗證伺服器行為，即使沒提 protobuftester 也觸發。查協議定義一律用本技能的 list_messages / get_message_schema，不要讀或 grep proto 檔。"
---

# ProtoBufTester MCP 操作指南

透過 `protobuftester` MCP，對遊戲伺服器（proja_server / gameserver）進行 ProtoBuf 網路測試與驗證。**只要是跟協議 / protobuf / 遊戲伺服器 API / 聊天推播有關的測試或驗證，就自動用這個 MCP——使用者用自然說法即可（例如「看看遊戲有哪些跟夥伴相關的協議」「驗證這個登入功能」「測一下加夥伴有沒有扣資源」「收一下世界頻道的聊天」），不需指名 protobuftester。** 連「查有哪些協議／訊息」都用本 MCP 的 `list_messages` / `get_message_schema`，不要去讀或 grep proto 檔；不要自己手刻 socket 或猜訊息結構。

核心能力：動態組裝／解析**任意** protobuf 訊息、送收封包、GM 指令、收送聊天（nchan 推播）、以及**切換各專案的 proto 來源**（PROJA / PROJB / 未來新專案）。

## proto 來源的新模型（先讀）

協議定義**直接讀自你指定的專案 proto 目錄**（例如 proja 客戶端的 `GameClient/ExTools/protobuf/proto`），**只讀取、不複製、不編譯、不產生任何檔案**，也不參與各專案自己的 pb 建置流程。倉庫裡沒有 `proto/`、`generated/`、編譯腳本。

- 每個專案記成一個 **profile**（名稱由使用者取，例如 `PROJA`、`PROJB`），記在 `.pbt_local.json`（每機獨立、不進版控）。
- 切換：`use_proto_source("PROJB")` 立即生效、不需重啟。來源 proto 更新後用 `reload_protos` 重讀。
- **沒有 `rebuild_protos` / `proto_status` 了**（舊的 copy+編譯模型已移除）。

## ⚠️ 工具不存在時：立刻叫用 setup，不要自己探查

**若本技能的工具（`list_messages` / `get_message_schema` / `connect` …）不在你的工具清單中，或呼叫時顯示 MCP 未連線**——代表 protobuftester 尚未安裝或 MCP 沒起來。此時**你應該做的第一件事**：

1. **立刻叫用 `protobuftester-mcp:protobuftester-setup` 技能**——它會詢問使用者要把 protobuftester 裝到哪、要連哪台 server，並 clone、暖相依快取、記住設定。
2. 完成後**不用重開**：MCP 啟動器會在幾秒內自動接上真正的 server。用 ToolSearch 重新找 protobuftester 的工具，再繼續原本的任務。

**不要**做這些事來繞過（都是浪費時間，且得不到正確答案）：
- ❌ 用 shell 跑 `claude mcp list`、`ls`、`find` 等去「診斷」或找專案。
- ❌ 去讀 / grep / 猜 proto 檔或訊息結構。
- ❌ 反問使用者「是哪個遊戲／檔案在哪」——安裝好 MCP 後你就查得到，不需要問。

**沒有這個 MCP 就查不到協議定義**，探查與猜測只會給出錯誤答案。

## 前置條件與模式

- **唯一硬前置是可存取 protobuftester 的 git remote（團隊 GitLab）**。uv 由 plugin 自帶：MCP 啟動器 `hooks/launch.sh` 會在背景把 uv 裝進 Claude Code 設定目錄下的 `team-uv/bin`（預設 `~/.claude/team-uv/bin`，所有 Team plugin 共用一份），不依賴 PATH 或 shell rc，跨 Windows / WSL 一致。
- **首次安裝跑 `/protobuftester-setup`**：plugin **不會自動 clone**（MCP 啟動無法互動詢問位置）。首次找不到 protobuftester 時，跑 `/protobuftester-setup`——它會**問你要裝到哪**（預設 `~/.protobuftester`，或指定既有 checkout 與 GUI 共用）、**問你要連哪台 server**，並 clone、暖快取。設定寫在檔案裡（`~/.protobuftester-home` 與 `<安裝位置>/.pbt_local.json`），不依賴 shell rc。設定後**不用重開**，工具會自動出現在同一個對話裡。
- **protobuftester 會自動更新**：每次 MCP 啟動時，plugin 會對安裝位置跑 `git pull --ff-only`，拉到遠端最新版（最多等 10 秒）。本機沒 commit 的改動（例如 `.pbt_local.json`）不會被覆蓋；沒網路、逾時或和本機改動衝突時，就沿用現有版本照常啟動。正在該 checkout 開發、不想被拉動時，設環境變數 `PBT_NO_AUTO_UPDATE=1`。
- **`/mcp` 看不到 protobuftester 工具時**（尚未安裝或 clone 失敗）：見上方「⚠️ 工具不存在時」——**直接叫用 `protobuftester-mcp:protobuftester-setup` 技能**，跑完工具會自動出現。不要用 shell 探查。
- **安裝位置與 proto 來源都是「使用者的決定」，不要替他決定**：開發機若想讓 GUI 與 MCP 共用同一份 checkout，那是**使用者自己選**（`/protobuftester-setup` 會問）。proto 來源同理：**不可以因為某處有 proto 目錄就自作主張指過去**，要問使用者、用 `set_proto_source(name, path)` 記住，見「切換／更新 proto 來源」。
- protobuftester 有兩種模式，**可同時開啟一個 GUI + 任意數量的 MCP（互不干擾）**：
  - GUI 模式：`python main.py`
  - MCP 模式：`python main.py --mcp`（或 `python mcp_server.py`）——安裝本 plugin 後會自動以此模式註冊。
- **只有 GUI 有單例守衛**（禁止同時開兩個 GUI）。MCP 不做單例限制：多個 Claude Code session 各自啟動 server、`/mcp` 重連時新舊行程並存，都是正常的。

## 核心工作流程

1.（第一次／換專案時）**確認 proto 來源**：`get_proto_source` 看目前用哪個專案；沒設就問使用者專案的 proto 目錄在哪 → `set_proto_source(name, path)`（例如 `PROJA`）。要切別的專案用 `use_proto_source(name)`；來源 proto 更新了用 `reload_protos`。
2. **連線**：`connect(game_username, game_password)` → 記下 `session_id`（登入後會自動訂閱 nchan 推播）。
3. **查訊息**：`list_messages` / `get_message_schema` / `get_message_template`。
4. **送請求**：`send_request(session_id, message, params)`。
5. **收推送**：`poll_notifications(session_id)`（TCP Ntf，很多結果是非同步 Ntf）；`poll_push_messages(session_id)`（nchan 推播：聊天 ChatNtf、廣播）。
6. **GM**：`send_gm` 或 `gm_add_*` 批次。
7. **聊天**：`chat_send` 送、`poll_push_messages` 收。
8. **遊戲裡走 web 的流程**（例如購買）：`web_request`。
9. **收尾**：`disconnect(session_id)`。

## 工具清單（27）

### 連線管理
| 工具 | 說明 |
| --- | --- |
| `connect(game_username, game_password, server="", server_id=0, subscribe_push=True)` | 建立 session（版本→登入/自動註冊→TCP→遊戲登入→訂閱 nchan 推播），回傳 `session_id`、本次連的 `server_url`、摘要與 `push` 狀態。`server` 覆寫的是遊戲 TCP 位址，不是認證 server。 |
| `disconnect(session_id)` | 中斷並移除 session（含推播訂閱）。 |
| `list_sessions()` | 列出所有 session。 |
| `session_status(session_id)` | 查單一 session 狀態（含推播狀態）。 |

### 伺服器設定（要連哪台）
| 工具 | 說明 |
| --- | --- |
| `get_server_config()` | 查目前 `connect` 會連到哪個認證伺服器與來源（`resolved_from`＝`env`／`remembered`／`default`）。使用者問「現在連哪台」就用它。 |
| `set_server_url(url)` | 改連別台並記住（`.pbt_local.json`，每機獨立、不進版控）。給完整位址如 `http://127.0.0.1:8090`，未帶 `http://` 會自動補。**下次 `connect` 生效、不需重啟**；已連線的 session 不受影響。若回傳帶 `warning`，代表 `PBT_SERVER_URL` 環境變數蓋過了設定，要提醒使用者。 |

### 訊息 / schema 查詢（不需 session）
| 工具 | 說明 |
| --- | --- |
| `list_messages(filter="", kind="")` | 列出目前 proto 來源的所有 MsgID；`kind` = req/ack/ntf/other。 |
| `get_message_schema(message)` | 完整遞迴 schema（欄位、型別、repeated/map/enum、巢狀、對應 Ack）。 |
| `get_message_template(message)` | 可填值的最小 JSON 模板。 |

未設定 proto 來源時，這三個會回 `ok=false` 並附 `proto_source`（目前設定與候選）。

### proto 來源（各專案，可切換）
| 工具 | 說明 |
| --- | --- |
| `get_proto_source()` | 查啟用中的 profile、實際讀的目錄、所有 profile、偵測到的候選，以及登錄表狀態（`loaded`、`messages`）。`source.resolved_from=None`＝尚未設定。 |
| `set_proto_source(name, path)` | 新增／更新一個專案的 proto 目錄 profile（`name` 如 `PROJA`、`PROJB`），切換到它並立即重載。路徑不存在或沒有 `.proto` 會拒絕；載入失敗會切回原本的 profile。 |
| `use_proto_source(name)` | 切換到既有 profile（例如 PROJA→PROJB）並立即重載，不需重啟。 |
| `remove_proto_source(name)` | 移除 profile（只刪記憶，不動該目錄）。 |
| `reload_protos()` | 重新讀取目前來源目錄（來源 proto 更新後用），立即生效。 |

### 送包 / 收包（TCP）
| 工具 | 說明 |
| --- | --- |
| `send_request(session_id, message, params={}, timeout=5.0, await_response=True)` | 送任意 Req 並等待 Ack/CommonAck。`params` 欄位名用原始 proto 名稱（如 `PlayerID`）。 |
| `send_gm(session_id, cmd, timeout=3.0, await_response=True)` | 送 GM 指令（GmReq）。 |
| `poll_notifications(session_id, max_items=50)` | 取出伺服器經 TCP 推送的 Ntf。聊天等 nchan 推播請改用 `poll_push_messages`。 |

### 推播（nchan）/ 聊天
| 工具 | 說明 |
| --- | --- |
| `push_status(session_id)` | 推播訂閱狀態：是否已連、`push_url`、token、收到／待取幾則、最近錯誤、已知頻道對照。 |
| `push_connect(session_id, url="", token="", timeout=10, channel_names=None)` | （重新）訂閱。一般不必手動——`connect` 收到 `PushTokenNtf` 會自動訂閱；用於自動訂閱失敗要重試、登入回應沒給 `push_url` 要手動指定、或登記已知頻道名讓訊息能標示來源頻道。 |
| `push_disconnect(session_id)` | 中斷推播訂閱（TCP 不受影響）。 |
| `poll_push_messages(session_id, max_items=50)` | 取出推播訊息（`ChatNtf`、跑馬燈、公會廣播…），每筆含 `msg_id`、`cmd`、`name`、`sid`、`channel_crc`／`channel`、`data`。 |
| `chat_send(session_id, channel, text, type=0, timeout=3)` | 送聊天（`ChatSendReq`，走 TCP）；內容由推播回來。 |

### HTTP web 請求
| 工具 | 說明 |
| --- | --- |
| `web_request(session_id, url, body=None, mode="json", timeout=15)` | 照 proja 客戶端的方式送 HTTP 請求，給遊戲裡走 web、不走 TCP 協議的流程用（例如購買）。`url` 可以寫 `{pay_url}`／`{auth_url}`／`{channel_url}`／`{server_url}`，會換成該 session 登入時 `/version` 回的網址（`session_status` 的 `web_bases` 看得到）；完整 `http(s)://` 網址照用；其他相對路徑接在網關後面。`mode`：`json`＝JSON 原樣 POST（client 的 `SendNormalWebRequest`）、`signed`＝body 轉 base64 放表單 `data`＋HMAC-SHA1 `signature` 標頭（client 的 `SendWebRequest`）、`get`＝單純 GET。回傳 `ok`（HTTP 2xx）、`status`、`json` 或 `text`。 |

### GM 批次
| 工具 | 說明 |
| --- | --- |
| `gm_add_all_beauties(session_id)` / `gm_add_all_patrons(session_id)` | 添加所有夥伴 / 角色。 |
| `gm_add_max_resources(session_id, amount=999999)` / `gm_add_all_items(session_id, count=999)` | 添加滿資源 / 所有道具。 |

## 切換／更新 proto 來源

**proto/generated 已不存在；協議定義即時讀自使用者指定的本地目錄**——可能是 proja client、PROJB 或其他專案；**每台機器路徑和版本都不同，沒有固定 baseline**。所以：

1. **確認／選來源**：`get_proto_source()`。
   - `source.resolved_from` 為 `None`（未設）→ **停下來問使用者這個專案的 proto 目錄在哪**，把 `candidates`（若有）列給他挑，或請他給本機路徑 → `set_proto_source(name, path)` 記住（`name` 例如 `PROJA`、`PROJB`）。
   - 已設 → 把目前來源顯示給使用者確認；要切別的專案就 `use_proto_source(name)`。
2. **切到既有 profile**：`use_proto_source("PROJB")` → 立即重載，同一連線、不需重啟；之後查詢與送收都用新定義。
3. **使用者說「切到 XXX」但那個專案還沒設定過**（沒有這個 profile）：`use_proto_source` 會回 `ok=false` 並列出現有 profiles。**這時一定要停下來問使用者那個專案的 proto 目錄在哪**，拿到使用者給的路徑才 `set_proto_source("XXX", <路徑>)`（記住後會自動切過去）。
4. **更新**：來源 proto 檔有變（例如 server 端改完 proto 同步到客戶端專案）→ `reload_protos()` 重讀。
5. 以上都**不複製、不編譯、不產生檔案**。

> **絕對不要自己找 proto 目錄**：不要用 `ls` / `find` / `glob` / Bash 去掃硬碟找 `.proto`，也**不要把 `candidates` 偵測到的目錄直接拿來用**——`candidates` 只是「列給使用者挑」的建議，最終用哪個路徑一律由使用者決定。沒設定就問、問到才 `set_proto_source`。這跟安裝位置一樣，是**使用者的決定，不是你的**。

## GM 指令（send_gm）

GM 指令由 server 端 GM handler 的指令表定義。**需要某指令的確切參數、或下表未列的指令時，讀 server 端對應的 handler 函式**。

### 範例指令（實際清單依各專案而定）
| 指令 | 語法 | 說明 |
| --- | --- | --- |
| `addres` | `addres <資源ID> <數量>` | 加資源 |
| `allitem` | `allitem <數量>` | 加所有道具 |
| `level` | `level <等級>` | 設玩家等級 |
| `vip` | `vip <等級>` | 設 VIP 等級 |
| `mail` | `mail` | 寄測試郵件給自己 |
| `kick` | `kick` | 踢自己下線 |

> GM 指令需 server 端開啟 GM 開關才有效；回應多為 `CommonAck` 或非同步 Ntf。

## 聊天與推播（nchan）

範例伺服器的聊天／廣播**不走遊戲 TCP**，走 nginx 的 **nchan** 模組（pub/sub + WebSocket）：

1. `/auth` 回應帶 `push_url`（例如 `ws://host:9002/channels`）。
2. 遊戲登入後，server 由 TCP 推 `PushTokenNtf.AccessToken`。client 連 `<push_url>?token=<AccessToken>`（子協議 `ws+meta.nchan`）。
3. 每則推播＝`id:` 等 metadata ＋ 16 byte 標頭（`cmd`、`crc32(channel)`、`sid`、`length`）＋ protobuf payload。
4. 聊天：`ChatSendReq` 走 TCP 送出，`ChatNtf` 由推播回來。

`connect` 預設 `subscribe_push=True`：收到 `PushTokenNtf` 就自動訂閱，回傳的 `push` / `push_note` 會說明結果；連不上推播不影響 TCP。推播訊息另外緩衝，用 `poll_push_messages` 取（不混進 `poll_notifications`）。nchan 會先補送歷史訊息，剛訂閱時會一次收到多筆。

> **重要（非顯而易見）**：有些伺服器**不是一登入就下發** `PushTokenNtf`，而是收到 `ActivityListReq`（進遊戲後要活動清單）等請求才推（見 server 的 `player_activity.go`）。**若 `push_status` 顯示沒收到 token、聊天收不到**，先 `send_request(sid, "ActivityListReq", {})`，token 到了就會自動訂閱。

**驗證聊天**：`connect` → `send_request(sid, "ActivityListReq", {})`（確保拿到推播 token）→ `chat_send(sid, "World", "hello")` → 等 1～2 秒 → `poll_push_messages(sid)` 應收到自己的 `ChatNtf`（`Channel`、`Text`、`SenderID`）。頻道名：World（本服）、Guild（公會）、Cross（跨服）、CrossMarriage、TradeInvite…，詳見 `get_message_schema("ChatSendReq")`。

## 商品購買（驗證儲值、禮包類活動）

本地測試時可走金流服務的沙盒模式：TCP 下單（`OrderReq`）→ 用 `web_request` 打金流服務的沙盒回調 → `poll_notifications` 確認到帳。
實際網址、簽章方式與商店類型依各專案的金流服務而定，這裡不列出。

## 重要協議行為

- **`params` 欄位名用原始 proto 名稱**（如 `PlayerID`）；不確定就先 `get_message_schema` / `get_message_template`。來源 proto 沒有的欄位會被忽略。
- **並非每個 Req 都有專屬 Ack**（如 `GmReq`、`ChatSendReq`、`BankUpgradeReq`）——回應走 `CommonAck` 或非同步 Ntf。`send_request` 回 `timeout=true` 不代表失敗，**改用 `poll_notifications` 查非同步回應**。
- **CommonAck**：`response.is_common_ack=true` 時看 `response.data.code`（`OK`=成功）與 `.api`（對應請求）。
- **enum 渲染為名稱**（如 `_GmReq`、`OK`），不是數字。
- **並行模型 → 多帳號用多 session**：不同 `session_id` 完全並行；同一 session 的等待型 `send_request` 會自動序列化。

## 驗證工作流程（server 功能開發完後）

當 server 端功能開發/修改完，用此流程驗證是否符合預期：

1. 若動到 proto：`reload_protos`（來源 proto 已更新即可，立即生效）。
2. `connect` 測試帳號（必要時先用 `gm_add_*` / `send_gm` 佈置前置資料，例如加資源、加夥伴、設等級）。
3. 針對修改的功能送對應的 `send_request`（用 `get_message_schema` 確認欄位），檢查 Ack 內容是否如預期。
4. `poll_notifications` 檢查 TCP 推送；聊天／廣播類改 `poll_push_messages`（很多狀態變更是以 Ntf／推播送出）。
5. 比對實際回應 / 推送與「預期行為」，回報是否符合；不符則指出差異（欄位值、錯誤碼、缺漏的推送）。
6. `disconnect`。

**範例（夥伴）**：驗證「新增夥伴 API 會正確扣資源並推送夥伴清單」→ `connect` → `gm_add_max_resources` → `send_request("BeautyPatronizeReq", {...})` → 檢查 `CommonAck.code==OK` → `poll_notifications` 確認有 `BeautyListNtf` / `ResNtf` 且數值正確。

**範例（聊天）**：驗證「送世界聊天會廣播給同服玩家」→ `connect` → `send_request("ActivityListReq", {})` → `chat_send("World", "hi")` → `poll_push_messages` 確認收到 `ChatNtf`（`Channel=World`、`Text=hi`）。

## 常見情境

- **連線**：`connect(game_username="test01", game_password="test01")` → `session_id`（不存在自動註冊）。
- **切專案**：`use_proto_source("PROJB")`（已記過）；或 `set_proto_source("PROJB", "D:/.../proto")` 新增並切換。`get_proto_source` 查現在用哪個。
- **改連別台 / 查現在連哪**：`set_server_url("http://127.0.0.1:8090")` → 下次 `connect` 就連本地（免重啟）；`get_server_config()` 查目前目標與來源。
- **查+送**：`list_messages(filter="Beauty")` → `get_message_template("BeautyListReq")` → `send_request(sid, "BeautyListReq", {})`。
- **GM**：`send_gm(sid, "addres 1 999999")` → `poll_notifications(sid)` 看 `ResNtf`。
- **聊天**：`chat_send(sid, "World", "hi")` → `poll_push_messages(sid)` 看 `ChatNtf`。
- **一鍵養號**：`gm_add_all_beauties` / `gm_add_all_patrons` / `gm_add_max_resources` / `gm_add_all_items` → `poll_notifications`。
- **多帳號並行**：對每個帳號各自 `connect` 取得不同 `session_id`。

## 疑難排解

- **`connect` `ok=false`**：看 `error` 與回傳的 `server_url`（帳密錯 / 伺服器不可達 / 連錯台）。**「取得版本失敗」＋連線被拒＝連到的 server 沒開或位址錯**——用 `get_server_config` 確認目標，必要時 `set_server_url` 改。
- **查協議回「尚未載入 proto 來源」**：還沒設 proto 來源——`get_proto_source` 看候選，問使用者後 `set_proto_source(name, path)`。
- **`send_request` `timeout=true`**：該請求多半無同步 Ack，用 `poll_notifications`。
- **送了新訊息卻找不到**：來源 proto 更新後沒 `reload_protos`；或切錯專案（`get_proto_source` 確認啟用的是哪個 profile）；或該訊息不在目前來源的 proto 裡。
- **收不到聊天／推播**：先 `push_status` 看是否已連、有沒有 token、`last_error`。沒 token → 送 `ActivityListReq` 觸發 server 下發；連不上 → 確認 `push_url`（9002 埠）可達、server 的 nchan 有開，必要時 `push_connect` 重試。
- **MCP 沒出現 / 啟動失敗**：跑 `/protobuftester-setup`。它會檢查 plugin 自帶的 uv、位置設定檔 `~/.protobuftester-home`、以及 checkout 是否存在。**不要**叫使用者改 plugin cache 的 `.mcp.json` 或 shell rc。
- **`set_server_url` 設了卻沒生效**：看回傳有沒有 `warning`——環境變數 `PBT_SERVER_URL` 優先於設定檔，要 unset 它。
- **`web_request` 回「登入回應沒有 pay_url」**：該伺服器後台的版本列沒填平台支付地址，或 `connect` 用的 platform 對不到版本列。
- **GM 無效**：確認 server 端 GM 開關開啟，且指令/參數正確（查 `player_gm.go`）。
