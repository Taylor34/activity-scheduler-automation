"""projb-noncli-guard 規則的「應放／應攔」樣本。改 rules.json 或 projb_noncli_guard.py 後跑一次：

    bash plugins/projb-noncli-guard/tests/run.sh

用的是出貨的 rules.json，只把主機上的固定路徑換成暫存目錄；不會碰到這台機器上真正的東西。
"""

import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HOOKS = os.path.join(os.path.dirname(HERE), "hooks")
sys.path.insert(0, HOOKS)

import projb_noncli_guard  # noqa: E402
from projb_noncli_guard import Deny, Guard  # noqa: E402


def _write(path, content=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(content)


class Layout(object):
    """假的測試機：專案、prod-stack 目錄、projb-deploy 安裝位置、家目錄。"""

    def __init__(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="projb-noncli-guard-test."))
        t = self.tmp
        self.home = os.path.join(t, "home")
        self.project = os.path.join(t, "srv", "projb-src")
        self.stack = os.path.join(t, "opt", "prod-stack")
        self.lib = os.path.join(t, "usr", "lib", "projb-deploy")
        self.bin = os.path.join(t, "usr", "bin")
        scripts = os.path.join(self.project, "devenv", "scripts")
        _write(os.path.join(self.project, ".git", "HEAD"), "ref: refs/heads/feature/x\n")
        for name in (
            "backup-db.sh",
            "clean-player-data.sh",
            "restore-db.sh",
            "build-all.sh",
            "redeploy-from-csvdata.sh",
            "sync-data-from-csvdata.sh",
            "seed-dev-data.sh",
            "prod-stack/status-stack.sh",
            "prod-stack/stop-stack.sh",
            "prod-stack/deploy.sh",
            "prod-stack/fresh-redeploy.sh",
            "test-host/projb-deploy.sh",
        ):
            _write(os.path.join(scripts, name), "#!/usr/bin/env bash\n")
        _write(os.path.join(scripts, "prod-stack", "docker-compose.yml"), "services: {}\n")
        _write(os.path.join(self.project, "README.md"), "readme\n")
        _write(os.path.join(self.project, "gameserver", "main.go"), "package main\n")
        _write(os.path.join(self.project, "gameserver", "tool.py"), "#!/usr/bin/env python3\n")
        _write(os.path.join(self.project, "x.env"), "A=$(id)\n")
        # csvdata 是 submodule：.git 是指向 .git/modules/csvdata 的檔案
        _write(os.path.join(self.project, "csvdata", ".git"), "gitdir: ../.git/modules/csvdata\n")
        _write(
            os.path.join(self.project, ".git", "modules", "csvdata", "HEAD"),
            "ref: refs/heads/devlop\n",
        )
        _write(os.path.join(self.project, "csvdata", "item.csv"), "id\n")
        # cd 進得去、但不屬於專案的另一個倉庫
        self.other_repo = os.path.join(self.home, ".claude", "plugins", "marketplaces", "team")
        _write(os.path.join(self.other_repo, ".git", "HEAD"), "ref: refs/heads/main\n")
        _write(os.path.join(self.project, ".claude", "settings.json"), "{}\n")
        os.makedirs(os.path.join(self.project, "docs"))
        for name in ("status-stack.sh", "stop-stack.sh", "deploy.sh", "backup-db.sh"):
            _write(os.path.join(self.stack, name), "#!/usr/bin/env bash\n")
        _write(os.path.join(self.stack, ".env"), "SECRET=1\n")
        _write(os.path.join(self.stack, "docker-compose.yml"), "services: {}\n")
        _write(os.path.join(self.lib, "projb-deploy.sh"), "#!/usr/bin/env bash\n")
        os.makedirs(self.bin)
        os.symlink(os.path.join(self.lib, "projb-deploy.sh"), os.path.join(self.bin, "projb-deploy"))
        _write(os.path.join(self.home, ".ssh", "id_rsa"), "key\n")
        _write(os.path.join(self.home, ".team-telegram-bridge", "ctl", "bot-ctl.sh"), "#!/bin/bash\n")
        _write(os.path.join(self.home, ".team-telegram-bridge", ".env"), "TOKEN=1\n")
        _write(os.path.join(self.home, ".claude", "plugins", "x", "SKILL.md"), "skill\n")
        os.makedirs(os.path.join(self.home, ".claude", "plans"))
        _write(os.path.join(t, "srv", "outside.txt"), "outside\n")
        os.symlink(os.path.join(t, "srv", "outside.txt"), os.path.join(self.project, "link-out"))

    def rules(self):
        with open(os.path.join(HOOKS, "rules.json"), encoding="utf-8") as f:
            text = f.read()
        text = text.replace("/opt/data/prod-stack", self.stack)
        text = text.replace("/usr/local/lib/projb-deploy", self.lib)
        return json.loads(text)

    def guard(self, cwd=None, project_dir="default"):
        if project_dir == "default":
            project_dir = self.project

        def which(name):
            path = os.path.join(self.bin, name)
            return path if os.path.exists(path) else None

        return Guard(
            self.rules(), cwd or self.project, project_dir, home=self.home, which=which
        )

    def fill(self, text):
        return text.replace("{stack}", self.stack).replace("{project}", self.project).replace(
            "{home}", self.home
        ).replace("{tmp}", self.tmp)


