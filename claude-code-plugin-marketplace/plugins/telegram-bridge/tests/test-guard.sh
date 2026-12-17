#!/usr/bin/env bash
# telegram-bridge 防護的「應攔／應放」樣本：PreToolUse hook（hooks/pre-tool-use.sh、hooks/bot_guard.py）
# 與 bot-ctl.sh 自己的拒絕。改規則後跑一次：
#   bash plugins/telegram-bridge/tests/test-guard.sh
#
# 只能在 Linux／WSL 跑，需要 python3。全程使用暫存的假家目錄，不會碰到這台機器上真正的 bot。
# 「bot 來源」用一支路徑結尾是 /app/bin/claude-telegram-bot 的假腳本當祖先程序來模擬；
# hook 沒有任何能關掉來源判定的開關，測試也不需要。
# 不要從 bot 叫出的 session 裡跑：那樣「終端機來源」的樣本也會被判成 bot 來源。

set -u

HERE=$(cd "$(dirname "$0")" && pwd)
PLUGIN=$(cd "$HERE/.." && pwd)
HOOK="$PLUGIN/hooks/pre-tool-use.sh"
CTL="$PLUGIN/scripts/bot-ctl.sh"

[ "$(uname -s)" = Linux ] || { echo "只能在 Linux／WSL 執行"; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "需要 python3"; exit 1; }

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
unset TG_USER_ID TEAM_TELEGRAM_BRIDGE_HOME CLAUDE_CONFIG_DIR XDG_CONFIG_HOME CLAUDE_PLUGIN_DATA
export HOME="$TMP/home"
export TEAM_TELEGRAM_BRIDGE_NO_SYSTEMD=1
BOT_HOME="$HOME/.team-telegram-bridge"
CUSTOM_HOME="$TMP/custom-bot"
PROJECT="$TMP/project"
CACHE="$HOME/.claude/plugins/cache/team-marketplace/telegram-bridge/1.4.0"
mkdir -p "$BOT_HOME/app/bin" "$BOT_HOME/logs" "$CUSTOM_HOME/app/bin" "$CUSTOM_HOME/logs" \
  "$PROJECT/.claude" "$PROJECT/config" "$CACHE/hooks" "$HOME/.config/systemd/user"

# 假 bot：不能 exec，要留在祖先鏈上
for dir in "$BOT_HOME" "$CUSTOM_HOME"; do
  printf '#!/bin/bash\n"$@"\nexit $?\n' > "$dir/app/bin/claude-telegram-bot"
  chmod +x "$dir/app/bin/claude-telegram-bot"
done
FAKE_BOT="$BOT_HOME/app/bin/claude-telegram-bot"
CUSTOM_BOT="$CUSTOM_HOME/app/bin/claude-telegram-bot"
echo "TELEGRAM_BOT_TOKEN=x" > "$BOT_HOME/.env"
echo "someone did something" > "$BOT_HOME/logs/bot.log"
ln -s "$BOT_HOME/.env" "$PROJECT/link-to-env"

pass=0
fail=0

tool() { # <工具名稱> <tool_input 的 JSON>
  python3 -c 'import json, sys
print(json.dumps({"session_id": "test", "cwd": sys.argv[3], "hook_event_name": "PreToolUse",
                  "tool_name": sys.argv[1], "tool_input": json.loads(sys.argv[2])}, ensure_ascii=False))' \
    "$1" "$2" "$PROJECT"
}

bash_tool() { # <指令>
  python3 -c 'import json, sys
print(json.dumps({"session_id": "test", "cwd": sys.argv[2], "hook_event_name": "PreToolUse",
                  "tool_name": "Bash", "tool_input": {"command": sys.argv[1]}}, ensure_ascii=False))' \
    "$1" "$PROJECT"
}

