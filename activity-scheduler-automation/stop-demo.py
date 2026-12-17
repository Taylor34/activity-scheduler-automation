#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""stop-demo.py — 關閉 start-demo.py 在背景開的 demo。

    python stop-demo.py

依 .demo/demo.pid 記的程序編號關掉表單後台與假 n8n。試玩資料（.demo/data.db）保留，
下次 start-demo.py 會接著用；要清掉就帶 --fresh 啟動。
"""
import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PID_FILE = HERE / '.demo' / 'demo.pid'


def port_open(port):
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(('127.0.0.1', port)) == 0


def kill(pid):
    if os.name == 'nt':
        r = subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'], capture_output=True)   # 輸出是系統編碼，不解碼
        return r.returncode == 0
    try:
        os.kill(pid, signal.SIGTERM)
        return True
    except OSError:
        return False


def main():
    if not PID_FILE.exists():
        print('[demo] 沒有在跑（找不到 .demo/demo.pid）')
        return
    info = json.loads(PID_FILE.read_text(encoding='utf-8'))
    n = sum(kill(p) for p in info.get('pids', []))
    ports = [info.get('port'), info.get('fake_port')]
    for _ in range(20):
        if not any(p and port_open(p) for p in ports):
            break
        time.sleep(0.3)
    PID_FILE.unlink(missing_ok=True)
    still = [p for p in ports if p and port_open(p)]
    if still:
        sys.exit(f'[demo] 埠 {still} 還有程式在聽，可能不是 demo 開的，請手動確認')
    print(f'[demo] 已關閉（結束 {n} 個程序，埠 {ports[0]}／{ports[1]} 已釋放）')


if __name__ == '__main__':
    main()