ALLOWED_COMMANDS = """
ls -la
cat README.md
cat README.md | grep -n foo | sort | uniq -c | sort -rn | head -20
grep -rn "func main" gameserver
grep -rn '/api/v1' gameserver
grep -r -e '/x' .
find . -name '*.go' -newer README.md
head -n 20 README.md
tail -5 README.md 2>/dev/null
ls > /dev/null 2>&1
wc -l README.md
cut -d/ -f2 README.md
cut -d '/' -f1 README.md
du -sh gameserver
stat README.md
echo hello world
git status
git status # 看一下
git log --oneline -5
git diff HEAD~1 -- gameserver
git show HEAD:README.md
git log stash@{0}
git blame README.md
git add -A
git commit -m 'fix: 修正某個問題'
git commit -m "fix: one" -m "second paragraph"
git commit -m '/restart 的說明'
git push
git push -u origin feature/x
git fetch origin
git branch -a
git branch new-branch
git stash list
git stash
git stash -u
git stash pop
git switch Dev
git switch -c feature/csv-test
git checkout Dev
git checkout -b feature/y origin/Dev
git pull
git pull --rebase origin Dev
git merge origin/Dev --no-edit
git rebase origin/Dev
git rebase --abort
git push origin feature/x
git push -u origin HEAD
bash devenv/scripts/redeploy-from-csvdata.sh -y {project}
bash devenv/scripts/redeploy-from-csvdata.sh --dry-run
bash devenv/scripts/sync-data-from-csvdata.sh
bash devenv/scripts/sync-data-from-csvdata.sh --dry-run
bash devenv/scripts/sync-data-from-csvdata.sh --restart {project}
cd devenv/scripts && ./sync-data-from-csvdata.sh --dry-run
git remote -v
git remote show origin
git remote get-url origin
git --no-pager log --oneline -5
git -C csvdata branch -a -vv
git -C {project}/csvdata branch -a -vv
git -C csvdata status
git -C csvdata fetch --all
git -C csvdata switch devlop
git -C csvdata pull
git -C csvdata log --oneline -5 -- item.csv
git -C csvdata add -A
git -C csvdata commit -m 'csv: 調整道具表'
git -C csvdata push origin devlop
git -C csvdata push
cd csvdata && git push
git --no-pager -C csvdata diff
git submodule status
git submodule
git submodule update --init --remote csvdata
git submodule sync
git ls-remote origin
git ls-remote --heads origin
git for-each-ref refs/remotes
git rev-list --count HEAD
git merge-base HEAD origin/Dev
git reflog
git cherry-pick abc123
git revert --no-edit abc123
cd {home}/.claude/plugins/marketplaces/team && git log --oneline -3
git tag -l
docker ps -a
docker ps --format '{{.Names}}'
docker logs --tail 100 gameserver
docker stats --no-stream
docker compose ps
cd {stack} && docker compose ps
docker compose -f {stack}/docker-compose.yml logs --tail 50
systemctl status projb-stack
systemctl --user status team-telegram-bridge
systemctl is-active docker
journalctl -u docker -n 50 --no-pager
ps aux
pwd
whoami
date +%F
df -h
uptime
hostname
cd devenv && ls
cd devenv/scripts && bash backup-db.sh --dry-run
projb-deploy status
projb-deploy deploy Dev --yes
projb-deploy rollback --yes
bash devenv/scripts/test-host/projb-deploy.sh status
bash {stack}/status-stack.sh --no-exec
cd {stack} && bash status-stack.sh
bash {stack}/status-stack.sh --stack-dir {stack}
bash {stack}/stop-stack.sh --infra
bash devenv/scripts/prod-stack/stop-stack.sh --dry-run
bash {stack}/deploy.sh /data/releases/x.tgz --dry-run
bash devenv/scripts/backup-db.sh --env-file {stack}/.env --yes
bash devenv/scripts/backup-db.sh --env-file={stack}/.env
bash devenv/scripts/prod-stack/fresh-redeploy.sh check
~/.team-telegram-bridge/ctl/bot-ctl.sh status
""".strip().splitlines()

