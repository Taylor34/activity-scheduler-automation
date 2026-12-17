#!/usr/bin/env bash
# 開一條 ngrok 隧道，讓公網的 n8n 打得進本機的「遊戲後台」和「表單回寫口」。
#
#   bash n8n/start-tunnel.sh                 # 用 ~/.activity-form/.ngrok-domain 的固定網域（沒有就隨機網域）
#   bash n8n/start-tunnel.sh --form-port 8890  # 表單跑在正式埠 8890 時
#   bash n8n/stop-tunnel.sh                  # 收工
#
# 結構：ngrok →（本機 127.0.0.1:8899）tunnel-proxy.py → 依路徑分流
#   https://<網域>/loginJson、/activityList…      → 後台 :8088（要帶 X-Tunnel-Token）
#   https://<網域>/formapi/api/job/<id>           → 表單 form-server（form-server 自己驗 job token）
# 只放行 n8n 真的會用到的那幾支路徑，其餘 404，所以整個後台不會裸奔在公網上。
#
# 前置（一次性）：
#   1. ngrok 執行檔：curl -sSL https://bin.equinox.io/c/bNyj1mQVY4c/ngrok-v3-stable-linux-amd64.tgz | tar -xz -C ~/.local/bin ngrok
#   2. authtoken：  ngrok config add-authtoken <到 dashboard.ngrok.com 拿>
#   3.（可選）固定網域寫進 ~/.activity-form/.ngrok-domain，一行，如 xxx-yyy.ngrok-free.dev
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEVENV="$HOME/.activity-form"; mkdir -p "$DEVENV"   # 本機設定與門票，不在 repo 裡
LOGS="$HOME/.activity-form/logs"; mkdir -p "$LOGS"
PROXY_PORT=8899; BACKEND_PORT=8088; FORM_PORT=8891
DOMAIN_FILE="$DEVENV/.ngrok-domain"
TOKEN_FILE="$DEVENV/.n8n-tunnel-token"
PROXY_PID="$LOGS/n8n-tunnel-proxy.svcpid"
NGROK_PID="$LOGS/n8n-ngrok.svcpid"
TS="$(date +%Y%m%d-%H%M%S)"

while [ $# -gt 0 ]; do
  case "$1" in
    --form-port) FORM_PORT="$2"; shift 2;;
    --backend-port) BACKEND_PORT="$2"; shift 2;;
    --proxy-port) PROXY_PORT="$2"; shift 2;;
    -h|--help) sed -n '2,20p' "$0"; exit 0;;
    *) echo "不認得的參數：$1"; exit 1;;
  esac
done

fail() { echo "[FAIL] $1" >&2; exit 1; }
ok() { echo "[ OK ] $1"; }

NGROK="$(command -v ngrok || true)"
[ -z "$NGROK" ] && [ -x "$HOME/.local/bin/ngrok" ] && NGROK="$HOME/.local/bin/ngrok"
[ -n "$NGROK" ] || fail "找不到 ngrok。免 sudo 裝：curl -sSL https://bin.equinox.io/c/bNyj1mQVY4c/ngrok-v3-stable-linux-amd64.tgz | tar -xz -C ~/.local/bin ngrok"
"$NGROK" config check >/dev/null 2>&1 || fail "ngrok 還沒設 authtoken：ngrok config add-authtoken <token>（到 dashboard.ngrok.com 拿）"
ss -tln 2>/dev/null | grep -q ":$BACKEND_PORT " || fail "後台 :$BACKEND_PORT 沒起來，先跑 devenv/scripts/start-platform.sh"
ss -tln 2>/dev/null | grep -q ":$FORM_PORT " || echo "[ ?  ] 表單 :$FORM_PORT 還沒起來（等一下要起，不然 n8n 回寫不了）"

# 門票：第一次自己產一組，存在 ~/.activity-form/.n8n-tunnel-token（不入版控）
if [ ! -s "$TOKEN_FILE" ]; then
  python3 -c "import secrets;print(secrets.token_urlsafe(24))" > "$TOKEN_FILE"
  chmod 600 "$TOKEN_FILE"
  echo "[ !! ] 產了一組新的隧道門票（$TOKEN_FILE 本來不存在）"
  echo "       n8n 那邊 TARGETS_INLINE 裡的 tunnel_token 要換成下面印出來的那組，不然後台會回 403"
  NEW_TOKEN=1
