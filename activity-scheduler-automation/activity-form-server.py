#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""activity-form-server.py — 共服活動排程表單的小後台。

它做兩件事：
  1. 把網頁（index.html）送給瀏覽器。
  2. 幫網頁存資料、讀資料。資料放在同一個資料夾的 data.db，那是 SQLite 資料庫，就是一個檔。

只用 Python 內建的東西，機器上不用裝任何套件。Python 3.8 以上。

怎麼跑：
    python3 activity-form-server.py --dir /data/activity-form --port 8890
      --dir   放 index.html 和 data.db 的資料夾。data.db 不存在會自動建。
      --port  開哪個埠。
      --host  預設 0.0.0.0，同網段都能連。只想自己測就填 127.0.0.1。

資料怎麼存：
  每一個活動存成一筆。設定頁（配套矩陣、跨服分組表）整包存成一筆。
  每一筆有一個「版本號」，改一次加 1。兩個人同時改同一筆時，靠這個號碼擋住後面那個人。
  另外有一個全域的「流水號」seq，整個資料庫每寫一次加 1。網頁靠它問「我上次看到之後，有哪些筆變了」。

  表：
    docs     現在這一份。欄位：kind（act 或 settings）、key（哪一筆）、version（版本號）、seq（流水號）、
             json（內容）、deleted（1 = 已刪）、updated_at、updated_by（誰改的）。
    history  每寫一次留一份，可以回頭查誰在幾點改成什麼。
    meta     只放 seq。

網頁會打的幾支 API。都用 JSON。

  網頁一開，先拿全部：
    GET /api/all
    回：{"seq": 34, "docs": [ {"kind":"act","key":"…","version":2,"data":{…活動內容…}}, … ]}
    seq 是「後台現在寫到第幾號」。docs 是所有還沒被刪的活動和設定。

  之後每 3 秒問一次「有什麼變了」：
    GET /api/changes?since=34
    回：{"seq": 36, "docs": [ …只有 seq 大於 34 的那幾筆，被刪的也會列，deleted 是 true… ]}
    網頁拿到後把畫面上那幾筆換成新的，然後記住 36，下次問 since=36。

  改了一個活動，存上去：
    PUT /api/doc/act/<那筆的 key>
    送：{"base": 2, "data": {…活動內容…}, "by": "小明"}
    base 是「我手上這筆是第幾版」。
    後台如果也是第 2 版：存進去，變第 3 版，回 {"version": 3, "seq": 37}。
    後台已經是第 3 版（別人先存了）：不存，回 409，並附上後台那一筆，網頁換成那筆並提示。

  刪一個活動：
    DELETE /api/doc/act/<key>
    送：{"base": 3, "by": "小明"}
    版本檢查跟上面一樣。刪掉不是真的清掉，是把 deleted 標成 1，history 還留著。

  設定頁存讀一樣，只是 kind 是 settings、key 固定是 main：
    PUT /api/doc/settings/main

  異動記錄（網頁的「記錄」頁用這支）：
    GET /api/history/recent?limit=100
    回：{"entries": [ {kind, key, version, deleted, updated_at, updated_by, data, prev, current_version, current_deleted}, … ]}
    最新的在前。data 是那一版的內容，prev 是同一筆的前一版（沒有就 null），current_version 是那筆現在的版本，
    網頁拿 data 和 prev 比對顯示「改了什麼」，拿 current_version 判斷這一步是不是最新、能不能撤銷。

  查單筆歷史（給工程用）：
    GET /api/history?kind=act&key=<key>          列最近 50 版，不含內容
    GET /api/history?kind=act&key=<key>&version=2  拿第 2 版的內容

  網頁本身：
    GET /            送 index.html
    GET /其他檔名     只能拿 --dir 底下的檔。路徑裡有 .. 或指到 data.db 一律回 404。

  送到後台（要啟動時給 --n8n-url 才會開；後台網址和帳密都放在 n8n，不經過這台）：
    GET  /api/targets
    回：{"targets": [ {"code":"local","name":"本地 8088","allow_verify":true,"is_prod":false}, … ]}
    這份清單是跟 n8n 要的（快取 60 秒）。n8n 沒設定或連不到就回 {"targets": [], "error": "…"}。

    POST /api/dispatch
    送：{"target":"local", "acts":[ …活動 JSON 陣列，就是匯出的那份… ],
         "options":{"online":true,"verify":true}, "by":"小明"}
    這裡建一筆「送出」記錄，把活動轉給 n8n，回 {"job_id": "20260910-153000-ab12cd", "status":"running"}。
    n8n 連不通就回 502，那筆記錄會是 failed。
    正式機的 target 不准 verify，會直接回 400。

    POST /api/job/<job_id>      ← 這支是給 n8n 回報用的，不是給網頁
    要帶 header X-Job-Token，值是建立那筆時發的一次性 token（只有 n8n 收得到），不對就 403。
    送：{"status":"running|done|failed", "result":{…}, "event":{…}, "restored":[活動ID,…]}
    result 整包覆蓋、event 會附加到 result.events 後面。
    restored 是掃尾回報「這幾筆的時間已經改回原本排程了」，收到就把記錄裡的紅字消掉；
    全部補好而且沒有別的失敗時，狀態會從「要處理」變回「完成」。

    GET  /api/jobs?limit=50     列出最近的送出記錄（不含 token）
    GET  /api/running?target=x  現在還有沒有在跑的（同一個後台一次只准跑一筆；超過 5 分鐘沒回報就自動收掉）
    POST /api/job/<job_id>/cancel  使用者按「不等了」，把那筆收掉（n8n 那頭停不掉，這只是不再等它）
    GET  /api/job/<job_id>      單筆（不含 token）

  從試算表匯入（要啟動時給 --sheet-dir 或 --sheet-google 才會開）：
    GET  /api/sheet/sources
    回：{"sources": [ {"id":"v1","name":"…","desc":"…"}, … ]}   只回代號和名稱，不回檔案路徑。
    POST /api/sheet/import
    送：{"source":"v1"}
    用同目錄 gen-activity-import.py 的轉換邏輯把試算表轉成活動 JSON，
    回：{"acts":[…], "skipped":["…"], "issues":["…"], "source":"…"}。
    只讀不寫：結果交給網頁預覽，使用者按「匯入」才會進表單、再照一般流程存檔。
    來源只能是清單上的代號，不接受路徑；sources.json 裡的路徑也不能跑出 --sheet-dir。

