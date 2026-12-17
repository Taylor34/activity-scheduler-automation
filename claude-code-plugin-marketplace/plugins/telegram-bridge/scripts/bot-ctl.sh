#!/usr/bin/env bash
# telegram-bridge 管理腳本：安裝／升級／設定／啟停 claude-code-telegram bot。
#
# 只支援 Linux（含 WSL2）。Windows 上 Claude Code 的 PowerShell 工具不受 bot 的目錄邊界檢查，
# 所以一律拒絕執行，不提供 Windows 分支。
#
# 所有狀態集中在 $TEAM_TELEGRAM_BRIDGE_HOME（預設 ~/.team-telegram-bridge），不放在 plugin cache，
# plugin 更新時設定與資料庫不受影響。安裝時會在 <HOME>/ctl/ 放一個入口，之後不經 Claude 也能手動管理：
#   ~/.team-telegram-bridge/ctl/bot-ctl.sh status
# 那個入口是 ctl-launcher.sh：每次都轉給目前安裝的 plugin 裡的這支腳本，
# plugin 已移除時才改用 <HOME>/ctl/lib/ 裡上次同步的副本。
#
# 用法：bot-ctl.sh <指令> [參數]，指令見 usage()。

set -u

# ---- 版本：升級 bot 時改這裡（tag 須先在內部 fork 審查後推上 GitLab）與 constraints.txt ----
BOT_REF="team-1.8.0.4"
# 這些版本會把 bot token 寫進 log（httpx 每次輪詢記下含 token 的網址）。
# 從這些版本升級上來時刪一次舊 log，之後的版本不會再寫入。
LEAKY_LOG_REFS="team-1.8.0.1 team-1.8.0.2"
BOT_REPO="ssh://git@git.example.com/team/claude-code-telegram.git"
BOT_COMMAND="claude-telegram-bot"
PYTHON_VERSION="3.12"
SERVICE="team-telegram-bridge"

HOME_DIR="${TEAM_TELEGRAM_BRIDGE_HOME:-$HOME/.team-telegram-bridge}"
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
APP="$HOME_DIR/app"
BIN="$APP/bin/$BOT_COMMAND"
ENV_FILE="$HOME_DIR/.env"
DATA_DIR="$HOME_DIR/data"
LOG_DIR="$HOME_DIR/logs"
LOG_FILE="$LOG_DIR/bot.log"
PID_FILE="$HOME_DIR/bot.pid"
STOP_FLAG="$HOME_DIR/.stopping"
STATE_FILE="$HOME_DIR/installed.json"
CTL_DIR="$HOME_DIR/ctl"
CTL_LIB="$CTL_DIR/lib"
UNIT_FILE="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/$SERVICE.service"
# 使用者執行過 autostart off 就寫入 off；不存在代表預設開啟（start 會自動 enable）
AUTOSTART_FILE="$HOME_DIR/autostart"
LOG_MAX_BYTES=$((10 * 1024 * 1024))

# 使用者可以用 set 修改的鍵。安全相關的鍵（ENVIRONMENT、DISABLE_*）刻意不開放；
# TELEGRAM_BOT_TOKEN 用 set-token（從 stdin 讀），避免出現在指令列與對話紀錄裡。
SETTABLE_KEYS="ALLOWED_USERS APPROVED_DIRECTORY TELEGRAM_BOT_USERNAME CLAUDE_CLI_PATH \
INTERACTIVE_TOOL_APPROVAL INTERACTIVE_TOOL_APPROVAL_TOOLS \
INTERACTIVE_TOOL_APPROVAL_TIMEOUT_SECONDS INTERACTIVE_TOOL_APPROVAL_TIMEOUT_ACTION \
VERBOSE_LEVEL CLAUDE_MODEL"

say() { printf '%s\n' "$*"; }
ok() { printf '  [OK]   %s\n' "$*"; }
bad() { printf '  [FAIL] %s\n' "$*"; }
warn() { printf '  [WARN] %s\n' "$*"; }
die() { printf '錯誤：%s\n' "$*" >&2; exit 1; }

usage() {
  cat <<EOF
用法：bot-ctl.sh <指令> [參數]

  doctor                        檢查環境（系統、uv、GitLab 存取、claude CLI、systemd、安裝與設定狀態）
  install [--force]             安裝或升級 bot 到 $BOT_REF（已是此版本則略過；--force 強制重裝）
  init-env --username <bot 帳號> --allowed-users <id,id> --approved-dir <目錄> [--force]
                                產生 .env（套用安全預設值，token 留空）
  set-token                     從 stdin 讀入 bot token 寫進 .env（不要放在指令列參數）
  set <KEY> <VALUE>             修改 .env 的設定（僅限：$SETTABLE_KEYS）
  check                         檢查 .env 是否符合安全規則（token 會遮蔽）
  start | stop | restart        啟動／停止／重啟 bot（有 systemd user 就用 systemd，否則用背景看門狗）
  status                        顯示執行狀態、安裝版本與最近的 log
  logs [行數]                    顯示 log 最後幾行（預設 50）
  autostart on|off              開機（登入）時自動啟動；僅 systemd 模式，start 預設開啟
  uninstall [--purge]           停止並移除程式；--purge 連 .env、資料庫、log 一起刪除
EOF
}

# ---------------------------------------------------------------- 共用