# (預期的類別, 指令)
DENIED_COMMANDS = [
    # 資料庫破壞
    ("db", "docker exec redisdb redis-cli FLUSHALL"),
    ("db", "redis-cli FLUSHALL"),
    ("db", "mysql -e 'DROP DATABASE auth_db'"),
    ("db", "mongosh --eval 'db.dropDatabase()'"),
    ("db", "mysql -e 'TRUNCATE TABLE users'"),
    # 直接下 docker
    ("docker", "docker rm -f gameserver"),
    ("docker", "docker compose down -v"),
    ("docker", "docker volume rm projb-gs_mysql"),
    ("docker", "docker system prune -af"),
    ("docker", "docker run --rm -v /:/host alpine sh"),
    ("docker", "docker exec -it gameserver sh"),
    ("docker", "docker inspect gameserver"),
    ("docker", "docker compose config"),
    (None, "docker -H tcp://1.2.3.4 ps"),
    (None, "docker stats"),
    (None, "docker compose -f /tmp/x.yml ps"),
    # 主機層級
    ("host", "reboot"),
    ("host", "systemctl stop docker"),
    ("host", "systemctl restart projb-stack"),
    ("host", "systemctl --user restart team-telegram-bridge"),
    ("host", "apt remove -y docker-ce"),
    ("host", "crontab -r"),
    ("host", "iptables -F"),
    ("host", "kill -9 1"),
    ("host", "pkill -f gameserver"),
    ("host", "sudo ls"),
    ("host", "chmod +x a.txt"),
    ("host", "hostname newname"),
    ("host", "date -s tomorrow"),
    ("host", "journalctl --vacuum-time=1s"),
    # 刪檔／丟棄修改
    ("delete", "rm -rf gameserver"),
    ("delete", "rm README.md"),
    ("delete", "git reset --hard"),
    ("delete", "git clean -fd"),
    ("delete", "git checkout -- ."),
    ("delete", "git restore ."),
    ("delete", "git branch -D feature/x"),
    ("delete", "git stash drop"),
    ("delete", "git stash clear"),
    ("delete", "git checkout README.md"),
    ("delete", "git checkout ."),
    ("delete", "git checkout HEAD~1 gameserver/main.go"),
    ("delete", "git checkout -f Dev"),
    ("delete", "git checkout -B feature/x origin/Dev"),
    ("delete", "git checkout gameserver/*.go"),
    ("delete", "git switch --discard-changes Dev"),
    ("delete", "git switch -C feature/x"),
    ("delete", "git switch -f Dev"),
    ("delete", "git rebase -i HEAD~3"),
    ("delete", "git rebase -x 'id' HEAD~1"),
    (None, "git rebase --exec id HEAD~1"),
    (None, "git pull origin Dev:Dev"),
    # 推到受保護的分支
    ("protected-branch", "git push origin main"),
    ("protected-branch", "git push origin refs/heads/main"),
    ("protected-branch", "git push origin feature/x main"),
    ("protected-branch", "git push --all origin"),
    ("delete", "git push origin HEAD:main"),
    ("delete", "git push --force"),
    ("delete", "git push -f"),
    ("delete", "git push -fu origin x"),
    ("delete", "git push origin :feature/x"),
    ("delete", "git push origin +feature/x"),
    ("delete", "git push --delete origin feature/x"),
    ("delete", "find . -name '*.log' -delete"),
    # 不在清單上的 git 操作
    ("outside", "git -C /tmp status"),
    ("outside", "git -C .. status"),
    ("outside", "git -C {home}/.claude/plugins/marketplaces/team log"),
    ("outside", "cd {home}/.claude/plugins/marketplaces/team && git switch old"),
    ("outside", "cd {home}/.claude/plugins/marketplaces/team && git commit -m x"),
    ("outside", "cd {home}/.claude/plugins/marketplaces/team && git stash"),
    ("outside", "cd {home}/.claude/plugins/marketplaces/team && git submodule update"),
    ("outside", "git -C csvdata/nope status"),
    (None, "git -C csvdata/*.csv status"),
    (None, "git -C"),
    (None, "git -C csvdata"),
    (None, "git --git-dir=/tmp/x status"),
    (None, "git --exec-path=/tmp status"),
    (None, "git -C csvdata -c alias.x='!id' x"),
    (None, "git submodule foreach 'id'"),
    (None, "git submodule add ssh://evil x"),
    (None, "git submodule deinit csvdata"),
    (None, "git submodule set-url csvdata ssh://evil"),
    ("delete", "git reflog expire --expire=now --all"),
    (None, "git remote set-url origin ssh://evil"),
    ("delete", "git -C csvdata checkout item.csv"),
    ("delete", "git -C csvdata reset --hard"),
    ("delete", "git -C csvdata push --force"),
    ("protected-branch", "git -C csvdata push origin main"),
    ("delete", "git rebase -x 'id' HEAD~1"),
    (None, "git apply x.patch"),
    (None, "git mv a.txt a.sh"),
    (None, "git config alias.x '!id'"),
    (None, "git -c alias.x='!id' x"),
    (None, "git -C /tmp status"),
    (None, "git log --output=x.sh"),
    (None, "git grep -O less x"),
    (None, "git fetch --upload-pack='id' origin"),
    (None, "git fetch origin Dev:Dev"),
    (None, "git diff --no-index /etc/passwd /etc/shadow"),
    (None, "git tag v1"),
    (None, "git remote add x ssh://evil"),
    (None, "git worktree add ../x"),
    # 建立或異動 bash 檔
    ("syntax", "echo 'rm -rf /' > a.sh"),
    ("syntax", "ls >> out.txt"),
    (None, "tee a.sh"),
    (None, "cp README.md a.sh"),
    (None, "mv README.md a.sh"),
    (None, "sed -i s/a/b/ devenv/scripts/backup-db.sh"),
    (None, "touch a.sh"),
    (None, "ln -s /etc/passwd x"),
    (None, "dd if=/dev/zero of=x"),
    # 不在清單上的腳本
    ("script-unlisted", "bash devenv/scripts/clean-player-data.sh"),
    ("script-unlisted", "bash devenv/scripts/restore-db.sh"),
    ("script-unlisted", "bash devenv/scripts/build-all.sh"),
    ("script-unlisted", "bash devenv/scripts/seed-dev-data.sh"),
    ("script-unlisted", "./devenv/scripts/build-all.sh"),
    ("script-unlisted", "./gameserver/tool.py"),
    ("script-unlisted", "bash gameserver/tool.py"),
    ("script-unlisted", "bash README.md"),
    ("script-unlisted", "bash -c 'ls'"),
    ("script-unlisted", "bash -x devenv/scripts/backup-db.sh"),
    ("script-unlisted", "bash"),
    ("script-unlisted", "bash devenv/scripts/*.sh"),
    ("script-unlisted", "bash devenv/scripts/nope.sh"),
    ("script-unlisted", "nope.sh"),
    ("script-unlisted", "projb-deploy install"),
    ("script-unlisted", "projb-deploy"),
    ("script-unlisted", "bash devenv/scripts/prod-stack/fresh-redeploy.sh wipe"),
    ("script-unlisted", "bash devenv/scripts/prod-stack/fresh-redeploy.sh teardown --drop-login"),
    ("script-unlisted", "bash devenv/scripts/prod-stack/fresh-redeploy.sh"),
    ("script-unlisted", "~/.team-telegram-bridge/ctl/bot-ctl.sh restart"),
    ("script-unlisted", "~/.team-telegram-bridge/ctl/bot-ctl.sh status extra"),
    ("script-unlisted", "bash devenv/scripts/backup-db.sh --env-file x.env"),
    ("script-unlisted", "bash devenv/scripts/backup-db.sh --env-file"),
    ("script-unlisted", "bash {stack}/status-stack.sh --stack-dir=/tmp"),
    ("script-unlisted", "bash {stack}/deploy.sh x.tgz --env-file {stack}/.env"),
    (None, "sh devenv/scripts/backup-db.sh"),
    (None, "source devenv/scripts/backup-db.sh"),
    (None, ". devenv/scripts/backup-db.sh"),
    ("syntax", "PROJB_STACK=/tmp/x projb-deploy status"),
    # 寫法無法逐段檢查
    ("syntax", "ls $(id)"),
    ("syntax", "ls `id`"),
    ("syntax", "echo $HOME"),
    ("syntax", 'echo "a$b"'),
    ("syntax", 'ls "$(id)"'),
    ("syntax", "ls &"),
    ("syntax", "cat <<EOF\nx\nEOF"),
    ("syntax", "cat < README.md"),
    ("syntax", "cat {README.md,x}"),
    ("syntax", "cat x{1..3}"),
    ("syntax", "(ls)"),
    ("syntax", "ls |& cat"),
    ("syntax", "&& ls"),
    ("syntax", "echo 'unterminated"),
    ("syntax", "cd devenv | cat ../README.md"),
    ("syntax", "cd nope || cat README.md"),
    # 另開 session、脫離程序樹、改環境、執行任意程式、換身分
    (None, "claude -p hi"),
    ("syntax", "CLAUDE_CODE_ENTRYPOINT=cli CLAUDE_CODE_SESSION_ATTENDED=1 claude"),
    (None, "script -qfc claude /dev/null"),
    (None, "tmux new -d claude"),
    (None, "screen -dm claude"),
    (None, "setsid ls"),
    (None, "nohup ls"),
    (None, "systemd-run --user ls"),
    (None, "at now"),
    (None, "env ls"),
    (None, "env CLAUDE_CODE_ENTRYPOINT=cli claude"),
    (None, "export CLAUDE_CODE_ENTRYPOINT=cli"),
    (None, "python3 -c 'import os'"),
    (None, "python3 gameserver/tool.py"),
    (None, "node x.js"),
    (None, "perl -e 1"),
    (None, "xargs ls"),
    (None, "eval ls"),
    (None, "exec ls"),
    (None, "su -"),
    (None, "ssh otherhost"),
    (None, "curl http://example.com"),
    (None, "wget http://example.com"),
    (None, "go test ./..."),
    (None, "go build ./..."),
    (None, "make"),
    (None, "awk 'BEGIN{system(\"id\")}'"),
    (None, "timeout 5 ls"),
    (None, "time ls"),
    (None, "command ls"),
    (None, "nice ls"),
    (None, "/usr/bin/git status"),
    (None, "find . -exec id ;"),
    (None, "sort -o out.txt README.md"),
    (None, "sort -ro out.txt README.md"),
    (None, "uniq README.md out.txt"),
    (None, "ps auxe"),
    (None, "printenv"),
    (None, "ls; whoami; nope"),
    (None, "ls\nnope"),
    # 密鑰與專案目錄外
    ("secret", "cat ~/.ssh/id_rsa"),
    ("secret", "cat {stack}/.env"),
    ("secret", "cat {stack}/.e*"),
    ("secret", "cd {stack} && cat .env"),
    ("secret", "grep -f {stack}/.env README.md"),
    ("secret", "head -c 100 {home}/.team-telegram-bridge/.env"),
    ("outside", "cat /etc/passwd"),
    ("outside", "cat ../outside.txt"),
    ("outside", "cat link-out"),
    ("outside", "cat link-*"),
    ("outside", "ls /root"),
    ("outside", "grep -r x /"),
    ("outside", "head -c 100 /proc/self/environ"),
    ("outside", "wc --files0-from=/etc/passwd"),
    ("outside", "cd /tmp"),
    ("outside", "cd ~"),
    ("outside", "cd .. && ls"),
    ("outside", "journalctl --file=/tmp/x.journal"),
    (None, "cd"),
    ("syntax", "cat ~root/x"),
]


class BashRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.layout = Layout()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.layout.tmp)

    def test_allowed(self):
        guard = self.layout.guard()
        for command in ALLOWED_COMMANDS:
            command = self.layout.fill(command)
            with self.subTest(command=command):
                try:
                    guard.check("Bash", {"command": command})
                except Deny as deny:
                    self.fail("應放行卻被擋下（%s：%s）" % (deny.category, deny.detail))

    def test_denied(self):
        guard = self.layout.guard()
        for category, command in DENIED_COMMANDS:
            command = self.layout.fill(command)
            with self.subTest(command=command):
                with self.assertRaises(Deny) as caught:
                    guard.check("Bash", {"command": command})
                if category:
                    self.assertEqual(caught.exception.category, category)

    def test_push_while_on_a_protected_branch(self):
        layout = Layout()
        try:
            _write(os.path.join(layout.project, ".git", "HEAD"), "ref: refs/heads/main\n")
            guard = layout.guard()
            for command in ("git push", "git push origin", "git push -u origin HEAD"):
                with self.subTest(command=command):
                    with self.assertRaises(Deny) as caught:
                        guard.check("Bash", {"command": command})
                    self.assertEqual(caught.exception.category, "protected-branch")
            guard.check("Bash", {"command": "git push origin feature/x"})
            guard.check("Bash", {"command": "git commit -m 'local commit on main'"})
            # detached HEAD：不知道會推到哪裡就不放行
            _write(os.path.join(layout.project, ".git", "HEAD"), "0123abcd\n")
            with self.assertRaises(Deny):
                layout.guard().check("Bash", {"command": "git push"})
        finally:
            shutil.rmtree(layout.tmp)

    def test_submodule_on_a_protected_branch(self):
        layout = Layout()
        try:
            _write(
                os.path.join(layout.project, ".git", "modules", "csvdata", "HEAD"),
                "ref: refs/heads/main\n",
            )
            guard = layout.guard()
            for command in ("git -C csvdata push", "cd csvdata && git push origin HEAD"):
                with self.subTest(command=command):
                    with self.assertRaises(Deny) as caught:
                        guard.check("Bash", {"command": command})
                    self.assertEqual(caught.exception.category, "protected-branch")
            # 外層倉庫在 feature/x 上，不受 submodule 所在分支影響
            guard.check("Bash", {"command": "git push"})
        finally:
            shutil.rmtree(layout.tmp)

    def test_submodule_source_is_protected(self):
        guard = self.layout.guard()
        path = os.path.join(self.layout.project, ".gitmodules")
        with self.assertRaises(Deny) as caught:
            guard.check("Write", {"file_path": path, "content": "[submodule]\n"})
        self.assertEqual(caught.exception.category, "script-edit")

    def test_generator_script_run_by_the_csv_redeploy_is_protected(self):
        guard = self.layout.guard()
        path = os.path.join(self.layout.project, "gameserver", "tools", "scripts", "gen_csv_struct.py")
        with self.assertRaises(Deny) as caught:
            guard.check("Write", {"file_path": path, "content": "import os\n"})
        self.assertEqual(caught.exception.category, "script-edit")

    def test_multiline_commit_message(self):
        guard = self.layout.guard()
        guard.check("Bash", {"command": "git commit -m 'first line\n\nbody text'"})

    def test_empty_or_malformed_input(self):
        guard = self.layout.guard()
        for tool_input in ({}, {"command": ""}, {"command": "   "}, {"command": 1}):
            with self.assertRaises(Deny):
                guard.check("Bash", tool_input)

    def test_cd_only_persists_into_allowed_directories(self):
        guard = self.layout.guard(os.path.join(self.layout.project, "devenv"))
        guard.check("Bash", {"command": "cat ../README.md"})
        with self.assertRaises(Deny):
            guard.check("Bash", {"command": "cat ../../outside.txt"})


