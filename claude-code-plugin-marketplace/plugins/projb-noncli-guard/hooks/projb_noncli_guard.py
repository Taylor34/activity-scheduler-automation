"""projb-noncli-guard 規則：非 CLI 來源（Telegram bot、claude -p、SDK 程式、排程…）能做的事。

只由 guard.sh 在判定為非 CLI 來源後呼叫：
  projb_noncli_guard.py            hook 輸入（JSON）從 stdin 讀入；結束碼 0 放行、2 拒絕（原因寫到 stderr）
  projb_noncli_guard.py --notice   印出給 Claude 看的限制摘要（SessionStart 用）
其他結束碼由 guard.sh 一律當成拒絕，所以這裡出錯不會變成放行。

做法是白名單：Bash 指令逐段拆開，每一段都要是認得的指令才放行，其餘一律拒絕。
黑名單擋不住改寫（萬用字元、編碼、變數拼接），白名單對不上的寫法自然過不了。
這仍然是軟防線：允許清單上的腳本與佈署流程會執行倉庫裡的程式碼，
作業系統層級的保證要靠權限受限的帳號。

可調整的清單在同目錄的 rules.json。只用標準函式庫，相容 Python 3.8 以上。
"""

import fnmatch
import glob as globlib
import json
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))

# 輸入不會被執行、也不是檔案路徑的內建工具
PASSIVE_TOOLS = frozenset(
    {
        "Skill",
        "SlashCommand",
        "Agent",
        "Task",
        "TodoWrite",
        "TaskCreate",
        "TaskUpdate",
        "TaskList",
        "TaskGet",
        "TaskOutput",
        "TaskStop",
        "BashOutput",
        "KillShell",
        "WebFetch",
        "WebSearch",
        "AskUserQuestion",
        "EnterPlanMode",
        "ExitPlanMode",
        "ToolSearch",
        "ListMcpResourcesTool",
        "ReadMcpResourceTool",
    }
)
READ_TOOLS = frozenset({"Read", "NotebookRead", "LS"})
SEARCH_TOOLS = frozenset({"Glob", "Grep"})
WRITE_TOOLS = frozenset({"Write", "Edit", "MultiEdit", "NotebookEdit"})
PATH_KEYS = ("file_path", "path", "notebook_path")

HINTS = {
    "db": "如果要清資料庫或直接操作資料庫，請程式人員協助處理。",
    "docker": "停服與佈署請用允許清單上的腳本（projb-deploy、stop-stack.sh、deploy.sh）；"
    "其他 docker 操作請程式人員協助處理。",
    "delete": "刪檔與丟棄修改只能由程式人員在終端機處理。",
    "host": "主機層級的操作只能由程式人員在終端機處理。",
    "script-edit": "bash 檔以及 compose、makefile、Dockerfile 不能從非 CLI 來源建立、修改或刪除；"
    "如果需要，請透過程式人員處理。",
    "script-unlisted": "只有允許清單上的 bash 檔可以執行；如果真的需要，請程式人員調整限制"
    "（projb-noncli-guard 的 hooks/rules.json）。",
    "command-unlisted": "這不在非 CLI 來源的允許清單上；如果真的需要，請程式人員調整限制"
    "（projb-noncli-guard 的 hooks/rules.json 與 projb_noncli_guard.py）。",
    "syntax": "非 CLI 來源的指令必須能逐段檢查：不能用 $ 變數、$( )、反引號、寫檔的重導向、"
    "子 shell、背景執行。請改成單純的指令；寫檔用 Write 工具，commit 訊息用單引號或多個 -m。",
    "secret": "密鑰與憑證不能從非 CLI 來源讀取。",
    "outside": "非 CLI 來源只能讀寫專案目錄裡的檔案；其他位置請程式人員在終端機處理。",
    "guard": "防護本身（projb-noncli-guard、.claude/ 底下的檔案、.git 內部檔案）只能由程式人員在終端機調整。",
    "protected-branch": "非 CLI 來源不能推送到受保護的分支；請推到功能分支後走 MR。",
}
ADVICE = (
    "這個 session 不是從終端機互動開啟的，套用非 CLI 限制。不要換寫法或換工具再試，"
    "請把擋下的原因與使用者原本想做的事告訴他。"
)

