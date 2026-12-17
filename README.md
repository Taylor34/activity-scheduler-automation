# AI 應用與流程自動化範例

以一個虛構的線上遊戲團隊為情境，示範怎麼用 Claude Code、MCP 與 n8n 把營運與開發流程自動化。
兩個範例各自獨立，資料都是虛構或佔位值，下載後就能在自己電腦上跑。

| 範例 | 內容 | 怎麼開始 |
|---|---|---|
| [`activity-scheduler-automation/`](activity-scheduler-automation/) | **遊戲營運活動排程自動化**：企劃用網頁表單排活動（多人協作、即時檢查），一鍵交給 n8n 寫進遊戲後台並上線；可從試算表匯入；另設計由 Claude Code（`claude -p` + MCP）上線後驗證的流程 | 進資料夾執行 `python start-demo.py` |
| [`claude-code-plugin-marketplace/`](claude-code-plugin-marketplace/) | **Claude Code 插件市集**：把團隊的 AI 工作方式做成可版本控管、一鍵安裝的插件，含 MCP Server、Asana 任務管線、非互動 session 的白名單防護、Telegram 遠端操作 | 在 Claude Code 執行 `/plugin marketplace add ./claude-code-plugin-marketplace` |

詳細說明見各資料夾的 README。

## 授權

[MIT](LICENSE)
