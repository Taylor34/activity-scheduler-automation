# AI 應用與流程自動化範例

以一個虛構的線上遊戲團隊為情境，示範怎麼用 Claude Code、MCP 與 n8n 把營運與開發流程自動化。
兩個範例各自獨立，資料都是虛構或佔位值，下載後就能在自己電腦上跑。

| 範例 | 內容 | 怎麼開始 |
|---|---|---|
| [`activity-scheduler-automation/`](activity-scheduler-automation/) | **遊戲營運活動排程自動化**：企劃用網頁表單排活動（多人協作、即時檢查），一鍵交給 n8n 寫進遊戲後台並上線；可從試算表匯入；另設計由 Claude Code（`claude -p` + MCP）上線後驗證的流程 | 進資料夾執行 `python start-demo.py` |
| [`claude-code-plugin-marketplace/`](claude-code-plugin-marketplace/) | **Claude Code 插件市集**：把團隊的 AI 工作方式做成可版本控管、一鍵安裝的插件，含 MCP Server、Asana 任務管線、非互動 session 的白名單防護、Telegram 遠端操作 | 在 Claude Code 執行 `/plugin marketplace add ./claude-code-plugin-marketplace` |

詳細說明見各資料夾的 README。

## 工作目錄

| 目錄 | 內容 | 開發者 |
|---|---|---|
| [`activity-scheduler-automation/`](activity-scheduler-automation/) | 遊戲營運活動排程自動化：網頁表單排活動、n8n 送後台上線、Claude Code 上線後驗證，附本機 demo | 由我規劃，完成無web版本流程後，由同仁接續完善 |
| [`claude-code-plugin-marketplace/plugins/asana-tools/`](claude-code-plugin-marketplace/plugins/asana-tools/) | Asana 任務處理：OAuth 設定、任務分析、附件處理、任務管線、任務驗證 | 我完成 |
| [`claude-code-plugin-marketplace/plugins/bluestacks-tools/`](claude-code-plugin-marketplace/plugins/bluestacks-tools/) | BlueStacks 5 Android 模擬器自動化：透過 ADB 安裝 APK、啟動 app、操作 UI | 我完成 |
| [`claude-code-plugin-marketplace/plugins/coding-style-checker/`](claude-code-plugin-marketplace/plugins/coding-style-checker/) | Unity C# 程式碼規範：寫 `.cs` 時由 hook 自動檢查，另有 `/check-style` 手動檢查 | 共同制定 |
| [`claude-code-plugin-marketplace/plugins/doc-format-tools/`](claude-code-plugin-marketplace/plugins/doc-format-tools/) | 文件輸出格式：HTML（dark mode）與 Markdown 技術規格文件的標準化輸出 | 我完成 |
| [`claude-code-plugin-marketplace/plugins/projb-noncli-guard/`](claude-code-plugin-marketplace/plugins/projb-noncli-guard/) | 非互動 session 的白名單防護：Telegram bot、`claude -p`、排程開的 session 只能做允許清單上的操作 | 我完成 |
| [`claude-code-plugin-marketplace/plugins/projb-verify/`](claude-code-plugin-marketplace/plugins/projb-verify/) | 功能與活動驗證：照企劃維護的測試流程，驗證遊戲的功能或上線活動 | 由我規劃，同仁執行 |
| [`claude-code-plugin-marketplace/plugins/protobuftester-mcp/`](claude-code-plugin-marketplace/plugins/protobuftester-mcp/) | ProtoBufTester MCP Server：讓 AI 對遊戲伺服器送收 ProtoBuf 封包、下 GM 指令做測試 | 由我規劃，同仁執行 |
| [`claude-code-plugin-marketplace/plugins/python-mcp/`](claude-code-plugin-marketplace/plugins/python-mcp/) | Python MCP Server：執行 Python 程式碼，處理 Excel、Word、PDF 文件 | 由我製作初版，後續交由同仁疊代 |
| [`claude-code-plugin-marketplace/plugins/telegram-bridge/`](claude-code-plugin-marketplace/plugins/telegram-bridge/) | 透過 Telegram 遠端操作 Claude Code：bot 的安裝、設定與管理 | 我完成 |
| [`claude-code-plugin-marketplace/plugins/team-common-bundle/`](claude-code-plugin-marketplace/plugins/team-common-bundle/) | 一鍵安裝包：團隊共用的插件（asana-tools、doc-format-tools、python-mcp、coding-style-checker、bluestacks-tools） | 同仁完成 |
| [`claude-code-plugin-marketplace/plugins/proja-bundle/`](claude-code-plugin-marketplace/plugins/proja-bundle/) | 一鍵安裝包：proja 專案專用的插件（protobuftester-mcp） | 同仁完成 |
| [`claude-code-plugin-marketplace/plugins/projb-bundle/`](claude-code-plugin-marketplace/plugins/projb-bundle/) | 一鍵安裝包：projb 測試機專用的插件（projb-noncli-guard） | 同仁完成 |
| [`claude-code-plugin-marketplace/plugins/projb-project-bundle/`](claude-code-plugin-marketplace/plugins/projb-project-bundle/) | 一鍵安裝包：projb 專案的測試流程（protobuftester-mcp、projb-verify） | 同仁完成 |

