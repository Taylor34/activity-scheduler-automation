#!/bin/sh
# protobuftester-mcp 環境安裝腳本（由 hooks/launch.sh 在 MCP 啟動時於背景呼叫；/protobuftester-setup 也會呼叫）
#
# 目的：uv 由 plugin 自帶、整個 Team marketplace 只裝一份，不依賴 PATH 或 shell rc。
#   - uv 放在 Claude Code 設定目錄下的 team-uv/bin（預設 ~/.claude/team-uv/bin），所有 Team plugin 共用。
#     位置由 ${CLAUDE_PLUGIN_DATA}（<設定目錄>/plugins/data/<plugin>）往上三層推得，不依賴 HOME 或 PATH。
#     用官方安裝器的 UV_UNMANAGED_INSTALL 安裝，不動 PATH、不寫 shell rc；多個 plugin 的 hook 同時啟動時以 mkdir 鎖互斥。
#   - protobuftester checkout 已存在時（/protobuftester-setup 跑過），預先下載 requirements.txt 的相依，
#     並寫下就緒標記；MCP 啟動器 hooks/launch.sh 看到標記就會自動把真正的 server 接上（不用重開）。
#   - checkout 不存在時只裝 uv，提醒使用者跑 /protobuftester-setup（clone 與選 server 需要互動，hook 做不了）。
#   - python-mcp/hooks/ensure-uv.sh 是同一套邏輯的副本（plugin 之間不能互相引用檔案），改動請同步。
#
# 用法：ensure-uv.sh <CLAUDE_PLUGIN_DATA> <CLAUDE_PLUGIN_ROOT>
# 輸出：stdout 只印一行狀態（給 setup 之類的呼叫者看）；安裝過程走 stderr。永遠 exit 0。

DATA="$1"
ROOT="$2"
KEY="plugin:protobuftester-mcp:protobuftester"

say() { printf '%s\n' "$*"; }
log() { printf '[protobuftester-mcp] %s\n' "$*" >&2; }

case "$DATA" in
  ''|*'${'*)
    say "protobuftester-mcp：這個 Claude Code 版本不支援 \${CLAUDE_PLUGIN_DATA}，無法自動安裝 uv。請更新 Claude Code。"
    exit 0 ;;
esac
[ -n "$ROOT" ] || exit 0

mkdir -p "$DATA" 2>/dev/null
CFG=$(cd "$DATA/../../.." 2>/dev/null && pwd)
[ -n "$CFG" ] || { say "protobuftester-mcp：無法從 $DATA 定位 Claude Code 設定目錄，MCP 尚未可用。"; exit 0; }
SHARED="$CFG/team-uv"
case "$(uname -s 2>/dev/null)" in
  MINGW*|MSYS*|CYGWIN*) WIN=1; UV="$SHARED/bin/uv.exe" ;;
  *)                    WIN=0; UV="$SHARED/bin/uv" ;;
esac
MARK="$DATA/warmed-for"

# 解析 protobuftester 位置，順序同 bootstrap.py：PROTOBUFTESTER_HOME ＞ ~/.protobuftester-home ＞ ~/.protobuftester
PBT="${PROTOBUFTESTER_HOME:-}"
[ -n "$PBT" ] || PBT=$(head -n 1 "$HOME/.protobuftester-home" 2>/dev/null | tr -d '\r')
[ -n "$PBT" ] || PBT="$HOME/.protobuftester"
[ "$WIN" = 1 ] && PBT=$(cygpath -m "$PBT" 2>/dev/null || printf '%s' "$PBT")
HAVE_CHECKOUT=0; [ -f "$PBT/mcp_server.py" ] && HAVE_CHECKOUT=1

# 快速路徑：uv 在、且已針對「這版 plugin ＋ 這個 checkout」預熱過 → 毫秒級結束
if [ -x "$UV" ] && [ "$(cat "$MARK" 2>/dev/null)" = "$ROOT|$PBT" ]; then
  exit 0
fi

