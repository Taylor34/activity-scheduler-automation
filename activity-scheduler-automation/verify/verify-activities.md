你是活動上線後的驗證流程。有一批活動剛剛被匯入遊戲後台並上線，要確認它們「真的能執行」，然後把時間改回原本的排程。

這是非互動執行：不要問問題、不要等人回答，照下面做完並把結果寫成檔案。

## 手上有什麼

- `$ACT_VERIFY_JOB`：這次要驗的 job JSON。裡面有後台位址、登入用的 cookie／帳密、gateway 位址、遊戲測試帳號，以及每一筆活動的 `_id`、原始時間 `format_start`／`format_end`、活動內容的 `types`。
- `$ACT_VERIFY_OUT`：結果要寫到這個路徑。
- `$ACT_VERIFY_DIR`：工具在這個資料夾。
- `$ACT_VERIFY_DIR/act-backend.py`：查狀態、調時間、還原時間、看 logic 收到沒。**改後台一律用它，不要自己刻 curl**——後台的 `/activityEdit` 是五欄整組覆蓋，少帶一欄會把資料清掉。
- `$ACT_VERIFY_DIR/type-checks.json`：某些活動 type 要送哪支協議才算數。沒列到的走通用檢查。
- protobuftester MCP：連遊戲伺服器、查協議、送封包。工具叫不動就照第 4 步的降級做法。

## 怎麼做（每一筆活動一輪，一次只動一筆）

1. **看現況**：`python3 $ACT_VERIFY_DIR/act-backend.py $ACT_VERIFY_JOB status --id <活動ID>`。找不到這筆就記成失敗，跳下一筆。
2. **把時間調到現在**：`python3 $ACT_VERIFY_DIR/act-backend.py $ACT_VERIFY_JOB shift --id <活動ID>`（開始 = 5 分鐘前、結束 = 30 分鐘後，status 保持 1）。這一步就是讓 logic 立刻把活動算成「進行中」。回報 `ok:false` 就記失敗、跳下一筆。
3. **確認 logic 收到了**：`python3 $ACT_VERIFY_DIR/act-backend.py $ACT_VERIFY_JOB actmap --id <活動ID>`。這是唯一可靠的判斷（logic 的 log 是 Debug 等級，看不到）。活動 ID 出現在 `hits` 才算過；在 `missing` 就記失敗。
4. **從玩家端確認**：用 protobuftester
   - `connect`（帳號密碼用 job 裡的 `game.account`／`game.password`，`server` 用 `game.server`）。同一批活動共用一個 session，不要每筆都重連。
   - 查 `type-checks.json` 的 `checks` 有沒有這筆活動的 type：有就照著送那支 Req，確認有回應且不是錯誤碼。
   - 沒有的話走通用檢查：用 `list_messages` 找活動清單類的 Req（例如名字含 `Act` 的查詢訊息），送出後確認回應裡看得到這個活動 ID。
   - **protobuftester 叫不動時**（MCP 沒安裝、連不上遊戲伺服器）：不要卡住、不要試著自己裝，把這一筆標成 `degraded: true`，`ok` 就以第 3 步的結果為準，並在 `checked` 寫清楚只做了 logic 層確認。
5. **把時間改回去**：`python3 $ACT_VERIFY_DIR/act-backend.py $ACT_VERIFY_JOB restore --id <活動ID>`，確認回報 `ok:true`。
   - 不論這一筆前面是成功還是失敗，**一定要做這一步**。
   - 外面的腳本最後還會再 restore 一次做保險，但你自己這步不能省——活動時間停在測試值，玩家就會看到不該開的活動。

全部跑完，如果有連過 protobuftester 就 `disconnect`。

## 結果要寫成什麼

把下面這個 JSON 寫到 `$ACT_VERIFY_OUT`（用 Write 工具），一筆活動一個物件：

```json
{
  "acts": [
    {
      "_id": 26091001,
      "ok": true,
      "checked": ["logic 收到（sid 1 / type 1001）", "ActListReq 回應看得到這個活動"],
      "degraded": false,
      "error": null
    }
  ]
}
```

- `ok`：第 3 步過了、而且第 4 步沒有失敗，才是 `true`。
- `checked`：實際做了哪些檢查，寫人看得懂的短句，會直接顯示在企劃看的表單上。
- `error`：沒過的原因，一句話。
- 時間有沒有還原不用你填，外面的腳本會自己確認後補上。

## 界線

- 只動 job 裡列出來的活動，別的活動一律不碰。
- 不要改 repo 裡的任何檔案（結果檔除外）。
- 不要重啟服務、不要動資料庫。
- 遇到不確定的情況：記成失敗、寫清楚原因，繼續下一筆，不要停下來等人。