require_linux() {
  local os
  os=$(uname -s 2>/dev/null || echo unknown)
  [ "$os" = "Linux" ] && return 0
  die "telegram-bridge 只支援 Linux（含 WSL2），偵測到的是 $os。Windows 上 Claude Code 的 PowerShell 工具會繞過 bot 的目錄限制，請改在 WSL 或 Linux 上安裝。"
}

is_wsl() { grep -qi microsoft /proc/version 2>/dev/null; }

find_uv() {
  local c
  for c in "${TEAM_UV:-}" \
    "${CLAUDE_PLUGIN_DATA:+$CLAUDE_PLUGIN_DATA/../../../team-uv/bin/uv}" \
    "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/team-uv/bin/uv"; do
    if [ -n "$c" ] && [ -x "$c" ]; then UV="$c"; return 0; fi
  done
  UV=$(command -v uv 2>/dev/null) && [ -n "$UV" ]
}

ensure_uv() {
  find_uv && return 0
  [ -n "${CLAUDE_PLUGIN_DATA:-}" ] || die "找不到 uv。請從 Claude Code 執行 /telegram-bridge-setup（會自動安裝共用的 uv）。"
  UV=$(sh "$SCRIPT_DIR/ensure-uv.sh" "$CLAUDE_PLUGIN_DATA") || die "uv 安裝失敗，見上方訊息。"
}

git_access() {
  GIT_SSH_COMMAND="ssh -o BatchMode=yes -o ConnectTimeout=10" \
    git ls-remote --exit-code "$BOT_REPO" "refs/tags/$BOT_REF" "refs/tags/$BOT_REF^{}" 2>/dev/null
}

# TEAM_TELEGRAM_BRIDGE_NO_SYSTEMD=1 強制改用背景看門狗（測試用，或不想動 systemd 的機器）
has_systemd() {
  [ "${TEAM_TELEGRAM_BRIDGE_NO_SYSTEMD:-0}" = 1 ] && return 1
  [ -d /run/systemd/system ] && systemctl --user show-environment >/dev/null 2>&1
}

env_get() {
  [ -f "$ENV_FILE" ] || return 0
  grep -E "^$1=" "$ENV_FILE" | tail -n 1 | cut -d= -f2- | tr -d '\r' | sed -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'\$/\1/"
}

env_put() {
  local key="$1" value="$2" tmp
  tmp=$(mktemp "$HOME_DIR/.env.XXXXXX") || die "無法建立暫存檔"
  awk -v k="$key" -v v="$value" '
    BEGIN { done = 0 }
    index($0, k "=") == 1 { if (!done) { print k "=" v; done = 1 } next }
    { print }
    END { if (!done) print k "=" v }
  ' "$ENV_FILE" > "$tmp" && chmod 600 "$tmp" && mv "$tmp" "$ENV_FILE"
}

state_ref() {
  [ -f "$STATE_FILE" ] || return 0
  sed -n 's/.*"ref": *"\([^"]*\)".*/\1/p' "$STATE_FILE"
}

# 服務用的 PATH：保留目前的 PATH（claude CLI、node 可能裝在使用者目錄），
# 但去掉 WSL 從 Windows 帶進來的 /mnt/* 項目，避免 bot 叫到 Windows 執行檔。
service_path() {
  printf '%s' "$PATH" | tr ':' '\n' | grep -v '^/mnt/' | grep -v '^$' | awk '!seen[$0]++' | paste -sd: -
}

# 內容相同就不動；不同時先寫暫存檔再 mv，
# 避免正在執行的腳本（bash 邊讀邊跑）讀到寫一半的檔案
sync_file() {
  local src="$1" dst="$2" tmp
  cmp -s "$src" "$dst" && return 0
  tmp="$(dirname "$dst")/.$(basename "$dst").tmp"
  cp "$src" "$tmp" && chmod +x "$tmp" && mv -f "$tmp" "$dst"
}

# 每次 session 都會被 hook 呼叫。ctl/bot-ctl.sh 是入口（ctl-launcher.sh），
# ctl/lib/ 是 plugin 被移除後才會用到的副本。
sync_ctl() {
  [ "$SCRIPT_DIR" = "$CTL_LIB" ] && return 0
  [ "$SCRIPT_DIR" = "$CTL_DIR" ] && return 0
  mkdir -p "$CTL_LIB"
  local f
  for f in bot-ctl.sh ensure-uv.sh constraints.txt; do
    sync_file "$SCRIPT_DIR/$f" "$CTL_LIB/$f"
  done
  chmod -x "$CTL_LIB/constraints.txt" 2>/dev/null
  sync_file "$SCRIPT_DIR/ctl-launcher.sh" "$CTL_DIR/bot-ctl.sh"
  # 1.3.0 以前整份腳本直接放在 ctl/，改成入口後這兩個檔案只留 lib/ 那份
  rm -f "$CTL_DIR/ensure-uv.sh" "$CTL_DIR/constraints.txt"
  return 0
}

# 這支腳本所屬的 plugin 版本；從 ctl/lib/ 的副本執行時沒有 plugin.json，回空字串
plugin_version() {
  sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "$SCRIPT_DIR/../.claude-plugin/plugin.json" 2>/dev/null | head -n 1
}

# 已安裝的 bot 與這支腳本要求的版本不同時回 0
version_gap() {
  [ -x "$BIN" ] && [ "$(state_ref)" != "$BOT_REF" ]
}

# 舊版 bot 留下的 log 含 bot token，整個刪掉；要在 bot 停止時呼叫
purge_logs() {
  rm -f "$LOG_FILE" "$LOG_FILE.1"
  say "已刪除舊版 bot 留下的 log（舊版會把 bot token 寫進 log，新版不會）。"
}