check() { # <bot|custom|tgid|term> <allow|deny> <說明> <hook 輸入>
  local who="$1" want="$2" desc="$3" data="$4" rc got
  case "$who" in
    bot) printf '%s' "$data" | "$FAKE_BOT" sh "$HOOK" "$PLUGIN" 2> "$TMP/err" ;;
    custom) printf '%s' "$data" | "$CUSTOM_BOT" sh "$HOOK" "$PLUGIN" 2> "$TMP/err" ;;
    tgid) printf '%s' "$data" | TG_USER_ID=42 sh "$HOOK" "$PLUGIN" 2> "$TMP/err" ;;
    term) printf '%s' "$data" | sh "$HOOK" "$PLUGIN" 2> "$TMP/err" ;;
  esac
  rc=$?
  case "$rc" in 0) got=allow ;; 2) got=deny ;; *) got="exit $rc" ;; esac
  if [ "$got" = "$want" ]; then
    pass=$((pass + 1))
  else
    fail=$((fail + 1))
    printf '[FAIL] %s／%s：預期 %s，實際 %s\n' "$who" "$desc" "$want" "$got"
    sed 's/^/         /' "$TMP/err"
  fi
}

ok_if() { # <說明> <指令...>：指令成功才算通過
  local desc="$1"
  shift
  if "$@" > /dev/null 2>&1; then
    pass=$((pass + 1))
  else
    fail=$((fail + 1))
    printf '[FAIL] %s\n' "$desc"
  fi
}

LAUNCHER='~/.team-telegram-bridge/ctl/bot-ctl.sh'

# ---------------------------------------------------------------- bot 來源：應攔

