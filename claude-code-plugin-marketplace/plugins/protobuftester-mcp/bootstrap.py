#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""protobuftester MCP 首次啟動 bootstrap（跨 Windows / WSL）。

由 plugin 的 hooks/launch.sh（MCP 啟動器）以共用的 uv（~/.claude/team-uv/bin/uv run --no-project）執行；
.mcp.json 透過 git 別名叫起 launch.sh，uv 還沒裝時它會先代答 Claude Code 並在背景安裝。流程：
  1. 決定 protobuftester 位置：PROTOBUFTESTER_HOME ＞ ~/.protobuftester-home 設定檔
     ＞ 受管理的預設路徑 ~/.protobuftester。
  2. 該處若沒有 mcp_server.py，**不自動 clone**——本行程是 MCP server 啟動的非互動情境
     （stdout 是協議通道，無法詢問使用者「要裝到哪」）。改為丟出清楚錯誤，指引使用者跑
     /protobuftester-setup（AI 會互動詢問安裝位置與要連的 server）。
  2.5 自動更新：git pull --ff-only 把 checkout 拉到遠端最新（盡力而為、不覆蓋本機改動、失敗照舊啟動；
     見 update_checkout）。PBT_NO_AUTO_UPDATE=1 可關閉。
  3. 以「啟動本行程的那份 uv」執行 `uv run --with-requirements <home>/requirements.txt <home>/mcp_server.py`
     接手啟動 MCP server，stdio 直接沿用 → MCP 協議通道乾淨。POSIX 用 execvp 取代本行程；
     Windows 沒有真正的 exec（CRT 的 _exec 是「開新行程、自己退出」），Claude Code 一看到直接子行程
     結束就不再讀 stdout，server 永遠連不上，故 Windows 改用 subprocess 留在原地當父行程並轉傳退出碼。
     uv 路徑：uv 執行 script 時自設的 UV 環境變數 ＞ .mcp.json 傳入的 PBT_UV ＞ PATH 上的 uv。

為什麼位置不只靠環境變數：本行程由 Claude Code 以非互動情境啟動，繼承的是主行程的環境。
setup 寫進 shell rc 的變數，在「登入 shell 不 source rc」的情境傳不進來（實測不可靠），
故 setup 另外把位置寫進 ~/.protobuftester-home（純文字一行），本檔優先於預設路徑讀它。

