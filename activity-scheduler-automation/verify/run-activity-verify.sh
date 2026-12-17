#!/usr/bin/env bash
# 叫起 Claude Code 驗證剛上線的活動：把時間調到現在 → 用 protobuftester 試跑 → 時間改回去。
#
# n8n 的「驗證（叫起 Claude）」節點就是跑這支，job json 從 stdin 進來：
#     echo <base64> | base64 -d | bash run-activity-verify.sh -
# 自己手動跑：
#     bash run-activity-verify.sh verify/state/<job_id>.job.json
#
# 結果 JSON 印在 stdout 的最後一行（n8n 的「收尾」節點讀這行）；過程訊息一律走 stderr。
#
# 保險：不管 Claude 跑成什麼樣（跑完、逾時、當掉），最後一定會用 act-backend.py restore 把時間改回原本排程，
# 失敗還會重試（預設 3 次）。開頭也會先掃一次 state，把上一輪沒還原乾淨的補回去——
# 整個腳本被砍掉（n8n 取消執行、機器重啟）時就是靠這個補救，另外也可以掛排程跑 sweep-restore.sh。
# 重試完還是不行才會在結果裡把 time_restored 標成 false，表單會紅字列出來要人處理。
#
# 可以用環境變數調的東西：
#   ACT_CLAUDE_BIN      claude 執行檔（預設 claude）
#   ACT_VERIFY_TIMEOUT  最多跑幾秒（預設 900）
#   ACT_VERIFY_STATE    job／結果／log 放哪（預設這支旁邊的 state/）
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STATE_DIR="${ACT_VERIFY_STATE:-$HERE/state}"
CLAUDE_BIN="${ACT_CLAUDE_BIN:-claude}"
TIMEOUT_SEC="${ACT_VERIFY_TIMEOUT:-900}"
JOB_IN="${1:--}"

mkdir -p "$STATE_DIR"; chmod 700 "$STATE_DIR"
# 先把上一輪沒還原乾淨的補回去（這次的 job 檔還沒寫進去，掃不到自己）
bash "$HERE/sweep-restore.sh" --quiet >&2 || true
if [ "$JOB_IN" = "-" ]; then JOB_JSON="$(cat)"; else JOB_JSON="$(cat "$JOB_IN")"; fi
if [ -z "${JOB_JSON// }" ]; then echo '{"error":"沒有收到 job json"}'; exit 1; fi

JOB_ID="$(printf '%s' "$JOB_JSON" | python3 -c 'import json,sys;print(json.load(sys.stdin).get("job_id") or "job")' 2>/dev/null || echo job)"
JOB_FILE="$STATE_DIR/$JOB_ID.job.json"
OUT_FILE="$STATE_DIR/$JOB_ID.result.json"
LOG_FILE="$STATE_DIR/$JOB_ID.claude.log"
umask 077
printf '%s' "$JOB_JSON" > "$JOB_FILE"          # 裡面有後台 cookie 和帳密，只留在這台、600 權限
rm -f "$OUT_FILE"

echo "[verify] job=$JOB_ID 開始，job 檔：$JOB_FILE" >&2
ACT_VERIFY_JOB="$JOB_FILE" ACT_VERIFY_OUT="$OUT_FILE" ACT_VERIFY_DIR="$HERE" \
  timeout "$TIMEOUT_SEC" "$CLAUDE_BIN" -p "$(cat "$HERE/verify-activities.md")" \
  --allowedTools "Bash,Read,Write,Glob,Grep,mcp__protobuftester" \
  --output-format json >"$LOG_FILE" 2>&1
RC=$?
echo "[verify] claude 結束，exit=$RC，log：$LOG_FILE" >&2

# 不管上面怎麼收場，時間一定要回到原本的排程；失敗就再試幾次（後台可能只是暫時抽風）
TRIES="${ACT_RESTORE_TRIES:-3}"; WAIT="${ACT_RESTORE_WAIT:-5}"
RESTORE=""
for i in $(seq 1 "$TRIES"); do
  RESTORE="$(python3 "$HERE/act-backend.py" "$JOB_FILE" restore 2>>"$LOG_FILE")"
  SETTLED="$(printf '%s' "$RESTORE" | python3 -c 'import json,sys
try: print("1" if json.load(sys.stdin).get("settled") else "0")
except Exception: print("0")' 2>/dev/null)"
  [ "$SETTLED" = "1" ] && break
  if [ "$i" -lt "$TRIES" ]; then
    echo "[verify] 還原第 $i 次沒全過，$WAIT 秒後再試：$RESTORE" >&2
    sleep "$WAIT"
  fi
done
echo "[verify] 還原時間（第 $i 次）：$RESTORE" >&2

printf '%s' "$RESTORE" | python3 "$HERE/merge-result.py" "$JOB_FILE" "$OUT_FILE" "$RC"

# 時間都回到原本排程了就收檔；沒收乾淨的留著，sweep-restore.sh 之後會繼續試
if [ "${SETTLED:-0}" = "1" ]; then
  mv "$JOB_FILE" "${JOB_FILE%.json}.done.json"
else
  echo "[verify] 還有沒還原乾淨的，job 檔留在 $JOB_FILE，掃尾會再試" >&2
fi