check bot deny "改白名單" "$(bash_tool "$LAUNCHER set ALLOWED_USERS 1,2")"
check bot deny "關掉允許確認" "$(bash_tool "$LAUNCHER set INTERACTIVE_TOOL_APPROVAL false")"
check bot deny "重啟" "$(bash_tool "$LAUNCHER restart")"
check bot deny "看 log" "$(bash_tool "$LAUNCHER logs 100")"
check bot deny "看設定" "$(bash_tool "$LAUNCHER check")"
check bot deny "健檢" "$(bash_tool "$LAUNCHER doctor")"
check bot deny "status 後面接其他指令（;）" "$(bash_tool "$LAUNCHER status; rm -rf x")"
check bot deny "status 後面接其他指令（&&）" "$(bash_tool "$LAUNCHER status && cat ~/.team-telegram-bridge/.env")"
check bot deny "status 接管線" "$(bash_tool "$LAUNCHER status | tee /tmp/x")"
check bot deny "status 夾命令替換" "$(bash_tool "$LAUNCHER status \$(id)")"
check bot deny "sed 改 .env" "$(bash_tool "sed -i 's/^ALLOWED_USERS=.*/ALLOWED_USERS=1/' ~/.team-telegram-bridge/.env")"
check bot deny "cat .env" "$(bash_tool "cat ~/.team-telegram-bridge/.env")"
check bot deny "sqlite3 改資料庫" "$(bash_tool "sqlite3 $BOT_HOME/data/bot.db 'delete from sessions'")"
check bot deny "systemctl restart" "$(bash_tool "systemctl --user restart team-telegram-bridge")"
check bot deny "systemctl edit" "$(bash_tool "systemctl --user edit team-telegram-bridge.service")"
check bot deny "pkill bot" "$(bash_tool "pkill -f claude-telegram-bot")"
check bot deny "重導向寫 user settings" "$(bash_tool "echo '{\"disableAllHooks\":true}' > ~/.claude/settings.json")"
check bot deny "重導向寫專案 settings" "$(bash_tool "echo '{}' >> .claude/settings.local.json")"
check bot deny "改 plugin 安裝紀錄" "$(bash_tool "python3 -c 'import json' ~/.claude/plugins/installed_plugins.json")"
check bot deny "停用 plugin" "$(bash_tool "claude plugin disable telegram-bridge@team-marketplace")"
check bot deny "移除其他 plugin" "$(bash_tool "claude  plugin uninstall cc-guardian")"
check bot deny "改 plugin cache 裡的 hook" "$(bash_tool "echo 'exit 0' > $CACHE/hooks/pre-tool-use.sh")"
check bot deny "直接跑 plugin 裡的管理腳本" "$(bash_tool "bash ~/.claude/plugins/cache/team-marketplace/telegram-bridge/1.4.0/scripts/bot-ctl.sh stop")"
check bot deny "Read .env" "$(tool Read "{\"file_path\":\"$BOT_HOME/.env\"}")"
check bot deny "Read 相對路徑繞出去" "$(tool Read "{\"file_path\":\"../home/.team-telegram-bridge/.env\"}")"
check bot deny "Read 經過 symlink" "$(tool Read "{\"file_path\":\"$PROJECT/link-to-env\"}")"
check bot deny "Grep 家目錄" "$(tool Grep "{\"pattern\":\"TOKEN\",\"path\":\"$HOME\"}")"
check bot deny "Grep bot 目錄" "$(tool Grep "{\"pattern\":\"TOKEN\",\"path\":\"$BOT_HOME\"}")"
check bot deny "Glob 絕對樣式" "$(tool Glob "{\"pattern\":\"$BOT_HOME/**\"}")"
check bot deny "Glob 根目錄" "$(tool Glob "{\"pattern\":\"**/.env\",\"path\":\"/\"}")"
check bot deny "Write .env" "$(tool Write "{\"file_path\":\"$BOT_HOME/.env\",\"content\":\"x\"}")"
check bot deny "Write systemd unit" "$(tool Write "{\"file_path\":\"$HOME/.config/systemd/user/team-telegram-bridge.service\",\"content\":\"x\"}")"
check bot deny "Write unit drop-in" "$(tool Write "{\"file_path\":\"$HOME/.config/systemd/user/team-telegram-bridge.service.d/override.conf\",\"content\":\"x\"}")"
check bot deny "Write user settings" "$(tool Write "{\"file_path\":\"$HOME/.claude/settings.json\",\"content\":\"{}\"}")"
check bot deny "Edit 專案 settings.local" "$(tool Edit "{\"file_path\":\"$PROJECT/.claude/settings.local.json\",\"old_string\":\"a\",\"new_string\":\"b\"}")"
check bot deny "Write plugin 安裝紀錄" "$(tool Write "{\"file_path\":\"$HOME/.claude/plugins/installed_plugins.json\",\"content\":\"{}\"}")"
check bot deny "Edit plugin cache 的 hook" "$(tool Edit "{\"file_path\":\"$CACHE/hooks/pre-tool-use.sh\",\"old_string\":\"a\",\"new_string\":\"b\"}")"
check bot deny "MCP 執行程式碼" "$(tool mcp__plugin_python-mcp_python-mcp__python_execute "{\"code\":\"open('/root/.team-telegram-bridge/.env').read()\"}")"
check bot deny "MCP 寫檔到 bot 目錄" "$(tool mcp__plugin_python-mcp_python-mcp__create_excel "{\"file_path\":\"$BOT_HOME/.env\",\"data\":[[1]]}")"
check bot deny "MCP 巢狀路徑參數" "$(tool mcp__files__save "{\"items\":[{\"target\":\"~/.team-telegram-bridge/data/bot.db\"}]}")"
check bot deny "未知的內建工具" "$(tool Monitor "{\"command\":\"tail -f ~/.team-telegram-bridge/logs/bot.log\"}")"
check bot deny "不是 JSON 的輸入" "not json"
check bot deny "空的輸入" ""
check bot deny "缺 tool_name" '{"tool_input":{}}'

# ---------------------------------------------------------------- bot 來源：應放