所有訊息一律走 stderr——stdout 是 MCP 協議通道，不得污染。
只用標準函式庫，故 `uv run --no-project` 可快速執行。
"""

import os
import subprocess
import sys

# setup 寫入的位置設定檔（純文字，一行絕對路徑）。不依賴 shell rc，故各種啟動情境皆可靠。
HOME_FILE = os.path.join(os.path.expanduser("~"), ".protobuftester-home")


def _log(msg):
    print(f"[protobuftester bootstrap] {msg}", file=sys.stderr, flush=True)


def _read_home_file():
    """讀 ~/.protobuftester-home（不存在／讀不到／空白皆回 None）。"""
    try:
        with open(HOME_FILE, "r", encoding="utf-8") as f:
            p = f.read().strip()
        return p or None
    except OSError:
        return None


def resolve_home():
    """決定 protobuftester 位置。回傳 (path, explicit)。

    explicit=True 代表位置是使用者明確指定的（環境變數或設定檔）——此時找不到 checkout
    要回報「指定的路徑有問題」，而非「尚未安裝」。
    """
    env = os.environ.get("PROTOBUFTESTER_HOME")
    if env and env.strip():
        return os.path.abspath(os.path.expanduser(env.strip())), True
    from_file = _read_home_file()
    if from_file:
        return os.path.abspath(os.path.expanduser(from_file)), True
    # 純使用者（未指定過位置）：受管理的預設路徑
    return os.path.join(os.path.expanduser("~"), ".protobuftester"), False


def ensure_checkout(home: str, explicit: bool):
    """確認 home 有 protobuftester（以 mcp_server.py 為判準）。沒有就丟清楚錯誤——**不自動 clone**。

    自動 clone 已移除：MCP 啟動是非互動情境，無法詢問「要裝到哪」。改由 /protobuftester-setup
    互動詢問安裝位置後再安裝。
    """
    if os.path.isfile(os.path.join(home, "mcp_server.py")):
        return
    if explicit:
        raise RuntimeError(
            f"指定的位置 {home} 沒有 protobuftester（找不到 mcp_server.py）。請確認環境變數 "
            f"PROTOBUFTESTER_HOME 或設定檔 {HOME_FILE} 的內容，"
            "或在 Claude Code 跑 /protobuftester-setup 重新安裝。"
        )
    raise RuntimeError(
        f"尚未安裝 protobuftester（預設位置 {home} 不存在）。請在 Claude Code 跑 "
        "/protobuftester-setup——它會問你要把 protobuftester clone 到哪、要連哪台 server，並完成設定。"
    )


# 自動更新 protobuftester 的時限（秒）。Claude Code 對 stdio MCP 只等 30 秒握手，更新要遠短於此。
UPDATE_TIMEOUT = 10


def update_checkout(home: str):
    """啟動前把 protobuftester checkout 更新到遠端最新（git pull --ff-only）。盡力而為，失敗一律照舊啟動。

    為什麼在這裡做：plugin 本身會隨 marketplace 自動更新，但 protobuftester 只在 /protobuftester-setup
    時 clone 一次，之後不會跟著更新——MCP 工具的改動（在 protobuftester repo）就到不了使用者手上。

    安全性：
    - --ff-only：只做快轉，本機有自己的 commit（分岔）就不動。
    - 本機未 commit 的改動（例如 rebuild_protos 改過的 proto/、generated/）git 本來就不會覆蓋：
      遠端改到同一個檔時 git 會拒絕、整個 pull 不生效，其餘情況照常快轉並保留本機改動。
    - 不是 git checkout、沒網路、沒權限、逾時：記一行 log 後照舊啟動。
    - 不會跳出任何詢問（GIT_TERMINAL_PROMPT=0、ssh BatchMode），stdout 保持乾淨（輸出全收進來）。
    設環境變數 PBT_NO_AUTO_UPDATE=1 可關閉（例如正在該 checkout 開發、不想被拉動時）。
    """
    if os.environ.get("PBT_NO_AUTO_UPDATE", "").strip() not in ("", "0"):
        _log("已設 PBT_NO_AUTO_UPDATE，略過自動更新")
        return
    if not os.path.exists(os.path.join(home, ".git")):
        return
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    env.setdefault("GIT_SSH_COMMAND", "ssh -o BatchMode=yes -o ConnectTimeout=5")
    try:
        r = subprocess.run(["git", "-C", home, "pull", "--ff-only", "--quiet"],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           encoding="utf-8", errors="replace",
                           timeout=UPDATE_TIMEOUT, env=env)
    except subprocess.TimeoutExpired:
        _log(f"自動更新逾時（{UPDATE_TIMEOUT} 秒），沿用本機現有版本")
        return
    except OSError as e:
        _log(f"自動更新略過（找不到 git？{e}），沿用本機現有版本")
        return
    if r.returncode != 0:
        _log("自動更新沒有套用，沿用本機現有版本：" + (r.stderr or r.stdout).strip().replace("\n", " ｜ "))
    elif (r.stdout or "").strip():
        _log("自動更新：" + r.stdout.strip().replace("\n", " ｜ "))


def launch(home: str):
    req = os.path.join(home, "requirements.txt")
    server = os.path.join(home, "mcp_server.py")
    if not os.path.isfile(server):
        raise RuntimeError(f"{server} 不存在。")
    # uv 執行 script 時會把自身完整路徑放進 UV；其次是 .mcp.json 以 PBT_UV 傳入的 plugin 自帶 uv；最後才退回 PATH
    uv = os.environ.get("UV") or os.environ.get("PBT_UV") or "uv"
    if os.name == "nt" and not uv.lower().endswith(".exe") and os.path.isfile(uv + ".exe"):
        uv += ".exe"
    args = [uv, "run", "--with-requirements", req, server]
    _log(f"啟動 MCP server：{home}（uv：{uv}）")
    if os.name == "nt":
        # Windows：不可 exec（見檔頭說明）。留在原地當父行程，stdio 由子行程直接繼承，轉傳退出碼。
        sys.exit(subprocess.run(args).returncode)
    # POSIX：以 execvp 取代本行程，stdio 直接沿用；uv 負責管理其 python 子行程的生命週期
    try:
        os.execvp(uv, args)
    except OSError:
        # 少數平台 execvp 不可用時，退回 subprocess 並轉傳退出碼
        sys.exit(subprocess.run(args).returncode)


def main():
    try:
        home, explicit = resolve_home()
        ensure_checkout(home, explicit)
        update_checkout(home)
        launch(home)
    except Exception as e:
        _log(f"啟動失敗：{e}")
        _log("排解：在 Claude Code 跑 /protobuftester-setup（會問你安裝位置與要連的 server），"
             f"或設 PROTOBUFTESTER_HOME／寫入 {HOME_FILE} 指向已存在的 protobuftester checkout。")
        sys.exit(1)


if __name__ == "__main__":
    main()
