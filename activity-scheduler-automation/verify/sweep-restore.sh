#!/usr/bin/env bash
# 掃尾：把「之前沒還原乾淨」的活動時間補改回去。
#
# 為什麼需要：run-activity-verify.sh 收尾一定會還原，但有兩種情況它來不及做——
#   * n8n 的執行被取消、n8n 重啟、機器斷電，整個腳本被砍掉；
#   * 還原時後台剛好連不上，重試幾次還是不行。
# 這時活動時間會停在測試值（大約「現在 ~ 30 分鐘後」），玩家會看到不該開的活動。
# 這支就是拿來兜底的：對 state 裡每一份 job 再還原一次，冪等，可以隨便重跑。
#
#   bash sweep-restore.sh              # 掃一遍
#   bash sweep-restore.sh --quiet      # 只有還沒處理完的才印（給排程用）
#
# 建議在 n8n 主機掛一個排程（n8n 的 Schedule Trigger，或 crontab），每 10 分鐘跑一次：
#   */10 * * * * bash <本工具目錄>/verify/sweep-restore.sh --quiet
#
# 已經處理完的 job 檔會改名成 *.job.done.json，下次不再掃；檔案留著給人查。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STATE_DIR="${ACT_VERIFY_STATE:-$HERE/state}"
QUIET=0
[ "${1:-}" = "--quiet" ] && QUIET=1
say() { [ "$QUIET" = 1 ] || echo "$@"; }

[ -d "$STATE_DIR" ] || { say "[sweep] 沒有 $STATE_DIR，沒事做"; exit 0; }
shopt -s nullglob
FILES=("$STATE_DIR"/*.job.json)
[ ${#FILES[@]} -eq 0 ] && { say "[sweep] 沒有待處理的 job"; exit 0; }

RC=0
for f in "${FILES[@]}"; do
  OUT="$(python3 "$HERE/act-backend.py" "$f" restore 2>&1)"
  SETTLED="$(printf '%s' "$OUT" | python3 -c 'import json,sys
try: print("1" if json.load(sys.stdin).get("settled") else "0")
except Exception: print("0")' 2>/dev/null)"
  if [ "$SETTLED" = "1" ]; then
    # 回頭跟表單說一聲，「送出」頁那個紅框才會消掉
    printf '%s' "$OUT" | python3 "$HERE/report-restored.py" "$f" 2>&1 | while read -r l; do say "$l"; done
    mv "$f" "${f%.json}.done.json"
    say "[sweep] $(basename "$f")：時間都對了，收工"
  else
    echo "[sweep] $(basename "$f")：還沒處理完，下次再試 → $OUT"
    RC=1
  fi
done
exit $RC
