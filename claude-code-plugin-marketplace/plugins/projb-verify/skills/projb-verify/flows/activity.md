---
feature: activity
kind: activity
triggers: ["驗活動", "驗上線活動", "驗 XX 活動", "檢查排行獎結算信", "活動 verify"]
---

# 活動上線驗證流程（verify-claude 容器）

驗「上線活動」每種內容是否正常：用測試帳號調時間→玩→調到剛結束收排行獎結算信→改回原時間。這套由 `verify-claude` 容器執行，本流程只負責送 job、收結果、整理回對話。

**鐵則：登入、改時間、送封包、改時間回去，全交給容器（`act-backend.py`、`run-activity-verify.sh`、protobuftester）。不要自己手刻改活動時間或送封包。** 只有一個例外可以自己做：第 2 步組 `acts` 時查一次 `activityList`（唯讀、不改任何東西）。

容器跟本機同一台，全程 `127.0.0.1`。

## 1. 健康檢查

```bash
curl -s http://127.0.0.1:18790/health
```

- `claude_login:false` → 請在這台跑 `docker exec -it verify-claude claude` 登入一次（互動式 OAuth，代替不了）。
- `busy:true` → 正在驗別批，一次一批；等它或 `/cancel`。
- 連不到 → `docker logs --tail 50 verify-claude`。

## 2. 組 `acts`

查目標後台每筆活動的原始時間與內容。連線資料在本機 `/opt/verify-claude/.env` 指的目標清單或 n8n。

1. `POST <base_url>/loginJson` body `{"account":..,"password":..}`，`code=="0"` 才成功，取 Set-Cookie。
2. 帶 cookie `GET <base_url>/activityList?page=1&limit=1&set_id=<活動ID>`，於 `data[]` 取 `_id` 相符那筆。
3. 每筆組成：

```json
{"_id": 37001, "format_start": "2026-10-01 00:00:00", "format_end": "2026-10-08 00:00:00",
 "types": [37001], "cross_server": []}
```

- `format_start`／`format_end`：`start_at`／`end_at`（時間字串格式由 server 控制，照回傳值格式化；不確定看容器端 `act-backend.py` 的 `fmt()`）。
- `types`：`act_func[].type`。`cross_server`：`act_func[0].cross_server`（無則 `[]`）。

## 3. 開回報接收端

```bash
JOB=$(date +%Y%m%d-%H%M%S)-$RANDOM
CBTOKEN=$(head -c16 /dev/urandom | od -An -tx1 | tr -d ' \n')
OUT=/tmp/verify-$JOB.jsonl
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/verify-receiver.py" --port 8890 --token "$CBTOKEN" --out "$OUT" --stop-on-final &
```

容器回報走 `http://host.docker.internal:8890`；接收端自動抹掉帳密，`$OUT` 不含密碼。

## 4. 送 job

```bash
printf '%s' '{"job_id":"'$JOB'","target":"<目標代號>","callback":"http://host.docker.internal:8890",
 "callback_token":"'$CBTOKEN'","acts":[ ...第 2 步... ]}' | \
curl -s -m 60 -X POST http://127.0.0.1:18790/verify \
  -H "X-Verify-Token: $(cat /opt/verify-claude/data/work/service.token)" \
  -H "Content-Type: application/json; charset=utf-8" --data-binary @-
```

回應：`202` 收下；`400` 資料錯或 Claude 沒登入；`403` 不准驗（正式機／`is_prod`）；`409` 正在驗別批。

指定測試帳號（不帶則用 `verifybot`）：加 `"game":{"account":..,"password":..}`；平行多隻加 `"games":[..]`（最多 3）。

## 5. 讀結果回報

輪詢 `cat "$OUT"`，一行一則 JSON：`{"event":{"pct","msg"}}` 進度；`{"verify_acts":{"<ID>":{"ok","items","degraded"}}}` 已驗完；`{"verify":{...}}` 最終結果（收到即跑完）。

判定：`ok` 假＝**沒過**（看 `error`）；有 item `status=="partial"` 或 `degraded`＝**部分**（看 `items`）；否則 **過**。每種內容一行「活動 → 內容 → 過／部分／沒過（＋原因）」回對話。

## 6. 收尾

確認最終結果每筆有 `time_restored`（容器自己改回時間，含掛掉後掃尾）。需要時 `docker exec verify-claude bash /opt/verify/sweep-restore.sh`。接收端有 `--stop-on-final`，通常已自結束。

取消：`printf '{"job_id":"%s"}' "$JOB" | curl -s -X POST http://127.0.0.1:18790/cancel -H "X-Verify-Token: $(cat /opt/verify-claude/data/work/service.token)" -H "Content-Type: application/json" --data-binary @-`（會先把時間改回去）。

## 限制

- 一次一批（`409`）；同時最多 3 隻（`MAX_WORKERS`）。
- 只驗非正式機（三道守門，正式機／`is_prod` 回 `403`，別繞）。
- 會改測試帳號的道具／等級／角色／排行分數，並建一個退不掉的公會。
- settle 收結算信那幾分鐘，該時段登入的任何玩家都會收到結算信，所以只准本地／測試機，驗完立刻改回。

## 每種活動怎麼玩、怎麼算正常（源頭在本 plugin）

每種活動內容的玩法與判定說明，源頭就在本 plugin 的 `flows/activity/`，依類型一份、git 追蹤，開發者和企劃直接改這裡：

- `flows/activity/_main.md`：容器裡那隻 Claude 的主流程（原 `verify-activities.md`）。
- `flows/activity/_common.md`：共通規則（排行分數、排行獎寄信、任務獎勵、活動商店、買東西、略過）。
- `flows/activity/<類型>.md`：每種活動一份。範例只保留 `4001.md`，新活動就照它的格式加一份。

**改完用 `scripts/publish-flow.sh` 提交並套用**（見 SKILL〈新增／調整流程〉）：commit、push main 後，projb 測試機上的 `/opt/verify-claude/sync-guide.sh` 會拉 git、把 `_common.md` ＋各類型檔組成容器的 `play-guide.md`（各類型檔第一行 `# ` 還原成 `### `）、`_main.md` 當 `verify-activities.md`，用容器的 `slice_guide` 驗過才以唯讀單檔掛載蓋掉映像內建那份。不用重包映像、不用重啟容器，下一次驗活動就生效；紀錄在 `/opt/verify-claude/guide-sync.log`。

## 設定值

| 項目 | 值 |
|---|---|
| 容器名 | `verify-claude` |
| 服務 API | `http://127.0.0.1:18790`（→ 容器 8790） |
| 服務門票 | `/opt/verify-claude/data/work/service.token` |
| compose 目錄 | `/opt/verify-claude` |
| 玩法說明同步 | `/opt/verify-claude/sync-guide.sh`（組好的檔在 `/opt/verify-claude/guide/`，勿手改） |
| 回報位址 | `http://host.docker.internal:8890` |

細節：`docker exec verify-claude cat /opt/verify/service/README.md`。