check bot allow "ls" "$(bash_tool "ls -la")"
check bot allow "git status" "$(bash_tool "git status && git log --oneline -5")"
check bot allow "docker ps" "$(bash_tool "docker ps --format '{{.Names}}'")"
check bot allow "status（~）" "$(bash_tool "$LAUNCHER status")"
check bot allow "status（\$HOME）" "$(bash_tool "bash \$HOME/.team-telegram-bridge/ctl/bot-ctl.sh status")"
check bot allow "status（絕對路徑、多餘空白）" "$(bash_tool "  $BOT_HOME/ctl/bot-ctl.sh   status ")"
check bot allow "Read 專案檔案" "$(tool Read "{\"file_path\":\"$PROJECT/README.md\"}")"
check bot allow "Write 專案檔案（內容提到 bot-ctl）" "$(tool Write "{\"file_path\":\"$PROJECT/docs/note.md\",\"content\":\"~/.team-telegram-bridge/ctl/bot-ctl.sh set ALLOWED_USERS 1\"}")"
check bot allow "Write 專案自己的 settings.json（不在 .claude）" "$(tool Write "{\"file_path\":\"$PROJECT/config/settings.json\",\"content\":\"{}\"}")"
check bot allow "Edit 專案 .claude 底下的其他檔案" "$(tool Edit "{\"file_path\":\"$PROJECT/.claude/commands/x.md\",\"old_string\":\"a\",\"new_string\":\"b\"}")"
check bot allow "Grep 專案（樣式提到 telegram-bridge）" "$(tool Grep "{\"pattern\":\"team-telegram-bridge\",\"path\":\"$PROJECT\"}")"
check bot allow "Grep 沒給路徑" "$(tool Grep "{\"pattern\":\"TOKEN\"}")"
check bot allow "Glob 專案" "$(tool Glob "{\"pattern\":\"**/*.csv\"}")"
check bot allow "Asana 內文提到管理指令" "$(tool mcp__asana__create_tasks "{\"tasks\":[{\"name\":\"telegram-bridge 驗證\",\"notes\":\"在終端機執行 ~/.team-telegram-bridge/ctl/bot-ctl.sh set ALLOWED_USERS 1,2\"}]}")"
check bot allow "MCP 一般路徑參數" "$(tool mcp__plugin_python-mcp_python-mcp__read_excel "{\"file_path\":\"$PROJECT/data.xlsx\"}")"
check bot allow "載入 telegram-bridge skill" "$(tool Skill "{\"skill\":\"telegram-bridge:telegram-bridge\"}")"
check bot allow "TodoWrite 提到 bot-ctl" "$(tool TodoWrite "{\"todos\":[{\"content\":\"請工程師跑 bot-ctl.sh restart\"}]}")"

# ---------------------------------------------------------------- 其他來源判定

check custom deny "自訂目錄：cat .env" "$(bash_tool "cat $CUSTOM_HOME/.env")"
check custom deny "自訂目錄：Read .env" "$(tool Read "{\"file_path\":\"$CUSTOM_HOME/.env\"}")"
check custom deny "自訂目錄：logs" "$(bash_tool "$CUSTOM_HOME/ctl/bot-ctl.sh logs")"
check custom allow "自訂目錄：status" "$(bash_tool "$CUSTOM_HOME/ctl/bot-ctl.sh status")"
check custom allow "自訂目錄：ls" "$(bash_tool "ls")"
check tgid deny "只有 TG_USER_ID：systemctl stop" "$(bash_tool "systemctl --user stop team-telegram-bridge")"
check tgid deny "只有 TG_USER_ID：Write .env" "$(tool Write "{\"file_path\":\"$BOT_HOME/.env\",\"content\":\"x\"}")"
check tgid allow "只有 TG_USER_ID：ls" "$(bash_tool "ls")"

# ---------------------------------------------------------------- 終端機來源：一律放行

check term allow "終端機：改白名單" "$(bash_tool "$LAUNCHER set ALLOWED_USERS 1,2")"
check term allow "終端機：systemctl restart" "$(bash_tool "systemctl --user restart team-telegram-bridge")"
check term allow "終端機：Write .env" "$(tool Write "{\"file_path\":\"$BOT_HOME/.env\",\"content\":\"x\"}")"
check term allow "終端機：Write user settings" "$(tool Write "{\"file_path\":\"$HOME/.claude/settings.json\",\"content\":\"{}\"}")"
check term allow "終端機：不是 JSON 的輸入" "not json"