# log 只給自己讀。先建好檔案再啟動，systemd 的 append: 與看門狗的 >> 就會沿用這個權限
secure_logs() {
  mkdir -p "$LOG_DIR"
  ( umask 077; : >> "$LOG_FILE" )
  chmod 600 "$LOG_DIR"/*.log "$LOG_DIR"/*.log.1 2>/dev/null
  return 0
}

is_running() {
  if [ -f "$UNIT_FILE" ] && has_systemd; then
    systemctl --user is-active --quiet "$SERVICE"
  else
    [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null
  fi
}

# 印 log 一律經過這裡：bot 在 token 無效時會把完整 token 寫進例外訊息
show_log() {
  tail -n "$1" "$LOG_FILE" | sed -E 's/[0-9]{6,}:[A-Za-z0-9_-]{30,}/<bot-token>/g'
}

rotate_log() {
  [ -f "$LOG_FILE" ] || return 0
  local size
  size=$(wc -c < "$LOG_FILE" 2>/dev/null || echo 0)
  [ "$size" -gt "$LOG_MAX_BYTES" ] && mv -f "$LOG_FILE" "$LOG_FILE.1"
  return 0
}

# ---------------------------------------------------------------- doctor

cmd_doctor() {
  local fail=0
  say "== 系統 =="
  if [ "$(uname -s 2>/dev/null)" = "Linux" ]; then
    if is_wsl; then ok "Linux（WSL）"; else ok "Linux"; fi
  else
    bad "$(uname -s 2>/dev/null)：只支援 Linux（含 WSL2）"; return 1
  fi

  say "== 相依工具 =="
  if find_uv; then ok "uv：$UV（$("$UV" --version 2>/dev/null)）"; else warn "uv 尚未安裝（install 時會自動裝進 ~/.claude/team-uv）"; fi
  if command -v git >/dev/null 2>&1; then ok "git：$(git --version)"; else bad "找不到 git"; fail=1; fi
  if git_access >/dev/null; then
    ok "GitLab 存取：可讀取 $BOT_REF"
  else
    bad "無法以 SSH 讀取 $BOT_REPO 的 tag $BOT_REF"
    say "         請確認 SSH key 已加入 GitLab，並先手動連線一次接受主機金鑰：ssh git@git.example.com"
    fail=1
  fi
  local claude_path
  claude_path=$(env_get CLAUDE_CLI_PATH)
  [ -n "$claude_path" ] || claude_path=$(command -v claude 2>/dev/null)
  if [ -n "$claude_path" ] && [ -x "$claude_path" ]; then
    ok "claude CLI：$claude_path（$("$claude_path" --version 2>/dev/null | head -n 1)）"
    case "$claude_path" in /mnt/*) bad "claude CLI 是 Windows 版（$claude_path），請在 WSL 內另外安裝並登入 Claude Code"; fail=1 ;; esac
  else
    bad "找不到 claude CLI，請先在這台機器上安裝並登入 Claude Code"; fail=1
  fi

  say "== 背景執行 =="
  if has_systemd; then
    ok "systemd user service 可用"
    if is_wsl; then warn "WSL 在所有終端機關閉後可能自動關機，bot 會跟著停止；首次測試請確認"; fi
  else
    warn "沒有 systemd，改用背景看門狗（WSL 可在 /etc/wsl.conf 設 [boot] systemd=true 後重開 WSL 啟用）"
  fi

  say "== 安裝狀態 =="
  if [ -x "$BIN" ]; then
    local ref
    ref=$(state_ref)
    if [ "$ref" = "$BOT_REF" ]; then
      ok "已安裝 $ref"
    else
      warn "plugin 要求 $BOT_REF、已安裝 ${ref:-未知版本}。升級：$CTL_DIR/bot-ctl.sh install（bot 會重啟）"
    fi
  else
    warn "bot 尚未安裝"
  fi
  if [ -f "$ENV_FILE" ]; then
    if cmd_check >/dev/null 2>&1; then ok ".env 檢查通過"; else warn ".env 尚未通過檢查（執行 check 查看原因）"; fi
  else
    warn ".env 尚未建立"
  fi
  if is_running; then ok "bot 執行中"; else warn "bot 未執行"; fi
  return $fail
}

# ---------------------------------------------------------------- install

cmd_install() {
  local force=0
  [ "${1:-}" = "--force" ] && force=1
  require_linux
  command -v git >/dev/null 2>&1 || die "找不到 git"

  local remote commit prev
  prev=$(state_ref)
  remote=$(git_access) || die "無法以 SSH 讀取 $BOT_REPO 的 tag $BOT_REF。請確認 SSH key 已加入 GitLab，並先手動執行一次：ssh git@git.example.com"
  # annotated tag 取 ^{} 那一行才是 commit
  commit=$(printf '%s\n' "$remote" | awk '/\^\{\}$/ { print $1 }')
  [ -n "$commit" ] || commit=$(printf '%s\n' "$remote" | awk 'NR == 1 { print $1 }')

  mkdir -p "$HOME_DIR" "$DATA_DIR" "$LOG_DIR"
  chmod 700 "$HOME_DIR"

  if [ "$force" = 0 ] && [ -x "$BIN" ] && [ "$(state_ref)" = "$BOT_REF" ]; then
    say "bot 已是 $BOT_REF，略過安裝（要重裝請加 --force）。"
    sync_ctl
    upgrade_autostart
    return 0
  fi

  ensure_uv
  local was_running=0
  is_running && was_running=1

  say "安裝 $BOT_COMMAND $BOT_REF（commit ${commit:0:7}）到 $APP ..."
  UV_TOOL_DIR="$APP/tools" UV_TOOL_BIN_DIR="$APP/bin" \
    "$UV" tool install --force --python "$PYTHON_VERSION" \
    --constraints "$SCRIPT_DIR/constraints.txt" \
    "git+$BOT_REPO@$BOT_REF" || die "uv tool install 失敗，見上方訊息。"
  [ -x "$BIN" ] || die "安裝後找不到 $BIN"

  if [ "$was_running" = 1 ]; then
    say "bot 原本在執行，先停止，裝好後重新啟動。"
    cmd_stop
  fi
  # 只在從會寫入 token 的版本升級上來時刪一次；寫入 installed.json 之後 prev 就不會再符合
  case " $LEAKY_LOG_REFS " in
    *" ${prev:-none} "*) purge_logs ;;
  esac

  printf '{\n  "ref": "%s",\n  "commit": "%s",\n  "installed_at": "%s"\n}\n' \
    "$BOT_REF" "$commit" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$STATE_FILE"
  sync_ctl
  say "安裝完成：$BIN"
  say "之後可以直接用 $CTL_DIR/bot-ctl.sh 管理 bot。"

  if [ "$was_running" = 1 ]; then
    cmd_start
  else
    upgrade_autostart
  fi
}

# 從 1.0.0 升級的機器：start 過（有 unit）但沒開自動啟動，升級時補開；首次安裝沒有 unit，交給 start
upgrade_autostart() {
  [ -f "$UNIT_FILE" ] && has_systemd && ensure_autostart
  return 0
}

# ---------------------------------------------------------------- 設定

validate_ids() {
  printf '%s' "$1" | grep -Eq '^[0-9]+(,[0-9]+)*$'
}

validate_dir() {
  local dir="$1"
  case "$dir" in /*) ;; *) echo "必須是絕對路徑：$dir"; return 1 ;; esac
  [ -d "$dir" ] || { echo "目錄不存在：$dir"; return 1; }
  local real home_real
  real=$(cd "$dir" && pwd -P)
  home_real=$(cd "$HOME" && pwd -P)
  case "$real" in
    /) echo "不可開放整個根目錄"; return 1 ;;
    "$home_real") echo "不可開放整個家目錄，請指定專案資料夾（例如 ~/projects）"; return 1 ;;
    "$HOME_DIR"|"$HOME_DIR"/*) echo "不可指向 bot 自己的目錄 $HOME_DIR"; return 1 ;;
    "$home_real/.ssh"|"$home_real/.ssh/"*|"$home_real/.claude"|"$home_real/.claude/"*) echo "不可指向 ~/.ssh 或 ~/.claude"; return 1 ;;
  esac
  # 家目錄的上層（例如 /home）等於開放整個家目錄，含 ~/.claude 的登入憑證
  case "$home_real/" in
    "$real/"*) echo "不可開放家目錄的上層目錄（$real），請指定專案資料夾（例如 ~/projects）"; return 1 ;;
  esac
  return 0
}

cmd_init_env() {
  require_linux
  local username="" users="" dir="" force=0
  while [ $# -gt 0 ]; do
    case "$1" in
      --username) username="${2:-}"; shift 2 ;;
      --allowed-users) users="${2:-}"; shift 2 ;;
      --approved-dir) dir="${2:-}"; shift 2 ;;
      --force) force=1; shift ;;
      *) die "未知參數：$1" ;;
    esac
  done
  username="${username#@}"
  [ -n "$username" ] || die "缺少 --username（bot 的帳號，不含 @）"
  validate_ids "$users" || die "--allowed-users 必須是逗號分隔的 Telegram 數字 ID，例如 123456789,987654321"
  [ -n "$dir" ] || die "缺少 --approved-dir"
  local msg
  msg=$(validate_dir "$dir") || die "$msg"
  dir=$(cd "$dir" && pwd -P)
  if [ -f "$ENV_FILE" ] && [ "$force" = 0 ]; then
    die ".env 已存在（$ENV_FILE）。要修改個別設定請用 set；要整份重建請加 --force（token 會清空）。"
  fi

  local claude_path
  claude_path=$(command -v claude 2>/dev/null || true)
  case "$claude_path" in /mnt/*) claude_path="" ;; esac

  mkdir -p "$HOME_DIR" "$DATA_DIR" "$LOG_DIR"
  chmod 700 "$HOME_DIR"
  (
    umask 077
    cat > "$ENV_FILE" <<EOF
# 由 telegram-bridge plugin 產生。修改後執行 bot-ctl.sh check，再 bot-ctl.sh restart。
# 本檔含 bot token，權限必須維持 600，不可放進 git 或分享。

# --- Telegram ---
# token 用 bot-ctl.sh set-token 寫入，或自己用編輯器填（不要貼在聊天或指令列）
TELEGRAM_BOT_TOKEN=
TELEGRAM_BOT_USERNAME=$username
ALLOWED_USERS=$users

# --- Claude ---
APPROVED_DIRECTORY=$dir
CLAUDE_CLI_PATH=$claude_path

# --- 安全設定（由 plugin 管理，check 會拒絕不安全的值）---
# production：關閉 debug，並套用較嚴格的費用與頻率限制（每人每日 \$5、單次請求 \$2、每分鐘 5 次）
ENVIRONMENT=production
INTERACTIVE_TOOL_APPROVAL=true
DISABLE_SECURITY_PATTERNS=false
DISABLE_TOOL_VALIDATION=false
ENABLE_VOICE_MESSAGES=false
ENABLE_API_SERVER=false
ENABLE_SCHEDULER=false

# --- 儲存 ---
DATABASE_URL=sqlite:///$DATA_DIR/bot.db
EOF
  )
  chmod 600 "$ENV_FILE"
  say "已建立 $ENV_FILE（權限 600）。"
  [ -n "$claude_path" ] || say "注意：找不到 WSL/Linux 版的 claude CLI，CLAUDE_CLI_PATH 留空。安裝 Claude Code 後用 set CLAUDE_CLI_PATH 補上。"
  say "下一步：填入 bot token（bot-ctl.sh set-token，或用編輯器改 $ENV_FILE）。"
}

cmd_set_token() {
  require_linux
  [ -f "$ENV_FILE" ] || die ".env 不存在，請先執行 init-env"
  local token
  if [ -t 0 ]; then
    printf '貼上 bot token（輸入不會顯示）：' >&2
    IFS= read -rs token
    printf '\n' >&2
  else
    IFS= read -r token
  fi
  token=$(printf '%s' "$token" | tr -d '[:space:]')
  printf '%s' "$token" | grep -Eq '^[0-9]+:[A-Za-z0-9_-]{30,}$' || die "token 格式不對（應為 <數字>:<英數字串>，由 BotFather 發給你）"
  env_put TELEGRAM_BOT_TOKEN "$token"
  say "已寫入 bot token（${token%%:*}:****）。"
}

cmd_set() {
  require_linux
  [ $# -eq 2 ] || die "用法：set <KEY> <VALUE>"
  local key="$1" value="$2"
  [ -f "$ENV_FILE" ] || die ".env 不存在，請先執行 init-env"
  case " $SETTABLE_KEYS " in
    *" $key "*) ;;
    *)
      [ "$key" = "TELEGRAM_BOT_TOKEN" ] && die "token 請用 set-token（從 stdin 讀入），不要放在指令列"
      die "不允許用 set 修改 $key。可修改的鍵：$SETTABLE_KEYS"
      ;;
  esac
  case "$key" in
    ALLOWED_USERS) validate_ids "$value" || die "ALLOWED_USERS 必須是逗號分隔的 Telegram 數字 ID" ;;
    APPROVED_DIRECTORY)
      local msg
      msg=$(validate_dir "$value") || die "$msg"
      value=$(cd "$value" && pwd -P)
      ;;
    TELEGRAM_BOT_USERNAME) value="${value#@}" ;;
    INTERACTIVE_TOOL_APPROVAL) case "$value" in true|false) ;; *) die "只能是 true 或 false" ;; esac ;;
  esac
  env_put "$key" "$value"
  say "已設定 $key=$value"
  if is_running; then say "bot 執行中，執行 restart 後生效。"; fi
}

cmd_check() {
  local errors=0
  e() { printf '  [FAIL] %s\n' "$*"; errors=$((errors + 1)); }
  [ -f "$ENV_FILE" ] || { say "  [FAIL] 找不到 $ENV_FILE，請先執行 init-env"; return 1; }

  local perm
  perm=$(stat -c '%a' "$ENV_FILE" 2>/dev/null)
  if [ "$perm" != "600" ]; then chmod 600 "$ENV_FILE"; say "  [FIX]  .env 權限 $perm → 600"; fi

  local token username users dir claude_path
  token=$(env_get TELEGRAM_BOT_TOKEN)
  username=$(env_get TELEGRAM_BOT_USERNAME)
  users=$(env_get ALLOWED_USERS)
  dir=$(env_get APPROVED_DIRECTORY)
  claude_path=$(env_get CLAUDE_CLI_PATH)

  if printf '%s' "$token" | grep -Eq '^[0-9]+:[A-Za-z0-9_-]{30,}$'; then
    say "  [OK]   TELEGRAM_BOT_TOKEN=${token%%:*}:****"
  else
    e "TELEGRAM_BOT_TOKEN 未填或格式不對（用 set-token 寫入）"
  fi
  if [ -n "$username" ]; then say "  [OK]   TELEGRAM_BOT_USERNAME=$username"; else e "TELEGRAM_BOT_USERNAME 未填"; fi
  if validate_ids "$users"; then say "  [OK]   ALLOWED_USERS=$users"; else e "ALLOWED_USERS 必須是逗號分隔的 Telegram 數字 ID"; fi

  local msg
  if msg=$(validate_dir "$dir"); then
    say "  [OK]   APPROVED_DIRECTORY=$dir"
    case "$dir" in /mnt/*) say "  [WARN] APPROVED_DIRECTORY 在 Windows 檔案系統上（$dir），速度慢且權限可能不正確，建議改用 WSL 內的目錄" ;; esac
  else
    e "APPROVED_DIRECTORY：$msg"
  fi

  if [ -n "$claude_path" ] && [ -x "$claude_path" ]; then
    say "  [OK]   CLAUDE_CLI_PATH=$claude_path"
  elif [ -n "$claude_path" ]; then
    e "CLAUDE_CLI_PATH 指向的檔案不存在或無法執行：$claude_path"
  elif command -v claude >/dev/null 2>&1; then
    say "  [WARN] CLAUDE_CLI_PATH 未設定，將依 PATH 找 claude（建議用 set CLAUDE_CLI_PATH 固定）"
  else
    e "找不到 claude CLI，請安裝 Claude Code 後用 set CLAUDE_CLI_PATH 設定"
  fi

  [ "$(env_get ENVIRONMENT)" = "production" ] || e "ENVIRONMENT 必須是 production"
  local key
  for key in DISABLE_SECURITY_PATTERNS DISABLE_TOOL_VALIDATION DEBUG DEVELOPMENT_MODE; do
    case "$(env_get "$key" | tr '[:upper:]' '[:lower:]')" in
      true|1|yes|on) e "$key 不可開啟" ;;
    esac
  done
  case "$(env_get ENABLE_API_SERVER | tr '[:upper:]' '[:lower:]')" in
    true|1|yes|on) say "  [WARN] ENABLE_API_SERVER 已開啟，會對外開放 webhook port" ;;
  esac
  [ "$(env_get INTERACTIVE_TOOL_APPROVAL)" = "true" ] || say "  [WARN] INTERACTIVE_TOOL_APPROVAL 未開啟：Bash/Write/Edit 不需在 Telegram 按允許就會執行"

  if [ "$errors" -gt 0 ]; then
    say "檢查未通過：$errors 項錯誤"
    return 1
  fi
  say "檢查通過"
  return 0
}

# ---------------------------------------------------------------- 啟停

write_unit() {
  mkdir -p "$(dirname "$UNIT_FILE")"
  cat > "$UNIT_FILE" <<EOF
# 由 telegram-bridge plugin 產生（bot-ctl.sh start），移除請用 bot-ctl.sh uninstall
[Unit]
Description=Team telegram-bridge (claude-code-telegram bot)
After=network-online.target
StartLimitIntervalSec=300
StartLimitBurst=10

[Service]
Type=simple
WorkingDirectory=$HOME_DIR
ExecStart=$BIN
Environment="PATH=$(service_path)"
Restart=always
RestartSec=5
StandardOutput=append:$LOG_FILE
StandardError=append:$LOG_FILE

[Install]
WantedBy=default.target
EOF
  systemctl --user daemon-reload
}

cmd_start() {
  require_linux
  [ -x "$BIN" ] || die "bot 尚未安裝，請先執行 install"
  say "== 檢查設定 =="
  cmd_check || die "設定檢查未通過，未啟動。"
  if is_running; then say "bot 已在執行。"; return 0; fi
  mkdir -p "$LOG_DIR"
  rotate_log
  secure_logs
  rm -f "$STOP_FLAG"

  if has_systemd; then
    write_unit
    systemctl --user start "$SERVICE" || die "systemctl --user start 失敗，執行 logs 查看原因"
    say "已用 systemd user service 啟動（$SERVICE）。"
    ensure_autostart
  else
    # 看門狗：bot 結束（/restart 指令或當機）就在 5 秒後重啟，直到 stop 建立停止旗標。
    # 由看門狗自己寫入 PID：setsid 可能 fork，$! 不一定是看門狗；它是 session leader，PID 即 process group。
    # env -i：不繼承呼叫端（例如 Claude Code session 的 CLAUDECODE 等變數），與 systemd 模式的環境一致
    # 重導向掛在整個 subshell 上：「cd && env ...」背景執行時會留一個 bash 等它結束，
    # 那個 bash 若還握著呼叫端的 stdout，呼叫端（Claude Code、管線）會等不到結束而卡住
    rm -f "$PID_FILE"
    ( cd "$HOME_DIR" && env -i HOME="$HOME" USER="${USER:-$(id -un)}" LOGNAME="${LOGNAME:-$(id -un)}" \
        LANG="${LANG:-C.UTF-8}" PATH="$(service_path)" ${XDG_RUNTIME_DIR:+XDG_RUNTIME_DIR="$XDG_RUNTIME_DIR"} \
        setsid nohup bash -c '
        echo $$ > "$4"
        while :; do
          "$1" >> "$2" 2>&1
          [ -f "$3" ] && break
          sleep 5
        done' _ "$BIN" "$LOG_FILE" "$STOP_FLAG" "$PID_FILE" & ) > /dev/null 2>&1 < /dev/null
    local i=0
    while [ ! -s "$PID_FILE" ] && [ "$i" -lt 50 ]; do sleep 0.1; i=$((i + 1)); done
    [ -s "$PID_FILE" ] || die "看門狗沒有啟動"
    say "已用背景看門狗啟動（PID $(cat "$PID_FILE")）。"
    warn "背景看門狗模式沒有自動啟動：重開機或 WSL 重啟後要再執行 start（啟用 systemd 即可自動啟動）"
  fi
  # token 錯誤之類的問題要等連上 Telegram 才會失敗，多等一下再判斷
  sleep 8
  if is_running; then
    say "bot 執行中。到 Telegram 對 bot 傳訊息測試。"
  else
    say "bot 啟動後就結束了，最近的 log："
    show_log 30 2>/dev/null
    return 1
  fi
}

cmd_stop() {
  require_linux
  if [ -f "$UNIT_FILE" ] && has_systemd; then
    systemctl --user stop "$SERVICE" 2>/dev/null
  fi
  if [ -f "$PID_FILE" ]; then
    local pid
    pid=$(cat "$PID_FILE")
    touch "$STOP_FLAG"
    if kill -0 "$pid" 2>/dev/null; then
      # setsid 讓看門狗成為 process group leader，整組一起送 SIGTERM
      kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null
      local i=0
      while kill -0 "$pid" 2>/dev/null && [ "$i" -lt 15 ]; do sleep 1; i=$((i + 1)); done
      kill -0 "$pid" 2>/dev/null && kill -KILL -- "-$pid" 2>/dev/null
    fi
    rm -f "$PID_FILE" "$STOP_FLAG"
  fi
  say "bot 已停止。"
}

cmd_restart() {
  cmd_stop
  cmd_start
}

cmd_status() {
  require_linux
  local ref pv
  ref=$(state_ref)
  pv=$(plugin_version)
  if [ "$SCRIPT_DIR" = "$CTL_LIB" ]; then
    say "管理腳本：$SCRIPT_DIR/bot-ctl.sh（上次同步的副本；找不到已安裝的 plugin）"
  else
    say "管理腳本：$SCRIPT_DIR/bot-ctl.sh（plugin ${pv:-版本不明}）"
  fi
  say "安裝版本：${ref:-未安裝}（plugin 要求 $BOT_REF）"
  if version_gap; then
    warn "plugin 要求 $BOT_REF、已安裝 ${ref:-未知版本}。升級：$CTL_DIR/bot-ctl.sh install（bot 會重啟）"
  fi
  if [ -f "$UNIT_FILE" ] && has_systemd; then
    say "執行方式：systemd user service（$SERVICE），自動啟動：$(systemctl --user is-enabled "$SERVICE" 2>/dev/null || echo disabled)"
  elif [ -f "$PID_FILE" ]; then
    say "執行方式：背景看門狗（PID $(cat "$PID_FILE")）"
  fi
  if is_running; then say "狀態：執行中"; else say "狀態：未執行"; fi
  [ -f "$LOG_FILE" ] || return 0
  # log 裡有其他人的操作紀錄，從 Telegram 查狀態時不顯示
  if under_bot; then
    say "（從 Telegram 查狀態不顯示 log，要看請工程師在終端機執行 logs）"
    return 0
  fi
  say "--- 最近的 log（$LOG_FILE）---"
  show_log 10
}

cmd_logs() {
  local n="${1:-50}"
  [ -f "$LOG_FILE" ] || die "還沒有 log（$LOG_FILE）"
  show_log "$n"
}

linger_hint() {
  if ! is_wsl && [ "$(loginctl show-user "$USER" -p Linger --value 2>/dev/null)" != "yes" ]; then
    say "注意：沒有登入時 user service 不會啟動。要開機即啟動，執行：loginctl enable-linger $USER"
  fi
}

# start 時呼叫：除非使用者明確關閉，否則確保 systemd 自動啟動已開啟（重開機／WSL 重啟後 bot 自己起來）
ensure_autostart() {
  [ "$(cat "$AUTOSTART_FILE" 2>/dev/null)" = off ] && return 0
  systemctl --user is-enabled "$SERVICE" >/dev/null 2>&1 && return 0
  if systemctl --user enable "$SERVICE" >/dev/null 2>&1; then
    say "已開啟自動啟動（重開機或 WSL 重啟後自動執行；不要的話用 autostart off）。"
    linger_hint
  else
    warn "自動啟動開啟失敗，可稍後手動執行 autostart on"
  fi
}

cmd_autostart() {
  require_linux
  has_systemd || die "沒有 systemd user service，無法設定自動啟動"
  [ -f "$UNIT_FILE" ] || die "請先執行一次 start"
  case "${1:-}" in
    on)
      systemctl --user enable "$SERVICE" && rm -f "$AUTOSTART_FILE" && say "已開啟自動啟動。"
      linger_hint
      ;;
    off) systemctl --user disable "$SERVICE" && echo off > "$AUTOSTART_FILE" && say "已關閉自動啟動。" ;;
    *) die "用法：autostart on|off" ;;
  esac
}

cmd_uninstall() {
  require_linux
  local purge=0
  [ "${1:-}" = "--purge" ] && purge=1
  cmd_stop
  if [ -f "$UNIT_FILE" ]; then
    has_systemd && systemctl --user disable "$SERVICE" 2>/dev/null
    rm -f "$UNIT_FILE"
    has_systemd && systemctl --user daemon-reload
  fi
  case "$HOME_DIR" in
    ""|/|"$HOME"|"$HOME/") die "HOME_DIR 設定異常（$HOME_DIR），拒絕刪除" ;;
  esac
  if [ "$purge" = 1 ]; then
    rm -rf "$HOME_DIR"
    say "已刪除 $HOME_DIR（程式、.env、資料庫、log）。"
  else
    rm -rf "$APP" "$STATE_FILE"
    say "已移除程式。保留 $HOME_DIR 裡的 .env、data/、logs/、ctl/；要全部刪除請加 --purge。"
  fi
  say "提醒："
  say "  1. 到 Telegram 的 @BotFather 用 /revoke 撤銷這個 bot 的 token（腳本無法代做）。"
  say "  2. bot 透過 Claude 執行產生的對話紀錄在 ~/.claude/projects/，與 Claude Code 共用，未刪除。"
  say "  3. 共用的 uv（~/.claude/team-uv）其他 Team plugin 也在用，未刪除。"
}

# 往上找祖先程序，看目前是不是在 bot 叫出的 claude 裡執行（bot 的每則訊息都會起一個 claude，也會觸發 hook）。
# 是的話不能重啟 bot（會殺掉正在處理的這則請求），也不能做任何管理操作（見最底下的 dispatch）。
# 與 hooks/pre-tool-use.sh 的 find_bot() 是同一套判斷，改這裡要一起改。
under_bot() {
  # bot 程序的 cmdline 是「<venv>/python <HOME>/app/bin/claude-telegram-bot」，比對前兩個參數的結尾。
  # 不比對 $BIN：它來自 TEAM_TELEGRAM_BRIDGE_HOME，呼叫端換一個值就會判成不在 bot 底下。
  local pid=$$ arg0 arg1
  while [ -n "$pid" ] && [ "$pid" -gt 1 ]; do
    arg0=""; arg1=""
    { IFS= read -r -d '' arg0; IFS= read -r -d '' arg1; } < "/proc/$pid/cmdline" 2>/dev/null
    case "$arg0" in */bin/"$BOT_COMMAND") return 0 ;; esac
    case "$arg1" in */bin/"$BOT_COMMAND") return 0 ;; esac
    pid=$(awk '/^PPid:/ { print $2 }' "/proc/$pid/status" 2>/dev/null)
  done
  return 1
}

