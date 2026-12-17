#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一條 ngrok 隧道同時服務兩個東西：遊戲後台，和表單的回寫口。

為什麼要它：n8n 在公網，要打進本機兩個服務——
  ① 遊戲後台 :8088     登入、回查、匯入、上線
  ② 表單 form-server   回寫進度（/api/job/<id>）
ngrok 一條隧道只能對一個本地埠，免費方案又不適合開兩條，所以中間放這支照路徑分流：

    https://<ngrok 網域>/loginJson        → 後台 127.0.0.1:8088/loginJson
    https://<ngrok 網域>/activityList     → 後台
    https://<ngrok 網域>/formapi/api/job/<id> → 表單 127.0.0.1:8891/api/job/<id>

**它同時是這條公網入口的門**，因為 ngrok 網址等於公開，後台密碼又通常很弱：
  * 只放行 n8n 真正會用到的那幾支路徑，其餘一律 404（後台其他頁面、gateway、靜態檔都進不來）。
  * 後台那幾支要帶 X-Tunnel-Token（--token 設的值，n8n 那邊放在 ACT_TARGETS 的 tunnel_token），
    沒帶或不對就 403。
  * /formapi 只開放 POST /api/job/<id> 這一支，而且靠 form-server 自己驗 X-Job-Token
    （那是每次送出隨機發的一次性 token），表單的其他 API 不會從公網露出去。

跑法（一般由 start-n8n-tunnel.sh 叫起）：
    python3 tunnel-proxy.py --port 8899 --token <自己想一組> \\
        --backend 127.0.0.1:8088 --form 127.0.0.1:8891
"""
import argparse
import http.client
import json
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# n8n 真正會用到的後台路徑，其他一律不放行
BACKEND_PATHS = {'/loginJson', '/login',
                 '/activityList', '/activityAdd', '/activityEdit', '/activityDel', '/activityProp',
                 '/actContentList', '/actContentSet', '/actContentDel',
                 '/serverList'}
FORM_JOB_RE = re.compile(r'^/formapi(/api/job/[A-Za-z0-9_.\-]{1,80})$')
MAX_BODY = 16 * 1024 * 1024
HOP = {'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization',
       'te', 'trailers', 'transfer-encoding', 'upgrade', 'host', 'content-length'}
BACKEND = ('127.0.0.1', 8088)
FORM = ('127.0.0.1', 8891)
TOKEN = ''


def log(msg):
    sys.stdout.write('%s %s\n' % (time.strftime('%H:%M:%S'), msg))
    sys.stdout.flush()


class Handler(BaseHTTPRequestHandler):
    server_version = 'activity-tunnel-proxy/1.0'
    protocol_version = 'HTTP/1.1'

    def log_message(self, fmt, *args):
        pass   # 自己印，格式統一

    def deny(self, code, why):
        body = json.dumps({'error': why}, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        log('%s %s %s → %d %s' % (self.address_string(), self.command, self.path.split('?')[0], code, why))

    def route(self):
        """回 (目的地, 要轉發的路徑) 或 None。"""
        path = self.path.split('?')[0]
        m = FORM_JOB_RE.match(path)
        if m:
            if self.command != 'POST':
                return None
            return FORM, self.path.replace('/formapi', '', 1)
        if path in BACKEND_PATHS:
            return BACKEND, self.path
        return None

    def handle_any(self):
        r = self.route()
        if not r:
            return self.deny(404, '這條隧道不開放這個路徑')
        dest, path = r
        if dest is BACKEND and TOKEN:
            if self.headers.get('X-Tunnel-Token') != TOKEN:
                return self.deny(403, 'X-Tunnel-Token 不對')
        n = int(self.headers.get('Content-Length') or 0)
        if n > MAX_BODY:
            return self.deny(413, '東西太大')
        body = self.rfile.read(n) if n else None
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
        headers.pop('X-Tunnel-Token', None)          # 內部服務不需要看到門票
        conn = http.client.HTTPConnection(dest[0], dest[1], timeout=60)
        try:
            conn.request(self.command, path, body=body, headers=headers)
            res = conn.getresponse()
            data = res.read()
        except Exception as e:  # noqa: BLE001
            conn.close()
            return self.deny(502, '後面那個服務沒回應：%s' % e)
        self.send_response(res.status)
        for k, v in res.getheaders():
            if k.lower() in HOP:
                continue
            self.send_header(k, v)                    # Set-Cookie 會有多筆，逐筆送
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)
        conn.close()
        log('%s %s %s → %s:%d %d' % (self.address_string(), self.command, path.split('?')[0],
                                     dest[0], dest[1], res.status))

    do_GET = do_POST = do_PUT = do_DELETE = handle_any


def main():
    global BACKEND, FORM, TOKEN
    ap = argparse.ArgumentParser(description='ngrok 隧道的分流入口（後台 + 表單回寫）')
    ap.add_argument('--port', type=int, default=8899)
    ap.add_argument('--host', default='127.0.0.1', help='預設只讓 ngrok（同一台）連，不對外開')
    ap.add_argument('--backend', default='127.0.0.1:8088')
    ap.add_argument('--form', default='127.0.0.1:8891')
    ap.add_argument('--token', default='', help='後台那幾支要帶的 X-Tunnel-Token；不給就不檢查（不建議）')
    args = ap.parse_args()
    h, p = args.backend.rsplit(':', 1); BACKEND = (h, int(p))
    h, p = args.form.rsplit(':', 1); FORM = (h, int(p))
    TOKEN = args.token
    log('分流入口啟動 http://%s:%d/　後台=%s:%d　表單=%s:%d　門票=%s'
        % (args.host, args.port, BACKEND[0], BACKEND[1], FORM[0], FORM[1], '有' if TOKEN else '沒有（不建議）'))
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == '__main__':
    main()
