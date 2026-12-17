#!/bin/sh
# protobuftester-mcp SessionStart hook：只做檢查與提醒，不安裝。
# uv 由 hooks/launch.sh（MCP 啟動器）在 MCP 啟動時於背景安裝；clone 與選 server 要互動，由 /protobuftester-setup 做。
# 這裡若發現還沒就緒，就在對話裡告訴 Claude／使用者接下來會怎樣，不用重開。
# 用法：session-start.sh <CLAUDE_PLUGIN_DATA> <CLAUDE_PLUGIN_ROOT>；永遠 exit 0。

DATA="$1"; ROOT="$2"
case "$DATA" in
  ''|*'${'*) echo "protobuftester-mcp：這個 Claude Code 版本不支援 \${CLAUDE_PLUGIN_DATA}，plugin 無法自動安裝 uv，請更新 Claude Code。"; exit 0 ;;
esac
case "$(uname -s 2>/dev/null)" in MINGW*|MSYS*|CYGWIN*) WIN=1 ;; *) WIN=0 ;; esac
mkdir -p "$DATA" 2>/dev/null
CFG=$(cd "$DATA/../../.." 2>/dev/null && pwd) || exit 0
UV="$CFG/team-uv/bin/uv"; [ "$WIN" = 1 ] && UV="$UV.exe"

PBT="${PROTOBUFTESTER_HOME:-}"
[ -n "$PBT" ] || PBT=$(head -n 1 "$HOME/.protobuftester-home" 2>/dev/null | tr -d '\r')
[ -n "$PBT" ] || PBT="$HOME/.protobuftester"
[ "$WIN" = 1 ] && PBT=$(cygpath -m "$PBT" 2>/dev/null || printf '%s' "$PBT")

if [ ! -f "$PBT/mcp_server.py" ]; then
  echo "protobuftester-mcp：尚未安裝 protobuftester（$PBT 沒有 mcp_server.py）。請跑 /protobuftester-setup（會問你要裝到哪、要連哪台 server）；跑完後工具會自動出現在這個對話裡，不用重開 Claude Code。"
  exit 0
fi
if [ -x "$UV" ] && [ "$(cat "$DATA/warmed-for" 2>/dev/null)" = "$ROOT|$PBT" ]; then
  exit 0
fi
echo "protobuftester-mcp：正在背景準備 uv 與相依套件（首次約 1–2 分鐘，需網路）。完成後 protobuftester 的工具會自動出現在這個對話裡，不用重開 Claude Code。若一直沒出現，用 /mcp 看 protobuftester 的狀態與錯誤訊息。"
exit 0