## 完整工作流程

正式環境裡，一檔活動從企劃排期到在遊戲裡開出來，會經過四個站：

```mermaid
flowchart LR
    subgraph S1["① 資料來源"]
        direction TB
        GS["📄 Google 試算表<br/>（Google Drive）<br/>企劃排的活動計畫"]
        CFG["⚙️ 伺服器常數檔 const.go<br/>＋ 企劃設定表 CSV"]
    end

    subgraph S2["② 活動排程網頁"]
        direction TB
        IMP["📥 從試算表匯入<br/>轉換 → 預覽 → 合併"]
        FORM["📝 排活動<br/>下拉只列合法 ID<br/>即時檢查、多人協作"]
        DB[("🗄️ 表單後台<br/>版本號＋異動歷史")]
        SEND["🚀 送到後台<br/>切小批、逾時重試"]
    end

    subgraph S3["③ 匯入功能（n8n）"]
        direction TB
        FLOW["🔐 登入後台<br/>🔍 回查已存在的 ID<br/>✍️ 建活動、逐筆寫內容<br/>✅ 再回查確認<br/>📢 上線"]
    end

    subgraph S4["④ 遊戲後台"]
        direction TB
        API[("🎮 後台 API")]
    end

    GS --> IMP --> FORM
    CFG -. "產生器產出下拉選項" .-> FORM
    FORM <--> DB
    FORM --> SEND --> FLOW --> API
    FLOW -. "每一步回寫進度" .-> SEND

    classDef src fill:#e8f0fe,stroke:#4285f4,color:#1a1a1a
    classDef web fill:#e6f4ea,stroke:#34a853,color:#1a1a1a
    classDef n8n fill:#fde7e9,stroke:#ea4b71,color:#1a1a1a
    classDef be fill:#fef7e0,stroke:#f9ab00,color:#1a1a1a
    class GS,CFG src
    class IMP,FORM,DB,SEND web
    class FLOW n8n
    class API be
```

| 站 | 誰負責 | 做什麼 | 擋掉什麼錯 |
|---|---|---|---|
| **① 資料來源** | 企劃、工程 | 企劃在 Google Drive 的試算表排活動計畫；工程維護伺服器常數檔，企劃維護設定表 | — |
| **② 活動排程網頁** | 企劃 | 從試算表一鍵匯入並預覽，或直接在網頁上排；選項由常數檔與設定表產生，存檔有版本號和歷史 | ID 填錯、配套漏填、跨服分組對不上、多人互蓋 |
| **③ 匯入功能（n8n）** | 自動 | 唯一碰後台的地方：登入、回查、寫入、再回查、上線，每一步回報給網頁 | 重複匯入、後台回「成功」其實沒寫進去 |
| **④ 遊戲後台** | — | 活動寫入並上線，玩家看得到 | — |

