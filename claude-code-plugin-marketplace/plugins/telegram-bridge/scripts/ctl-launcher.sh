#!/usr/bin/env bash
# telegram-bridge 管理入口：安裝後放在 ~/.team-telegram-bridge/ctl/bot-ctl.sh。
#
# 每次執行都轉給「目前安裝的 plugin」裡的 scripts/bot-ctl.sh，所以 plugin 一更新，
# 這個入口認得的 BOT_REF 就是新的，不用等下一個 Claude Code session 來同步。
# 找不到 plugin（已移除）才退回 lib/ 裡上次同步的副本，並印出警告。

set -u

HERE=$(cd "$(dirname "$0")" && pwd)
REGISTRY="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/plugins/installed_plugins.json"

# 印出目前安裝的 plugin 的 bot-ctl.sh 路徑。同一個 plugin 可能有多筆安裝紀錄
# （user 與各 project scope），取版本最新且檔案還在的那一筆。
# 不依賴 jq：installPath 的最後一段就是版本號，用 grep 取出後照版本排序。
current_plugin_script() {
  [ -f "$REGISTRY" ] || return 0
  local path
  grep -oE '"installPath"[[:space:]]*:[[:space:]]*"[^"]*/telegram-bridge/[^"/]+/?"' "$REGISTRY" 2>/dev/null \
    | sed -E -e 's/^"installPath"[[:space:]]*:[[:space:]]*"//' -e 's/\/?"$//' \
    | awk -F/ '{ print $NF "\t" $0 }' | sort -V -r | cut -f2- \
    | while IFS= read -r path; do
        if [ -f "$path/scripts/bot-ctl.sh" ]; then
          printf '%s\n' "$path/scripts/bot-ctl.sh"
          break
        fi
      done
}

target=$(current_plugin_script)
if [ -n "$target" ]; then
  exec bash "$target" "$@"
fi

if [ -f "$HERE/lib/bot-ctl.sh" ]; then
  echo "[WARN] 找不到已安裝的 telegram-bridge plugin，改用上次同步的副本（它認得的 bot 版本可能不是最新）。" >&2
  exec bash "$HERE/lib/bot-ctl.sh" "$@"
fi

echo "錯誤：找不到 telegram-bridge 的管理腳本，請在 Claude Code 執行 /telegram-bridge-setup。" >&2
exit 1
