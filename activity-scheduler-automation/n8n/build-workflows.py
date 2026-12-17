#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 n8n/src/*.js 組成可以直接 Import 到 n8n 的 workflow JSON。

為什麼要產生器：Code 節點的程式碼在 workflow JSON 裡是一坨單行字串，改不動也看不出 diff。
所以程式碼寫在 src/*.js（照常看、照常 review），這支把它們塞進節點。

跑法（在這個資料夾）：
    python3 build-workflows.py
產出：
    activity-import.workflow.json   表單送出 → 回查 → 匯入 → 上線 →（要的話）叫 Claude 驗證
    activity-targets.workflow.json  回「可以送去哪些後台」的清單給表單

兩個檔都進 git，這樣要用的人不必先跑產生器；改了 src/*.js 記得重跑，別手改產出的 JSON。
"""
import datetime
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE / 'src'


# 產生時間當版本號：n8n 跑起來會回報它，表單的「送出」頁看得到，
# 一眼就知道 n8n 上跑的是不是你剛匯入的那一版（改了沒重新匯入是很常見的坑）。
VERSION = datetime.datetime.now().strftime('%m%d-%H%M')


def code_node(name, file, pos, node_id, prefix=''):
    return {
        'parameters': {'mode': 'runOnceForAllItems',
                       'jsCode': ("const WF_VERSION = '%s';\n" % VERSION) + prefix + (SRC / file).read_text(encoding='utf-8')},
        'id': node_id, 'name': name, 'type': 'n8n-nodes-base.code', 'typeVersion': 2, 'position': pos,
    }


def webhook_node(name, method, path, response_mode, pos, node_id, webhook_id):
    return {
        'parameters': {'httpMethod': method, 'path': path, 'authentication': 'headerAuth',
                       'responseMode': response_mode, 'options': {}},
        'id': node_id, 'name': name, 'type': 'n8n-nodes-base.webhook', 'typeVersion': 2, 'position': pos,
        'webhookId': webhook_id,
        # 匯入後要在 n8n 選一個 Header Auth 憑證，值就是 activity-form-server 的 --n8n-token
        'credentials': {'httpHeaderAuth': {'id': 'REPLACE_ME', 'name': 'activity-form token'}},
    }


def chain(names):
    return {a: {'main': [[{'node': b, 'type': 'main', 'index': 0}]]} for a, b in zip(names, names[1:])}


def wf(name, nodes, names):
    return {'name': name, 'nodes': nodes, 'connections': chain(names), 'active': False,
            'settings': {'executionOrder': 'v1'}, 'pinData': {}, 'tags': []}


def main():
    # ---- 匯入流程 ----
    # 不用 IF 節點（各版 n8n 的參數格式差很多）：不需要驗證時，指令就跑 true，收尾節點自己認得。
    verify_cmd = ("={{ $json.need_verify ? ('echo ' + $json.verify_b64 + ' | base64 -d | bash '"
                  " + $json.verify_script + ' -') : 'true' }}")
    names = ['收到表單送出', '匯入與上線', '驗證（叫起 Claude）', '收尾']
    nodes = [
        webhook_node(names[0], 'POST', 'act-import', 'onReceived', [-200, 0],
                     'b1a0e6d2-0001-4a00-9000-000000000001', 'a7c1e6d2-0001-4a00-9000-000000000001'),
        code_node(names[1], 'import-flow.js', [40, 0], 'b1a0e6d2-0002-4a00-9000-000000000002'),
        {'parameters': {'command': verify_cmd, 'executeOnce': True},
         'id': 'b1a0e6d2-0003-4a00-9000-000000000003', 'name': names[2],
         'type': 'n8n-nodes-base.executeCommand', 'typeVersion': 1, 'position': [280, 0],
         'onError': 'continueRegularOutput', 'continueOnFail': True},
        code_node(names[3], 'finish.js', [520, 0], 'b1a0e6d2-0004-4a00-9000-000000000004'),
    ]
    imp = wf('活動匯入（排程表單 → 遊戲後台）', nodes, names)

    # ---- 環境清單 ----
    tnames = ['表單問有哪些後台', '整理清單', '回給表單']
    tnodes = [
        webhook_node(tnames[0], 'GET', 'act-targets', 'responseNode', [-200, 0],
                     'c1a0e6d2-0001-4a00-9000-000000000001', 'd7c1e6d2-0001-4a00-9000-000000000001'),
        code_node(tnames[1], 'targets.js', [40, 0], 'c1a0e6d2-0002-4a00-9000-000000000002'),
        {'parameters': {'respondWith': 'json', 'responseBody': '={{ JSON.stringify($json) }}', 'options': {}},
         'id': 'c1a0e6d2-0003-4a00-9000-000000000003', 'name': tnames[2],
         'type': 'n8n-nodes-base.respondToWebhook', 'typeVersion': 1, 'position': [280, 0]},
    ]
    tgt = wf('活動匯入：後台清單', tnodes, tnames)

    # ---- 不含驗證的版本 ----
    # 很多 n8n（託管版、或設了 NODES_EXCLUDE 的）停用 Execute Command 節點，
    # 有那個節點的 workflow 會直接 publish 失敗：Unrecognized node type: n8n-nodes-base.executeCommand。
    # 這一版把它拿掉，只做「回查 → 匯入 → 上線 → 回寫」，適合不做驗證的環境。
    nv_names = ['收到表單送出', '匯入與上線', '收尾']
    nv_nodes = [
        webhook_node(nv_names[0], 'POST', 'act-import', 'onReceived', [-200, 0],
                     'e1a0e6d2-0001-4a00-9000-000000000001', 'f7c1e6d2-0001-4a00-9000-000000000001'),
        code_node(nv_names[1], 'import-flow.js', [40, 0], 'e1a0e6d2-0002-4a00-9000-000000000002',
                  prefix='const FORCE_NO_VERIFY = true;   // 這一版沒有驗證步驟\n'),
        code_node(nv_names[2], 'finish.js', [280, 0], 'e1a0e6d2-0003-4a00-9000-000000000003'),
    ]
    nv = wf('活動匯入（不含驗證）', nv_nodes, nv_names)

    for fname, data in (('activity-import.workflow.json', imp),
                        ('activity-import-noverify.workflow.json', nv),
                        ('activity-targets.workflow.json', tgt)):
        (HERE / fname).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print('[產出]', fname, len(json.dumps(data)), 'bytes  版本', VERSION)


if __name__ == '__main__':
    main()
