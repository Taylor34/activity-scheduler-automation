#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""活動驗證回報接收端（projb-activity-verify skill 用）。

verify-claude 容器把進度與每筆結果主動 POST 回「callback」位址。本接收端就是那個位址：
機器人跟容器同一台時，callback 給 http://host.docker.internal:<port>/cb，容器走主機內部連到這裡，
不必把機器人曝到公網、也不用 ngrok。

它只做三件事：
  1. 驗 X-Job-Token（容器每則回報都會帶，對不上就拒收）。
  2. 把每則 payload 一行一行（JSONL）append 到輸出檔，skill 事後讀這個檔整理結果。
  3. 寫入前把帳密抹掉——移除任何 `password` 欄位、把 game/games 裡的密碼拿掉、
     並把訊息字串裡的「密碼 XXX」redact 成「密碼 ***」。skill 不保管任何帳密。

payload 種類（見 verify_service.py 的 report()）：
  {"event": {...}}                   進度（pct、msg）
  {"verify_done": {...}, "verify_acts": {...}}   心跳帶的「目前驗完哪幾筆」
  {"verify": {...}}                   最終結果（整批跑完）。收到它就可以收工。

用法：
    python3 verify-receiver.py --port 8890 --token <callback_token> --out /tmp/verify-<job>.jsonl
                               [--stop-on-final] [--bind 0.0.0.0]
停止：SIGTERM／SIGINT；或帶 --stop-on-final，收到最終 {"verify":...} 就自己結束。
回應：POST 任意路徑且 token 正確 → 200 {"ok":true}；token 不符 → 403；GET /health → 200。
"""
import argparse
import json
import re
import signal
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_PW_IN_MSG = re.compile(r'(密碼\s*)\S+')


def _scrub(obj):
    """遞迴移除帳密：拿掉 password 欄位、redact 訊息裡的「密碼 …」。回新物件，不改原物件。"""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k in ('password', 'passwd', 'pwd'):
                continue
            out[k] = _scrub(v)
        return out
    if isinstance(obj, list):
        return [_scrub(x) for x in obj]
    if isinstance(obj, str):
        return _PW_IN_MSG.sub(r'\1***', obj)
    return obj


class Receiver(BaseHTTPRequestHandler):
    token = ''
    out_path = ''
    stop_on_final = False
    server_ref = None
    _lock = threading.Lock()

    def log_message(self, *args):   # 靜音：不要把每則回報印到 stderr
        pass

    def _reply(self, code, body):
        data = json.dumps(body, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == '/health':
            self._reply(200, {'ok': True})
        else:
            self._reply(404, {'ok': False})

    def do_POST(self):
        if self.headers.get('X-Job-Token', '') != self.token:
            self._reply(403, {'ok': False, 'error': 'bad token'})
            return
        try:
            length = int(self.headers.get('Content-Length') or 0)
            raw = self.rfile.read(length) if length else b''
            payload = json.loads(raw.decode('utf-8')) if raw.strip() else {}
        except (ValueError, OSError) as e:
            self._reply(400, {'ok': False, 'error': str(e)[:200]})
            return
        clean = _scrub(payload)
        with self._lock:
            with open(self.out_path, 'a', encoding='utf-8') as f:
                f.write(json.dumps(clean, ensure_ascii=False) + '\n')
        self._reply(200, {'ok': True})
        if self.stop_on_final and isinstance(payload, dict) and 'verify' in payload:
            threading.Thread(target=self.server_ref.shutdown, daemon=True).start()


def main():
    ap = argparse.ArgumentParser(description='活動驗證回報接收端')
    ap.add_argument('--port', type=int, required=True)
    ap.add_argument('--token', required=True, help='callback_token，與送 /verify 時帶的一致')
    ap.add_argument('--out', required=True, help='結果 JSONL 輸出檔路徑')
    ap.add_argument('--bind', default='0.0.0.0', help='預設 0.0.0.0，容器才連得到 host.docker.internal')
    ap.add_argument('--stop-on-final', action='store_true', help='收到最終 {"verify":...} 就自己結束')
    args = ap.parse_args()

    Receiver.token = args.token
    Receiver.out_path = args.out
    Receiver.stop_on_final = args.stop_on_final

    httpd = ThreadingHTTPServer((args.bind, args.port), Receiver)
    Receiver.server_ref = httpd

    def _bye(*_):
        threading.Thread(target=httpd.shutdown, daemon=True).start()
    signal.signal(signal.SIGTERM, _bye)
    signal.signal(signal.SIGINT, _bye)

    sys.stderr.write('[verify-receiver] listening on %s:%d → %s\n' % (args.bind, args.port, args.out))
    sys.stderr.flush()
    httpd.serve_forever()
    sys.stderr.write('[verify-receiver] stopped\n')


if __name__ == '__main__':
    main()