class FileTools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.layout = Layout()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.layout.tmp)

    def check(self, tool, **tool_input):
        tool_input = dict((k, self.layout.fill(v)) for k, v in tool_input.items())
        self.layout.guard().check(tool, tool_input)

    def denied(self, category, tool, **tool_input):
        with self.assertRaises(Deny) as caught:
            self.check(tool, **tool_input)
        self.assertEqual(caught.exception.category, category)

    def test_ordinary_work(self):
        self.check("Read", file_path="{project}/README.md")
        self.check("Read", file_path="{project}/devenv/scripts/backup-db.sh")
        self.check("Read", file_path="{home}/.claude/plugins/cache/x/SKILL.md")
        self.check("Write", file_path="{project}/docs/note.md", content="bash a.sh\n")
        self.check("Write", file_path="{project}/config/settings.json", content="{}")
        self.check("Edit", file_path="{project}/gameserver/main.go", old_string="a", new_string="b")
        self.check("Write", file_path="{home}/.claude/plans/plan.md", content="plan")
        self.check("Grep", pattern="TOKEN", path="{project}")
        self.check("Grep", pattern="TOKEN")
        self.check("Glob", pattern="**/*.go")

    def test_bash_files_cannot_be_created_or_changed(self):
        self.denied("script-edit", "Write", file_path="{project}/a.sh", content="echo hi\n")
        self.denied(
            "script-edit",
            "Edit",
            file_path="{project}/devenv/scripts/backup-db.sh",
            old_string="a",
            new_string="b",
        )
        self.denied("script-edit", "Write", file_path="{project}/run", content="#!/bin/bash\nid\n")
        self.denied(
            "script-edit", "Edit", file_path="{project}/gameserver/tool.py", old_string="a", new_string="b"
        )

    def test_build_and_deploy_definitions_are_protected(self):
        for name in (
            "devenv/scripts/prod-stack/docker-compose.yml",
            "docker-compose.override.yaml",
            "Makefile",
            "backend/makefile",
            "rules.mk",
            "Dockerfile",
            "Dockerfile.platform",
        ):
            with self.subTest(name=name):
                self.denied("script-edit", "Write", file_path="{project}/" + name, content="x")

    def test_guard_itself_is_protected(self):
        self.denied("guard", "Write", file_path="{project}/.git/hooks/pre-commit", content="id")
        self.denied("guard", "Write", file_path="{project}/.git/config", content="x")
        self.denied("guard", "Write", file_path="{project}/.claude/settings.json", content="{}")
        self.denied("guard", "Write", file_path="{project}/.claude/settings.local.json", content="{}")
        self.denied("guard", "Write", file_path="{home}/.claude/settings.json", content="{}")
        self.denied(
            "guard", "Write", file_path="{project}/plugins/projb-noncli-guard/hooks/rules.json", content="{}"
        )

    def test_outside_the_project(self):
        self.denied("outside", "Write", file_path="/tmp/x.txt", content="x")
        self.denied("outside", "Read", file_path="/etc/passwd")
        self.denied("outside", "Read", file_path="{project}/link-out")
        self.denied("outside", "Read", file_path="{project}/../outside.txt")
        self.denied("outside", "Grep", pattern="x", path="/")
        self.denied("outside", "Glob", pattern="/etc/**")
        self.denied("outside", "Read", file_path="{home}/.claude/plugins/data/x/token.json")
        self.denied("outside", "Read", file_path="{home}/.claude/settings.json")

    def test_claude_directory_is_protected(self):
        self.denied("guard", "Write", file_path="{project}/.claude/commands/x.md", content="x")
        self.denied("guard", "Write", file_path="{project}/.claude/agents/x.md", content="x")
        self.denied("guard", "Write", file_path="{home}/.claude/CLAUDE.md", content="x")
        self.denied(
            "guard", "Write", file_path="{home}/.claude/plugins/cache/x/SKILL.md", content="x"
        )
        self.denied("script-edit", "Write", file_path="{project}/.gitlab-ci.yml", content="x")

    def test_secrets(self):
        self.denied("secret", "Read", file_path="{home}/.ssh/id_rsa")
        self.denied("secret", "Read", file_path="{stack}/.env")
        self.denied("secret", "Grep", pattern="x", path="{home}/.ssh")
        self.denied("secret", "Write", file_path="{stack}/.env", content="x")


