#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""start-demo.py — 在背景啟動 demo（表單後台 + 假 n8n），啟動後立刻回到命令列。

    python start-demo.py                  # 預設 mixed 情境
    python start-demo.py --scenario ok    # 全部成功的情境
    python start-demo.py --fresh          # 清掉上次的試玩資料再開
    python start-demo.py --no-browser     # 不自動開瀏覽器

關閉用 stop-demo.py。程序編號記在 .demo/demo.pid，log 在 .demo/*.log。
只用 Python 內建模組，Windows／macOS／Linux 都能跑。
"""
import argparse
import json
import os
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE / '.demo'
PID_FILE = WORK / 'demo.pid'

BANNER = ('<div style="background:#FFF2C8;color:#7A4F00;padding:8px 16px;font-size:13px;text-align:center;'
          'border-bottom:1px solid #E0C060">🧪 <b>Demo 模式</b>：資料全為虛構，「送到後台」接的是<b>假的 n8n</b>，'
          '畫面上的成功、跳過、失敗都是示範流程。</div>')


def port_open(port):
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(('127.0.0.1', port)) == 0


def alive(pid):
    if os.name == 'nt':
        out = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True).stdout   # 系統編碼，不解碼
        return str(pid).encode() in out
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def spawn(cmd, log):
    kw = {'stdout': open(log, 'w', encoding='utf-8'), 'stderr': subprocess.STDOUT, 'stdin': subprocess.DEVNULL}
    if os.name == 'nt':
        kw['creationflags'] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
    else:
        kw['start_new_session'] = True
    return subprocess.Popen(cmd, **kw).pid


def main():
    ap = argparse.ArgumentParser(description='在背景啟動 demo')
    ap.add_argument('--port', type=int, default=8891)
    ap.add_argument('--fake-port', type=int, default=8898)
    ap.add_argument('--scenario', choices=['mixed', 'ok'], default='mixed')
    ap.add_argument('--fresh', action='store_true', help='清掉上次的試玩資料')
    ap.add_argument('--no-browser', action='store_true')
    args = ap.parse_args()

    WORK.mkdir(exist_ok=True)
    if PID_FILE.exists():
        info = json.loads(PID_FILE.read_text(encoding='utf-8'))
        if any(alive(p) for p in info.get('pids', [])):
            sys.exit(f'demo 已經在跑了：http://127.0.0.1:{info.get("port")}/（要重開先執行 stop-demo.py）')
        PID_FILE.unlink()
    for p in (args.port, args.fake_port):
        if port_open(p):
            sys.exit(f'埠 {p} 已被其他程式佔用，用 --port／--fake-port 換一個')
    if args.fresh:
        for f in ('data.db', 'data.db-wal', 'data.db-shm'):
            (WORK / f).unlink(missing_ok=True)
        print('[demo] 已清掉上次的試玩資料')

    py = [sys.executable, '-X', 'utf8']
    print('[demo] 產生網頁…')
    r = subprocess.run(py + [str(HERE / 'gen-activity-form.py'), '--out', str(WORK / 'index.html')],
                       capture_output=True, text=True, encoding='utf-8')
    if r.returncode != 0:
        sys.exit('[demo] 產生網頁失敗：\n' + r.stdout + r.stderr)
    page = WORK / 'index.html'
    page.write_text(page.read_text(encoding='utf-8').replace('<div class="app">', BANNER + '\n<div class="app">', 1),
                    encoding='utf-8')

    pids = [
        spawn(py + [str(HERE / 'n8n/fake-n8n.py'), '--port', str(args.fake_port), '--scenario', args.scenario],
              WORK / 'fake-n8n.log'),
        spawn(py + [str(HERE / 'activity-form-server.py'), '--dir', str(WORK), '--port', str(args.port),
                    '--host', '127.0.0.1', '--n8n-url', f'http://127.0.0.1:{args.fake_port}/webhook',
                    '--n8n-token', 'demo-token', '--public-url', f'http://127.0.0.1:{args.port}',
                    '--sheet-dir', str(HERE / 'demo-repo' / 'sheet')],
              WORK / 'form-server.log'),
    ]
    PID_FILE.write_text(json.dumps({'pids': pids, 'port': args.port, 'fake_port': args.fake_port,
                                    'scenario': args.scenario}), encoding='utf-8')

    for _ in range(30):
        if port_open(args.port) and port_open(args.fake_port):
            break
        time.sleep(0.3)
    else:
        print('[demo] 服務沒有起來，看 .demo/form-server.log 與 .demo/fake-n8n.log')
        sys.exit(1)

    url = f'http://127.0.0.1:{args.port}/'
    print(f'[demo] 已在背景啟動（情境：{args.scenario}）')
    print(f'[demo] 網址：{url}')
    print('[demo] 關閉：python stop-demo.py')
    if not args.no_browser:
        webbrowser.open(url)


if __name__ == '__main__':
    main()
