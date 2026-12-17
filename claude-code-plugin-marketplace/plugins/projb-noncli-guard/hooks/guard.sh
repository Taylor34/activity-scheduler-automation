#!/bin/sh
# projb-noncli-guard hook 入口：判斷這個 session 是不是「人在終端機互動開啟的 Claude Code」（CLI）。
# 是 CLI 就立刻放行，不讀 stdin、不起 python；不是的話交給 projb_noncli_guard.py 套用非 CLI 限制。
#
# 用法：guard.sh <pre-tool-use|session-start> <CLAUDE_PLUGIN_ROOT> <CLAUDE_PLUGIN_DATA>
#   pre-tool-use ：hook 輸入（JSON）由 stdin 傳入；結束碼 0 放行、2 拒絕（stderr 的文字交給 Claude）
#   session-start：非 CLI 時印出限制摘要（會進到 Claude 的 context），永遠結束碼 0
#
# CLI 的判定是正面表列，下面每一項都符合才算；認不得的來源一律當非 CLI：
#   1. CLAUDE_CODE_ENTRYPOINT 是 cli（claude -p 是 sdk-cli、Python SDK 是 sdk-py）
#   2. CLAUDE_CODE_SESSION_ATTENDED 是 1（claude -p 是 0）；沒有這個變數的舊版 Claude Code 只看第 1 項
#   3. 沒有 TG_USER_ID，祖先程序裡也沒有 telegram bot
# 終端機（TTY）不能拿來判斷：從終端機執行的 claude -p 一樣掛在終端機上，hook 自己則永遠沒有終端機。
# 這些環境變數由啟動 claude 的程式決定，所以非 CLI 來源不能有辦法另外起一個 claude——
# projb_noncli_guard.py 的 Bash 白名單不放行 claude、script、tmux、env、bash -c、python 這類指令。
#
# Claude Code 對 hook 的其他錯誤與逾時一律放行，所以判定為非 CLI 之後，
# 任何非預期狀況都要走 deny（exit 2），不可以讓腳本以其他結束碼收場。

# 每次工具呼叫都會跑到這裡。Windows 的 Git Bash 起一個 uname 要幾十毫秒，
# 所以 sh 是 bash 時先看內建的 OSTYPE；是 dash（沒有 OSTYPE）才問 uname。
case "${OSTYPE:-}" in
  linux*) ;;
  "") [ "$(uname -s 2>/dev/null)" = Linux ] || exit 0 ;;
  *) exit 0 ;;
esac
# 讀 /proc/<pid>/cmdline 要用 bash 的 read -d ''；sh 是 dash 時改用 bash 重跑
[ -n "${BASH_VERSION:-}" ] || exec bash "$0" "$@"

MODE="${1:-}"
ROOT="${2:-}"
DATA="${3:-}"
case "$ROOT" in ""|*'${'*) ROOT="${0%/*}/.." ;; esac
case "$DATA" in *'${'*) DATA="" ;; esac
BOT_COMMAND="claude-telegram-bot"

# 往上找祖先程序裡的 telegram bot（cmdline 是「<venv>/python <HOME>/app/bin/claude-telegram-bot」）。
# 與 telegram-bridge 的 hooks/pre-tool-use.sh 是同一套判斷。
under_bot() {
  local pid=$$ arg0 arg1 key val ppid
  while [ -n "$pid" ] && [ "$pid" -gt 1 ] 2>/dev/null; do
    arg0=""; arg1=""
    { IFS= read -r -d '' arg0; IFS= read -r -d '' arg1; } < "/proc/$pid/cmdline" 2>/dev/null
    case "$arg0" in */bin/"$BOT_COMMAND") return 0 ;; esac
    case "$arg1" in */bin/"$BOT_COMMAND") return 0 ;; esac
    ppid=""
    while read -r key val; do
      if [ "$key" = "PPid:" ]; then ppid="$val"; break; fi
    done < "/proc/$pid/status" 2>/dev/null
    pid="$ppid"
  done
  return 1
}

source=""
if [ "${CLAUDE_CODE_ENTRYPOINT:-}" != cli ]; then
  source="entrypoint=${CLAUDE_CODE_ENTRYPOINT:-未設定}"
elif [ -n "${CLAUDE_CODE_SESSION_ATTENDED+x}" ] && [ "$CLAUDE_CODE_SESSION_ATTENDED" != 1 ]; then
  source="attended=$CLAUDE_CODE_SESSION_ATTENDED"
elif [ -n "${TG_USER_ID:-}" ]; then
  source="telegram"
elif under_bot; then
  source="telegram"
fi
[ -n "$source" ] || exit 0

# ---------------------------------------------------------------- 以下只在非 CLI 來源執行

deny() {
  printf 'projb-noncli-guard：%s\n' "$1" >&2
  exit 2
}

py=$(command -v python3 2>/dev/null)

if [ "$MODE" = session-start ]; then
  [ -n "$py" ] && "$py" -I "$ROOT/hooks/projb_noncli_guard.py" --notice
  exit 0
fi

[ "$MODE" = pre-tool-use ] || deny "安全檢查的呼叫方式不對（$MODE），這個操作已被擋下，請聯絡程式人員。"
[ -n "$py" ] || deny "安全檢查無法執行（找不到 python3），這個操作已被擋下，請聯絡程式人員。"

PROJB_NONCLI_GUARD_SOURCE="$source" PROJB_NONCLI_GUARD_DATA="$DATA" "$py" -I "$ROOT/hooks/projb_noncli_guard.py"
rc=$?
[ "$rc" = 0 ] && exit 0
[ "$rc" = 2 ] && exit 2
deny "安全檢查執行失敗（結束碼 $rc），這個操作已被擋下，請聯絡程式人員。"