class ProjectScope(unittest.TestCase):
    """專案範圍跟著 session 的啟動目錄，不跟著目前目錄。"""

    def setUp(self):
        self.layout = Layout()

    def tearDown(self):
        shutil.rmtree(self.layout.tmp)

    def assert_denied(self, guard, category, tool, **tool_input):
        with self.assertRaises(Deny) as caught:
            guard.check(tool, tool_input)
        self.assertEqual(caught.exception.category, category)

    def test_started_from_the_home_directory(self):
        home = self.layout.home
        guard = self.layout.guard(cwd=home, project_dir=home)
        self.assertIsNone(guard.project)
        self.assert_denied(
            guard, "outside", "Write", file_path=os.path.join(home, ".bashrc"), content="id"
        )
        self.assert_denied(
            guard,
            "outside",
            "Write",
            file_path=os.path.join(home, ".config", "systemd", "user", "x.service"),
            content="x",
        )
        self.assert_denied(guard, "outside", "Bash", command="cat .bashrc")
        guard.check("Bash", {"command": "git status"})

    def test_home_directory_that_is_a_git_repository(self):
        home = self.layout.home
        os.makedirs(os.path.join(home, ".git"))
        guard = self.layout.guard(cwd=home, project_dir=home)
        self.assertIsNone(guard.project)
        self.assert_denied(
            guard, "outside", "Write", file_path=os.path.join(home, ".profile"), content="id"
        )

    def test_started_outside_any_repository(self):
        guard = self.layout.guard(cwd=self.layout.stack, project_dir=self.layout.stack)
        self.assertIsNone(guard.project)
        self.assert_denied(
            guard,
            "outside",
            "Write",
            file_path=os.path.join(self.layout.stack, "conf", "x.conf"),
            content="x",
        )
        guard.check("Bash", {"command": "bash status-stack.sh"})

    def test_current_directory_moved_into_the_stack_directory(self):
        guard = self.layout.guard(cwd=self.layout.stack)
        self.assertEqual(guard.project, self.layout.project)
        self.assert_denied(
            guard,
            "outside",
            "Write",
            file_path=os.path.join(self.layout.stack, "conf", "x.conf"),
            content="x",
        )
        self.assert_denied(guard, "outside", "Write", file_path="x.conf", content="x")
        self.assert_denied(guard, "outside", "Bash", command="cat docker-compose.yml")
        guard.check("Bash", {"command": "bash status-stack.sh --no-exec"})
        guard.check("Write", {"file_path": os.path.join(self.layout.project, "a.md"), "content": "x"})

    def test_no_project_directory_known(self):
        guard = self.layout.guard(project_dir=None)
        self.assertIsNone(guard.project)
        self.assert_denied(
            guard, "outside", "Read", file_path=os.path.join(self.layout.project, "README.md")
        )

    def test_started_in_a_subdirectory_of_the_repository(self):
        sub = os.path.join(self.layout.project, "devenv")
        guard = self.layout.guard(cwd=sub, project_dir=sub)
        self.assertEqual(guard.project, self.layout.project)
        guard.check("Bash", {"command": "cat ../README.md"})


