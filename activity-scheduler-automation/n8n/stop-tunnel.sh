#!/usr/bin/env bash
# 關掉 start-tunnel.sh 開的 ngrok 與分流入口。
set -uo pipefail
LOGS="$HOME/.activity-form/logs"
for f in n8n-ngrok n8n-tunnel-proxy; do
  P="$LOGS/$f.svcpid"
  if [ -s "$P" ] && kill -0 "$(cat "$P")" 2>/dev/null; then
    kill "$(cat "$P")" 2>/dev/null && echo "[ OK ] 已停 $f（pid $(cat "$P")）"
  else
    echo "[ -- ] $f 沒在跑"
  fi
  rm -f "$P"
done