install_uv() {
  mkdir -p "$SHARED/bin" 2>/dev/null || return 1
  LOCK="$SHARED/.installing"
  # 超過 10 分鐘的鎖視為上次中斷留下的殘骸
  if [ -d "$LOCK" ] && [ -n "$(find "$LOCK" -maxdepth 0 -mmin +10 2>/dev/null)" ]; then rmdir "$LOCK" 2>/dev/null; fi
  if mkdir "$LOCK" 2>/dev/null; then
    log "下載 uv 到 $SHARED/bin（所有 Team plugin 共用，不動 PATH）"
    if [ "$WIN" = 1 ]; then
      WBIN=$(cygpath -w "$SHARED/bin" 2>/dev/null || printf '%s' "$SHARED/bin")
      # 清掉 PSModulePath 再叫 Windows PowerShell 5.1：若 Claude Code 是從 PowerShell 7 啟動，
      # 繼承的 PSModulePath 會讓 5.1 誤載 PowerShell 7 的 Microsoft.PowerShell.Security 模組，
      # 安裝器第一步 Get-ExecutionPolicy 就失敗（CouldNotAutoloadMatchingModule）。
      env -u PSModulePath powershell.exe -NoProfile -ExecutionPolicy Bypass -Command \
        "\$env:UV_UNMANAGED_INSTALL='$WBIN'; irm https://astral.sh/uv/install.ps1 | iex" >&2
    elif command -v curl >/dev/null 2>&1; then
      curl -LsSf https://astral.sh/uv/install.sh | env UV_UNMANAGED_INSTALL="$SHARED/bin" sh >&2
    else
      wget -qO- https://astral.sh/uv/install.sh | env UV_UNMANAGED_INSTALL="$SHARED/bin" sh >&2
    fi
    rmdir "$LOCK" 2>/dev/null
  else
    log "另一個 plugin 的 hook 正在安裝共用的 uv，等待它完成"
    i=0
    while [ ! -x "$UV" ] && [ -d "$LOCK" ] && [ "$i" -lt 300 ]; do sleep 1; i=$((i + 1)); done
  fi
  [ -x "$UV" ]
}

if [ ! -x "$UV" ] && ! install_uv; then
  if [ "$WIN" = 1 ]; then
    HINT="PowerShell 執行：\$env:UV_UNMANAGED_INSTALL='$(cygpath -w "$SHARED/bin" 2>/dev/null)'; irm https://astral.sh/uv/install.ps1 | iex"
  else
    HINT="執行：curl -LsSf https://astral.sh/uv/install.sh | env UV_UNMANAGED_INSTALL='$SHARED/bin' sh"
  fi
  say "protobuftester-mcp：自動安裝 uv 失敗（多半是網路或代理），MCP 尚未可用。下次啟動 Claude Code 會再試；或手動安裝，$HINT"
  exit 0
fi

if [ "$HAVE_CHECKOUT" != 1 ]; then
  say "protobuftester-mcp：uv 已就緒，但尚未安裝 protobuftester（$PBT 沒有 mcp_server.py）。請跑 /protobuftester-setup（會問你要裝到哪、要連哪台 server），跑完工具會自動出現。"
  exit 0
fi

# 預熱：依 checkout 的 requirements.txt 下載相依。plugin 更新或換 checkout 時會再跑一次。
log "準備 MCP 相依（首次約 1–2 分鐘）"
if ! "$UV" run --no-project --with-requirements "$PBT/requirements.txt" python -c "import mcp, google.protobuf" >&2 2>&1; then
  say "protobuftester-mcp：uv 已安裝，但下載相依失敗（多半是網路）。下次啟動 Claude Code 會再試一次。"
  exit 0
fi
printf '%s' "$ROOT|$PBT" > "$MARK"

# 清掉 Claude Code 的 MCP 連線失敗快取（<設定目錄>/mcp-needs-auth-cache.json，15 分鐘內會跳過重連）。
# 有接線員後 MCP 通常不會再啟動失敗，這裡是保險。只移除本 plugin 的鍵；檔案壞掉就跳過。
CFGP="$CFG"; [ "$WIN" = 1 ] && CFGP=$(cygpath -m "$CFG" 2>/dev/null || printf '%s' "$CFG")
"$UV" run --no-project python - "$CFGP/mcp-needs-auth-cache.json" "$KEY" 2>/dev/null <<'PY'
import json, os, sys
path, key = sys.argv[1], sys.argv[2]
try:
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
except (OSError, ValueError):
    sys.exit(0)
if isinstance(d, dict) and key in d:
    del d[key]
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f)
    os.replace(tmp, path)
PY

say "protobuftester-mcp：uv（$SHARED/bin，Team plugin 共用）與相依已就緒，MCP 啟動器會自動接上真正的 server。"
exit 0