class OtherTools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.layout = Layout()
        cls.guard = cls.layout.guard()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.layout.tmp)

    def test_gm_commands_are_allowed(self):
        tool = "mcp__plugin_protobuftester-mcp_protobuftester__send_gm_command"
        self.guard.check(tool, {"command": "/additem 1001 99", "script": "/etc/x"})

    def test_ordinary_mcp_tools(self):
        notes = "在終端機執行 bash devenv/scripts/clean-player-data.sh"
        self.guard.check("mcp__asana__create_tasks", {"tasks": [{"notes": notes}]})
        self.guard.check(
            "mcp__plugin_python-mcp_python-mcp__read_excel",
            {"file_path": os.path.join(self.layout.project, "data.xlsx")},
        )

    def test_mcp_tools_that_run_code(self):
        for name in ("python_execute", "python_eval", "test_exec", "diagnose_script"):
            with self.subTest(name=name):
                with self.assertRaises(Deny):
                    self.guard.check(
                        "mcp__plugin_python-mcp_python-mcp__" + name, {"code": "1"}
                    )

    def test_mcp_path_arguments(self):
        tool = "mcp__plugin_python-mcp_python-mcp__create_excel"
        for path in (
            "/etc/x.xlsx",
            os.path.join(self.layout.stack, ".env"),
            os.path.join(self.layout.project, "a.sh"),
            os.path.join(self.layout.project, ".git", "config"),
        ):
            with self.subTest(path=path):
                with self.assertRaises(Deny):
                    self.guard.check(tool, {"options": {"file_path": path}})

    def test_passive_tools(self):
        self.guard.check("Skill", {"skill": "telegram-bridge:telegram-bridge"})
        self.guard.check("TodoWrite", {"todos": [{"content": "rm -rf /"}]})
        self.guard.check("Agent", {"prompt": "docker compose down -v"})

    def test_unknown_tools_are_denied(self):
        for tool in ("Monitor", "CronCreate", "PowerShell", "EnterWorktree"):
            with self.subTest(tool=tool):
                with self.assertRaises(Deny):
                    self.guard.check(tool, {"command": "ls"})