> 另有選用的第 ⑤ 站：上線後由 Claude Code（`claude -p` + MCP）從玩家端驗證活動開得起來，設計與防護見 [`activity-scheduler-automation/README.md`](activity-scheduler-automation/README.md#4-ai-應用治理讓-agent-改正式資料怎麼確保安全)。

## 活動匯入流程

企劃、AI、MCP 在整條流程中各自負責的步驟：從企劃在 Google Drive 排活動計畫開始，經資料合法性檢查、產生 xlsx 與 json，先在測試服匯入、啟動、連線驗證，通過後進 git 版控，再到正式服重複同樣的匯入與驗證。每一個測試關卡失敗就停下來，找出是哪個流程出錯。

[![活動匯入流程](docs/activity-import-flow.jpg)](docs/activity-import-flow.jpg)

點圖可看原尺寸：[`docs/activity-import-flow.jpg`](docs/activity-import-flow.jpg)

## 下載與試玩 demo（約 3 分鐘）

**實際運作的畫面**：demo 啟動後的活動排程表單。左邊是活動清單，右邊編輯一個活動的時間、跨服分組與每筆內容；功能 ID、獎勵群組的下拉只列合法選項，上方狀態列即時顯示檢查結果。

[![活動排程表單運作畫面](docs/activity-form-screenshot.png)](docs/activity-form-screenshot.png)

**demo 模擬的流程**：對照上面的流程圖，demo 把「測試服」這半段搬到你的電腦上跑一遍：

| 流程圖的步驟 | demo 裡對應的是 |
|---|---|
| 企劃在 Google Drive 排活動計畫 | 網頁表單排活動，也可以「從試算表匯入」兩版虛構的試算表（初版、企劃改過的更新版） |
| AI 資料合法性檢查 | 表單即時檢查：ID 是否存在、配套是否齊全、跨服分組是否對得上，錯的當場標紅 |
| 產生 xlsx & json | 表單直接匯出後台格式的 `act_import.json` |
| MCP 匯入後台、後台檢查、活動啟動（測試服） | 「送到後台」交給 n8n：回查已存在的 ID → 匯入 → 回查確認 → 上線，每一步回報進度 |
| AI 連線測試 | 勾「上線後驗證」時，模擬 Claude Code 登入遊戲確認活動開得起來、再把時間改回去 |

遊戲後台與 n8n 由一支模擬程式代替，不會連到任何真實系統。
進 git 版控、client 端測試、正式服的步驟需要真實環境，demo 不包含。

### 1. 下載

兩種方式擇一：

- **不用 git**：本頁右上綠色 **Code** 按鈕 → **Download ZIP** → 解壓縮。
- **用 git**：

  ```bash
  git clone https://github.com/Taylor34/activity-scheduler-automation.git
  ```

### 2. 啟動活動排程 demo

只需要 **Python 3.8 以上**（[python.org 下載](https://www.python.org/downloads/)），不用安裝任何套件、不用資料庫、不用 n8n 帳號。

```bash
cd activity-scheduler-automation/activity-scheduler-automation
python start-demo.py
```

- 啟動後會自動開瀏覽器到 <http://127.0.0.1:8891/>；沒有自動開就自己貼這個網址。
- macOS／Linux 把 `python` 換成 `python3`；Windows 找不到 `python` 時改用 `py`。
- 下載 ZIP 時，資料夾名稱會多 `-main`，例如 `activity-scheduler-automation-main/activity-scheduler-automation`。

### 3. 建議的試玩順序

1. 第一次開會問名字，隨便填一個。
2. **排活動**：點左邊一筆活動，換它的類型，看功能 ID 下拉怎麼只剩合法選項、配套內容自動帶出。
3. **送到後台**：右上「匯出 act_import.json」→ 選環境「本地 8088（假的）」→「送到後台」，看分批進度與每筆結果。
4. **從試算表匯入**：工具列「從試算表匯入」→ 選「初版」用「取代目前全部」匯入 → 再選「更新版」用「依活動 ID 合併」匯入，到「記錄」頁看每筆改了什麼。
5. **多人協作**：開第二個瀏覽器分頁、換個名字，兩邊同時改同一筆，晚存的會被擋下。

「送到後台」接的是模擬 n8n 的程式，不會連到任何真實系統，畫面上的成功、跳過、失敗都是示範情境。

### 4. 關閉

```bash
python stop-demo.py
```

想從頭再玩一次：`python start-demo.py --fresh`。看全部順利的情境：`python start-demo.py --scenario ok`。

### 插件市集範例

需要 [Claude Code](https://docs.claude.com/en/docs/claude-code)。在下載的資料夾裡開 Claude Code，執行：

```
/plugin marketplace add ./claude-code-plugin-marketplace
/plugin install team-common-bundle@team-marketplace
```

各插件的用途與首次設定見 [`claude-code-plugin-marketplace/README.md`](claude-code-plugin-marketplace/README.md)。

## 授權

[MIT](LICENSE)