沒有登入、沒有 HTTPS。同一個網段的人都能開、都能改。
"""
import argparse
import json
import os
import secrets
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

TZ = timezone(timedelta(hours=8))
MAX_BODY = 8 * 1024 * 1024
KINDS = ('act', 'settings')
STATIC_EXT = {'.html': 'text/html; charset=utf-8', '.js': 'application/javascript; charset=utf-8',
              '.css': 'text/css; charset=utf-8', '.json': 'application/json; charset=utf-8',
              '.png': 'image/png', '.ico': 'image/x-icon', '.svg': 'image/svg+xml', '.txt': 'text/plain; charset=utf-8'}
LOCK = threading.Lock()
ROOT = ''
DB_PATH = ''
N8N_URL = ''            # n8n webhook 的前綴，例如 https://n8n.example.com/webhook
N8N_TOKEN = ''          # 打 n8n 時放在 X-Form-Token
PUBLIC_URL = ''         # 這台對 n8n 而言的網址；沒給就從請求的 Host 推
JOB_STATUS = ('queued', 'running', 'done', 'failed')
TARGETS_TTL = 60
TARGETS_CACHE = {'at': 0.0, 'data': None}
SHEET_DIR = ''          # 本地試算表 CSV 的資料夾（內含 sources.json）；demo 用 demo-repo/sheet
SHEET_GOOGLE = False    # 是否提供「線上 Google 試算表」這個來源
IMPORTER = None         # gen-activity-import.py 載入後的模組（用到才載入）


# ---------- 從試算表匯入（呼叫 gen-activity-import.py 的轉換邏輯）----------
def importer():
    """載入同目錄的 gen-activity-import.py（檔名有連字號，不能直接 import）。"""
    global IMPORTER
    if IMPORTER is None:
        import importlib.util
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gen-activity-import.py')
        if not os.path.isfile(path):
            raise RuntimeError('找不到 %s，要和 activity-form-server.py 放在同一個資料夾' % path)
        spec = importlib.util.spec_from_file_location('gen_activity_import', path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        IMPORTER = mod
    return IMPORTER


def sheet_sources():
    """可選的試算表來源。只回 id、名稱、說明，不回路徑。"""
    out = []
    if SHEET_GOOGLE:
        out.append({'id': 'google', 'name': '線上 Google 試算表', 'desc': '依 gen-activity-import.py 的 SHEET_ID 線上抓'})
    if SHEET_DIR:
        try:
            with open(os.path.join(SHEET_DIR, 'sources.json'), encoding='utf-8') as f:
                for s in json.load(f):
                    out.append({'id': str(s['id']), 'name': s.get('name', s['id']), 'desc': s.get('desc', ''),
                                '_schedule': s['schedule'], '_map': s['map']})
        except (OSError, ValueError, KeyError) as e:
            print('%s 讀不到 %s/sources.json：%s' % (now(), SHEET_DIR, e))
    return out


def sheet_file(rel):
    """sources.json 裡寫的相對路徑 → 實際路徑；不准跑出 SHEET_DIR。"""
    full = os.path.realpath(os.path.join(SHEET_DIR, rel))
    if not full.startswith(os.path.realpath(SHEET_DIR) + os.sep) or not os.path.isfile(full):
        raise RuntimeError('來源檔不存在或不在試算表資料夾內：%s' % rel)
    return full


def sheet_import(src_id):
    """把一個試算表來源轉成活動 JSON 陣列。回 {acts, skipped, issues, source}。不寫任何東西。"""
    src = next((s for s in sheet_sources() if s['id'] == src_id), None)
    if not src:
        raise ValueError('沒有這個來源：%s' % src_id)
    mod = importer()
    if src_id == 'google':
        if mod.SHEET_ID.startswith('YOUR_'):
            raise ValueError('gen-activity-import.py 的 SHEET_ID 還是佔位值，先填入自己的試算表 ID 與分頁 gid')
        sched, _ = mod.load_csv(None, mod.SCHEDULE_GID, '共服活動排程')
        mp, _ = mod.load_csv(None, mod.MAP_GID, '功能ID 對照')
    else:
        sched, _ = mod.load_csv(sheet_file(src['_schedule']), None, '共服活動排程')
        mp, _ = mod.load_csv(sheet_file(src['_map']), None, '功能ID 對照')
    # 不打 gateway：表單後台所在的機器通常沒有遊戲伺服器，直接用內建的 type 字典快照
    acts, skipped, issues = mod.parse_schedule(sched, mod.build_type_map(mp), mod.load_act_dict(False))
    clean = [{k: v for k, v in a.items() if k == '_id' or not k.startswith('_')} for a in acts]
    return {'acts': clean, 'skipped': skipped, 'issues': issues, 'source': src['name']}


def now():
    return datetime.now(TZ).strftime('%Y-%m-%d %H:%M:%S')


def db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as conn:
        conn.executescript('''
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS docs (
                kind TEXT NOT NULL, key TEXT NOT NULL, version INTEGER NOT NULL, seq INTEGER NOT NULL,
                json TEXT NOT NULL, deleted INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL, updated_by TEXT NOT NULL, PRIMARY KEY (kind, key));
            CREATE INDEX IF NOT EXISTS docs_seq ON docs(seq);
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, key TEXT NOT NULL, version INTEGER NOT NULL,
                json TEXT NOT NULL, deleted INTEGER NOT NULL, updated_at TEXT NOT NULL, updated_by TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS history_doc ON history(kind, key, version);
            CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v INTEGER NOT NULL);
            INSERT OR IGNORE INTO meta (k, v) VALUES ('seq', 0);
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, target TEXT NOT NULL, status TEXT NOT NULL,
                created_at TEXT NOT NULL, created_by TEXT NOT NULL, updated_at TEXT NOT NULL,
                options TEXT NOT NULL, request TEXT NOT NULL, result TEXT NOT NULL, token TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS jobs_created ON jobs(created_at);
        ''')


def row_to_doc(r, with_json=True):
    d = {'kind': r['kind'], 'key': r['key'], 'version': r['version'], 'seq': r['seq'], 'deleted': bool(r['deleted']),
         'updated_at': r['updated_at'], 'updated_by': r['updated_by']}
    if with_json:
        d['data'] = json.loads(r['json']) if r['json'] else None
    return d


def write_doc(kind, key, base, data, by, deleted=False):
    """版本檢查後寫入。回 (status, payload)。"""
    with LOCK, db() as conn:
        cur = conn.execute('SELECT * FROM docs WHERE kind=? AND key=?', (kind, key)).fetchone()
        current = cur['version'] if cur else 0
        if current != int(base or 0):
            return 409, {'error': 'conflict', 'doc': row_to_doc(cur) if cur else None}
        seq = conn.execute("SELECT v FROM meta WHERE k='seq'").fetchone()['v'] + 1
        conn.execute("UPDATE meta SET v=? WHERE k='seq'", (seq,))
        version = current + 1
        js = json.dumps(data, ensure_ascii=False, separators=(',', ':')) if not deleted else (cur['json'] if cur else '{}')
        ts = now()
        conn.execute('INSERT OR REPLACE INTO docs (kind, key, version, seq, json, deleted, updated_at, updated_by) VALUES (?,?,?,?,?,?,?,?)',
                     (kind, key, version, seq, js, 1 if deleted else 0, ts, by))
        conn.execute('INSERT INTO history (kind, key, version, json, deleted, updated_at, updated_by) VALUES (?,?,?,?,?,?,?)',
                     (kind, key, version, js, 1 if deleted else 0, ts, by))
        return 200, {'version': version, 'seq': seq, 'updated_at': ts}


# ---------- 送到後台（n8n）----------
def n8n_call(path, payload=None, timeout=20):
    """打 n8n 的 webhook。payload 是 None 就是 GET。回 (狀態碼, body 字串)，連不到就丟例外。"""
    url = N8N_URL.rstrip('/') + '/' + path.lstrip('/')
    data = json.dumps(payload, ensure_ascii=False).encode('utf-8') if payload is not None else None
    req = urllib.request.Request(url, data=data, method='POST' if data else 'GET')
    if data:
        req.add_header('Content-Type', 'application/json; charset=utf-8')
    if N8N_TOKEN:
        req.add_header('X-Form-Token', N8N_TOKEN)
    # n8n 前面常擋一層 Cloudflare，它看到 Python 預設的 User-Agent 會直接回
    # 403 "error code: 1010"（瀏覽器簽名封鎖）。換成自己的名字就過得去。
    req.add_header('User-Agent', 'activity-form-server/1.0')
    req.add_header('ngrok-skip-browser-warning', 'true')   # n8n 若也掛在 ngrok 後面
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:  # 4xx／5xx 也要看得到 body
        return e.code, e.read().decode('utf-8', 'replace')


def fetch_targets(force=False):
    """跟 n8n 要「可以送去哪些後台」的清單。回 (list, 錯誤字串)。只回代號和名字，網址帳密留在 n8n。"""
    if not N8N_URL:
        return [], '這台沒有設定 n8n：啟動時要加 --n8n-url'
    if not force and TARGETS_CACHE['data'] is not None and time.time() - TARGETS_CACHE['at'] < TARGETS_TTL:
        return TARGETS_CACHE['data'], None
    try:
        status, body = n8n_call('act-targets')
    except Exception as e:  # noqa: BLE001
        return [], '連不到 n8n：%s' % e
    if status != 200:
        return [], 'n8n 回 %d：%s' % (status, body[:200])
    try:
        j = json.loads(body)
    except Exception as e:  # noqa: BLE001
        return [], 'n8n 回的不是 JSON：%s' % e
    raw = j.get('targets') if isinstance(j, dict) else j
    if not isinstance(raw, list):
        return [], 'n8n 回的格式不對，要 {"targets": [...]}'
    out = []
    for t in raw:
        if not isinstance(t, dict) or not t.get('code'):
            continue
        out.append({'code': str(t['code']), 'name': str(t.get('name') or t['code']),
                    'allow_verify': bool(t.get('allow_verify')), 'is_prod': bool(t.get('is_prod'))})
    TARGETS_CACHE['at'], TARGETS_CACHE['data'] = time.time(), out
    return out, None


STALE_MIN = 5           # 超過這麼久沒回報就當 n8n 那邊斷了：自動收掉，不再擋住新的送出


def running_job(target=None):
    """回還在跑的那一筆（可指定 target）。順手把太久沒回報的標成失敗。"""
    with LOCK, db() as conn:
        rows = conn.execute("SELECT * FROM jobs WHERE status IN ('queued','running') ORDER BY created_at DESC").fetchall()
        now_dt = datetime.now(TZ)
        for r in rows:
            try:
                upd = datetime.strptime(r['updated_at'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=TZ)
            except ValueError:
                upd = now_dt
            if (now_dt - upd).total_seconds() > STALE_MIN * 60:
                cur = json.loads(r['result'] or '{}')
                cur.setdefault('events', []).append(
                    {'stage': 'flow', 'ok': False, 'at': now(),
                     'msg': '超過 %d 分鐘沒有回報，當成斷掉了（n8n 那邊出錯，或回寫不到這台）' % STALE_MIN})
                conn.execute('UPDATE jobs SET status=?, result=?, updated_at=? WHERE id=?',
                             ('failed', json.dumps(cur, ensure_ascii=False), now(), r['id']))
                continue
            if json.loads(r['request'] or '{}').get('parent'):
                continue                          # 批次自己那筆不算，看整包那筆就好
            if target is None or r['target'] == target:
                return {'id': r['id'], 'target': r['target'], 'created_at': r['created_at'],
                        'created_by': r['created_by'], 'status': r['status']}
    return None


BATCH_ACTS = 5          # 一批最多幾個活動
BATCH_FUNCS = 25        # 一批的活動內容總數上限（有些活動一個就有 11 筆內容）
BATCH_WAIT_SEC = 60     # 一批正常幾秒內就跑完；超過這麼久還沒結束，當成這批沒跑成
BATCH_RETRY = 2         # 一批沒跑成時再試幾次
RETRY_COOLDOWN_SEC = 20 # 重試前等多久（有開限流時改成等整個限流視窗過去）
# 限流，預設關。只有 n8n 經過有流量上限的通道回連這台時才需要（本地測試用的 ngrok 免費方案：
# 75 秒內約 120 個請求之後，後面的在通道那端被直接擋掉，連 n8n 的回報也擋，看起來像「突然沒聲音」）。
# 正式環境 n8n 直接連後台，不必開。開法：--rate-limit 90；try-local.sh 接真 n8n 時會自動帶。
RATE_WINDOW_SEC = 75
RATE_MAX_REQ = 0        # 每個視窗最多估計送出幾個請求；0 = 不限流


def chunk_acts(acts):
    """切批：每批是一次 n8n 執行。批小，單次執行短、進度看得到、出錯只要重跑那一批。"""
    out, cur, funcs = [], [], 0
    for a in acts:
        n = len(a.get('act_func') or []) or 1
        if cur and (len(cur) >= BATCH_ACTS or funcs + n > BATCH_FUNCS):
            out.append(cur); cur, funcs = [], 0
        cur.append(a); funcs += n
    if cur:
        out.append(cur)
    return out


def batch_cost(group):
    """這一批大概會打幾個請求：每個活動 1 次建立 + N 次內容 + 1 次回查 + 1 次上線，加上固定開銷。"""
    funcs = sum(len(a.get('act_func') or []) or 1 for a in group)
    return funcs + len(group) * 3 + 8


def job_status(jid):
    with db() as conn:
        r = conn.execute('SELECT status, result FROM jobs WHERE id=?', (jid,)).fetchone()
    return (r['status'], json.loads(r['result'] or '{}')) if r else (None, {})


def _counts(acts):
    cnt = {}
    for a in acts:
        k = a.get('state') or 'failed'
        cnt[k] = cnt.get(k, 0) + 1
    return cnt


def _fmt_counts(cnt):
    return '、'.join('%s %d' % (k, v) for k, v in cnt.items())


def run_batches(parent, target, target_name, acts, options, by, callback_base):
    """背景把每一批依序送給 n8n，等它跑完再送下一批，結果併回 parent 這筆。"""
    groups = chunk_acts(acts)
    n = len(groups)
    merged = {'acts': [], 'summary': {}}
    sent = []                                    # 滑動視窗：[(送出時間, 估計請求數)]
    set_job(parent, 'running', event={'stage': 'dispatch', 'ok': True, 'pct': 5,
                                      'msg': '%d 筆分成 %d 批送（每批一次 n8n 執行，進度與重試以批為單位）' % (len(acts), n)})

    def stopped():
        st, _ = job_status(parent)
        return st != 'running'

    def finish(extra_msg=''):
        """收尾：送出的每一筆都要有交代。沒回報的（重試也救不回來）明確列成失敗，不能當成功。"""
        have = {str(x.get('_id')) for x in merged['acts']}
        lost = [x for x in acts if str(x.get('_id')) not in have]
        for x in lost:
            merged['acts'].append({'_id': x.get('_id'), 'state': 'failed',
                                   'msg': '這筆所在的批次一直沒有回報（重試 %d 次仍失敗），後台應該沒有這筆，請再送一次' % BATCH_RETRY})
        cnt = _counts(merged['acts'])
        # 驗證後時間沒改回去的也要人處理：整包標 failed（網頁顯示「要處理」），掃尾補好後 set_job 會改回 done
        nr = sum(1 for x in merged['acts'] if isinstance(x.get('verify'), dict) and x['verify'].get('time_restored') is False)
        merged['summary'] = dict(cnt, total=len(acts), batches=n, lost=len(lost), not_restored=nr)
        bad = cnt.get('failed', 0) + nr
        set_job(parent, 'failed' if bad else 'done', result=merged,
                event={'stage': 'done', 'ok': not bad,
                       'msg': (extra_msg + '；' if extra_msg else '') + '全部跑完：' + _fmt_counts(cnt)})

    def wait_quota(cost, i):
        """最近一段時間送出的量加上這批會超過上限，就等最舊那批滑出視窗。回 False 表示使用者按了中斷。"""
        if RATE_MAX_REQ <= 0:
            return True
        told = False
        while True:
            now_t = time.time()
            sent[:] = [(t, c) for t, c in sent if now_t - t < RATE_WINDOW_SEC]
            if not sent or sum(c for _, c in sent) + cost <= RATE_MAX_REQ:
                return True
            wait = int(RATE_WINDOW_SEC - (now_t - sent[0][0])) + 1
            if not told:
                set_job(parent, 'running', event={
                    'stage': 'import', 'ok': True, 'pct': 5 + int(90 * (i - 1) / n),
                    'msg': '第 %d/%d 批：限流中，約 %d 秒後送（通道有流量上限，太快會被掐斷）' % (i, n, wait)})
                told = True
            if stopped():
                return False
            time.sleep(min(wait, 5))

    for i, g in enumerate(groups, 1):
        cost = batch_cost(g)
        for attempt in range(BATCH_RETRY + 1):
            if stopped() or not wait_quota(cost, i):
                set_job(parent, None, event={'stage': 'flow', 'ok': False, 'msg': '已停止，第 %d 批之後沒有送' % i})
                return
            jid, token = create_job(target, options,
                                    {'acts': g, 'target_name': target_name, 'parent': parent,
                                     'batch': {'i': i, 'n': n}}, by)
            payload = {'job_id': jid, 'target': target, 'acts': g, 'options': options, 'by': by,
                       'callback': '%s/api/job/%s' % (callback_base, jid), 'callback_token': token}
            try:
                code, text = n8n_call('act-import', payload)
                if code >= 300:
                    raise RuntimeError('n8n 回 %d：%s' % (code, text[:150]))
            except Exception as e:  # noqa: BLE001
                set_job(jid, 'failed', event={'stage': 'dispatch', 'ok': False, 'msg': str(e)})
                finish('第 %d/%d 批送不出去：%s' % (i, n, e))
                return
            sent.append((time.time(), cost))

            deadline = time.time() + BATCH_WAIT_SEC
            sst, sres = 'running', {}
            while time.time() < deadline:
                time.sleep(2)
                sst, sres = job_status(jid)
                if sst in ('done', 'failed'):
                    break
            if sst not in ('done', 'failed'):     # 逾時就是失敗，不能留在「進行中」然後被跳過
                sst = 'failed'
                set_job(jid, 'failed', event={'stage': 'flow', 'ok': False,
                                              'msg': '%d 秒沒有跑完（n8n 沒有回報：執行出錯，或回寫打不到這台）' % BATCH_WAIT_SEC})
            got = sres.get('acts') or []

            if sst == 'failed' and not got and attempt < BATCH_RETRY:
                cool = RATE_WINDOW_SEC if RATE_MAX_REQ > 0 else RETRY_COOLDOWN_SEC
                set_job(parent, 'running', event={
                    'stage': 'import', 'ok': False, 'pct': 5 + int(90 * (i - 1) / n),
                    'msg': '第 %d/%d 批沒有回報，等 %d 秒後重試（第 %d 次）' % (i, n, cool, attempt + 1)})
                for _ in range(max(1, cool // 5)):
                    if stopped():
                        break
                    time.sleep(5)
                sent.clear()                      # 有限流時，視窗已經整個過去了
                continue

            have = {str(x.get('_id')) for x in merged['acts']}
            for x in got:
                if str(x.get('_id')) not in have:
                    merged['acts'].append(x)
                    have.add(str(x.get('_id')))
            cnt = _counts(merged['acts'])
            merged['summary'] = dict(cnt, total=len(acts), batches=n, batches_done=i)
            set_job(parent, 'running', result=merged, event={
                'stage': 'import', 'ok': sst != 'failed', 'pct': 5 + int(90 * i / n),
                'msg': '第 %d/%d 批%s（累計 %s）' % (i, n, '完成' if sst == 'done' else '沒跑完', _fmt_counts(cnt))})
            break

    finish()


def job_to_dict(r, with_result=True):
    req = json.loads(r['request'] or '{}')
    d = {'id': r['id'], 'target': r['target'], 'target_name': req.get('target_name') or r['target'],
         'status': r['status'], 'created_at': r['created_at'], 'created_by': r['created_by'],
         'updated_at': r['updated_at'], 'options': json.loads(r['options'] or '{}'),
         'count': len(req.get('acts') or []), 'batch': req.get('batch')}
    if with_result:
        d['result'] = json.loads(r['result'] or '{}')
    return d


def create_job(target, options, request, by):
    """建一筆送出記錄。回 (job_id, token)。"""
    jid = datetime.now(TZ).strftime('%Y%m%d-%H%M%S') + '-' + secrets.token_hex(3)
    token = secrets.token_urlsafe(24)
    ts = now()
    with LOCK, db() as conn:
        conn.execute('INSERT INTO jobs (id, target, status, created_at, created_by, updated_at, options, request, result, token) '
                     'VALUES (?,?,?,?,?,?,?,?,?,?)',
                     (jid, target, 'queued', ts, by, ts,
                      json.dumps(options, ensure_ascii=False), json.dumps(request, ensure_ascii=False), '{}', token))
    return jid, token


def apply_restored(cur, ids):
    """掃尾回報「這幾筆的時間已經改回去了」，把記錄裡的紅字消掉。回 (這次消掉幾筆, 還剩幾筆沒還原)。"""
    want = {str(i) for i in (ids or [])}
    fixed = 0
    for a in cur.get('acts') or []:
        v = a.get('verify')
        if str(a.get('_id')) in want and isinstance(v, dict) and v.get('time_restored') is False:
            v['time_restored'] = True
            v['restored_at'] = now()
            v.pop('restore_error', None)
            fixed += 1
    left = sum(1 for a in (cur.get('acts') or [])
               if isinstance(a.get('verify'), dict) and a['verify'].get('time_restored') is False)
    if isinstance(cur.get('summary'), dict):
        cur['summary']['not_restored'] = left
    return fixed, left


def set_job(jid, status=None, result=None, event=None, restored=None):
    """改一筆送出記錄。result 整包覆蓋，event 附加到 result.events，
    restored 是掃尾回報「時間已經改回去」的活動 ID 清單。回 True/False（有沒有這筆）。"""
    with LOCK, db() as conn:
        r = conn.execute('SELECT * FROM jobs WHERE id=?', (jid,)).fetchone()
        if not r:
            return False
        cur = json.loads(r['result'] or '{}')
        if isinstance(result, dict):
            events = cur.get('events') or []
            cur = dict(result)
            if 'events' not in cur:
                cur['events'] = events
        st = status if status in JOB_STATUS else r['status']
        if restored:
            fixed, left = apply_restored(cur, restored)
            if fixed:
                cur.setdefault('events', []).append(
                    {'stage': 'restore', 'ok': True, 'at': now(),
                     'msg': '時間已經改回原本排程（%d 筆）%s' % (fixed, '' if not left else '，還有 %d 筆沒好' % left)})
            # 只是「時間沒還原」才被標成要處理的話，補好就恢復成完成
            if not left and st == 'failed' and not any(a.get('state') == 'failed' for a in (cur.get('acts') or [])):
                st = 'done'
        if isinstance(event, dict):
            ev = dict(event)
            ev.setdefault('at', now())
            cur.setdefault('events', []).append(ev)
        conn.execute('UPDATE jobs SET status=?, result=?, updated_at=? WHERE id=?',
                     (st, json.dumps(cur, ensure_ascii=False), now(), jid))
    return True


class Handler(BaseHTTPRequestHandler):
    server_version = 'activity-form/1.0'

    # ---- 回應工具 ----
    def send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        n = int(self.headers.get('Content-Length') or 0)
        if n > MAX_BODY:
            raise ValueError('body too large')
        raw = self.rfile.read(n) if n else b''
        return json.loads(raw.decode('utf-8')) if raw else {}

    def log_message(self, fmt, *args):  # 只印到 stdout，systemd 會收進 journal
        sys.stdout.write('%s %s %s\n' % (now(), self.address_string(), fmt % args))
        sys.stdout.flush()

    # ---- 路由 ----
    def do_GET(self):
        u = urlparse(self.path)
        if u.path == '/api/all':
            with db() as conn:
                rows = conn.execute('SELECT * FROM docs WHERE deleted=0 ORDER BY seq').fetchall()
                seq = conn.execute("SELECT v FROM meta WHERE k='seq'").fetchone()['v']
            return self.send_json(200, {'seq': seq, 'docs': [row_to_doc(r) for r in rows]})
        if u.path == '/api/changes':
            since = int((parse_qs(u.query).get('since') or ['0'])[0] or 0)
            with db() as conn:
                rows = conn.execute('SELECT * FROM docs WHERE seq>? ORDER BY seq', (since,)).fetchall()
                seq = conn.execute("SELECT v FROM meta WHERE k='seq'").fetchone()['v']
            return self.send_json(200, {'seq': seq, 'docs': [row_to_doc(r) for r in rows]})
        if u.path == '/api/history/recent':
            limit = min(int((parse_qs(u.query).get('limit') or ['100'])[0] or 100), 500)
            with db() as conn:
                rows = conn.execute('SELECT * FROM history ORDER BY id DESC LIMIT ?', (limit,)).fetchall()
                entries = []
                for r in rows:
                    prev = conn.execute('SELECT json FROM history WHERE kind=? AND key=? AND version=?',
                                        (r['kind'], r['key'], r['version'] - 1)).fetchone()
                    cur = conn.execute('SELECT version, deleted FROM docs WHERE kind=? AND key=?', (r['kind'], r['key'])).fetchone()
                    entries.append({
                        'id': r['id'], 'kind': r['kind'], 'key': r['key'], 'version': r['version'], 'deleted': bool(r['deleted']),
                        'updated_at': r['updated_at'], 'updated_by': r['updated_by'],
                        'data': json.loads(r['json']) if r['json'] else None,
                        'prev': json.loads(prev['json']) if prev and prev['json'] else None,
                        'current_version': cur['version'] if cur else None,
                        'current_deleted': bool(cur['deleted']) if cur else True,
                    })
            return self.send_json(200, {'entries': entries})
        if u.path == '/api/history':
            q = parse_qs(u.query)
            kind, key = (q.get('kind') or [''])[0], (q.get('key') or [''])[0]
            ver = (q.get('version') or [''])[0]
            with db() as conn:
                if ver:
                    r = conn.execute('SELECT * FROM history WHERE kind=? AND key=? AND version=?', (kind, key, int(ver))).fetchone()
                    return self.send_json(200 if r else 404, {'kind': kind, 'key': key, 'version': int(ver), 'data': json.loads(r['json']) if r else None,
                                                              'updated_at': r['updated_at'] if r else None, 'updated_by': r['updated_by'] if r else None})
                rows = conn.execute('SELECT kind, key, version, deleted, updated_at, updated_by, length(json) AS bytes FROM history '
                                    'WHERE kind=? AND key=? ORDER BY version DESC LIMIT 50', (kind, key)).fetchall()
            return self.send_json(200, {'kind': kind, 'key': key, 'versions': [dict(r) for r in rows]})
        if u.path == '/api/targets':
            targets, err = fetch_targets(force=(parse_qs(u.query).get('force') or [''])[0] == '1')
            return self.send_json(200, {'targets': targets, 'error': err})
        if u.path == '/api/sheet/sources':
            return self.send_json(200, {'sources': [{k: v for k, v in s.items() if not k.startswith('_')} for s in sheet_sources()]})
        if u.path == '/api/running':
            return self.send_json(200, {'running': running_job((parse_qs(u.query).get('target') or [None])[0])})
        if u.path == '/api/jobs':
            running_job()          # 順手把停太久的收掉，網頁輪詢時就會自己清乾淨
            limit = min(int((parse_qs(u.query).get('limit') or ['50'])[0] or 50), 200)
            with db() as conn:
                rows = conn.execute('SELECT * FROM jobs ORDER BY created_at DESC, rowid DESC LIMIT ?', (limit * 4,)).fetchall()
            # 每一批自己那筆（有 parent）不列出來，使用者只要看整包那筆
            jobs = [job_to_dict(r) for r in rows if not json.loads(r['request'] or '{}').get('parent')]
            return self.send_json(200, {'jobs': jobs[:limit]})
        if u.path.startswith('/api/job/'):
            jid = unquote(u.path[len('/api/job/'):])
            with db() as conn:
                r = conn.execute('SELECT * FROM jobs WHERE id=?', (jid,)).fetchone()
            return self.send_json(200 if r else 404, job_to_dict(r) if r else {'error': 'not found'})
        if u.path.startswith('/api/'):
            return self.send_json(404, {'error': 'not found'})
        return self.serve_static(u.path)

    def do_POST(self):
        u = urlparse(self.path)
        if u.path == '/api/dispatch':
            return self.dispatch()
        if u.path == '/api/sheet/import':
            return self.sheet_import()
        if u.path.startswith('/api/job/') and u.path.endswith('/cancel'):
            return self.cancel_job(unquote(u.path[len('/api/job/'):-len('/cancel')]))
        if u.path.startswith('/api/job/'):
            return self.job_callback(unquote(u.path[len('/api/job/'):]))
        return self.send_json(404, {'error': 'not found'})

    def sheet_import(self):
        """POST /api/sheet/import {"source": "v1"} → 回轉好的活動 JSON 給網頁預覽。只讀試算表，不寫資料庫。"""
        try:
            src = str(self.read_json().get('source') or '')
        except ValueError as e:
            return self.send_json(400, {'error': 'bad json: %s' % e})
        try:
            res = sheet_import(src)
        except ValueError as e:
            return self.send_json(400, {'error': str(e)})
        except Exception as e:  # noqa: BLE001  轉換或連線失敗：回訊息給網頁，不讓服務掛掉
            return self.send_json(502, {'error': '轉換失敗：%s' % e})
        print('%s 試算表匯入預覽：%s，%d 個活動、略過 %d、問題 %d' %
              (now(), res['source'], len(res['acts']), len(res['skipped']), len(res['issues'])))
        return self.send_json(200, res)

    def cancel_job(self, jid):
        """使用者按「不等了」。只是這邊不再等它，n8n 那頭停不掉——它要是後來跑完了還是會回寫進來。

        這支路徑刻意不開放給隧道（tunnel-proxy 只放行 /formapi/api/job/<id>），所以外面按不到。
        """
        try:
            body = self.read_json()
        except Exception:  # noqa: BLE001
            body = {}
        with db() as conn:
            r = conn.execute('SELECT status FROM jobs WHERE id=?', (jid,)).fetchone()
        if not r:
            return self.send_json(404, {'error': 'not found'})
        if r['status'] not in ('queued', 'running'):
            return self.send_json(400, {'error': '這筆已經結束了（%s）' % r['status']})
        who = str(body.get('by') or '')[:64] or '有人'
        set_job(jid, 'failed', event={'stage': 'flow', 'ok': False,
                                      'msg': '%s 按了中斷，不再等 n8n 回報（n8n 那邊如果還在跑，跑完仍會回寫進來）' % who})
        return self.send_json(200, {'ok': True})

    # ---- 送到後台 ----
    def public_base(self):
        """這台對 n8n 而言的網址。沒給 --public-url 就用請求的 Host（n8n 不同機時一定要給）。"""
        if PUBLIC_URL:
            return PUBLIC_URL.rstrip('/')
        return 'http://%s' % (self.headers.get('Host') or '127.0.0.1:8890')

    def dispatch(self):
        try:
            body = self.read_json()
        except Exception as e:  # noqa: BLE001
            return self.send_json(400, {'error': 'bad json: %s' % e})
        acts = body.get('acts')
        if not isinstance(acts, list) or not acts:
            return self.send_json(400, {'error': '沒有要送的活動'})
        if not all(isinstance(a, dict) and a.get('_id') for a in acts):
            return self.send_json(400, {'error': '每一筆活動都要有 _id'})
        if not N8N_URL:
            return self.send_json(503, {'error': '這台沒有設定 n8n：啟動時要加 --n8n-url'})
        target = str(body.get('target') or '')
        targets, err = fetch_targets()
        if err:
            return self.send_json(502, {'error': err})
        t = next((x for x in targets if x['code'] == target), None)
        if not t:
            return self.send_json(400, {'error': '沒有這個後台：%s' % (target or '（沒選）')})
        opts = body.get('options') or {}
        options = {'online': bool(opts.get('online', True)), 'verify': bool(opts.get('verify')),
                   'dry_run': bool(opts.get('dry_run'))}
        if options['dry_run']:
            options['online'] = options['verify'] = False   # 只測連線就什麼都不寫
        if options['verify'] and not t['allow_verify']:
            return self.send_json(400, {'error': '「%s」不能做調時間驗證' % t['name']})
        busy = running_job(target)
        if busy:
            return self.send_json(409, {
                'error': '「%s」還有一筆在跑（%s 於 %s 送出），等它跑完再送' % (t['name'], busy['created_by'], busy['created_at'][5:16]),
                'job_id': busy['id']})
        by = str(body.get('by') or '')[:64] or '匿名'
        jid, _token = create_job(target, options, {'acts': acts, 'target_name': t['name']}, by)
        set_job(jid, 'running')
        # 分批送是有狀態、要等的事，丟到背景執行緒做：網頁關掉、人走掉都會繼續跑完
        threading.Thread(target=run_batches, daemon=True,
                         args=(jid, target, t['name'], acts, options, by, self.public_base())).start()
        return self.send_json(200, {'job_id': jid, 'status': 'running'})

    def job_callback(self, jid):
        """n8n 回報進度／結果。要帶 X-Job-Token。"""
        with db() as conn:
            r = conn.execute('SELECT token FROM jobs WHERE id=?', (jid,)).fetchone()
        if not r:
            return self.send_json(404, {'error': 'not found'})
        if not secrets.compare_digest(self.headers.get('X-Job-Token') or '', r['token']):
            return self.send_json(403, {'error': 'bad token'})
        try:
            body = self.read_json()
        except Exception as e:  # noqa: BLE001
            return self.send_json(400, {'error': 'bad json: %s' % e})
        st = body.get('status')
        set_job(jid, st if st in JOB_STATUS else None, body.get('result'), body.get('event'), body.get('restored'))
        if body.get('restored'):
            # 掃尾回報打的是「批次」那筆的 callback，但網頁只列整包那筆：一併轉給整包，紅框才會消失
            with db() as conn:
                pr = conn.execute('SELECT request FROM jobs WHERE id=?', (jid,)).fetchone()
            parent = json.loads(pr['request'] or '{}').get('parent') if pr else None
            if parent:
                set_job(parent, restored=body.get('restored'))
        return self.send_json(200, {'ok': True})

    def do_PUT(self):
        return self.write_from_request(deleted=False)

    def do_DELETE(self):
        return self.write_from_request(deleted=True)

    def write_from_request(self, deleted):
        u = urlparse(self.path)
        parts = u.path.split('/')
        if len(parts) != 5 or parts[1] != 'api' or parts[2] != 'doc' or parts[3] not in KINDS or not parts[4]:
            return self.send_json(404, {'error': 'not found'})
        kind, key = parts[3], unquote(parts[4])[:200]
        try:
            body = self.read_json()
        except Exception as e:  # noqa: BLE001
            return self.send_json(400, {'error': 'bad json: %s' % e})
        data = body.get('data')
        if not deleted and not isinstance(data, dict):
            return self.send_json(400, {'error': 'data must be an object'})
        by = str(body.get('by') or '')[:64] or '匿名'
        status, payload = write_doc(kind, key, body.get('base', 0), data, by, deleted=deleted)
        return self.send_json(status, payload)

    def serve_static(self, path):
        rel = unquote(path)
        if rel in ('', '/'):
            rel = '/index.html'
        full = os.path.realpath(os.path.join(ROOT, rel.lstrip('/')))
        if not full.startswith(ROOT + os.sep) or not os.path.isfile(full):
            return self.send_json(404, {'error': 'not found'})
        ext = os.path.splitext(full)[1].lower()
        if ext not in STATIC_EXT or os.path.basename(full) == 'data.db':
            return self.send_json(404, {'error': 'not found'})
        with open(full, 'rb') as f:
            body = f.read()
        self.send_response(200)
        self.send_header('Content-Type', STATIC_EXT[ext])
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-cache')
        self.end_headers()
        self.wfile.write(body)


def main():
    global ROOT, DB_PATH, N8N_URL, N8N_TOKEN, PUBLIC_URL, RATE_MAX_REQ
    ap = argparse.ArgumentParser(description='共服活動排程表單小後台')
    ap.add_argument('--dir', required=True, help='放 index.html 與 data.db 的資料夾')
    ap.add_argument('--port', type=int, default=8890)
    ap.add_argument('--host', default='0.0.0.0')
    ap.add_argument('--n8n-url', default=os.environ.get('ACTFORM_N8N_URL', ''),
                    help='n8n webhook 前綴，例如 https://n8n.example.com/webhook。不給就不開「送到後台」')
    ap.add_argument('--n8n-token', default=os.environ.get('ACTFORM_N8N_TOKEN', ''),
                    help='打 n8n 時放在 X-Form-Token 的密鑰')
    ap.add_argument('--n8n-token-file', default=os.environ.get('ACTFORM_N8N_TOKEN_FILE', ''),
                    help='改從檔案讀那個密鑰（推薦：命令列參數 ps 看得到、shell 歷史也會留）')
    ap.add_argument('--public-url', default=os.environ.get('ACTFORM_PUBLIC_URL', ''),
                    help='這台對 n8n 而言的網址，例如 http://10.0.0.5:8890。n8n 不在同一台時一定要給')
    ap.add_argument('--rate-limit', type=int, default=int(os.environ.get('ACTFORM_RATE_LIMIT', '0') or 0),
                    help='限流：每 %d 秒最多估計送出幾個請求，0 = 不限（預設）。只有 n8n 經有流量上限的通道回連時才需要' % RATE_WINDOW_SEC)
    ap.add_argument('--sheet-dir', default=os.environ.get('ACTFORM_SHEET_DIR', ''),
                    help='本地試算表 CSV 的資料夾（內含 sources.json），開「從試算表匯入」用；demo 是 demo-repo/sheet')
    ap.add_argument('--sheet-google', action='store_true',
                    help='另外提供「線上 Google 試算表」來源（用 gen-activity-import.py 的 SHEET_ID；這台要連得到 docs.google.com）')
    args = ap.parse_args()
    global SHEET_DIR, SHEET_GOOGLE
    SHEET_DIR = os.path.realpath(args.sheet_dir) if args.sheet_dir else ''
    SHEET_GOOGLE = args.sheet_google
    if SHEET_DIR and not os.path.isfile(os.path.join(SHEET_DIR, 'sources.json')):
        sys.exit('--sheet-dir 底下沒有 sources.json：%s' % SHEET_DIR)
    N8N_URL, N8N_TOKEN, PUBLIC_URL = args.n8n_url, args.n8n_token, args.public_url
    RATE_MAX_REQ = max(0, args.rate_limit)
    if args.n8n_token_file:
        try:
            with open(args.n8n_token_file, encoding='utf-8') as f:
                N8N_TOKEN = f.read().strip()
        except OSError as e:
            sys.exit('讀不到 --n8n-token-file：%s' % e)
        if not N8N_TOKEN:
            sys.exit('%s 是空的' % args.n8n_token_file)
    ROOT = os.path.realpath(args.dir)
    if not os.path.isdir(ROOT):
        sys.exit('資料夾不存在：%s' % ROOT)
    DB_PATH = os.path.join(ROOT, 'data.db')
    init_db()
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print('%s activity-form-server 啟動 http://%s:%d/  dir=%s  db=%s  n8n=%s' %
          (now(), args.host, args.port, ROOT, DB_PATH, N8N_URL or '（沒設定，不開送到後台）'))
    sys.stdout.flush()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
