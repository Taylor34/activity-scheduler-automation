#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""假的 n8n，只給本地試玩用。**不會碰任何真的後台**。

用途：想看看「送到後台」長什麼樣、點起來順不順，但還不想（或還不能）接真的 n8n 時，
用這支頂著。它會照真 workflow 的格式，分階段回寫進度給表單，讓「送出」頁真的動起來。

跑法（一般由 try-local.sh 叫起）：
    python3 fake-n8n.py --port 8898 [--scenario mixed|ok] [--step-sec 1.5]

情境：
    mixed（預設）第 1 筆假裝後台已經有了 → 跳過；第 3 筆假裝驗證沒過、而且時間沒改回去
                 （表單會出現紅框警告）；其餘正常上線並驗證通過。一次看完所有狀態。
    ok           全部匯入、上線、驗證通過。

它假裝有三個後台環境：local（可驗證）、test（可驗證）、prod（正式機，不可驗證）。
"""
import argparse
import json
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TARGETS = [
    {'code': 'local', 'name': '本地 8088（假的）', 'allow_verify': True, 'is_prod': False},
    {'code': 'test', 'name': '測試機（假的）', 'allow_verify': True, 'is_prod': False},
    {'code': 'prod', 'name': '正式機（假的）', 'allow_verify': False, 'is_prod': True},
]
STEP = 1.5
SCENARIO = 'mixed'


def post_back(url, token, payload):
    req = urllib.request.Request(url, data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
                                 headers={'Content-Type': 'application/json', 'X-Job-Token': token}, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            r.read()
    except Exception as e:  # noqa: BLE001
        print('回寫失敗：%s' % e)


def run_job(body):
    cb, token = body.get('callback'), body.get('callback_token')
    acts = body.get('acts') or []
    opts = body.get('options') or {}
    tgt = next((t for t in TARGETS if t['code'] == body.get('target')), {})
    verify = bool(opts.get('verify')) and tgt.get('allow_verify') and not tgt.get('is_prod')
    say = lambda stage, ok, msg: post_back(cb, token, {'event': {'stage': stage, 'ok': ok, 'msg': msg}})

    rows = []
    for i, a in enumerate(acts):
        skipped = SCENARIO == 'mixed' and i == 0 and len(acts) > 1
        rows.append({'_id': a.get('_id'), 'state': 'skipped' if skipped else '', 'msg': '', 'i': i})

    time.sleep(STEP)
    say('login', True, '登入 %s（假的，沒有真的連線）' % tgt.get('name', '?'))
    time.sleep(STEP)
    if opts.get('dry_run'):
        for r in rows:
            r['state'] = 'skipped' if r['state'] == 'skipped' else 'ready'
            r['msg'] = '後台已經有這個 ID' if r['state'] == 'skipped' else '可以匯入（這次沒有真的匯入）'
        post_back(cb, token, {'status': 'done',
                              'result': {'acts': [{'_id': r['_id'], 'state': r['state'], 'msg': r['msg']} for r in rows],
                                         'summary': {'total': len(rows), 'dry_run': True}},
                              'event': {'stage': 'done', 'ok': True, 'msg': '只測連線（假的）：沒有寫入任何東西'}})
        return
    n_skip = sum(1 for r in rows if r['state'] == 'skipped')
    for r in rows:
        if r['state'] == 'skipped':
            r['msg'] = '後台已經有這個 ID，沒有動它'
    say('check', True, '回查完成：要匯入 %d 筆、已存在 %d 筆' % (len(rows) - n_skip, n_skip))

    time.sleep(STEP)
    for r in rows:
        if r['state'] != 'skipped':
            r['state'], r['msg'] = 'imported', '匯入成功'
    say('import', True, '匯入完成：成功 %d 筆' % (len(rows) - n_skip))

    if opts.get('online', True):
        time.sleep(STEP)
        for r in rows:
            if r['state'] == 'imported':
                r['state'], r['msg'] = 'online', '已上線'
        say('online', True, '上線 %d 筆' % sum(1 for r in rows if r['state'] == 'online'))

    result = {'acts': [{'_id': r['_id'], 'state': r['state'], 'msg': r['msg']} for r in rows],
              'summary': {'total': len(rows)}}
    if not verify:
        time.sleep(STEP)
        post_back(cb, token, {'status': 'done', 'result': result, 'event': {'stage': 'done', 'ok': True, 'msg': '跑完了'}})
        return

    post_back(cb, token, {'status': 'running', 'result': result,
                          'event': {'stage': 'verify', 'ok': True, 'msg': '交給 Claude 驗證（假的）'}})
    time.sleep(STEP * 2)
    bad = 0
    out = []
    for r in rows:
        if r['state'] != 'online':
            out.append({'_id': r['_id'], 'state': r['state'], 'msg': r['msg']})
            continue
        fail = SCENARIO == 'mixed' and r['i'] == 2
        if fail:
            bad += 1
            out.append({'_id': r['_id'], 'state': 'online', 'msg': r['msg'] + '，驗證沒過',
                        'verify': {'ok': False, 'error': '（假的示範）logic 沒收到這個活動',
                                   'time_restored': False, 'orig_start': '2026-09-11 15:19:24',
                                   'orig_end': '2026-09-13 15:19:24',
                                   'restore_error': '（假的示範）這裡會寫還原失敗的真正原因，例如後台連不上'}})
        else:
            out.append({'_id': r['_id'], 'state': 'verified', 'msg': r['msg'] + '，驗證通過',
                        'verify': {'ok': True, 'checked': ['logic 收到（sid 1 / type 7001）', '活動清單協議看得到'],
                                   'degraded': False, 'time_restored': True}})
    post_back(cb, token, {
        'status': 'failed' if bad else 'done',
        'result': {'acts': out, 'summary': {'total': len(rows),
                                            'verified': sum(1 for o in out if o['state'] == 'verified'),
                                            'not_restored': bad}},
        'event': {'stage': 'verify', 'ok': not bad,
                  'msg': ('有 %d 筆活動的時間沒改回去，要手動處理' % bad) if bad else '驗證完成，時間都改回去了'},
    })


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print('%s %s' % (time.strftime('%H:%M:%S'), fmt % args))

    def _json(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path.rstrip('/').endswith('act-targets'):
            return self._json(200, {'targets': TARGETS})
        self._json(404, {'error': 'not found'})

    def do_POST(self):
        if not self.path.rstrip('/').endswith('act-import'):
            return self._json(404, {'error': 'not found'})
        n = int(self.headers.get('Content-Length') or 0)
        body = json.loads(self.rfile.read(n) or b'{}')
        print('收到送出：%s，%d 筆，options=%s' % (body.get('target'), len(body.get('acts') or []), body.get('options')))
        threading.Thread(target=run_job, args=(body,), daemon=True).start()
        self._json(200, {'ok': True})


def main():
    global STEP, SCENARIO
    ap = argparse.ArgumentParser(description='假的 n8n（本地試玩用，不碰真後台）')
    ap.add_argument('--port', type=int, default=8898)
    ap.add_argument('--host', default='127.0.0.1')
    ap.add_argument('--scenario', choices=['mixed', 'ok'], default='mixed')
    ap.add_argument('--step-sec', type=float, default=1.5)
    args = ap.parse_args()
    STEP, SCENARIO = args.step_sec, args.scenario
    print('假 n8n 啟動 http://%s:%d/webhook（情境：%s）' % (args.host, args.port, args.scenario))
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == '__main__':
    main()
