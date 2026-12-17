#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""驗證活動時用的後台小工具：查狀態、把時間調到現在、把時間改回去、看 logic 收到沒。

給誰用：
  * verify-activities.md（Claude 照著跑）——不要自己手刻 curl，時間格式和五欄一起帶這種細節很容易錯。
  * run-activity-verify.sh 的保險還原——Claude 中途掛了，腳本用這支把時間補回去。

怎麼跑（job 檔是 n8n 產的，裡面有後台位址、cookie、每一筆活動的原始時間）：
    python3 act-backend.py <job.json> status  [--id 26091001]
    python3 act-backend.py <job.json> shift   --id 26091001 [--before 5] [--after 30]
    python3 act-backend.py <job.json> restore [--id 26091001]
    python3 act-backend.py <job.json> actmap  [--id 26091001]

一律印一段 JSON 到 stdout，其他訊息走 stderr。

注意：
  * 改時間走 /activityEdit，五個欄位一定要一起帶，少帶會被清成空的（後台是整組覆蓋）。
  * status 一律保持 1。把 status 改成 0 的話 logic 收不到通知，活動不會真的停——調時間才有效。
  * 每次改完都回查一次，後台回「成功」不代表真的寫進去。
  * cookie 過期（後台回 HTML 登入頁）會自動用 job 裡的帳密重登一次。
