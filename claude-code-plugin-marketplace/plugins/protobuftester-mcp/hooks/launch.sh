#!/usr/bin/env bash
# protobuftester-mcp MCP 啟動器（接線員）
#
# .mcp.json 以 `git -C <plugin> -c alias.x='!bash launch.sh' x` 叫起本檔：uv 還沒裝好時，
# Windows 與 WSL 都保證存在、又能跑 shell 腳本的只有 git（Git for Windows 自帶 bash）。
#
# 流程：
#   1. 共用的 uv（<Claude 設定目錄>/team-uv/bin）、protobuftester checkout、本版 plugin 的相依都就緒
#      → 直接 exec bootstrap.py（平常都走這條）。
#   2. 否則進入「接線員」模式：先回應 Claude Code 的 initialize（工具清單暫時為空），
#      背景跑 hooks/ensure-uv.sh 裝 uv；每秒重新解析 protobuftester 位置並檢查，所以 /protobuftester-setup
#      跑完的那一刻就會接上真正的 server（不用重開 Claude Code）：
#      重送 initialize 給它、吞掉它的回應、再對 Claude Code 送 tools/list_changed，工具就會出現在同一個對話裡。
#      Claude Code 對 stdio MCP 只等 30 秒握手、且失敗會快取 15 分鐘，所以不能讓它等安裝。
#
# python-mcp/hooks/launch.sh 是同一套邏輯的副本（plugin 之間不能互相引用檔案），只差 ready() 與 SERVER，改動請同步。
# stdout 是 MCP 協議通道，所有訊息一律走 stderr。

PLUGIN="protobuftester-mcp"
DATA="${CLAUDE_PLUGIN_DATA:-}"; ROOT="${CLAUDE_PLUGIN_ROOT:-}"
log() { printf '[%s launch] %s\n' "$PLUGIN" "$*" >&2; }
[ -n "$DATA" ] && [ -n "$ROOT" ] || { log "缺少 CLAUDE_PLUGIN_DATA / CLAUDE_PLUGIN_ROOT，請更新 Claude Code"; exit 1; }

case "$(uname -s 2>/dev/null)" in MINGW*|MSYS*|CYGWIN*) WIN=1 ;; *) WIN=0 ;; esac
if [ "$WIN" = 1 ]; then DATA=$(cygpath -m "$DATA"); ROOT=$(cygpath -m "$ROOT"); fi
mkdir -p "$DATA" 2>/dev/null
CFG=$(cd "$DATA/../../.." 2>/dev/null && pwd) || { log "無法從 $DATA 定位 Claude Code 設定目錄"; exit 1; }
UV="$CFG/team-uv/bin/uv"; [ "$WIN" = 1 ] && UV="$UV.exe"
MARK="$DATA/warmed-for"
[ -n "${CLAUDE_PROJECT_DIR:-}" ] && cd "$CLAUDE_PROJECT_DIR" 2>/dev/null

# protobuftester 位置，順序同 bootstrap.py：PROTOBUFTESTER_HOME ＞ ~/.protobuftester-home ＞ ~/.protobuftester
resolve_pbt() {
  local p="${PROTOBUFTESTER_HOME:-}"
  [ -n "$p" ] || p=$(head -n 1 "$HOME/.protobuftester-home" 2>/dev/null | tr -d '')
  [ -n "$p" ] || p="$HOME/.protobuftester"
  [ "$WIN" = 1 ] && p=$(cygpath -m "$p" 2>/dev/null || printf '%s' "$p")
  printf '%s' "$p"
}
ready() {
  PBT=$(resolve_pbt)
  [ -x "$UV" ] && [ -f "$PBT/mcp_server.py" ] && [ "$(cat "$MARK" 2>/dev/null)" = "$ROOT|$PBT" ]
}
SERVER=("$UV" run --no-project "$ROOT/bootstrap.py")

# ---- 快速路徑 ----
if ready; then exec "${SERVER[@]}"; fi

# ---- 接線員模式 ----
log "環境尚未就緒（uv、checkout 或相依缺其一），先代為回應 Claude Code，並在背景安裝"
out() { printf '%s\n' "$1"; }
jid() { printf '%s' "$1" | sed -nE 's/.*"id"[[:space:]]*:[[:space:]]*("[^"]*"|-?[0-9]+).*/\1/p'; }
jmethod() { printf '%s' "$1" | sed -nE 's/.*"method"[[:space:]]*:[[:space:]]*"([^"]*)".*/\1/p'; }