fi
TUNNEL_TOKEN="$(tr -d '\r\n' < "$TOKEN_FILE")"

# 分流入口
if [ -s "$PROXY_PID" ] && kill -0 "$(cat "$PROXY_PID")" 2>/dev/null; then
  ok "分流入口已經在跑（pid $(cat "$PROXY_PID")）"
else
  nohup python3 "$HERE/tunnel-proxy.py" --port "$PROXY_PORT" --token "$TUNNEL_TOKEN" \
    --backend "127.0.0.1:$BACKEND_PORT" --form "127.0.0.1:$FORM_PORT" \
    > "$LOGS/n8n-tunnel-proxy-$TS.log" 2>&1 &
  echo $! > "$PROXY_PID"; sleep 1
  kill -0 "$(cat "$PROXY_PID")" 2>/dev/null || fail "分流入口起不來，看 $LOGS/n8n-tunnel-proxy-$TS.log"
  ok "分流入口 127.0.0.1:$PROXY_PORT（後台→$BACKEND_PORT、表單→$FORM_PORT）"
fi

# ngrok
if [ -s "$NGROK_PID" ] && kill -0 "$(cat "$NGROK_PID")" 2>/dev/null; then
  ok "ngrok 已經在跑（pid $(cat "$NGROK_PID")）"
else
  DOMAIN_ARG=""
  [ -s "$DOMAIN_FILE" ] && DOMAIN_ARG="--domain=$(tr -d '\r\n' < "$DOMAIN_FILE")"
  nohup "$NGROK" http "$PROXY_PORT" $DOMAIN_ARG --log stdout > "$LOGS/n8n-ngrok-$TS.log" 2>&1 &
  echo $! > "$NGROK_PID"; sleep 3
  kill -0 "$(cat "$NGROK_PID")" 2>/dev/null || fail "ngrok 起不來，看 $LOGS/n8n-ngrok-$TS.log"
fi

URL=""
for _ in $(seq 1 10); do
  URL="$(curl -s -m 3 http://127.0.0.1:4040/api/tunnels 2>/dev/null |
        python3 -c 'import json,sys
try:
    d=json.load(sys.stdin); print(next((t["public_url"] for t in d.get("tunnels",[]) if t.get("public_url","").startswith("https")), ""))
except Exception: print("")' 2>/dev/null)"
  [ -n "$URL" ] && break
  sleep 1
done
[ -n "$URL" ] || fail "拿不到 ngrok 網址，看 $LOGS/n8n-ngrok-$TS.log（免費方案同時只能開一條隧道，別的 ngrok 還開著嗎？）"

echo ""
echo "──────────────────────────────────────────────"
echo " 隧道開好了：$URL"
echo ""
echo " ① n8n 的 ACT_TARGETS 這樣填（密碼換成真的）："
echo "   [{\"code\":\"local\",\"name\":\"開發機 8088\","
echo "     \"base_url\":\"$URL\","
echo "     \"account\":\"admin\",\"password\":\"<後台密碼>\","
echo "     \"tunnel_token\":\"$TUNNEL_TOKEN\","
echo "     \"allow_verify\":false,\"is_prod\":false}]"
echo ""
echo " ② 表單那台（form-server）啟動時要帶："
echo "   --public-url $URL/formapi"
echo "   例：bash try-local.sh --n8n-url <你的n8n>/webhook --n8n-token <n8n憑證值> --public-url $URL/formapi"
echo ""
echo " ③ 自己先確認隧道通不通（應該分別是 200 和 403）："
echo "   curl -s -o /dev/null -w '%{http_code}\\n' -H \"X-Tunnel-Token: $TUNNEL_TOKEN\" $URL/login"
echo "   curl -s -o /dev/null -w '%{http_code}\\n' $URL/login"
echo ""
echo " ngrok 檢視器：http://127.0.0.1:4040 　收工：bash n8n/stop-tunnel.sh"
echo "──────────────────────────────────────────────"