# 由 plugin 的 SessionStart hook 呼叫：plugin 更新後自動套用，使用者不用再做任何事。
# 沒安裝過就不做事（首次安裝走 /telegram-bridge-setup）。冪等，每次 session 都跑也只花幾十毫秒。
cmd_auto_upgrade() {
  [ "$(uname -s 2>/dev/null)" = Linux ] || return 0
  [ -x "$BIN" ] || return 0
  # SessionStart hook 的輸出會進到 Claude 的 context：讓它知道自己在 Telegram session 裡
  if under_bot; then
    say "這個 session 是 Telegram bot 叫出的。bot 的管理（白名單、token、設定、啟停、升級、移除）與 Claude 設定檔只能由工程師在這台機器的終端機處理；使用者提出這類要求時，說明原因並請他聯絡工程師，不要嘗試執行或改用其他方法。只有 $CTL_DIR/bot-ctl.sh status 可以用。"
  fi
  sync_ctl
  upgrade_autostart
  [ "$(state_ref)" = "$BOT_REF" ] && return 0
  if under_bot; then
    say "bot 有新版 $BOT_REF 待升級；這個 session 是 bot 叫出的，不能自己重啟，下次在終端機開 Claude Code 時會自動升級。"
    return 0
  fi
  command -v flock >/dev/null 2>&1 || { say "bot 有新版 $BOT_REF，請執行 /telegram-bridge-setup 升級（缺 flock，無法背景自動升級）。"; return 0; }
  mkdir -p "$LOG_DIR"
  ( umask 077; : >> "$LOG_DIR/upgrade.log" )
  # flock -n：另一個 session 已在升級就直接略過；失敗的話下次 session 會再試
  local cmd="flock -n '$HOME_DIR/.upgrade.lock' bash '$SCRIPT_DIR/bot-ctl.sh' install >> '$LOG_DIR/upgrade.log' 2>&1"
  if has_systemd; then
    # 用獨立的 transient unit 跑：就算 under_bot 漏判、呼叫端在 bot 的 cgroup 裡，
    # install 內的 restart（systemctl stop bot）也不會連升級程序一起殺掉
    systemd-run --user --quiet --collect --unit="$SERVICE-upgrade-$$" \
      --setenv=PATH="$PATH" --setenv=HOME="$HOME" \
      ${CLAUDE_PLUGIN_DATA:+--setenv=CLAUDE_PLUGIN_DATA="$CLAUDE_PLUGIN_DATA"} \
      bash -c "$cmd" >/dev/null 2>&1 || { say "背景升級啟動失敗，請執行 /telegram-bridge-setup。"; return 0; }
  else
    ( setsid nohup bash -c "$cmd" < /dev/null > /dev/null 2>&1 & )
  fi
  say "正在背景把 bot 升級到 $BOT_REF，完成後會自動重啟（log：$LOG_DIR/upgrade.log）。"
}

