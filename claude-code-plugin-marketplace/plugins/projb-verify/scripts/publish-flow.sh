#!/usr/bin/env bash
# =============================================================================
# 測試流程改完後：commit ＋ push 到 team_marketplace main，活動玩法（flows/activity/）有改就套用到 verify-claude 容器。
#
#   publish-flow.sh "<改了什麼>"
#
# 只收 plugins/projb-verify/skills/projb-verify/flows/ 底下的變更；checkout 裡有其他檔案被改就中止，不 commit。
# 可修改的 checkout：$TEAM_MARKETPLACE，預設 /srv/projb-src/.team-marketplace（projb 測試機；TG 機器人只能改 /srv/projb-src 底下）。
# 套用到容器靠主機的 /opt/verify-claude/sync-guide.sh（沒有這支就只 push，例如開發機）。
# =============================================================================
set -euo pipefail

REPO=${TEAM_MARKETPLACE:-/srv/projb-src/.team-marketplace}
FLOWS=plugins/projb-verify/skills/projb-verify/flows
SYNC=/opt/verify-claude/sync-guide.sh
CHECK=/opt/verify-claude/assemble-guide.sh
msg=${1:-}

die() { echo "✗ $*" >&2; exit 1; }

[ -n "$msg" ] || die '用法：publish-flow.sh "<改了什麼>"'
[ -d "$REPO/.git" ] || die "找不到可修改的 team_marketplace checkout：$REPO"
cd "$REPO"
[ "$(git rev-parse --abbrev-ref HEAD)" = main ] || die "$REPO 不在 main 分支"

others=$(git status --porcelain -uall -- . ":(exclude)$FLOWS")
[ -z "$others" ] || die "flows/ 以外有變更，不 commit（請確認是不是改錯地方）：
$others"

git add -A -- "$FLOWS"
# 活動玩法說明有改：commit 前先用容器的切段落程式驗格式，驗不過就不推（避免把壞格式推上 git）
if [ -x "$CHECK" ] && ! git diff --cached --quiet -- "$FLOWS/activity"; then
    FLOWS="$REPO/$FLOWS/activity" "$CHECK" --check || die "活動玩法說明格式驗證沒過，未 commit；照上面訊息修好再跑"
fi
if git diff --cached --quiet; then
    echo "· flows/ 沒有變更，不用 commit"
else
    git diff --cached --stat | sed 's/^/    /'
    git commit -q -m "projb-verify 流程：$msg"
    git pull -q --rebase origin main || { git rebase --abort 2>/dev/null || true; die "和 git 上別人的修改衝突，未 push；請人工處理 $REPO"; }
    git push -q origin HEAD:main || die "push 失敗（commit 還在本機 $REPO）"
    echo "✓ 已推上 team_marketplace main：$(git log -1 --format='%h %s')"
fi

# 活動玩法說明是容器裡那隻 Claude 讀的：拉進 verify-claude（sync-guide.sh 內容沒變就不覆寫）
if [ -x "$SYNC" ]; then
    "$SYNC"
else
    echo "· 這台沒有 $SYNC：活動玩法說明只推上 git，未套用到容器"
fi
