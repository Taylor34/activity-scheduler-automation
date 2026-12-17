"""telegram-bridge PreToolUse 規則：bot 叫出的 session 不能管理 bot 自己。

只由 pre-tool-use.sh 在判定為 bot 來源後呼叫，hook 輸入（JSON）從 stdin 讀入。
結束碼：0 放行；2 拒絕（原因寫到 stderr，Claude Code 會交給 Claude）。
其他結束碼由 pre-tool-use.sh 一律當成拒絕，所以這裡出錯不會變成放行。

bot fork 的 src/claude/self_protection.py 是同一套規則（在 bot 程序內再擋一次），
改規則時兩邊一起改。

只用標準函式庫，相容 Python 3.8 以上（找不到 bot 的 python 時會退回系統的 python3）。
"""

import json
import os
import re
import sys
import time

SERVICE = "team-telegram-bridge"
DEFAULT_HOME_NAME = ".team-telegram-bridge"

# 輸入不會被執行、也不是檔案路徑的內建工具
PASSIVE_TOOLS = frozenset(
    {
        "Skill",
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
    }
)
READ_TOOLS = frozenset({"Read", "NotebookRead", "LS"})
SEARCH_TOOLS = frozenset({"Glob", "Grep"})
WRITE_TOOLS = frozenset({"Write", "Edit", "MultiEdit", "NotebookEdit"})
PATH_KEYS = ("file_path", "path", "notebook_path")

# 指令類工具（Bash、沒列在上面的內建工具、會執行程式的 MCP 工具）的輸入
# 只要出現這些字串就拒絕，不逐一判斷是 sed -i、重導向還是 sqlite3。
COMMAND_MARKERS = (
    SERVICE,  # ~/.team-telegram-bridge、systemd unit、systemctl 的對象
    "telegram-bridge",  # plugin 目錄、claude plugin disable telegram-bridge
    "bot-ctl",
    "claude-telegram-bot",
    ".claude/settings",  # user 與專案的 settings.json／settings.local.json
    "installed_plugins",
)
CLAUDE_PLUGIN_COMMAND = re.compile(r"\bclaude\s+plugins?\b")

# MCP 工具名稱帶這些字的視為會執行程式（例如 python-mcp 的 python_execute）
EXEC_LIKE_MCP = re.compile(
    r"(exec|eval|run|shell|bash|command|script|terminal)", re.IGNORECASE
)

TOKEN = re.compile(r"[0-9]{6,}:[A-Za-z0-9_-]{30,}")

ADVICE = (
    "從 Telegram 進來的 session 不能管理 bot：白名單、token、啟停、升級、移除、"
    "bot 的檔案與 Claude 設定檔，都只能由工程師在這台機器的終端機處理。"
    "不要換其他寫法或工具再試。請直接告訴使用者這項操作需要聯絡工程師，"
    "並附上他原本想做的事，方便轉交。"
    "在 Telegram 上只能查狀態：%s/ctl/bot-ctl.sh status"
)


def _inside(path, directory):
    return path == directory or path.startswith(directory.rstrip(os.sep) + os.sep)


def _resolve(path, cwd):
    return os.path.realpath(os.path.join(cwd, os.path.expanduser(path)))