# ---------------------------------------------------------------- main

cmd="${1:-}"
[ $# -gt 0 ] && shift

# 從 Telegram（bot 叫出的 claude）只能查狀態。能改白名單就等於能決定誰可以操作這台機器，
# 不能由使用 bot 的人透過 bot 自己決定。守衛放在這裡而不是各個 cmd_* 裡：
# install 內部呼叫的 cmd_stop／cmd_start、auto-upgrade 的同步都不受影響。
case "$cmd" in
  status|auto-upgrade|""|-h|--help|help) ;;
  *)
    if under_bot; then
      die "從 Telegram 進來的 session 不能執行「$cmd」：bot 的管理（白名單、token、設定、啟停、升級、移除）只能由工程師在這台機器的終端機操作，請聯絡工程師。在 Telegram 上只能用 status。"
    fi
    ;;
esac

case "$cmd" in
  doctor) require_linux; cmd_doctor ;;
  install) cmd_install "$@" ;;
  init-env) cmd_init_env "$@" ;;
  set-token) cmd_set_token ;;
  set) cmd_set "$@" ;;
  check) require_linux; cmd_check ;;
  start) cmd_start ;;
  stop) cmd_stop ;;
  restart) require_linux; cmd_restart ;;
  status) cmd_status ;;
  logs) cmd_logs "$@" ;;
  autostart) cmd_autostart "$@" ;;
  uninstall) cmd_uninstall "$@" ;;
  auto-upgrade) cmd_auto_upgrade ;;
  ""|-h|--help|help) usage ;;
  *) usage; exit 1 ;;
esac
