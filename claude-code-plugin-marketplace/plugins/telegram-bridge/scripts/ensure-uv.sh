#!/bin/sh
# telegram-bridge：確保 Team marketplace 共用的 uv 存在（由 bot-ctl.sh install 呼叫）
#
#   - uv 放在 Claude Code 設定目錄下的 team-uv/bin（預設 ~/.claude/team-uv/bin），所有 Team plugin 共用。
#     位置由 ${CLAUDE_PLUGIN_DATA}（<設定目錄>/plugins/data/<plugin>）往上三層推得，不依賴 HOME 或 PATH。
#   - 用官方安裝器的 UV_UNMANAGED_INSTALL 安裝，不動 PATH、不寫 shell rc；多個 plugin 同時安裝時以 mkdir 鎖互斥。
#   - 安裝 uv 的部分與 python-mcp/hooks/ensure-uv.sh 同一套邏輯（plugin 之間不能互相引用檔案），改動請同步。
#     本 plugin 只支援 Linux，所以沒有 Windows 分支。
#
# 用法：ensure-uv.sh <CLAUDE_PLUGIN_DATA>
# 輸出：成功時 stdout 印出 uv 的完整路徑並 exit 0；失敗時 stderr 印原因並 exit 1。

DATA="$1"

log() { printf '[telegram-bridge] %s\n' "$*" >&2; }

case "$DATA" in
  ''|*'${'*)
    log "這個 Claude Code 版本不支援 \${CLAUDE_PLUGIN_DATA}，無法定位共用的 uv。請更新 Claude Code。"
    exit 1 ;;
esac

mkdir -p "$DATA" 2>/dev/null
CFG=$(cd "$DATA/../../.." 2>/dev/null && pwd)
[ -n "$CFG" ] || { log "無法從 $DATA 定位 Claude Code 設定目錄。"; exit 1; }
SHARED="$CFG/team-uv"
UV="$SHARED/bin/uv"

if [ -x "$UV" ]; then
  printf '%s\n' "$UV"
  exit 0
fi

mkdir -p "$SHARED/bin" 2>/dev/null || { log "無法建立 $SHARED/bin"; exit 1; }
LOCK="$SHARED/.installing"
# 超過 10 分鐘的鎖視為上次中斷留下的殘骸
if [ -d "$LOCK" ] && [ -n "$(find "$LOCK" -maxdepth 0 -mmin +10 2>/dev/null)" ]; then rmdir "$LOCK" 2>/dev/null; fi
if mkdir "$LOCK" 2>/dev/null; then
  log "下載 uv 到 $SHARED/bin（所有 Team plugin 共用，不動 PATH）"
  if command -v curl >/dev/null 2>&1; then
    curl -LsSf https://astral.sh/uv/install.sh | env UV_UNMANAGED_INSTALL="$SHARED/bin" sh >&2
  else
    wget -qO- https://astral.sh/uv/install.sh | env UV_UNMANAGED_INSTALL="$SHARED/bin" sh >&2
  fi
  rmdir "$LOCK" 2>/dev/null
else
  log "另一個 plugin 正在安裝共用的 uv，等待它完成"
  i=0
  while [ ! -x "$UV" ] && [ -d "$LOCK" ] && [ "$i" -lt 300 ]; do sleep 1; i=$((i + 1)); done
fi

if [ -x "$UV" ]; then
  printf '%s\n' "$UV"
  exit 0
fi
log "自動安裝 uv 失敗（多半是網路或代理）。可手動執行：curl -LsSf https://astral.sh/uv/install.sh | env UV_UNMANAGED_INSTALL='$SHARED/bin' sh"
exit 1
