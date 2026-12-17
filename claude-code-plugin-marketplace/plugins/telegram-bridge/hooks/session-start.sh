#!/bin/sh
# telegram-bridge SessionStart hook：plugin 更新後自動套用，使用者不用再做任何事。
# 只對已安裝的 Linux／WSL 機器動作，實際工作交給 bot-ctl.sh auto-upgrade；有動作才輸出訊息。
# 用法：session-start.sh <CLAUDE_PLUGIN_DATA> <CLAUDE_PLUGIN_ROOT>；永遠 exit 0，不影響 session。

DATA="$1"; ROOT="$2"
[ "$(uname -s 2>/dev/null)" = Linux ] || exit 0
[ -d "${TEAM_TELEGRAM_BRIDGE_HOME:-$HOME/.team-telegram-bridge}/app" ] || exit 0
case "$DATA" in *'${'*) DATA="" ;; esac
CLAUDE_PLUGIN_DATA="$DATA" bash "$ROOT/scripts/bot-ctl.sh" auto-upgrade 2>&1 | sed 's/^/telegram-bridge：/'
exit 0
