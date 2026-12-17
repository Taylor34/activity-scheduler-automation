#!/usr/bin/env bash
# 接真 n8n 之前，先確認兩邊連得到彼此。只讀，不改任何東西。
#
#   bash check-n8n-link.sh --n8n-url https://你的n8n/webhook --n8n-token <token>
#   bash check-n8n-link.sh --n8n-url ... --n8n-token ... --public-backend https://xxx.ngrok-free.dev
#
#   --public-backend  你打算給 n8n 用的「後台對外網址」（ngrok／Cloudflare Tunnel／區網 IP）。
#                     給了就從這台繞出去打一次，確認外面真的連得進來。
#
# 這條鏈路有三段，缺一不可：
#   ① 表單那台  →  n8n webhook        （送出時打）
#   ② n8n       →  遊戲後台 8088       （登入、回查、匯入、上線）
#   ③ n8n       →  表單那台 /api/job/  （回寫進度，就是 --public-url 那個位址）
# 這支能替你測 ① 和 ②（有給 --public-backend 的話），③ 只能在 n8n 那台測，指令會印出來給你貼。
set -uo pipefail
N8N_URL=""; N8N_TOKEN=""; PUB_BACKEND=""; BACKEND_PORT=8088; FORM_PORT=8891
while [ $# -gt 0 ]; do
  case "$1" in
    --n8n-url) N8N_URL="$2"; shift 2;;
    --n8n-token) N8N_TOKEN="$2"; shift 2;;
    --public-backend) PUB_BACKEND="$2"; shift 2;;
    --form-port) FORM_PORT="$2"; shift 2;;
    -h|--help) sed -n '2,18p' "$0"; exit 0;;
    *) echo "不認得的參數：$1"; exit 1;;
  esac
done
ok()   { echo "[ OK ] $*"; }
bad()  { echo "[FAIL] $*"; RC=1; }
warn() { echo "[ ?  ] $*"; }
RC=0
WSL_IP="$(hostname -I 2>/dev/null | awk '{print $1}')"

echo "── 本地這邊 ──────────────────────────────"
for p in $BACKEND_PORT 8092 5000; do
  L="$(ss -tln 2>/dev/null | awk -v p=":$p" '$4 ~ p"$" {print $4}' | head -1)"
  if [ -z "$L" ]; then bad "埠 $p 沒有人在聽（服務沒起來？跑 devenv/scripts/status.sh 看看）"
  elif [ "${L%:*}" = "127.0.0.1" ]; then bad "埠 $p 只綁 127.0.0.1，外面連不進來"
  else ok "埠 $p 在聽（$L），綁在所有介面，外面連得進來"; fi
done
echo "       WSL IP：$WSL_IP　← 這是 WSL 內部位址，區網和公網都到不了，"
echo "       要讓外面連進來得靠 Windows 的 portproxy（devenv/fix-portproxy.ps1 -ExposeLan）或隧道。"

echo ""
echo "── ① 這台 → n8n ─────────────────────────"
if [ -z "$N8N_URL" ]; then
  warn "沒給 --n8n-url，跳過"
else
  BODY="$(curl -s -m 15 -w '\n%{http_code}' -H "X-Form-Token: $N8N_TOKEN" "${N8N_URL%/}/act-targets" 2>&1)"
  CODE="$(printf '%s' "$BODY" | tail -1)"; TEXT="$(printf '%s' "$BODY" | sed '$d')"
  case "$CODE" in
    200) if printf '%s' "$TEXT" | grep -q '"targets"'; then
           ok "n8n 回了後台清單：$(printf '%s' "$TEXT" | head -c 200)"
         else bad "n8n 回 200 但格式不對（workflow 是不是沒接到 Code 節點？）：$(printf '%s' "$TEXT" | head -c 200)"; fi;;
    403|401) bad "n8n 回 $CODE：token 不對，或 Webhook 節點的 Header Auth 憑證沒選對";;
    404) bad "n8n 回 404：路徑或 workflow 沒 Active。--n8n-url 要填到 /webhook 為止（測試用的是 /webhook-test）";;
    000|"") bad "連不到 n8n：$TEXT";;
    *) bad "n8n 回 $CODE：$(printf '%s' "$TEXT" | head -c 200)";;
  esac
fi

echo ""
echo "── ② n8n → 遊戲後台 ─────────────────────"
if [ -z "$PUB_BACKEND" ]; then
  warn "沒給 --public-backend，只能從這台自己測 127.0.0.1"
  curl -s -m 10 -o /dev/null -w '' "http://127.0.0.1:$BACKEND_PORT/login" && ok "本機打得到後台 $BACKEND_PORT（不代表外面打得到）" || bad "本機都打不到後台"
else
  CODE="$(curl -s -m 20 -o /dev/null -w '%{http_code}' "${PUB_BACKEND%/}/login" 2>&1)"
  if [ "$CODE" = "200" ]; then ok "從外面繞回來打得到後台：$PUB_BACKEND"
  else bad "打不到 $PUB_BACKEND （HTTP $CODE）——隧道沒開、網址錯、或防火牆擋住"; fi
fi

echo ""
echo "── ③ n8n → 表單（回寫進度）──────────────"
echo "     這段只能在 n8n 那台測。ssh 上去貼這行（把 <表單對外網址> 換成你給 --public-url 的值）："
echo "       curl -s -o /dev/null -w '%{http_code}\\n' <表單對外網址>/api/targets"
echo "     要 200。不是 200 的話 n8n 跑完會回寫不了，送出頁就會一直停在「進行中」。"
echo ""
echo "     順便在 n8n 那台確認它打得到後台（②的另一面）："
echo "       curl -s -o /dev/null -w '%{http_code}\\n' ${PUB_BACKEND:-<後台對外網址>}/login"
echo ""
[ $RC -eq 0 ] && echo "以上這台能測的都過了。" || echo "有沒過的項目，照上面的訊息處理。"
exit $RC
