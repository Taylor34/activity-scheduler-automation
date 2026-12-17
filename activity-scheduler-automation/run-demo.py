#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run-demo.py — 一鍵試玩（Windows／macOS／Linux 都能跑，只用 Python 內建模組）。

做的事：
  1. 用 demo-repo/ 的虛構資料重跑產生器，做出 index.html
  2. 起假的 n8n（n8n/fake-n8n.py，不碰任何真後台，成功／跳過／失敗都是演出來的）
  3. 起表單後台（activity-form-server.py），資料庫放在 .demo/，和任何正式資料無關
  4. 印網址，Ctrl+C 全部收掉

用法：
    python run-demo.py                  # 預設 mixed 情境：一筆「已存在跳過」、一筆驗證失敗、其餘上線
    python run-demo.py --scenario ok    # 全部成功
    python run-demo.py --fresh          # 清掉試玩資料重來

試玩：瀏覽器開 http://127.0.0.1:8891/ → 第一次輸入名字 → 右上「匯出 act_import.json」
     → 對話框下方選環境 → 「送到後台」→ 自動跳到「送出」頁看分批進度與每筆結果。
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE / '.demo'

BANNER = ('<div style="background:#FFF2C8;color:#7A4F00;padding:8px 16px;font-size:13px;text-align:center;'
          'border-bottom:1px solid #E0C060">🧪 <b>Demo 模式</b>：資料全為虛構，「送到後台」接的是<b>假的 n8n</b>，'
          '畫面上的成功、跳過、失敗都是示範流程。</div>')


def main():
    ap = argparse.ArgumentParser(description='一鍵試玩活動排程表單（假 n8n）')
    ap.add_argument('--port', type=int, default=8891)
    ap.add_argument('--fake-port', type=int, default=8898)
    ap.add_argument('--scenario', choices=['mixed', 'ok'], default='mixed')
    ap.add_argument('--fresh', action='store_true', help='清掉 .demo/ 裡的試玩資料庫')
    args = ap.parse_args()

    WORK.mkdir(exist_ok=True)
    if args.fresh:
        for f in ('data.db', 'data.db-wal', 'data.db-shm'):
            (WORK / f).unlink(missing_ok=True)
        print('[demo] 已清掉試玩資料庫')

    py = [sys.executable, '-X', 'utf8']
    print('[demo] 產生網頁…')
    subprocess.run(py + [str(HERE / 'gen-activity-form.py'), '--out', str(WORK / 'index.html')], check=True)
    page = WORK / 'index.html'
    page.write_text(page.read_text(encoding='utf-8').replace('<div class="app">', BANNER + '\n<div class="app">', 1),
                    encoding='utf-8')

    procs = []
    try:
        procs.append(subprocess.Popen(py + [str(HERE / 'n8n/fake-n8n.py'), '--port', str(args.fake_port),
                                            '--scenario', args.scenario]))
        procs.append(subprocess.Popen(py + [str(HERE / 'activity-form-server.py'), '--dir', str(WORK),
                                            '--port', str(args.port), '--host', '127.0.0.1',
                                            '--n8n-url', f'http://127.0.0.1:{args.fake_port}/webhook',
                                            '--n8n-token', 'demo-token',
                                            '--public-url', f'http://127.0.0.1:{args.port}',
                                            '--sheet-dir', str(HERE / 'demo-repo' / 'sheet')]))
        time.sleep(1.5)
        print('\n' + '─' * 56)
        print(f' 開這個網址試玩： http://127.0.0.1:{args.port}/')
        print(' 怎麼試：右上「匯出 act_import.json」→ 選環境 →「送到後台」')
        print(' Ctrl+C 結束')
        print('─' * 56)
        while all(p.poll() is None for p in procs):
            time.sleep(0.5)
        print('[demo] 有服務意外結束了，看上面的錯誤訊息')
    except KeyboardInterrupt:
        print('\n[demo] 收工')
    finally:
        for p in procs:
            p.terminate()


if __name__ == '__main__':
    main()