class Guard:
    def __init__(self, home, bot_home, claude_dir, cwd):
        self.home = home
        self.bot_home = bot_home
        self.bot_home_real = os.path.realpath(bot_home)
        self.claude_dir_real = os.path.realpath(claude_dir)
        self.cwd = cwd

    # ---- 路徑規則

    def _read_reason(self, resolved):
        if _inside(resolved, self.bot_home_real):
            return "讀取 bot 的目錄（裡面有 bot token 與其他人的對話紀錄）"
        return None

    def _write_reason(self, resolved):
        if _inside(resolved, self.bot_home_real):
            return "修改 bot 的目錄（設定、資料庫、程式）"
        parts = resolved.split(os.sep)
        name = parts[-1]
        parent = parts[-2] if len(parts) > 1 else ""
        if any(p.startswith(SERVICE + ".service") for p in parts):
            return "修改 bot 的 systemd unit"
        if parent == ".claude" and name in ("settings.json", "settings.local.json"):
            return "修改 Claude 設定檔（可以關掉 hook 或放寬權限）"
        if name == "installed_plugins.json":
            return "修改 plugin 安裝紀錄"
        plugins_dir = os.path.join(self.claude_dir_real, "plugins")
        if _inside(resolved, plugins_dir) and "telegram-bridge" in parts:
            return "修改 telegram-bridge plugin 的檔案"
        return None

    def _file_tool(self, tool, tool_input):
        paths = [
            tool_input[k]
            for k in PATH_KEYS
            if isinstance(tool_input.get(k), str) and tool_input[k]
        ]
        if tool in SEARCH_TOOLS:
            root = _resolve(paths[0], self.cwd) if paths else os.path.realpath(self.cwd)
            targets = [root]
            pattern = tool_input.get("pattern")
            if tool == "Glob" and isinstance(pattern, str):
                # 樣式開頭不含萬用字元的那段目錄（/a/b/**/*.env → /a/b）
                literal = re.split(r"[*?\[{]", pattern, maxsplit=1)[0]
                if "/" in literal:
                    targets.append(_resolve(literal.rsplit("/", 1)[0] or "/", root))
            for target in targets:
                reason = self._read_reason(target)
                if reason:
                    return reason
                if _inside(self.bot_home_real, target):
                    return "搜尋範圍包含 bot 的目錄（裡面有 bot token）"
            return None
        for path in paths:
            resolved = _resolve(path, self.cwd)
            reason = self._read_reason(resolved)
            if not reason and tool in WRITE_TOOLS:
                reason = self._write_reason(resolved)
            if reason:
                return reason
        return None

    # ---- 指令規則

    def _status_commands(self):
        launchers = {self.bot_home + "/ctl/bot-ctl.sh"}
        for home in {self.home, os.path.realpath(self.home)}:
            if self.bot_home != home and _inside(self.bot_home, home):
                rel = self.bot_home[len(home.rstrip(os.sep)) :]
                for prefix in ("~", "$HOME", "${HOME}"):
                    launchers.add(prefix + rel + "/ctl/bot-ctl.sh")
        commands = set()
        for launcher in launchers:
            for form in (launcher, '"%s"' % launcher):
                commands.add(form + " status")
                commands.add("bash " + form + " status")
        return commands

    def _command_reason(self, text):
        markers = list(COMMAND_MARKERS)
        if SERVICE not in self.bot_home:
            markers += [self.bot_home, self.bot_home_real]
        for marker in markers:
            if marker and marker in text:
                return "指令提到 bot 或它的防護（%s）" % marker
        if CLAUDE_PLUGIN_COMMAND.search(text):
            return "指令會變更已安裝的 plugin"
        return None

    def _path_values(self, value):
        """MCP 工具輸入裡看起來是單一路徑的字串（不含空白、以 / ~ . 開頭）。"""
        if isinstance(value, str):
            if value[:1] in ("/", "~", ".") and not re.search(r"\s", value):
                yield value
        elif isinstance(value, dict):
            for v in value.values():
                for found in self._path_values(v):
                    yield found
        elif isinstance(value, list):
            for v in value:
                for found in self._path_values(v):
                    yield found

    # ---- 入口

    def decide(self, tool, tool_input):
        """回傳拒絕原因；None 代表放行。"""
        if tool in PASSIVE_TOOLS:
            return None
        if tool in READ_TOOLS or tool in SEARCH_TOOLS or tool in WRITE_TOOLS:
            return self._file_tool(tool, tool_input)
        if tool == "Bash":
            command = tool_input.get("command")
            if not isinstance(command, str):
                return "Bash 輸入格式無法判讀"
            if " ".join(command.split()) in self._status_commands():
                return None
            return self._command_reason(command)
        if tool.startswith("mcp__") and not EXEC_LIKE_MCP.search(tool):
            # 一般 MCP 工具（Asana 之類）的文字內容不檢查，只看像路徑的參數
            for path in self._path_values(tool_input):
                resolved = _resolve(path, self.cwd)
                reason = self._read_reason(resolved) or self._write_reason(resolved)
                if reason:
                    return reason
            return None
        return self._command_reason(json.dumps(tool_input, ensure_ascii=False))


def _summary(tool, tool_input):
    if tool == "Bash":
        text = str(tool_input.get("command", ""))
    else:
        text = json.dumps(tool_input, ensure_ascii=False)
    return TOKEN.sub("<bot-token>", text)[:300]


def _log(bot_home, payload, tool, tool_input, reason):
    """被擋下的嘗試記到 logs/guard.log（JSONL）；寫不進去不影響判定。"""
    try:
        log_dir = os.path.join(bot_home, "logs")
        if not os.path.isdir(log_dir):
            return
        entry = {
            "time": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "tg_user_id": os.environ.get("TG_USER_ID", ""),
            "session_id": payload.get("session_id", ""),
            "tool": tool,
            "reason": reason,
            "input": _summary(tool, tool_input),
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


def _say(message):
    # bot 的服務環境沒有設定 LANG，不依賴 stderr 的預設編碼
    sys.stderr.buffer.write((message + "\n").encode("utf-8"))
    sys.stderr.buffer.flush()


def main():
    home = os.path.expanduser("~")
    bot_home = os.environ.get("TB_BOT_HOME") or os.path.join(home, DEFAULT_HOME_NAME)
    claude_dir = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(home, ".claude")
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        tool = payload["tool_name"]
        tool_input = payload.get("tool_input") or {}
        if not isinstance(tool, str) or not isinstance(tool_input, dict):
            raise ValueError("unexpected hook input")
        cwd = payload.get("cwd") or os.getcwd()
        reason = Guard(home, bot_home, claude_dir, cwd).decide(tool, tool_input)
    except Exception as e:
        _say(
            "telegram-bridge：安全檢查無法判讀這次工具呼叫（%s），已擋下，請聯絡工程師。"
            % type(e).__name__
        )
        return 2
    if reason is None:
        return 0
    _log(bot_home, payload, tool, tool_input, reason)
    _say("telegram-bridge：已擋下（%s）。%s" % (reason, ADVICE % bot_home))
    return 2


if __name__ == "__main__":
    sys.exit(main())
