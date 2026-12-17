#!/bin/sh
# python-mcp SessionStart hook：只做檢查與提醒，不安裝。
# 安裝由 hooks/launch.sh（MCP 啟動器）在 MCP 啟動時於背景進行；這裡若發現還沒就緒，
# 就在對話裡告訴 Claude／使用者「工具稍後會自動出現，不用重開」。
# 用法：session-start.sh <CLAUDE_PLUGIN_DATA> <CLAUDE_PLUGIN_ROOT>；永遠 exit 0。

DATA="$1"; ROOT="$2"
case "$DATA" in
  ''|*'${'*) echo "python-mcp：這個 Claude Code 版本不支援 \${CLAUDE_PLUGIN_DATA}，plugin 無法自動安裝 uv，請更新 Claude Code。"; exit 0 ;;
esac
case "$(uname -s 2>/dev/null)" in MINGW*|MSYS*|CYGWIN*) WIN=1 ;; *) WIN=0 ;; esac
mkdir -p "$DATA" 2>/dev/null
CFG=$(cd "$DATA/../../.." 2>/dev/null && pwd) || exit 0
UV="$CFG/team-uv/bin/uv"; [ "$WIN" = 1 ] && UV="$UV.exe"
if [ -x "$UV" ] && [ "$(cat "$DATA/warmed-for" 2>/dev/null)" = "$ROOT" ]; then
  exit 0
fi
echo "python-mcp：正在背景安裝 uv 與 Python 環境（首次約 1–2 分鐘，需網路）。完成後 python-mcp 的工具會自動出現在這個對話裡，不用重開 Claude Code。若一直沒出現，用 /mcp 看 python-mcp 的狀態與錯誤訊息。"
exit 0
