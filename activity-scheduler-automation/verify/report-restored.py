#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""掃尾成功後，回頭告訴表單「這幾筆的時間已經改回去了」，把「送出」頁的紅字消掉。

用法（sweep-restore.sh 會自己叫）：
    python3 act-backend.py <job> restore | python3 report-restored.py <job>

job 檔裡有表單的 callback 網址和一次性 token（n8n 送過來時附的）。
沒有 callback（例如手動造的 job 檔）就什麼都不做，安靜結束——掃尾本身照樣有把時間改回去。
"""
import json
import sys
import urllib.error
import urllib.request


def main():
    job = json.load(open(sys.argv[1], encoding='utf-8'))
    cb, token = job.get('callback'), job.get('callback_token')
    try:
        res = json.loads(sys.stdin.read() or '{}')
    except ValueError:
        res = {}
    # 已經改回去的，以及活動根本不在了（沒有時間需要還原）的，都算處理完
    done = [a['_id'] for a in (res.get('acts') or []) if a.get('settled')]
    if not (cb and token and done):
        return 0
    body = json.dumps({'restored': done}, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(cb, data=body, method='POST',
                                 headers={'Content-Type': 'application/json; charset=utf-8', 'X-Job-Token': token})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            r.read()
        sys.stderr.write('[report] 已回報表單：%s 這 %d 筆的時間改回去了\n' % (job.get('job_id'), len(done)))
    except Exception as e:  # noqa: BLE001  回報失敗不影響「時間已經改回去」這件事
        sys.stderr.write('[report] 回報表單失敗（時間還是有改回去）：%s\n' % e)
    return 0


if __name__ == '__main__':
    sys.exit(main())
