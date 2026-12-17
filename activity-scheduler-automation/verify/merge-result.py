#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 Claude 的驗證結果和「時間有沒有真的改回去」併成一份給 n8n 的 JSON。

run-activity-verify.sh 用：
    python3 act-backend.py <job> restore | python3 merge-result.py <job> <claude 結果檔> <claude exit code>

刻意不信 Claude 自己說「我改回去了」——以剛剛 act-backend.py restore 實際做完的結果為準。
"""
import json
import sys


def main():
    job = json.load(open(sys.argv[1], encoding='utf-8'))
    try:
        restore = json.loads(sys.stdin.read() or '{}')
    except ValueError:
        restore = {}
    rmap = {str(a.get('_id')): a for a in (restore.get('acts') or [])}
    try:
        res = json.load(open(sys.argv[2], encoding='utf-8'))
        acts = {str(a.get('_id')): a for a in (res.get('acts') or [])}
    except Exception:  # noqa: BLE001  Claude 逾時、被砍、或根本沒寫結果檔
        acts = {}
    rc = sys.argv[3]
    out = []
    for a in job.get('acts') or []:
        aid = str(a['_id'])
        got = acts.get(aid) or {'_id': a['_id'], 'ok': False,
                                'error': 'Claude 沒有給這一筆的結果（exit %s，看同資料夾的 .claude.log）' % rc}
        r = rmap.get(aid)
        got['time_restored'] = bool(r and r.get('ok'))
        got['orig_start'], got['orig_end'] = a.get('format_start'), a.get('format_end')
        if r and not r.get('ok'):
            got['restore_error'] = r.get('error') or '還原失敗'
        out.append(got)
    print(json.dumps({'job_id': job.get('job_id'), 'acts': out, 'claude_exit': int(rc), 'restore': restore},
                     ensure_ascii=False))


if __name__ == '__main__':
    main()