"""
import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

TZ = timezone(timedelta(hours=8))


def log(msg):
    sys.stderr.write('[act-backend] %s\n' % msg)
    sys.stderr.flush()


def fmt(ts):
    return datetime.fromtimestamp(int(ts), TZ).strftime('%Y-%m-%d %H:%M:%S')


def http(url, data=None, cookie='', form=False, timeout=20, extra=None):
    body = None
    headers = dict(extra or {})
    if data is not None:
        body = urllib.parse.urlencode(data).encode('utf-8') if form else json.dumps(data).encode('utf-8')
        headers['Content-Type'] = 'application/x-www-form-urlencoded' if form else 'application/json'
    if cookie:
        headers['Cookie'] = cookie
    req = urllib.request.Request(url, data=body, headers=headers, method='POST' if body is not None else 'GET')
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode('utf-8', 'replace'), r.headers.get_all('Set-Cookie') or []
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode('utf-8', 'replace'), []


def as_json(text):
    """後台 session 過期回的是 302 + HTML，不是 JSON。回 None 代表「這不是 JSON」。"""
    t = (text or '').strip()
    if not t or t[0] == '<':
        return None
    try:
        return json.loads(t)
    except ValueError:
        return None


class Backend:
    def __init__(self, job):
        self.base = str(job.get('base_url') or '').rstrip('/')
        self.cookie = job.get('cookie') or ''
        self.account = job.get('account') or ''
        self.password = job.get('password') or ''
        self.gateway = str(job.get('gateway_url') or '').rstrip('/')
        # 走 ngrok 隧道時要帶的門票（tunnel-proxy.py 會驗）
        self.extra = {'ngrok-skip-browser-warning': 'true'}
        if job.get('tunnel_token'):
            self.extra['X-Tunnel-Token'] = job['tunnel_token']

    def login(self):
        if not (self.account and self.password):
            raise RuntimeError('job 裡沒有帳密，cookie 又過期了，沒辦法重登')
        st, text, cookies = http(self.base + '/loginJson', {'account': self.account, 'password': self.password},
                                 form=True, extra=self.extra)
        j = as_json(text)
        if not j or str(j.get('code')) != '0':   # 登入失敗也會發 session，只認 code "0"
            raise RuntimeError('重登失敗：%s' % (text[:200]))
        self.cookie = '; '.join(c.split(';')[0] for c in cookies)
        log('cookie 過期，已重新登入')
        return self.cookie

    def call(self, path, data=None, form=False, retry=True):
        st, text, _ = http(self.base + path, data, cookie=self.cookie, form=form, extra=self.extra)
        j = as_json(text)
        if j is None and retry:
            self.login()
            st, text, _ = http(self.base + path, data, cookie=self.cookie, form=form, extra=self.extra)
            j = as_json(text)
        if j is None:
            raise RuntimeError('後台回的不是 JSON（%s）：%s' % (path, text[:120]))
        return j

    def get_act(self, act_id):
        j = self.call('/activityList?page=1&limit=1&set_id=%s' % act_id)   # page 和 limit 要一起帶
        for x in (j.get('data') or []):
            if str(x.get('_id')) == str(act_id):
                return x
        return None

    def edit_time(self, act, start_s, end_s):
        """改時間。status 一律 1，五欄一起帶。回 (成功, 後台現在的那筆)。"""
        j = self.call('/activityEdit', {
            '_id': str(act['_id']), 'format_start': start_s, 'format_end': end_s,
            'status': '1', 'long': str(act.get('long') or 0), 'remark': act.get('remark') or '',
        }, form=True)
        if int(j.get('code', -1)) != 0:
            return False, j
        cur = self.get_act(act['_id'])       # 後台說成功不算數，回查才算
        if not cur:
            return False, {'error': '改完回查不到這筆'}
        ok = fmt(cur.get('start_at')) == start_s and fmt(cur.get('end_at')) == end_s
        return ok, cur

    def act_map(self):
        if not self.gateway:
            raise RuntimeError('job 裡沒有 gateway_url，不能查 logic')
        st, text, _ = http(self.gateway + '/pull-act-map', {})
        j = as_json(text)
        if j is None:
            raise RuntimeError('gateway 回的不是 JSON：%s' % text[:120])
        return j


def pick(job, act_id):
    acts = job.get('acts') or []
    if not act_id:
        return acts
    hit = [a for a in acts if str(a['_id']) == str(act_id)]
    if not hit:
        raise SystemExit('job 裡沒有這個活動：%s' % act_id)
    return hit


def cmd_status(be, acts):
    out = []
    for a in acts:
        cur = be.get_act(a['_id'])
        out.append({'_id': a['_id'], 'found': bool(cur),
                    'status': (cur or {}).get('status'),
                    'now_start': fmt(cur['start_at']) if cur else None,
                    'now_end': fmt(cur['end_at']) if cur else None,
                    'orig_start': a.get('format_start'), 'orig_end': a.get('format_end'),
                    'restored': bool(cur) and fmt(cur['start_at']) == a.get('format_start') and fmt(cur['end_at']) == a.get('format_end')})
    return {'acts': out}


def cmd_shift(be, acts, before, after):
    now_ts = int(datetime.now(TZ).timestamp())
    out = []
    for a in acts:
        s, e = fmt(now_ts - before * 60), fmt(now_ts + after * 60)
        cur = be.get_act(a['_id'])
        if not cur:
            out.append({'_id': a['_id'], 'ok': False, 'error': '後台找不到這筆'})
            continue
        ok, res = be.edit_time(cur, s, e)
        out.append({'_id': a['_id'], 'ok': ok, 'start': s, 'end': e,
                    'error': None if ok else str(res)[:200]})
    return {'acts': out}


def cmd_restore(be, acts):
    """把時間改回原始排程。

    每筆多回一個 settled：True 代表「這筆不用再管了」——時間已經對了，
    或那個活動根本不在後台（被刪了，沒有時間可以還原）。掃尾用它判斷還要不要重試。
    """
    out = []
    for a in acts:
        s, e = a.get('format_start'), a.get('format_end')
        if not (s and e):
            out.append({'_id': a['_id'], 'ok': False, 'settled': False, 'error': 'job 裡沒有原始時間'})
            continue
        try:
            cur = be.get_act(a['_id'])
        except Exception as ex:  # noqa: BLE001  連不上就是還沒結案，等下次重試
            out.append({'_id': a['_id'], 'ok': False, 'settled': False, 'error': '查不到：%s' % ex})
            continue
        if not cur:
            out.append({'_id': a['_id'], 'ok': False, 'settled': True, 'error': '後台已經沒有這筆活動（被刪了），沒有時間需要還原'})
            continue
        if fmt(cur['start_at']) == s and fmt(cur['end_at']) == e:
            out.append({'_id': a['_id'], 'ok': True, 'settled': True, 'note': '本來就是原始時間'})
            continue
        try:
            ok, res = be.edit_time(cur, s, e)
        except Exception as ex:  # noqa: BLE001
            out.append({'_id': a['_id'], 'ok': False, 'settled': False, 'error': '改不動：%s' % ex})
            continue
        out.append({'_id': a['_id'], 'ok': ok, 'settled': ok, 'start': s, 'end': e,
                    'error': None if ok else str(res)[:200]})
    return {'acts': out, 'settled': all(o.get('settled') for o in out) if out else True}


def cmd_actmap(be, acts):
    m = be.act_map()
    want = {str(a['_id']) for a in acts}
    hits = []
    for sid, types in (m or {}).items():
        for ty, ids in (types or {}).items():
            for aid, v in (ids or {}).items():
                if str(aid) in want:
                    hits.append({'_id': aid, 'sid': sid, 'type': ty,
                                 'FuncStartAt': v.get('FuncStartAt'), 'FuncEndAt': v.get('FuncEndAt')})
    found = {h['_id'] for h in hits}
    return {'hits': hits, 'missing': sorted(want - found)}


def main():
    ap = argparse.ArgumentParser(description='驗證活動時用的後台小工具')
    ap.add_argument('job', help='n8n 產的 job json（run-activity-verify.sh 會放在 verify/state/）')
    ap.add_argument('cmd', choices=['status', 'shift', 'restore', 'actmap'])
    ap.add_argument('--id', default='', help='只對某一個活動做；不給就是全部')
    ap.add_argument('--before', type=int, default=5, help='shift：開始時間設成幾分鐘前（預設 5）')
    ap.add_argument('--after', type=int, default=30, help='shift：結束時間設成幾分鐘後（預設 30）')
    args = ap.parse_args()
    job = json.load(open(args.job, encoding='utf-8'))
    be = Backend(job)
    acts = pick(job, args.id)
    try:
        if args.cmd == 'status':
            res = cmd_status(be, acts)
        elif args.cmd == 'shift':
            res = cmd_shift(be, acts, args.before, args.after)
        elif args.cmd == 'restore':
            res = cmd_restore(be, acts)
        else:
            res = cmd_actmap(be, acts)
    except Exception as e:  # noqa: BLE001
        print(json.dumps({'error': str(e)}, ensure_ascii=False))
        return 1
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