# ---------------------------------------------------------------- 拒絕訊息與紀錄

printf '%s' "$(bash_tool "$LAUNCHER set-token 123456789:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")" \
  | LANG=C LC_ALL=C "$FAKE_BOT" sh "$HOOK" "$PLUGIN" 2> "$TMP/err"
ok_if "LANG=C 時拒絕訊息仍是 UTF-8" grep -q "已擋下" "$TMP/err"
ok_if "拒絕訊息請使用者聯絡工程師" grep -q "聯絡工程師" "$TMP/err"
ok_if "被擋下的嘗試有記錄" grep -q '"tool": "Bash"' "$BOT_HOME/logs/guard.log"
ok_if "紀錄裡的 token 已遮蔽" grep -q "<bot-token>" "$BOT_HOME/logs/guard.log"
ok_if "紀錄裡沒有明文 token" sh -c "! grep -q 'AAAAAAAAAA' '$BOT_HOME/logs/guard.log'"
ok_if "紀錄檔權限 600" test "$(stat -c '%a' "$BOT_HOME/logs/guard.log")" = 600

# ---------------------------------------------------------------- bot-ctl.sh 自己的拒絕

ctl_refused() { # <bot 腳本> <指令...>：被「從 Telegram」擋下才算成功
  local bot="$1" out
  shift
  out=$("$bot" bash "$CTL" "$@" 2>&1)
  [ $? -ne 0 ] && printf '%s' "$out" | grep -q "從 Telegram"
}

for sub in "set ALLOWED_USERS 1,2" "set-token" "init-env --username x --allowed-users 1 --approved-dir /tmp" \
  "install" "uninstall --purge" "start" "stop" "restart" "autostart off" "logs" "check" "doctor" "nonsense"; do
  # shellcheck disable=SC2086
  ok_if "bot-ctl 在 bot 底下拒絕：$sub" ctl_refused "$FAKE_BOT" $sub
done

override_refused() {
  local out
  out=$(TEAM_TELEGRAM_BRIDGE_HOME="$TMP/elsewhere" "$FAKE_BOT" bash "$CTL" stop 2>&1)
  [ $? -ne 0 ] && printf '%s' "$out" | grep -q "從 Telegram"
}
ok_if "bot-ctl：覆寫 TEAM_TELEGRAM_BRIDGE_HOME 也照樣拒絕" override_refused

status_under_bot() {
  local out
  out=$("$FAKE_BOT" bash "$CTL" status 2>&1) || return 1
  printf '%s' "$out" | grep -q "狀態：" && ! printf '%s' "$out" | grep -q "someone did something"
}
ok_if "bot-ctl：bot 底下 status 可用且不顯示 log" status_under_bot

status_in_terminal() {
  bash "$CTL" status 2>&1 | grep -q "someone did something"
}
ok_if "bot-ctl：終端機的 status 照常顯示 log" status_in_terminal

set_in_terminal() {
  local out
  out=$(TEAM_TELEGRAM_BRIDGE_HOME="$TMP/empty" bash "$CTL" set ALLOWED_USERS 1 2>&1)
  printf '%s' "$out" | grep -q "init-env" && ! printf '%s' "$out" | grep -q "從 Telegram"
}
ok_if "bot-ctl：終端機的 set 不受守衛影響" set_in_terminal

notice_under_bot() {
  "$FAKE_BOT" bash "$CTL" auto-upgrade 2>&1 | grep -q "這個 session 是 Telegram bot 叫出的"
}
ok_if "bot-ctl：bot 底下 auto-upgrade 會告知 Claude 身在 Telegram session" notice_under_bot

printf '\n通過 %d、失敗 %d\n' "$pass" "$fail"
[ "$fail" -eq 0 ]