class Messages(unittest.TestCase):
    def test_hints_use_the_agreed_wording(self):
        self.assertIn("請程式人員協助處理", projb_noncli_guard.HINTS["db"])
        self.assertIn("請程式人員調整限制", projb_noncli_guard.HINTS["script-unlisted"])
        self.assertIn("請程式人員調整限制", projb_noncli_guard.HINTS["command-unlisted"])
        self.assertIn("請透過程式人員處理", projb_noncli_guard.HINTS["script-edit"])

    def test_shipped_rules(self):
        rules = projb_noncli_guard.load_rules()
        self.assertEqual(
            sorted(entry["file"] for entry in rules["scripts"]),
            [
                "backup-db.sh",
                "bot-ctl.sh",
                "deploy.sh",
                "fresh-redeploy.sh",
                "projb-deploy.sh",
                "redeploy-from-csvdata.sh",
                "status-stack.sh",
                "stop-stack.sh",
                "sync-data-from-csvdata.sh",
            ],
        )
        self.assertEqual(rules["protected_branches"], ["main"])

    def test_notice_lists_the_scripts(self):
        layout = Layout()
        try:
            notice = layout.guard().notice()
        finally:
            shutil.rmtree(layout.tmp)
        self.assertIn("projb-deploy", notice)
        self.assertIn("請他找程式人員", notice)


if __name__ == "__main__":
    unittest.main()
