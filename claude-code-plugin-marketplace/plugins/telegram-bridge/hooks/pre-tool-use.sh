#!/bin/sh
# telegram-bridge PreToolUse hook：從 Telegram bot 叫出的 session 不能管理 bot 自己
# （白名單、token、啟停、升級、bot 的檔案，以及會讓這道防護失效的 Claude 設定檔）。
# 終端機的 session 不受影響：往上找不到 bot 程序就立刻放行，不讀 stdin、不起 python。
#
# 用法：pre-tool-use.sh <CLAUDE_PLUGIN_ROOT>，hook 輸入（JSON）由 stdin 傳入。
# 結束碼：0 放行；2 拒絕（stderr 的文字會交給 Claude）。
#
# Claude Code 對 hook 的其他錯誤與逾時一律放行，所以判定為 bot 來源之後，
# 任何非預期狀況都要走 deny（exit 2），不可以讓腳本以其他結束碼收場。
# 這是軟防線：擋得住直接下的指令，擋不住刻意改寫（萬用字元、編碼、先寫腳本再執行）。

# 每次工具呼叫都會跑到這裡。Windows 的 Git Bash 起一個 uname 要幾十毫秒，
# 所以 sh 是 bash 時先看內建的 OSTYPE；是 dash（沒有 OSTYPE）才問 uname。
case "${OSTYPE:-}" in
  linux*) ;;
  "") [ "$(uname -s 2>/dev/null)" = Linux ] || exit 0 ;;
  *) exit 0 ;;
esac
# 讀 /proc/<pid>/cmdline 要用 bash 的 read -d ''；sh 是 dash 時改用 bash 重跑
[ -n "${BASH_VERSION:-}" ] || exec bash "$0" "$@"

ROOT="${1:-}"
case "$ROOT" in ""|*'${'*) ROOT="${0%/*}/.." ;; esac
BOT_COMMAND="claude-telegram-bot"

# 往上找祖先程序裡的 bot（cmdline 是「<venv>/python <HOME>/app/bin/claude-telegram-bot」）。
# 只比對結尾，不綁 TEAM_TELEGRAM_BRIDGE_HOME：那個變數可以被呼叫端覆寫。
# 與 scripts/bot-ctl.sh 的 under_bot() 是同一套判斷，改這裡要一起改。
bot_bin=""
bot_py=""
find_bot() {
  local pid=$$ arg0 arg1 key val ppid
  while [ -n "$pid" ] && [ "$pid" -gt 1 ] 2>/dev/null; do
    arg0=""; arg1=""
    { IFS= read -r -d '' arg0; IFS= read -r -d '' arg1; } < "/proc/$pid/cmdline" 2>/dev/null
    case "$arg1" in
      */bin/"$BOT_COMMAND")
        bot_bin="$arg1"
        case "${arg0##*/}" in python*) bot_py="$arg0" ;; esac
        return 0
        ;;
    esac
    case "$arg0" in */bin/"$BOT_COMMAND") bot_bin="$arg0"; return 0 ;; esac
    ppid=""
    while read -r key val; do
      if [ "$key" = "PPid:" ]; then ppid="$val"; break; fi
    done < "/proc/$pid/status" 2>/dev/null
    pid="$ppid"
  done
  return 1
}

from_bot=0
find_bot && from_bot=1
# bot（team-1.8.0.4 起）會把發問者的 Telegram ID 放進 claude 的環境；
# 就算程序脫離了 bot 的祖先鏈（setsid、nohup），帶著這個變數的仍算 bot 來源。
[ -n "${TG_USER_ID:-}" ] && from_bot=1
[ "$from_bot" = 1 ] || exit 0

# ---------------------------------------------------------------- 以下只在 bot 來源執行

deny() {
  printf 'telegram-bridge：%s\n' "$1" >&2
  exit 2
}

bot_home="${TEAM_TELEGRAM_BRIDGE_HOME:-$HOME/.team-telegram-bridge}"
case "$bot_bin" in
  */app/bin/"$BOT_COMMAND") bot_home="${bot_bin%/app/bin/$BOT_COMMAND}" ;;
esac

py=""
for c in "$bot_py" python3; do
  if [ -n "$c" ] && command -v "$c" >/dev/null 2>&1; then py="$c"; break; fi
done
[ -n "$py" ] || deny "安全檢查無法執行（找不到 python），這個操作已被擋下，請聯絡工程師。"

TB_BOT_HOME="$bot_home" "$py" -I "$ROOT/hooks/bot_guard.py"
rc=$?
[ "$rc" = 0 ] && exit 0
[ "$rc" = 2 ] && exit 2
deny "安全檢查執行失敗（結束碼 $rc），這個操作已被擋下，請聯絡工程師。"
