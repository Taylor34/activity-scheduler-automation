---
name: projb-verify
description: "要驗證 projb 遊戲的某個功能或某個上線活動時自動使用，使用者不必指名工具。照企劃維護的『測試流程』跑：某功能怎麼驗、某活動怎麼驗，一個功能一份流程 .md。涵蓋 proto 功能驗證（送收封包、查欄位、GM）與活動上線驗證（調時間→玩→收排行獎結算信→改回）。凡是『驗證某功能／驗某活動／測 XX 是否正常／照流程驗／檢查某協議行為／活動 verify』的請求都觸發。新增或調整測試流程也用本技能。"
---

# projb 功能／活動驗證

照「測試流程」驗證 projb 的功能或活動。流程由企劃維護，**依功能分、一個功能一份 `.md`**，放在本技能的 `flows/`（git 追蹤）。流程 `.md` 只有被用到時才讀，平常不佔 context。

## 怎麼跑

1. **認出要驗哪個**：使用者說「測 XX 功能」「驗 OO 活動」。
2. **找流程**：先定流程目錄 `FLOWS`——projb 測試機上有可修改的 checkout `/srv/projb-src/.team-marketplace` 就用它（先 `git -C /srv/projb-src/.team-marketplace pull -q --ff-only` 拿最新），`FLOWS=/srv/projb-src/.team-marketplace/plugins/projb-verify/skills/projb-verify/flows`；沒有就用 `FLOWS=${CLAUDE_PLUGIN_ROOT}/skills/projb-verify/flows`。`ls "$FLOWS"`，挑對應那支，**只讀那一支**。找不到對應的 → 回報沒有這個流程，問使用者要不要新增（見下方）。
3. **照流程跑**：流程 `.md` 寫了要用哪個工具、送什麼、查什麼、怎麼判定。照它做，不要自己臨場發揮。
4. **回報**：每項一行「功能／內容 → 過／部分／沒過（＋原因）」回在對話。

## 能用的工具（流程會指定用哪個）

- **proto 功能驗證** → `protobuftester` MCP：連 server、送 Req、查 Ack／Ntf、下 GM。查協議用它的 `list_messages`／`get_message_schema`，不要 grep proto 檔。
- **活動上線驗證** → `verify-claude` 容器（調時間→玩→收排行獎結算信→改回）。做法在 [flows/activity.md](flows/activity.md)。

容器與 server 一律在同一台（開發人員本機，或企劃的 Telegram 機器人在 projb 測試機上），打 `127.0.0.1`。

## 新增／調整流程（開發者、企劃）

使用者說「修正／調整 XX 的驗證流程」「XX 流程改成…」「新增 XX 流程」→ 直接改、改完就提交並套用，不用再要使用者去 commit：

1. **在可修改的 checkout 改**：projb 測試機（含 Telegram 機器人）是 `/srv/projb-src/.team-marketplace`（TG 機器人只能改 `/srv/projb-src` 底下的檔），開發機用自己的 team_marketplace clone。先 `git -C <checkout> pull -q --ff-only`。**不要改 `${CLAUDE_PLUGIN_ROOT}`（plugin cache）裡的檔。**
   - **功能流程**：`flows/<功能>.md`，新增照 [flows/_template.md](flows/_template.md) 的格式。
   - **活動玩法說明**（容器裡那隻 Claude 讀的）：`flows/activity/` 下——`_common.md` 共通規則、`_main.md` 主流程樣板（`{{GUIDE}}` `{{JOB}}` `{{OUT}}` `{{DIR}}` 佔位不要動）、每種活動一份 `<type>.md`。**`<type>.md` 第一行必須是 `# <type 數字> <名稱>`**（組檔時還原成 `### `，容器按標題裡的 type 數字切段落）；新活動就照這格式加一份。
   - 只改使用者要改的那段，改完把改動前後重點講給使用者聽。
2. **提交並套用**：`bash "${CLAUDE_PLUGIN_ROOT}/scripts/publish-flow.sh" "<改了什麼，一句話>"`（開發機加 `TEAM_MARKETPLACE=<checkout>`）。
   它只收 `flows/` 底下的變更 →（projb 測試機上、活動玩法有改時）先用容器的切段落程式驗格式 → commit → 推上 team_marketplace main → 跑 `/opt/verify-claude/sync-guide.sh` 組成容器的 `play-guide.md`／`verify-activities.md` 並套用。**不重啟容器、不重包映像，下一次驗活動就用新的。**
   - 驗格式沒過 → 不 commit、不推，容器維持舊版：照錯誤訊息修好再跑一次。
   - 只想把 git 最新版重新套用到容器（例如別人在開發機改完 push）：`/opt/verify-claude/sync-guide.sh`。
3. **回報**：commit 說明＋「已套用，下一次驗活動生效」，或失敗原文。

只改流程內容（`flows/` 底下）不用升 plugin 版本號：projb 測試機直接讀 git checkout；開發機要等下次 plugin 升版才會在 cache 看到。