# 只用來挑提示語：指令被白名單拒絕時，看它像哪一類
CATEGORY_HINTS = (
    (
        "db",
        re.compile(
            r"flushall|flushdb|truncate\s+table|\bdrop\s+(database|table|schema|index)"
            r"|dropdatabase|\.drop\(|deletemany|delete\s+from|\b(redis-cli|mongosh|mongo"
            r"|mysql|mysqldump|mongorestore|mongodump)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "docker",
        re.compile(
            r"\bdocker(\s+compose|-compose)?\s+(rm|rmi|down|kill|stop|restart|start|up"
            r"|volume|system|network|prune|exec|run|cp|build|pull|push|create|update)\b"
        ),
    ),
    (
        "delete",
        re.compile(
            r"(^|[\s;&|])(rm|rmdir|shred|unlink)\b"
            r"|\bgit\s+(-C\s+\S+\s+|--no-pager\s+)*(reset|clean|restore|checkout|rm|stash)\b"
            r"|\bbranch\s+-D\b"
            r"|\bfind\b.*\s-delete\b"
        ),
    ),
    (
        "host",
        re.compile(
            r"\b(reboot|shutdown|poweroff|halt|systemctl|service|apt|apt-get|dpkg|yum"
            r"|dnf|snap|crontab|iptables|nft|ufw|useradd|userdel|usermod|passwd|chmod"
            r"|chown|mount|umount|kill|pkill|killall|sudo|su)\b"
        ),
    ),
)


class Deny(Exception):
    def __init__(self, category, detail):
        Exception.__init__(self, detail)
        self.category = category
        self.detail = detail


# ---------------------------------------------------------------- 指令拆解


class Token(object):
    __slots__ = ("text", "glob", "tilde")

    def __init__(self, text, glob, tilde):
        self.text = text
        self.glob = glob  # 含未加引號的 * ? [
        self.tilde = tilde  # 以未加引號的 ~ 開頭

    def __repr__(self):
        return "Token(%r)" % self.text


_SAFE_REDIRECT = re.compile(r"(>\s*/dev/null|>&[12])(?=[\s;&|]|$)")
_SAFE_AMP_REDIRECT = re.compile(r"&>\s*/dev/null(?=[\s;&|]|$)")


def tokenize(command):
    """把指令拆成「段」（以 && || ; | 換行分開），回傳 [(Token 串, 接在後面的運算子)]。

    換行視同 ;，最後一段的運算子是 None。
    任何會讓「檢查的內容」與「bash 實際執行的內容」不一致的寫法都直接拒絕。
    """
    segments = []
    current = []
    buf = []
    state = {"started": False, "glob": False, "tilde": False}

    def end_token():
        if state["started"]:
            current.append(Token("".join(buf), state["glob"], state["tilde"]))
        del buf[:]
        state["started"] = state["glob"] = state["tilde"] = False

    def end_segment(operator):
        end_token()
        if not current:
            raise Deny("syntax", "「%s」前面沒有指令" % operator)
        segments.append((list(current), operator))
        del current[:]

    i = 0
    n = len(command)
    while i < n:
        c = command[i]
        nxt = command[i + 1] if i + 1 < n else ""
        if c in " \t":
            end_token()
            i += 1
        elif c == "\n":
            end_token()
            if current:
                end_segment(";")
            i += 1
        elif c == "\\":
            if not nxt:
                raise Deny("syntax", "結尾多了一個反斜線")
            if nxt != "\n":
                buf.append(nxt)
                state["started"] = True
            i += 2
        elif c == "'":
            end = command.find("'", i + 1)
            if end < 0:
                raise Deny("syntax", "單引號沒有成對")
            buf.append(command[i + 1 : end])
            state["started"] = True
            i = end + 1
        elif c == '"':
            i += 1
            while True:
                if i >= n:
                    raise Deny("syntax", "雙引號沒有成對")
                d = command[i]
                if d == '"':
                    break
                if d in "$`":
                    raise Deny("syntax", "雙引號裡有 %s（會被 bash 展開），請改用單引號" % d)
                if d == "\\" and i + 1 < n and command[i + 1] in '"\\$`\n':
                    if command[i + 1] != "\n":
                        buf.append(command[i + 1])
                    i += 2
                    continue
                buf.append(d)
                i += 1
            state["started"] = True
            i += 1
        elif c in "$`":
            raise Deny("syntax", "用了 %s（變數或命令替換）" % c)
        elif c in "()":
            raise Deny("syntax", "用了括號（子 shell 或函式）")
        elif c == "{":
            # stash@{0}、@{upstream} 這種不會展開；有逗號或 .. 的才是大括號展開
            match = re.match(r"\{[^\s{}]*\}", command[i:])
            if not match or "," in match.group(0) or ".." in match.group(0):
                raise Deny("syntax", "用了大括號（展開或指令群組）")
            buf.append(match.group(0))
            state["started"] = True
            i += len(match.group(0))
        elif c == "}":
            raise Deny("syntax", "用了大括號（展開或指令群組）")
        elif c == "<":
            raise Deny("syntax", "用了 <（輸入重導向、heredoc 或程序替換）")
        elif c == ">":
            match = _SAFE_REDIRECT.match(command, i)
            if not match:
                raise Deny("syntax", "用了寫檔的重導向（只接受 >/dev/null、2>&1）")
            if state["started"] and "".join(buf) in ("1", "2"):
                del buf[:]
                state["started"] = False
            end_token()
            i = match.end()
        elif c == "&":
            if nxt == "&":
                end_segment("&&")
                i += 2
            else:
                match = _SAFE_AMP_REDIRECT.match(command, i)
                if not match:
                    raise Deny("syntax", "用了 &（背景執行）")
                end_token()
                i = match.end()
        elif c == "|":
            if nxt == "&":
                raise Deny("syntax", "用了 |&")
            end_segment("||" if nxt == "|" else "|")
            i += 2 if nxt == "|" else 1
        elif c == ";":
            if nxt == ";":
                raise Deny("syntax", "用了 ;;")
            end_segment(";")
            i += 1
        elif c == "#" and not state["started"]:
            end = command.find("\n", i)
            i = n if end < 0 else end
        else:
            if c in "*?[":
                state["glob"] = True
            if c == "~" and not state["started"]:
                state["tilde"] = True
            buf.append(c)
            state["started"] = True
            i += 1
    end_token()
    if current:
        segments.append((list(current), None))
    if not segments:
        raise Deny("syntax", "空的指令")
    return segments


# ---------------------------------------------------------------- 規則


def _inside(path, directory):
    return path == directory or path.startswith(directory.rstrip(os.sep) + os.sep)


def _flag_name(text):
    return text.split("=", 1)[0]


def _has_short(text, letters):
    """-rf 這種短旗標組合裡是否含有指定字母。"""
    return (
        text.startswith("-")
        and not text.startswith("--")
        and any(letter in text[1:] for letter in letters)
    )


FIND_DENIED = frozenset(
    {
        "-exec",
        "-execdir",
        "-ok",
        "-okdir",
        "-delete",
        "-fprint",
        "-fprint0",
        "-fprintf",
        "-fls",
    }
)
PS_ALLOWED = frozenset({(), ("aux",), ("-ef",), ("-e",), ("ax",), ("-A",), ("ux",)})
HOSTNAME_ALLOWED = frozenset({"-I", "-f", "-s", "-i", "-A", "-d"})

# git：switch／checkout／pull／merge／rebase／stash 會把工作目錄換成別的分支的內容（含 bash 檔），
# 這是刻意放行的——企劃要能自己切分支、拉 csv 更新來測試；換進來的內容都來自 git 歷史。
# 會丟掉修改或歷史的寫法（checkout 路徑、reset、clean、restore、stash drop、強制推送）不放行。
GIT_TREE = frozenset(
    {"switch", "checkout", "pull", "merge", "rebase", "cherry-pick", "revert"}
)
GIT_TREE_DENIED = frozenset(
    {
        "-f",
        "--force",
        "--discard-changes",
        "-C",
        "-B",
        "-i",
        "--interactive",
        "--ours",
        "--theirs",
        "--orphan",
    }
)
GIT_STASH_ALLOWED = frozenset({"push", "save", "pop", "apply", "list", "show"})
# foreach 會執行任意指令；add／deinit／set-url 會改掉 submodule 的來源
GIT_SUBMODULE_ALLOWED = frozenset({"status", "summary", "update", "init", "sync"})
GIT_READ = frozenset(
    {
        "status",
        "log",
        "diff",
        "show",
        "blame",
        "rev-parse",
        "ls-files",
        "describe",
        "shortlog",
        "grep",
        "fetch",
        "ls-remote",
        "ls-tree",
        "rev-list",
        "merge-base",
        "cat-file",
        "for-each-ref",
        "show-ref",
        "show-branch",
        "name-rev",
        "diff-tree",
        "whatchanged",
        "cherry",
        "reflog",
        "count-objects",
    }
)
GIT_WRITE = frozenset({"add", "commit", "push"})
GIT_DENIED_FLAGS = (
    "--output",
    "--exec",
    "--upload-pack",
    "--receive-pack",
    "--open-files-in-pager",
    "--ext-diff",
    "--textconv",
    "--no-index",
)
GIT_PUSH_DENIED = frozenset(
    {
        "-f",
        "--force",
        "--force-with-lease",
        "--force-if-includes",
        "-d",
        "--delete",
        "--mirror",
        "--prune",
        "--no-verify",
    }
)
GIT_BRANCH_DENIED = frozenset(
    {
        "-d",
        "-D",
        "-m",
        "-M",
        "-c",
        "-C",
        "-f",
        "--delete",
        "--move",
        "--copy",
        "--force",
        "-u",
        "--set-upstream-to",
        "--unset-upstream",
        "--edit-description",
    }
)
GIT_TAG_ALLOWED = frozenset({"-l", "--list", "-n"})

DOCKER_READ = frozenset({"ps", "logs", "images", "version", "stats"})
COMPOSE_READ = frozenset({"ps", "logs", "images", "ls", "top", "version"})
COMPOSE_PATH_OPTS = frozenset({"-f", "--file", "--project-directory"})
COMPOSE_NAME_OPTS = frozenset({"-p", "--project-name"})

SYSTEMCTL_READ = frozenset(
    {
        "status",
        "is-active",
        "is-enabled",
        "is-failed",
        "list-units",
        "list-unit-files",
        "list-timers",
        "list-sockets",
    }
)
SYSTEMCTL_DENIED_FLAGS = frozenset({"-H", "--host", "-M", "--machine"})
JOURNALCTL_DENIED = (
    "--vacuum",
    "--rotate",
    "--flush",
    "--sync",
    "--relinquish-var",
    "--smart-relinquish-var",
    "--setup-keys",
    "--update-catalog",
)


class Guard(object):
    def __init__(self, rules, cwd, project_dir=None, home=None, which=shutil.which):
        self.rules = rules
        self.home = os.path.realpath(home or os.path.expanduser("~"))
        self.which = which
        # cwd 只用來解析相對路徑；專案範圍由 project_dir 決定（見 _project_root）
        self.cwd = os.path.realpath(cwd)
        self.project = self._project_root(project_dir)
        project_roots = [self.project] if self.project else []
        self.extra_write_dirs = self._dirs("write_dirs")
        self.read_roots = project_roots + self._dirs("read_dirs")
        self.write_roots = project_roots + self.extra_write_dirs
        self.secrets = self._dirs("secret_paths")
        self.script_dirs = self._dirs("script_dirs")
        self.scripts = dict((entry["file"], entry) for entry in rules.get("scripts", []))
        self.path_commands = dict(
            (entry["command"], entry)
            for entry in rules.get("scripts", [])
            if entry.get("command")
        )
        self.guarded_flags = frozenset(rules.get("guarded_flags", []))
        self.protected_files = rules.get("protected_files", [])
        self.protected_dir_names = frozenset(rules.get("protected_dir_names", []))
        self.protected_branches = frozenset(rules.get("protected_branches", []))
        self.mcp_allow = rules.get("mcp_allow", [])
        self.exec_like_mcp = re.compile(
            rules.get("exec_like_mcp", "(exec|eval|run|shell|bash)"), re.IGNORECASE
        )

    def _project_root(self, project_dir):
        """session 啟動目錄所在的 git 倉庫根目錄；沒有合格的專案就回 None。

        用啟動目錄（CLAUDE_PROJECT_DIR）而不是目前目錄：目前目錄會跟著 cd 移動，
        cd 進得去的地方（prod-stack 目錄、plugin 目錄）不能因此變成可寫的「專案」。
        不在 git 倉庫裡，或倉庫根目錄是家目錄、家目錄的上層時不算專案——
        從家目錄啟動的排程不該因此能寫 ~/.bashrc。
        """
        if not project_dir:
            return None
        path = os.path.realpath(project_dir)
        while not os.path.exists(os.path.join(path, ".git")):
            parent = os.path.dirname(path)
            if parent == path:
                return None
            path = parent
        if _inside(self.home, path):
            return None
        return path

    def _expand(self, path):
        if path == "~" or path.startswith("~/"):
            path = self.home + path[1:]
        return path

    def _dirs(self, key):
        dirs = []
        for path in self.rules.get(key, []):
            if "{project}" in path:
                if not self.project:
                    continue
                path = path.replace("{project}", self.project)
            dirs.append(os.path.realpath(self._expand(path)))
        return dirs

    # ---- 路徑

    def _real(self, text, base):
        return os.path.realpath(os.path.join(base, self._expand(text)))

    def _resolve(self, token, base):
        """Token 可能指到的實際路徑；有萬用字元就照 bash 的方式展開後逐一檢查。"""
        text = token.text
        if token.tilde and not (text == "~" or text.startswith("~/")):
            raise Deny("syntax", "用了 ~使用者 的寫法")
        expanded = self._expand(text) if token.tilde else text
        path = os.path.join(base, expanded)
        if token.glob:
            matches = globlib.glob(path)
            if matches:
                return [os.path.realpath(m) for m in matches]
        return [os.path.realpath(path)]

    def _is_secret(self, real):
        return any(_inside(real, secret) for secret in self.secrets)

    def _check_read(self, real, what):
        if self._is_secret(real):
            raise Deny("secret", what)
        if not any(_inside(real, root) for root in self.read_roots):
            raise Deny("outside", what)

    def _is_script_file(self, real, new_content=None):
        name = os.path.basename(real)
        if any(fnmatch.fnmatchcase(name, pattern) for pattern in self.protected_files):
            return True
        if isinstance(new_content, str) and new_content.startswith("#!"):
            return True
        try:
            with open(real, "rb") as f:
                return f.read(2) == b"#!"
        except (IOError, OSError):
            return False

    def _check_protected(self, real, what):
        parts = real.split(os.sep)
        if self.protected_dir_names.intersection(parts):
            raise Deny("guard", what)
        # .claude/ 底下的設定、hook、agents、commands 會影響之後的終端機 session；
        # 只有 rules.json 明列的目錄（plans、todos）可以寫
        if ".claude" in parts and not any(_inside(real, d) for d in self.extra_write_dirs):
            raise Deny("guard", what)

    def _check_write(self, real, what, new_content=None):
        if self._is_secret(real):
            raise Deny("secret", what)
        self._check_protected(real, what)
        if not any(_inside(real, root) for root in self.write_roots):
            raise Deny("outside", what)
        if self._is_script_file(real, new_content):
            raise Deny("script-edit", what)

    def _confine_token(self, token, base):
        for real in self._resolve(token, base):
            self._check_read(real, token.text)

    def _confine_args(self, tokens, base, skip_first_positional=False):
        """read 類指令的參數：每個像路徑的東西都要落在可讀範圍內。"""
        skipped = not skip_first_positional
        for token in tokens:
            text = token.text
            if text.startswith("-") and len(text) > 1:
                match = re.search(r"(~/|\.{0,2}/)", text)
                if match:
                    value = text[match.start() :]
                    self._confine_token(Token(value, token.glob, value.startswith("~")), base)
                continue
            if not skipped:
                skipped = True
                continue
            self._confine_token(token, base)

    # ---- Bash：各指令

    def _cmd_cd(self, args, base):
        if len(args) != 1 or args[0].glob:
            raise Deny("command-unlisted", "cd 只接受一個明確的目錄")
        real = self._resolve(args[0], base)[0]
        roots = self.read_roots + self.script_dirs
        if self._is_secret(real) or not any(_inside(real, root) for root in roots):
            raise Deny("outside", "cd %s" % args[0].text)
        # cd 失敗時 ; 後面的指令會留在原目錄執行，所以目錄必須真的存在
        if not os.path.isdir(real):
            raise Deny("command-unlisted", "cd %s（目錄不存在）" % args[0].text)
        return real

    def _cmd_plain(self, name, args, base):
        texts = [a.text for a in args]
        if name == "hostname":
            if not set(texts) <= HOSTNAME_ALLOWED:
                raise Deny("host", "hostname 只能查詢")
            return
        if name == "date":
            if any(_flag_name(t) in ("-s", "--set", "-f", "--file") for t in texts):
                raise Deny("host", "date 只能查詢")
        for text in texts:
            if not (text.startswith("-") or text.startswith("+")):
                raise Deny("command-unlisted", "%s 不接受參數 %s" % (name, text))

    def _cmd_ps(self, args, base):
        if tuple(a.text for a in args) not in PS_ALLOWED:
            raise Deny("command-unlisted", "ps 只接受 aux、-ef、-e、ax、-A、ux")

    def _cmd_read(self, name, args, base):
        texts = [a.text for a in args]
        if name == "find" and FIND_DENIED.intersection(texts):
            raise Deny("command-unlisted", "find 不能用 -exec／-delete／-fprint 這類動作")
        if name == "sort":
            for text in texts:
                if _flag_name(text) in (
                    "--output",
                    "--compress-program",
                    "--temporary-directory",
                    "--files0-from",
                ) or _has_short(text, "oT"):
                    raise Deny("command-unlisted", "sort 不能用 -o／-T 這類會寫檔的選項")
        if name == "uniq" and len([t for t in texts if not t.startswith("-")]) > 1:
            raise Deny("command-unlisted", "uniq 的第二個參數是輸出檔")
        if name == "echo":
            return
        # 不是路徑的參數（樣式、分隔字元、欄位）先拿掉，剩下的才當路徑檢查
        value_flags = {
            "grep": ("-e", "--regexp", "-A", "-B", "-C", "-m"),
            "cut": ("-d", "-f", "-c", "-b", "--delimiter", "--fields", "--output-delimiter"),
            "sort": ("-t", "-k", "-S", "--field-separator", "--key"),
            "head": ("-n", "-c"),
            "tail": ("-n", "-c"),
        }.get(name, ())
        paths = []
        skip = False
        for token in args:
            if skip:
                skip = False
            elif token.text in value_flags:
                skip = True
            elif name in ("cut", "sort") and token.text.startswith("-"):
                pass  # -d/、-t/ 這種黏在一起的分隔字元
            else:
                paths.append(token)
        pattern_first = name == "grep" and not any(
            _flag_name(t) in ("-e", "-f", "--regexp", "--file") or _has_short(t, "ef")
            for t in texts
        )
        self._confine_args(paths, base, skip_first_positional=pattern_first)

    def _in_project(self, base):
        return bool(self.project) and _inside(base, self.project)

    def _cmd_git(self, args, base):
        # 全域選項只接受 -C <專案裡的目錄>（在 submodule 裡操作用）與 --no-pager；
        # -c、--git-dir、--exec-path 這類可以換掉設定或執行檔的不放行
        i = 0
        while i < len(args):
            text = args[i].text
            if text == "-C":
                if i + 1 >= len(args) or args[i + 1].glob:
                    raise Deny("command-unlisted", "git -C 後面要接一個明確的目錄")
                real = self._resolve(args[i + 1], base)[0]
                if not self._in_project(real) or not os.path.isdir(real):
                    raise Deny("outside", "git -C %s" % args[i + 1].text)
                base = real
                i += 2
            elif text in ("--no-pager", "-P", "--no-optional-locks"):
                i += 1
            else:
                break
        args = args[i:]
        if not args:
            raise Deny("command-unlisted", "git 少了子指令")
        sub = args[0].text
        rest = args[1:]
        texts = [a.text for a in rest]
        verbs = [t for t in texts if not t.startswith("-")]
        if sub.startswith("-"):
            raise Deny("command-unlisted", "git 不能帶全域選項（%s）" % sub)
        for text in texts:
            name = _flag_name(text)
            if name in GIT_DENIED_FLAGS or text.startswith("-O"):
                raise Deny("command-unlisted", "git 不能用 %s" % name)
        # 會改到倉庫的操作只能在專案裡做；cd 進得去的其他倉庫（plugin 目錄）只能查詢
        mutating = (
            sub in GIT_WRITE
            or sub in GIT_TREE
            or (sub == "stash" and (not verbs or verbs[0] not in ("list", "show")))
            or (sub == "submodule" and verbs[:1] and verbs[0] not in ("status", "summary"))
            or (sub == "branch" and verbs)
        )
        if mutating and not self._in_project(base):
            raise Deny("outside", "在專案以外的倉庫執行 git %s" % sub)
        if sub in GIT_READ or sub in GIT_WRITE:
            if sub == "push":
                self._git_push(texts, base)
            if sub == "fetch" and any(":" in t for t in verbs):
                raise Deny("command-unlisted", "git fetch 不能用 src:dst 的寫法")
            if sub == "reflog" and verbs[:1] and verbs[0] in ("expire", "delete"):
                raise Deny("delete", "git reflog %s 會刪掉復原用的紀錄" % verbs[0])
        elif sub in GIT_TREE:
            letters = "fCBi" + {"rebase": "x", "checkout": "p"}.get(sub, "")
            extra = {"rebase": ("-x",), "checkout": ("-p", "--patch")}.get(sub, ())
            for text in texts:
                name = _flag_name(text)
                if name in GIT_TREE_DENIED or name in extra or _has_short(text, letters):
                    raise Deny("delete", "git %s 不能用 %s" % (sub, name))
            if sub == "pull" and any(":" in t for t in verbs):
                raise Deny("command-unlisted", "git pull 不能用 src:dst 的寫法")
            if sub == "checkout":
                # git checkout <路徑> 會丟掉那個檔案的修改；只接受分支或 commit
                if "--" in texts:
                    raise Deny("delete", "git checkout -- <路徑> 會丟掉修改")
                for token in rest:
                    if token.text.startswith("-"):
                        continue
                    if token.glob or os.path.lexists(os.path.join(base, token.text)):
                        raise Deny(
                            "delete",
                            "git checkout %s 是路徑，會丟掉修改（切分支請用 git switch）"
                            % token.text,
                        )
        elif sub == "branch":
            if GIT_BRANCH_DENIED.intersection(_flag_name(t) for t in texts) or any(
                _has_short(t, "dDmMcCfu") for t in texts
            ):
                raise Deny("delete", "git branch 只能列出或建立分支")
        elif sub == "tag":
            if not set(texts) <= GIT_TAG_ALLOWED:
                raise Deny("command-unlisted", "git tag 只能列出")
        elif sub == "remote":
            if verbs[:1] and verbs[0] not in ("show", "get-url"):
                raise Deny("command-unlisted", "git remote 只能查詢（-v、show、get-url）")
        elif sub == "stash":
            if verbs and verbs[0] not in GIT_STASH_ALLOWED:
                raise Deny("delete", "git stash %s 會丟掉暫存的修改" % verbs[0])
        elif sub == "submodule":
            if verbs and verbs[0] not in GIT_SUBMODULE_ALLOWED:
                raise Deny(
                    "command-unlisted",
                    "git submodule 只能用 %s" % "／".join(sorted(GIT_SUBMODULE_ALLOWED)),
                )
        else:
            raise Deny("command-unlisted", "git %s" % sub)
        skip = False
        for token in rest:
            text = token.text
            if skip or text in ("-m", "--message", "--author", "--date", "--grep"):
                skip = not skip  # 訊息、作者這類文字不是路徑
            elif text.startswith(("/", "~", "../")) or "/../" in text:
                self._confine_token(token, base)

    @staticmethod
    def _current_branch(base):
        """base 所在倉庫目前的分支；detached 或讀不到時回 None。"""
        path = base
        while True:
            git = os.path.join(path, ".git")
            if os.path.exists(git):
                break
            parent = os.path.dirname(path)
            if parent == path:
                return None
            path = parent
        try:
            if os.path.isfile(git):  # worktree 與 submodule 的 .git 是指向實際目錄的檔案
                with open(git) as f:
                    line = f.read().strip()
                if not line.startswith("gitdir:"):
                    return None
                git = os.path.join(path, line[len("gitdir:") :].strip())
            with open(os.path.join(git, "HEAD")) as f:
                head = f.read().strip()
        except (IOError, OSError):
            return None
        prefix = "ref: refs/heads/"
        return head[len(prefix) :] if head.startswith(prefix) else None

    def _git_push(self, texts, base):
        for text in texts:
            if _flag_name(text) in GIT_PUSH_DENIED or _has_short(text, "fd"):
                raise Deny("delete", "git push 不能用 %s" % _flag_name(text))
            if not text.startswith("-") and (text.startswith("+") or ":" in text):
                raise Deny("delete", "git push 不能用 +ref 或 src:dst 的寫法")
        if not self.protected_branches:
            return
        if any(_flag_name(t) in ("--all", "--branches") for t in texts):
            raise Deny("protected-branch", "git push --all 會連受保護的分支一起推")
        # 第一個位置參數是 remote，其餘是要推的分支；沒寫就是推目前的分支
        refs = [t for t in texts if not t.startswith("-")][1:]
        current = self._current_branch(base)
        targets = []
        for ref in refs or ["HEAD"]:
            if ref in ("HEAD", "@"):
                if current is None:
                    raise Deny("protected-branch", "無法判斷目前在哪個分支")
                ref = current
            targets.append(ref[len("refs/heads/") :] if ref.startswith("refs/heads/") else ref)
        for target in targets:
            if target in self.protected_branches:
                raise Deny("protected-branch", "git push 到 %s" % target)

    def _cmd_docker(self, args, base):
        if not args:
            raise Deny("command-unlisted", "docker 少了子指令")
        sub = args[0].text
        rest = args[1:]
        if sub.startswith("-"):
            raise Deny("command-unlisted", "docker 不能帶全域選項（%s）" % sub)
        if sub == "compose":
            i = 0
            while i < len(rest) and rest[i].text.startswith("-"):
                name = _flag_name(rest[i].text)
                inline = "=" in rest[i].text
                if name in COMPOSE_PATH_OPTS:
                    value = rest[i].text.split("=", 1)[1] if inline else None
                    if value is None:
                        if i + 1 >= len(rest):
                            raise Deny("command-unlisted", "%s 少了路徑" % name)
                        value = rest[i + 1].text
                        i += 1
                    real = self._real(value, base)
                    roots = self.read_roots + self.script_dirs
                    if self._is_secret(real) or not any(_inside(real, r) for r in roots):
                        raise Deny("outside", "%s %s" % (name, value))
                elif name in COMPOSE_NAME_OPTS:
                    if not inline:
                        i += 1
                else:
                    raise Deny("command-unlisted", "docker compose 不能用 %s" % name)
                i += 1
            if i >= len(rest) or rest[i].text not in COMPOSE_READ:
                raise Deny(
                    "docker",
                    "docker compose %s" % (rest[i].text if i < len(rest) else ""),
                )
            return
        if sub not in DOCKER_READ:
            raise Deny("docker", "docker %s" % sub)
        if sub == "stats" and "--no-stream" not in [a.text for a in rest]:
            raise Deny("command-unlisted", "docker stats 要加 --no-stream")

    def _cmd_systemctl(self, args, base):
        texts = [a.text for a in args]
        if SYSTEMCTL_DENIED_FLAGS.intersection(_flag_name(t) for t in texts):
            raise Deny("host", "systemctl 不能指定其他主機")
        verbs = [t for t in texts if not t.startswith("-")]
        if not verbs or verbs[0] not in SYSTEMCTL_READ:
            raise Deny("host", "systemctl %s" % (verbs[0] if verbs else ""))

    def _cmd_journalctl(self, args, base):
        for text in (a.text for a in args):
            if text.startswith(JOURNALCTL_DENIED):
                raise Deny("host", "journalctl 只能查詢")
        self._confine_args([a for a in args if "/" in a.text], base)

    def _script(self, path_token, args, base, resolved=None):
        if path_token.glob:
            raise Deny("script-unlisted", path_token.text)
        real = resolved or self._resolve(path_token, base)[0]
        if not os.path.isfile(real):
            raise Deny("script-unlisted", "%s（找不到這個檔案）" % path_token.text)
        entry = self.scripts.get(os.path.basename(real))
        if not entry or not any(_inside(real, d) for d in self.script_dirs):
            raise Deny("script-unlisted", path_token.text)
        texts = [a.text for a in args]
        if any(a.glob for a in args):
            raise Deny("script-unlisted", "%s 的參數不能用萬用字元" % entry["file"])
        if "exact_args" in entry and texts != entry["exact_args"]:
            raise Deny(
                "script-unlisted",
                "%s 只能用：%s" % (entry["file"], " ".join(entry["exact_args"])),
            )
        if "first_arg" in entry and (not texts or texts[0] not in entry["first_arg"]):
            raise Deny(
                "script-unlisted",
                "%s 只能用：%s" % (entry["file"], "／".join(entry["first_arg"])),
            )
        i = 0
        while i < len(texts):
            name = _flag_name(texts[i])
            if name in self.guarded_flags:
                if "=" in texts[i]:
                    value = texts[i].split("=", 1)[1]
                else:
                    value = texts[i + 1] if i + 1 < len(texts) else ""
                    i += 1
                allowed = [
                    os.path.realpath(self._expand(p))
                    for p in entry.get("path_args", {}).get(name, [])
                ]
                if not value or self._real(value, base) not in allowed:
                    raise Deny(
                        "script-unlisted",
                        "%s 的 %s 不能指到 %s" % (entry["file"], name, value or "（空）"),
                    )
            i += 1

    def _segment(self, tokens, base):
        """檢查一段指令，回傳這段之後的工作目錄。"""
        head = tokens[0]
        name = head.text
        args = tokens[1:]
        if head.glob or not name:
            raise Deny("command-unlisted", name)
        if "=" in name and "/" not in name.split("=", 1)[0]:
            raise Deny("syntax", "指令前面加了環境變數（%s）" % name.split("=", 1)[0])
        if name == "cd":
            return self._cmd_cd(args, base)
        if name == "bash":
            if not args or args[0].text.startswith("-"):
                raise Deny("script-unlisted", "bash 後面只能直接接允許清單上的腳本")
            self._script(args[0], args[1:], base)
        elif "/" in name or head.tilde:
            self._script(head, args, base)
        elif name in self.path_commands:
            found = self.which(name)
            if not found:
                raise Deny("script-unlisted", "%s（這台機器沒有安裝）" % name)
            self._script(head, args, base, resolved=os.path.realpath(found))
        elif name in ("pwd", "whoami", "id", "date", "uptime", "free", "df", "hostname"):
            self._cmd_plain(name, args, base)
        elif name == "ps":
            self._cmd_ps(args, base)
        elif name in (
            "ls",
            "cat",
            "head",
            "tail",
            "wc",
            "stat",
            "du",
            "grep",
            "find",
            "sort",
            "uniq",
            "cut",
            "echo",
        ):
            self._cmd_read(name, args, base)
        elif name == "git":
            self._cmd_git(args, base)
        elif name == "docker":
            self._cmd_docker(args, base)
        elif name == "systemctl":
            self._cmd_systemctl(args, base)
        elif name == "journalctl":
            self._cmd_journalctl(args, base)
        elif name.endswith((".sh", ".bash")):
            raise Deny("script-unlisted", name)
        else:
            raise Deny("command-unlisted", name)
        return base

    def check_bash(self, command):
        try:
            base = self.cwd
            before = None
            for tokens, after in tokenize(command):
                # 管線的每一段在子 shell 裡跑，|| 的後半只在前半失敗時跑：
                # cd 放在這些位置時，後面的指令實際上不在新目錄裡執行
                if tokens[0].text == "cd" and (
                    before in ("|", "||") or after in ("|", "||")
                ):
                    raise Deny("syntax", "cd 不能放在管線或 || 裡")
                base = self._segment(tokens, base)
                before = after
        except Deny as deny:
            # 白名單拒絕時，看指令像哪一類，換成對應的提示語（資料庫優先）
            if deny.category in ("command-unlisted", "syntax", "docker", "host", "delete"):
                generic = deny.category in ("command-unlisted", "syntax")
                for category, pattern in CATEGORY_HINTS:
                    if (generic or category == "db") and pattern.search(command):
                        raise Deny(category, deny.detail)
            raise

    # ---- 檔案工具與 MCP

    def _file_tool(self, tool, tool_input):
        paths = [
            tool_input[k]
            for k in PATH_KEYS
            if isinstance(tool_input.get(k), str) and tool_input[k]
        ]
        if tool in SEARCH_TOOLS:
            root = self._real(paths[0], self.cwd) if paths else self.cwd
            self._check_read(root, paths[0] if paths else ".")
            pattern = tool_input.get("pattern")
            if tool == "Glob" and isinstance(pattern, str):
                literal = re.split(r"[*?\[{]", pattern, maxsplit=1)[0]
                if "/" in literal:
                    self._check_read(
                        self._real(literal.rsplit("/", 1)[0] or "/", root), pattern
                    )
            return
        if not paths:
            raise Deny("command-unlisted", "%s 沒有指定路徑" % tool)
        for path in paths:
            real = self._real(path, self.cwd)
            if tool in WRITE_TOOLS:
                self._check_write(real, path, tool_input.get("content"))
            else:
                self._check_read(real, path)

    def _path_values(self, value):
        if isinstance(value, str):
            if value[:1] in ("/", "~", ".") and not re.search(r"\s", value):
                yield value
        elif isinstance(value, dict):
            for item in value.values():
                for found in self._path_values(item):
                    yield found
        elif isinstance(value, list):
            for item in value:
                for found in self._path_values(item):
                    yield found

    def _mcp_tool(self, tool, tool_input):
        if any(name in tool for name in self.mcp_allow):
            return
        if self.exec_like_mcp.search(tool.split("__")[-1]):
            raise Deny("command-unlisted", "%s（可以執行任意程式的 MCP 工具）" % tool)
        for path in self._path_values(tool_input):
            real = self._real(path, self.cwd)
            self._check_read(real, path)
            # 分不出這個工具是讀還是寫，受保護的檔案一律不給碰
            self._check_protected(real, path)
            if self._is_script_file(real):
                raise Deny("script-edit", path)

    # ---- 入口

    def check(self, tool, tool_input):
        """不放行就丟出 Deny。"""
        if tool in PASSIVE_TOOLS:
            return
        if tool in READ_TOOLS or tool in SEARCH_TOOLS or tool in WRITE_TOOLS:
            self._file_tool(tool, tool_input)
        elif tool == "Bash":
            command = tool_input.get("command")
            if not isinstance(command, str) or not command.strip():
                raise Deny("syntax", "Bash 輸入格式無法判讀")
            self.check_bash(command)
        elif tool.startswith("mcp__"):
            self._mcp_tool(tool, tool_input)
        else:
            raise Deny("command-unlisted", "工具 %s" % tool)

    def notice(self):
        scripts = []
        for entry in self.rules.get("scripts", []):
            name = entry.get("command") or entry["file"]
            limit = entry.get("first_arg") or entry.get("exact_args")
            scripts.append("%s（%s）" % (name, "／".join(limit)) if limit else name)
        return (
            "這個 session 不是從終端機互動開啟的，套用非 CLI 限制（每次工具呼叫都會檢查）：\n"
            "- 檔案：只能讀寫專案目錄 %s；不能建立、修改 bash 檔、compose、makefile、Dockerfile、.claude/ 底下的檔案。\n"
            "- Bash：只接受允許清單上的單純指令（ls／cat／grep／find、git status／log／diff／add／commit／push／"
            "switch／pull／stash、docker ps／logs、systemctl status 等），不能用 $ 變數、$( )、反引號、寫檔的重導向。"
            "切分支用 git switch；在 submodule 裡操作用 git -C <目錄>（例如 git -C csvdata branch -a）；不能推到 %s。\n"
            "- 腳本：只能執行 %s。\n"
            "- 清資料庫、刪檔、丟棄修改、主機層級操作、讀取密鑰一律不行。\n"
            "被擋下時不要換寫法再試：告訴使用者原因，清資料庫請他找程式人員協助，"
            "清單外的需求請他找程式人員調整限制。"
        ) % (
            self.project or "（這個 session 不在 git 倉庫裡啟動，沒有可讀寫的專案目錄）",
            "、".join(sorted(self.protected_branches)) or "（未設定）",
            "、".join(scripts),
        )


# ---------------------------------------------------------------- hook 入口


def _say(message):
    # 服務環境可能沒有設定 LANG，不依賴 stdout／stderr 的預設編碼
    sys.stderr.buffer.write((message + "\n").encode("utf-8"))
    sys.stderr.buffer.flush()


def _log(payload, tool, tool_input, deny):
    """被擋下的嘗試記成 JSONL；寫不進去不影響判定。"""
    try:
        log_dir = os.environ.get("PROJB_NONCLI_GUARD_DATA") or os.path.join(
            os.path.expanduser("~"), ".claude", "projb-noncli-guard"
        )
        os.makedirs(log_dir, mode=0o700, exist_ok=True)
        if tool == "Bash":
            summary = str(tool_input.get("command", ""))
        else:
            summary = json.dumps(tool_input, ensure_ascii=False)
        entry = {
            "time": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "source": os.environ.get("PROJB_NONCLI_GUARD_SOURCE", ""),
            "tg_user_id": os.environ.get("TG_USER_ID", ""),
            "session_id": payload.get("session_id", ""),
            "tool": tool,
            "category": deny.category,
            "detail": deny.detail,
            "input": summary[:300],
        }
        fd = os.open(
            os.path.join(log_dir, "guard.log"),
            os.O_WRONLY | os.O_APPEND | os.O_CREAT,
            0o600,
        )
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass


def load_rules(path=None):
    with open(path or os.path.join(HERE, "rules.json"), encoding="utf-8") as f:
        return json.load(f)


def main(argv):
    project_dir = os.environ.get("CLAUDE_PROJECT_DIR")
    if "--notice" in argv:
        guard = Guard(load_rules(), project_dir or os.getcwd(), project_dir)
        sys.stdout.buffer.write(("projb-noncli-guard：" + guard.notice() + "\n").encode("utf-8"))
        return 0
    payload = {}
    tool = "?"
    tool_input = {}
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        tool = payload["tool_name"]
        tool_input = payload.get("tool_input") or {}
        if not isinstance(tool, str) or not isinstance(tool_input, dict):
            raise ValueError("unexpected hook input")
        cwd = payload.get("cwd") or project_dir or os.getcwd()
        Guard(load_rules(), cwd, project_dir).check(tool, tool_input)
    except Deny as deny:
        _log(payload, tool, tool_input, deny)
        _say(
            "projb-noncli-guard：已擋下（%s）。%s%s"
            % (deny.detail, HINTS.get(deny.category, ""), ADVICE)
        )
        return 2
    except Exception as e:
        _say(
            "projb-noncli-guard：安全檢查無法判讀這次工具呼叫（%s），已擋下，請聯絡程式人員。"
            % type(e).__name__
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