IFS= read -r -t 120 INIT || { log "等不到 initialize，結束"; exit 1; }
INIT="${INIT%$'\r'}"
ID=$(jid "$INIT"); [ -n "$ID" ] || ID=0
PV=$(printf '%s' "$INIT" | sed -nE 's/.*"protocolVersion"[[:space:]]*:[[:space:]]*"([^"]*)".*/\1/p'); [ -n "$PV" ] || PV="2024-11-05"
out "{\"jsonrpc\":\"2.0\",\"id\":$ID,\"result\":{\"protocolVersion\":\"$PV\",\"capabilities\":{\"tools\":{\"listChanged\":true},\"prompts\":{\"listChanged\":true},\"resources\":{\"listChanged\":true}},\"serverInfo\":{\"name\":\"$PLUGIN\",\"version\":\"installing\"}}}"

# 背景安裝（stdin 一定要斷開，免得安裝程式吃掉 MCP 通道的資料；stdout 導到 stderr）
( sh "$ROOT/hooks/ensure-uv.sh" "$DATA" "$ROOT" </dev/null >&2 2>&1 ) &

handle() {
  local line="${1%$'\r'}" id method
  [ -n "$line" ] || return 0
  id=$(jid "$line"); [ -n "$id" ] || return 0   # 通知（無 id）不用回
  method=$(jmethod "$line")
  case "$method" in
    tools/list)               out "{\"jsonrpc\":\"2.0\",\"id\":$id,\"result\":{\"tools\":[]}}" ;;
    prompts/list)             out "{\"jsonrpc\":\"2.0\",\"id\":$id,\"result\":{\"prompts\":[]}}" ;;
    resources/list)           out "{\"jsonrpc\":\"2.0\",\"id\":$id,\"result\":{\"resources\":[]}}" ;;
    resources/templates/list) out "{\"jsonrpc\":\"2.0\",\"id\":$id,\"result\":{\"resourceTemplates\":[]}}" ;;
    ping)                     out "{\"jsonrpc\":\"2.0\",\"id\":$id,\"result\":{}}" ;;
    *) out "{\"jsonrpc\":\"2.0\",\"id\":$id,\"error\":{\"code\":-32601,\"message\":\"$PLUGIN 尚未就緒：正在安裝，或尚未跑 /protobuftester-setup\"}}" ;;
  esac
}

handover() {
  log "環境已就緒，接上真正的 server"
  local init2 notify
  init2=$(printf '%s' "$INIT" | sed -E 's/"id"[[:space:]]*:[[:space:]]*("[^"]*"|-?[0-9]+)/"id":"__team_init__"/')
  notify='{"jsonrpc":"2.0","method":"notifications/tools/list_changed"}
{"jsonrpc":"2.0","method":"notifications/prompts/list_changed"}
{"jsonrpc":"2.0","method":"notifications/resources/list_changed"}'
  {
    printf '%s\n' "$init2" '{"jsonrpc":"2.0","method":"notifications/initialized"}'
    [ -n "$BUF" ] && printf '%s' "$BUF"
    exec cat
  } | "${SERVER[@]}" | awk -v n="$notify" '
      !done && $0 ~ /"id"[ \t]*:[ \t]*"__team_init__"/ { done=1; print n; fflush(); next }
      { print; fflush() }'
  exit $?
}

BUF=""; DEADLINE=$((SECONDS + 1800))
while :; do
  if ready; then handover; fi
  IFS= read -r -t 1 CHUNK; rc=$?
  if [ "$rc" -eq 0 ]; then
    handle "$BUF$CHUNK"; BUF=""
  elif [ "$rc" -gt 128 ]; then
    BUF="$BUF$CHUNK"                       # 逾時：可能讀到半行，先存著
  else
    log "Claude Code 關閉了連線，結束"; exit 0
  fi
  if [ "$SECONDS" -ge "$DEADLINE" ]; then log "等待安裝超過 30 分鐘，放棄（看上方 stderr 的安裝訊息）"; exit 1; fi
done
