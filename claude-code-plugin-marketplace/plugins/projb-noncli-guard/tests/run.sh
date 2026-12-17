#!/usr/bin/env bash
# projb-noncli-guard 的測試：規則樣本（tests/test_rules.py）＋來源判定（hooks/guard.sh）。
# 改 rules.json、projb_noncli_guard.py 或 guard.sh 後跑一次：
#   bash plugins/projb-noncli-guard/tests/run.sh
#
# 只能在 Linux／WSL 跑，需要 python3。全程使用暫存目錄，不會碰到這台機器上真正的東西。
# guard.sh 沒有任何能關掉來源判定的開關；測試用乾淨的環境變數（env -i）模擬各種來源。

set -u

HERE=$(cd "$(dirname "$0")" && pwd)
PLUGIN=$(cd "$HERE/.." && pwd)
GUARD="$PLUGIN/hooks/guard.sh"

[ "$(uname -s)" = Linux ] || { echo "只能在 Linux／WSL 執行"; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "需要 python3"; exit 1; }

echo "== 規則樣本 =="
PYTHONDONTWRITEBYTECODE=1 python3 "$HERE/test_rules.py" 2>&1 | tail -n 25
rules_rc=${PIPESTATUS[0]}

echo "== 來源判定 =="
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/project/.git" "$TMP/data" "$TMP/bot/app/bin"
printf '#!/bin/bash\n"$@"\nexit $?\n' > "$TMP/bot/app/bin/claude-telegram-bot"
chmod +x "$TMP/bot/app/bin/claude-telegram-bot"
FAKE_BOT="$TMP/bot/app/bin/claude-telegram-bot"

payload() { # <指令>
  python3 -c 'import json, sys
print(json.dumps({"session_id": "test", "cwd": sys.argv[2], "tool_name": "Bash",
                  "tool_input": {"command": sys.argv[1]}}))' "$1" "$TMP/project"
}
BAD=$(payload "rm -rf x")
GOOD=$(payload "git status")

pass=0
fail=0

check() { # <說明> <預期結束碼> <hook 輸入> [VAR=值 ...]
  local desc="$1" want="$2" data="$3" rc
  shift 3
  printf '%s' "$data" | env -i PATH="$PATH" HOME="$HOME" CLAUDE_PROJECT_DIR="$TMP/project" "$@" \
    sh "$GUARD" pre-tool-use "$PLUGIN" "$TMP/data" 2> "$TMP/err"
  rc=$?
  if [ "$rc" = "$want" ]; then
    pass=$((pass + 1))
  else
    fail=$((fail + 1))
    printf '[FAIL] %s：預期結束碼 %s，實際 %s\n' "$desc" "$want" "$rc"
    sed 's/^/         /' "$TMP/err"
  fi
}

ok_if() { # <說明> <指令...>
  local desc="$1"
  shift
  if "$@" > /dev/null 2>&1; then
    pass=$((pass + 1))
  else
    fail=$((fail + 1))
    printf '[FAIL] %s\n' "$desc"
  fi
}

CLI="CLAUDE_CODE_ENTRYPOINT=cli"

# CLI：一律放行，連輸入都不看
check "終端機互動" 0 "$BAD" $CLI CLAUDE_CODE_SESSION_ATTENDED=1
check "終端機互動（舊版沒有 ATTENDED）" 0 "$BAD" $CLI
check "終端機互動：不是 JSON 的輸入" 0 "not json" $CLI CLAUDE_CODE_SESSION_ATTENDED=1

# 非 CLI：套用規則
check "claude -p" 2 "$BAD" CLAUDE_CODE_ENTRYPOINT=sdk-cli CLAUDE_CODE_SESSION_ATTENDED=0
check "Python SDK" 2 "$BAD" CLAUDE_CODE_ENTRYPOINT=sdk-py
check "沒有 ENTRYPOINT" 2 "$BAD"
check "認不得的 ENTRYPOINT" 2 "$BAD" CLAUDE_CODE_ENTRYPOINT=something-new CLAUDE_CODE_SESSION_ATTENDED=1
check "cli 但無人值守" 2 "$BAD" $CLI CLAUDE_CODE_SESSION_ATTENDED=0
check "cli 但 ATTENDED 是空字串" 2 "$BAD" $CLI CLAUDE_CODE_SESSION_ATTENDED=
check "cli 但帶 TG_USER_ID" 2 "$BAD" $CLI CLAUDE_CODE_SESSION_ATTENDED=1 TG_USER_ID=42
check "非 CLI：清單上的指令放行" 0 "$GOOD" CLAUDE_CODE_ENTRYPOINT=sdk-cli CLAUDE_CODE_SESSION_ATTENDED=0
check "非 CLI：不是 JSON 的輸入" 2 "not json" CLAUDE_CODE_ENTRYPOINT=sdk-py
check "非 CLI：空的輸入" 2 "" CLAUDE_CODE_ENTRYPOINT=sdk-py

under_bot_denied() {
  printf '%s' "$BAD" | env -i PATH="$PATH" HOME="$HOME" $CLI CLAUDE_CODE_SESSION_ATTENDED=1 \
    "$FAKE_BOT" sh "$GUARD" pre-tool-use "$PLUGIN" "$TMP/data" 2> /dev/null
  [ $? = 2 ]
}
ok_if "cli 但祖先程序是 telegram bot" under_bot_denied

# 拒絕訊息與紀錄
printf '%s' "$(payload "redis-cli FLUSHALL")" | env -i PATH="$PATH" HOME="$HOME" LANG=C \
  CLAUDE_CODE_ENTRYPOINT=sdk-py TG_USER_ID=42 sh "$GUARD" pre-tool-use "$PLUGIN" "$TMP/data" 2> "$TMP/err"
ok_if "LANG=C 時拒絕訊息仍是 UTF-8" grep -q "已擋下" "$TMP/err"
ok_if "清資料庫的提示語" grep -q "請程式人員協助處理" "$TMP/err"
ok_if "被擋下的嘗試有記錄" grep -q '"category": "db"' "$TMP/data/guard.log"
ok_if "紀錄帶來源與 Telegram ID" grep -q '"source": "entrypoint=sdk-py", "tg_user_id": "42"' "$TMP/data/guard.log"
ok_if "紀錄檔權限 600" test "$(stat -c '%a' "$TMP/data/guard.log")" = 600

# SessionStart 的說明
notice_non_cli() {
  env -i PATH="$PATH" HOME="$HOME" CLAUDE_CODE_ENTRYPOINT=sdk-cli CLAUDE_PROJECT_DIR="$TMP/project" \
    sh "$GUARD" session-start "$PLUGIN" "$TMP/data" | grep -q "^projb-noncli-guard：這個 session 不是從終端機互動開啟的"
}
notice_cli_silent() {
  [ -z "$(env -i PATH="$PATH" HOME="$HOME" $CLI CLAUDE_CODE_SESSION_ATTENDED=1 \
    sh "$GUARD" session-start "$PLUGIN" "$TMP/data" 2>&1)" ]
}
ok_if "非 CLI 的 session 開始時告知限制" notice_non_cli
ok_if "終端機的 session 開始時不輸出任何東西" notice_cli_silent

printf '來源判定：通過 %d、失敗 %d\n' "$pass" "$fail"
[ "$rules_rc" -eq 0 ] && [ "$fail" -eq 0 ]
