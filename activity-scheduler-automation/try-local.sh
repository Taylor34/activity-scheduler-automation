#!/usr/bin/env bash
# 在自己的機器上試玩「送到後台」，不會碰到已經部署在機器上的那份表單。
#
#   bash try-local.sh                     # 用假的 n8n（不碰真後台，純看流程）
#   bash try-local.sh --scenario ok       # 假 n8n，全部成功
#   bash try-local.sh --n8n-url https://你的n8n/webhook --n8n-token xxx   # 接真的 n8n
#   bash try-local.sh --fresh             # 連同試玩用的 data.db 一起清掉重來
#
# 它做的事：重跑產生器做一份 index.html → 放到 /tmp/activity-form-try（**獨立的 data.db**）
# → 起 activity-form-server（預設埠 8891，不是正式的 8890）→ 印網址。Ctrl+C 全部收掉。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DIR=/tmp/activity-form-try
PORT=8891
FAKE_PORT=8898
SCENARIO=mixed
N8N_URL=""
N8N_TOKEN="try-local-token"
PUBLIC_URL=""
FRESH=0

while [ $# -gt 0 ]; do
  case "$1" in
    --dir) DIR="$2"; shift 2;;
    --port) PORT="$2"; shift 2;;
    --n8n-url) N8N_URL="$2"; shift 2;;
    --n8n-token) N8N_TOKEN="$2"; shift 2;;
    --public-url) PUBLIC_URL="$2"; shift 2;;
    --scenario) SCENARIO="$2"; shift 2;;
    --fresh) FRESH=1; shift;;
    -h|--help) sed -n '2,12p' "$0"; exit 0;;
    *) echo "不認得的參數：$1"; exit 1;;
  esac
done

# n8n 的網址和密鑰可以放這兩個檔（都不入版控），就不必每次打在命令列上
DEVENV="$HOME/.activity-form"   # 本機設定（n8n 網址／密鑰），不在 repo 裡
URL_FILE="$DEVENV/.n8n-url"
TOKEN_FILE="$DEVENV/.n8n-form-token"
[ -z "$N8N_URL" ] && [ -s "$URL_FILE" ] && N8N_URL="$(tr -d '\r\n' < "$URL_FILE")" && echo "[try] n8n 網址讀自 $URL_FILE"
TOKEN_ARGS=(--n8n-token "$N8N_TOKEN")
if [ -s "$TOKEN_FILE" ]; then
  TOKEN_ARGS=(--n8n-token-file "$TOKEN_FILE")
  echo "[try] n8n 密鑰讀自 $TOKEN_FILE（內容不會印出來）"
fi

PIDS=()
cleanup() {
  echo ""; echo "[try] 收工，關掉試玩用的服務"
  for p in "${PIDS[@]:-}"; do [ -n "$p" ] && kill "$p" 2>/dev/null; done
  wait 2>/dev/null
}
trap cleanup EXIT INT TERM

port_busy() { ss -tln 2>/dev/null | grep -q ":$1 "; }

mkdir -p "$DIR"
[ "$FRESH" = 1 ] && rm -f "$DIR"/data.db "$DIR"/data.db-wal "$DIR"/data.db-shm && echo "[try] 已清掉試玩用的資料庫"

echo "[try] 產生網頁…"
python3 -X utf8 "$HERE/gen-activity-form.py" --out "$DIR/index.html" | tail -2

MODE=real
if [ -z "$N8N_URL" ]; then
  MODE=fake
  if port_busy "$FAKE_PORT"; then echo "[try] 埠 $FAKE_PORT 被佔著，先關掉那個程式再跑"; exit 1; fi
  echo "[try] 起假的 n8n（情境：$SCENARIO，不會碰任何真後台）"
  python3 "$HERE/n8n/fake-n8n.py" --port "$FAKE_PORT" --scenario "$SCENARIO" &
  PIDS+=($!)
  N8N_URL="http://127.0.0.1:$FAKE_PORT/webhook"
  sleep 1
else
  echo "[try] 接真的 n8n：$N8N_URL"
fi

# 讓人一眼看出這頁是試玩、以及送出到底會不會動到真東西
python3 - "$DIR/index.html" "$MODE" <<'PYBANNER'
import io, sys
p, mode = sys.argv[1], sys.argv[2]
s = io.open(p, encoding='utf-8').read()
if mode == 'fake':
    bar = ('<div style="background:#FFF2C8;color:#7A4F00;padding:8px 16px;font-size:13px;text-align:center;'
           'border-bottom:1px solid #E0C060">🧪 <b>試玩模式</b>：這頁接的是<b>假的 n8n</b>，按「送到後台」'
           '不會碰到任何真的後台，畫面上的成功、失敗、警告全是演出來的示範。</div>')
else:
    bar = ('<div style="background:#7B1D1D;color:#fff;padding:8px 16px;font-size:13px;text-align:center;'
           'border-bottom:1px solid #B33">⚠ <b>本地試玩頁，但接的是真的 n8n</b>：按「送到後台」'
           '會真的把活動匯入指定環境並上線，送出前確認選對環境。</div>')
s = s.replace('<div class="app">', bar + '\n<div class="app">', 1)
io.open(p, 'w', encoding='utf-8').write(s)
print('[try] 已加上模式橫幅（%s）' % mode)
PYBANNER

if port_busy "$PORT"; then echo "[try] 埠 $PORT 被佔著，用 --port 換一個"; exit 1; fi
WSL_IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
PUBLIC_URL="${PUBLIC_URL:-http://127.0.0.1:$PORT}"
# 接真 n8n 時，n8n 是經本地測試用的通道（n8n/start-tunnel.sh）回連這台，那條通道有流量上限，所以開限流；
# 假 n8n 在本機，用不到
RATE_ARGS=()
[ "$MODE" = real ] && RATE_ARGS=(--rate-limit 90)
python3 "$HERE/activity-form-server.py" --dir "$DIR" --port "$PORT" --host 0.0.0.0 \
  --n8n-url "$N8N_URL" "${TOKEN_ARGS[@]}" "${RATE_ARGS[@]}" --public-url "$PUBLIC_URL" \n  --sheet-dir "$HERE/demo-repo/sheet" &
PIDS+=($!)
sleep 1

echo ""
echo "──────────────────────────────────────────────"
echo " 開這個網址試玩："
echo "   WSL 內／Windows 瀏覽器： http://127.0.0.1:$PORT/"
[ -n "$WSL_IP" ] && echo "   127.0.0.1 連不上就用：   http://$WSL_IP:$PORT/"
echo ""
echo " 怎麼試：左邊隨便點幾個活動 → 右上「匯出 act_import.json」"
echo "         → 對話框下面選環境、按「送到後台」→ 自動跳到「送出」頁看進度"
echo ""
echo " 資料庫：$DIR/data.db（和正式那份完全分開，隨便玩）"
echo " Ctrl+C 結束"
echo "──────────────────────────────────────────────"
wait
