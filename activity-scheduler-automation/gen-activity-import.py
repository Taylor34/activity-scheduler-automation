#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gen-activity-import.py — 把 Google 試算表「營運活動排程／共服活動排程」轉成後台活動匯入檔

產出兩個檔（預設放本目錄 temp/，已 gitignore）。temp/ 是本工具專用工作目錄：
**每次執行先清空 temp/ 內容再產生**，不留上次殘留；來源 CSV 副本（src_*.csv）也一併放這裡供比對：
    act_import.json         後台「活動管理 → 導入」／POST /activityProp 用的 Activity JSON 陣列
    act_import_summary.md   給人看的摘要：略過項、需人工確認、每個活動的內容清單

用法：
    python3 devenv/scripts/gen-activity-import/gen-activity-import.py                 # 線上抓試算表（需可連 docs.google.com）
    python3 devenv/scripts/gen-activity-import/gen-activity-import.py --out DIR       # 指定輸出目錄
    python3 devenv/scripts/gen-activity-import/gen-activity-import.py --schedule a.csv --map b.csv   # 用本地 CSV（離線／固定版本）
    python3 devenv/scripts/gen-activity-import/gen-activity-import.py --no-gateway    # 不打本地 gateway 取 type 字典，用內建快照
    python3 devenv/scripts/gen-activity-import/gen-activity-import.py --out DIR --clean  # 自訂目錄也先清空（預設只自動清 temp/）

資料來源（試算表須開「知道連結的人可檢視」；以公開 CSV export 讀單一分頁）：
    共服活動排程        gid <排程分頁>  每 3 天一期；三個子區塊：一般活動／直播活動／抽卡活動
    共服活動(24D後…)    gid <對照分頁>  功能ID → 活動TypeID 對照（idx4/idx5/idx6）

轉換規則（與 docs/backend-activity-api-guide.html §6 對齊）：
    - 起迄以 +0800 轉 unix 秒；status=0（匯入即編輯中）、long=0、reward_at=0（死欄位）
    - 功能ID→type：先查對照分頁；老服／抽卡／直播配套走前綴（411→2001、412→3001、413→4001、414→5001、
      416→4001、4165→5001、417→4001）；8xxx 衝榜與 14001 試算表功能ID 即 type；4000301 依名稱分 跑男 18001／西瓜 19001
    - func_id 依 docs/activity-func-id-hidden-rule.html：7001、8001～8016（8009 除外）、8018～8020 伺服器不讀 → 一律填 0
      （與後台手填一致）；8009／8017 伺服器會拿 func_id 查表（ShopCashGroupDB／BanquetRankDB），試算表給不出 →
      輸出 0 並列 issue 提醒人工填，匯入前必改（填錯玩家點特惠商城會 panic）
    - 地底/月球：程式碼 23001=月球 4060013、23002=地底 4017003（試算表曾標反，此處保留防呆覆寫）
    - 排名類型 "2_500,1_400" → [[2,500],[1,400]]（[榜單類型, 名次上限]）
    - cross_scope 一律 3（多服；企劃 2026-08-27 定案）、act_banner ["0","0","0","0"]
    - act_param 預設 [0,0,0,0]；備註「功能參數填[0,0,0,0,41001]」→ 第 5 個為活動分組
    - 「這期無直播活動」等無功能ID 的活動整筆略過；「↑↑↑」裝飾列忽略

匯入前必讀（docs/backend-activity-api-guide.html §9 坑清單）：
    - gameserver/data 必須含所有功能ID（先 sync-data-from-csvdata.sh 或 redeploy-from-csvdata.sh），否則活動上線會 panic
    - ID 重複不覆蓋也不報錯：匯入前先 /activityList?set_id= 確認不存在
    - 匯入一律 status=0，要上線再 /activityEdit status=1（五欄全帶）
"""
import argparse
import csv
import io
import json
import re
import shutil
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2] if len(HERE.parents) > 2 else HERE   # 放在淺層目錄（例如雲端機器的 /data/activity-form）也不會出錯
SHEET_ID = 'YOUR_GOOGLE_SHEET_ID'
SCHEDULE_GID = 'YOUR_SCHEDULE_GID'
MAP_GID = 'YOUR_MAP_GID'
GATEWAY = 'http://127.0.0.1:8092'
TZ = timezone(timedelta(hours=8))

DEFAULT_PARAM = [0, 0, 0, 0]
DEFAULT_BANNER = ['0', '0', '0', '0']
CROSS_SCOPE = 3  # actty.MultiServer

# func_id 規則（docs/activity-func-id-hidden-rule.html）：
#   伺服器不讀 func_id 的 type → 一律 0（後台網頁對 7001／8001～8016 隱藏此欄、手填也是 0；8018～8020 顯示但不讀）
FUNC_ID_ZERO_TYPES = {7001} | {t for t in range(8001, 8017) if t != 8009} | {8018, 8019, 8020}
#   會拿 func_id 查 CSV 的衝榜 type → 試算表無此值，輸出 0 並提醒人工填
FUNC_ID_MANUAL_TYPES = {
    8009: 'ShopCashGroupDB 的 id（csvdata/server/ShopCashGroupDB.csv 第一欄，如 4130001）',
    8017: 'BanquetRankDB 的 id（csvdata/server/BanquetRankDB.csv 第一欄，60001～）',
}

# gateway /get-act-rank 快照（2026-08-27）；能連 gateway 時以 live 為準
ACT_DICT_SNAPSHOT = {1001: '海底冒险', 1002: '品茶', 1003: '赛马', 1004: '服装秀/维密秀', 1005: '帕青哥', 1006: '跳伞', 1007: '新春初诣', 1008: '新年歌会', 1009: '荞麦面', 1010: '足球', 1011: '保龄球', 1012: '魔术', 2001: '限时任务', 3001: '充值任务', 4001: '现金礼包商城', 4002: '0.01折礼包', 5001: '元宝商城', 6001: '瑜伽', 6002: '摩托艇', 6003: '飞镖', 7001: '商会储值', 8001: '商战积分冲榜', 8002: '赚速冲榜', 8003: '元宝消耗冲榜', 8004: '门客赚钱冲榜', 8005: '门客资质冲榜', 8006: '美人亲密冲榜', 8007: '关卡冲榜', 8008: '子嗣赚钱冲榜', 8009: '宴会积分冲榜', 8010: '美人魅力冲榜', 8011: '医馆积分冲榜', 8012: '商会美人亲密冲榜', 8013: '商会经验冲榜', 8014: '商会门客赚钱冲榜', 8015: '商会商战积分冲榜(常驻)', 8016: '商会赚钱冲榜', 8017: '宴会争霸', 8018: '跨服商会商战', 8019: '押镖冲榜', 8020: '酿酒冲榜', 12001: '回归活动', 13001: '皮肤运营(滑雪)', 13002: '皮肤运营(烟花)', 14001: '选美2048', 15001: '鬼市活动', 16001: '音乐祭', 18001: '跑男活动', 19001: '大西瓜活动', 20001: '大南瓜活动', 21001: '服装特惠礼包', 22001: '烟火大会', 23001: '月球探险', 23002: '地底探险', 24001: '石油大亨', 25001: '飞盘掠影', 26001: '新七日活动', 27001: '爱礼小屋', 28001: '月初签到登录', 29001: '月初签到拼图', 30001: '月初签到转盘', 31001: '水浒集卡', 32001: '黑猫', 33001: '小吃街', 34001: '爬塔', 35001: '首充重置', 36001: '商会据点站', 37001: '弓道大会', 38001: '大航海', 39001: '异形生物', 40001: '挖彩蛋', 41001: '限时招募', 42001: '直播活动'}

# 依 server 程式碼（gameserver/common/actty/const.go、logic/player/player_moonexplore.go）：
#   23001 MoonExplore  讀 MoonExplorationPlace 表        ← 4060013（MoonExploration_Ui_Title_1）
#   23002 GroundExplore 讀 UndergroundExplorationPlace 表 ← 4017003（Underground_Ui_Title_1）
CODE_OVERRIDE = {4060013: 23001, 4017003: 23002}

# 功能ID 前綴（csvdata release-v1.0.2 驗證：411→TaskLimitTimeGroupDB、412→RechargeRewardDB、413/414/416/4165/417→ShopCashGroupDB）
PREFIX_RULES = [('4165', 5001), ('411', 2001), ('412', 3001), ('413', 4001), ('414', 5001), ('416', 4001), ('417', 4001)]

# 三個子區塊在試算表中的欄位索引
BLOCKS = [
    dict(kind='一般活動', id=1, start=2, end=3, name=2, func=3, award=4, rank=5, note=None, cross=5),
    dict(kind='直播活動', id=7, start=8, end=9, name=8, func=9, award=10, rank=11, note=10, cross=11),
    dict(kind='抽卡活動', id=13, start=14, end=15, name=14, func=15, award=None, rank=None, note=16, cross=16),
]


# ---------- 來源 ----------
def fetch_csv(gid: str) -> str:
    url = f'https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv&gid={gid}'
    with urllib.request.urlopen(url, timeout=30) as r:
        return r.read().decode('utf-8-sig')


def load_csv(path_or_none, gid, label):
    """回傳 (rows, 原文)。本地檔先整個讀進記憶體，之後清理 temp 才不會把自己讀的來源刪掉。"""
    if path_or_none:
        text = Path(path_or_none).read_text(encoding='utf-8-sig')
        print(f'[來源] {label}: 本地 {path_or_none}')
    else:
        text = fetch_csv(gid)
        print(f'[來源] {label}: 線上 gid={gid}')
    return list(csv.reader(io.StringIO(text))), text


def clean_workdir(out: Path, default_out: Path, force: bool):
    """每次執行先清空工作目錄內容（只刪目錄內的檔案／子目錄，保留目錄本身）。
    預設 temp/ 一律清；自訂 --out 只在 --clean 時清，避免誤刪別人的目錄。"""
    out.mkdir(parents=True, exist_ok=True)
    if out.resolve() != default_out.resolve() and not force:
        print(f'[清理] 自訂輸出目錄 {out} 不自動清理（要清請加 --clean）')
        return
    removed = 0
    for child in out.iterdir():
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()
        removed += 1
    print(f'[清理] {out}：已清除 {removed} 個殘留項目')


def load_act_dict(use_gateway: bool):
    if use_gateway:
        try:
            req = urllib.request.Request(f'{GATEWAY}/get-act-rank', method='POST')
            with urllib.request.urlopen(req, timeout=3) as r:
                d = json.load(r)
            print(f'[字典] gateway {GATEWAY}/get-act-rank（{len(d["act"])} 個 type）')
            return {int(k): v for k, v in d['act'].items()}
        except Exception as e:  # noqa: BLE001
            print(f'[字典] gateway 不可用（{e}），改用內建快照')
    return dict(ACT_DICT_SNAPSHOT)


# ---------- 對照 ----------
def build_type_map(rows):
    """共服活動(24D後) 分頁：idx4=功能ID, idx5=活動TypeID, idx6=活動名稱 → {func: {type: name}}"""
    by_func = {}
    for r in rows:
        if len(r) < 7:
            continue
        f, t, n = r[4].strip(), r[5].strip(), r[6].strip()
        if f.isdigit() and t.isdigit():
            by_func.setdefault(int(f), {})[int(t)] = n
    return by_func


def resolve_type(func_id, name, by_func, issues):
    if func_id in CODE_OVERRIDE:
        sheet_t = by_func.get(func_id, {})
        if sheet_t and CODE_OVERRIDE[func_id] not in sheet_t:
            issues.append(f'func {func_id} {name}：試算表 type {list(sheet_t)} 與程式碼 {CODE_OVERRIDE[func_id]} 不符，已依程式碼')
        return CODE_OVERRIDE[func_id]
    s = str(func_id)
    for pre, t in PREFIX_RULES:
        if s.startswith(pre) and len(s) == 7:
            return t
    cands = by_func.get(func_id)
    if cands:
        if len(cands) == 1:
            return next(iter(cands))
        for t, n in cands.items():
            key = n.split('(')[0].split('-')[0].strip()
            if key and key in name:
                return t
        for t in cands:
            if ('跑男' in name and t == 18001) or (('壽司' in name or '西瓜' in name) and t == 19001):
                return t
        issues.append(f'func {func_id} {name}：多個 type 候選 {cands}，無法判定')
        return None
    if 8001 <= func_id <= 8020 or func_id == 14001:
        return func_id
    issues.append(f'func {func_id} {name}：找不到 type 對照')
    return None


def resolve_func_id(t, func, aid, name, issues):
    """依 type 決定匯入檔的 func_id：不讀的填 0；要查表的填 0 並列 issue 提醒人工填；其餘照試算表。"""
    if t in FUNC_ID_ZERO_TYPES:
        return 0
    if t in FUNC_ID_MANUAL_TYPES:
        issues.append(f'{aid}：type {t}（{name}）func_id 需人工填 {FUNC_ID_MANUAL_TYPES[t]}；'
                      f'本檔先填 0，匯入前必改，填錯玩家點特惠商城會 panic')
        return 0
    return func


# ---------- 解析 ----------
def to_unix(s):
    s = s.strip()
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M'):
        try:
            return int(datetime.strptime(s, fmt).replace(tzinfo=TZ).timestamp())
        except ValueError:
            pass
    raise ValueError(f'時間格式不對: {s!r}')


def parse_rank(s):
    s = s.strip()
    if not s:
        return []
    return [[int(a), int(b)] for a, b in (p.strip().split('_') for p in s.split(','))]


def parse_param_note(s):
    m = re.search(r'\[([\d,\s]+)\]', s or '')
    return [int(x) for x in m.group(1).split(',')] if m else None


def is_act_id(s):
    return bool(re.fullmatch(r'\d{11}', s.strip()))


def cell(row, i):
    return row[i].strip() if i is not None and i < len(row) else ''


def parse_schedule(rows, by_func, act_dict):
    acts, skipped, issues = [], [], []
    i = 0
    while i < len(rows):
        r = rows[i]
        if not any(is_act_id(cell(r, k)) for k in (1, 7, 13)):
            i += 1
            continue
        hdr, dates = r, rows[i + 2]
        body, j = [], i + 4
        while j < len(rows) and not any(is_act_id(cell(rows[j], k)) for k in (1, 7, 13)):
            rr = ['' if c.strip().startswith('↑') else c for c in rows[j]]
            if any(c.strip() for c in rr):
                body.append(rr)
            j += 1
        for B in BLOCKS:
            aid = cell(hdr, B['id'])
            if not is_act_id(aid):
                continue
            aid = int(aid)
            st, en = cell(dates, B['start']), cell(dates, B['end'])
            cross = json.loads(cell(hdr, B['cross']) or '[]')
            funcs, names, omitted = [], [], []
            for br in body:
                name, func = cell(br, B['name']), cell(br, B['func'])
                if not name and not func:
                    continue
                if not func.isdigit():
                    if name:
                        omitted.append(name)
                    continue
                func = int(func)
                t = resolve_type(func, name, by_func, issues)
                if t is None:
                    continue
                if t not in act_dict:
                    issues.append(f'{aid}：type {t}（{name}）不在 gateway 字典')
                    continue
                note = cell(br, B['note'])
                param = parse_param_note(note) if '功能參數' in note else None
                award = cell(br, B['award'])
                funcs.append({
                    'type': t, 'func_id': resolve_func_id(t, func, aid, name, issues),
                    'act_param': param or list(DEFAULT_PARAM),
                    'act_banner': list(DEFAULT_BANNER),
                    'rank_type': parse_rank(cell(br, B['rank'])),
                    'cross_server': cross, 'cross_scope': CROSS_SCOPE,
                    'award_group': int(award) if award.isdigit() else 0,
                })
                names.append(name)
            if not funcs:
                skipped.append(f'{aid} {B["kind"]} {st[:10]}~{en[:10]}：{"、".join(omitted) or "無內容"} → 整個活動略過')
                continue
            seen = {}
            for f, n in zip(funcs, names):
                if f['type'] in seen:
                    issues.append(f'{aid}：type {f["type"]} 重複（{seen[f["type"]]} 與 {n}）')
                seen[f['type']] = n
            acts.append({
                '_id': aid, 'start_at': to_unix(st), 'end_at': to_unix(en), 'reward_at': 0,
                'act_func': funcs,
                'remark': f'共服{B["kind"]} {st[:10]}~{en[:10]} {names[0]}',
                'status': 0, 'long': 0,
                '_names': names, '_kind': B['kind'], '_st': st, '_en': en,
            })
        i = j
    ids = [a['_id'] for a in acts]
    if len(ids) != len(set(ids)):
        issues.append('活動 ID 有重複')
    for a in acts:
        if a['start_at'] >= a['end_at']:
            issues.append(f'{a["_id"]} 開始 >= 結束')
    return acts, skipped, issues


# ---------- 輸出 ----------
def dump_json(acts, path: Path):
    clean = [{k: v for k, v in a.items() if k == '_id' or not k.startswith('_')} for a in acts]
    txt = json.dumps(clean, ensure_ascii=False, indent=2)
    # 純量陣列與二維陣列壓成單行，方便人眼比對
    txt = re.sub(r'\[\s+((?:-?\d+|"[^"]*")(?:,\s+(?:-?\d+|"[^"]*"))*)\s+\]',
                 lambda m: '[' + re.sub(r',\s+', ', ', m.group(1)) + ']', txt)
    txt = re.sub(r'\[\s+(\[[^\[\]]*\](?:,\s+\[[^\[\]]*\])*)\s+\]',
                 lambda m: '[' + re.sub(r'\],\s+\[', '], [', m.group(1)) + ']', txt)
    path.write_text(txt + '\n', encoding='utf-8')


def dump_summary(acts, skipped, issues, path: Path, src_note: str):
    L = ['# 共服活動排程 → 後台匯入檔 摘要', '',
         f'- 來源：營運活動排程／共服活動排程（gid {SCHEDULE_GID}）{src_note}',
         f'- 產生：{datetime.now(TZ).strftime("%Y-%m-%d %H:%M")} +0800，`devenv/scripts/gen-activity-import/gen-activity-import.py`',
         f'- 活動數：{len(acts)}（一般 {sum(a["_kind"] == "一般活動" for a in acts)}、直播 {sum(a["_kind"] == "直播活動" for a in acts)}、抽卡 {sum(a["_kind"] == "抽卡活動" for a in acts)}）',
         f'- 內容筆數：{sum(len(a["act_func"]) for a in acts)}',
         f'- 時區：+0800；status 全部 0（匯入即為編輯中）；long=0；cross_scope={CROSS_SCOPE}',
         '']
    if skipped:
        L += ['## 略過', ''] + [f'- {s}' for s in skipped] + ['']
    L += ['## 需人工確認', '']
    if issues:
        L += ['### 產生器偵測到的問題', ''] + [f'- ⚠ {s}' for s in issues] + ['']
    L += [
        '### 企劃已確認（2026-08-27 回覆；提問→答覆→本檔處理）', '',
        '1. 抽卡活動的「充值任务 4120201」要不要填活動分組 41001？',
        '   → **沒有功能，可忽略**，填不填皆不影響。→ 本檔維持 `[0,0,0,0]`，不改。',
        '2. 地底探險／月球探索的 type 在試算表標反（程式碼 23001＝月球 4060013、23002＝地底 4017003）。',
        '   → **試算表已修正**（「共服活動(24D後)」分頁：4017003→23002、4060013→23001）。→ 本檔本來就依程式碼，不改；產生器保留防呆覆寫。',
        '3. 一般活動用 5001～5012 還是 1001～1012？',
        '   → **刻意的**：檔期不同，活動TypeID 1001 的功能ID 由 1001 改填 5001，要吃不同內容。→ 本檔照試算表 5001～5012，不改。',
        '4. 抽卡／直播配套活動 cross_scope 要 1 還是 3？',
        '   → **都填 3（多服）**，多服合併開活動。→ 本檔全部 3，不改。',
        '5. 「這期無直播活動」整筆略過？',
        '   → **可直接移除**，不保留空框架。→ 本檔略過，不改。',
        '',
        '### 工程端備註（不用問企劃）', '',
        '- cross_server 照試算表（server_id 分組），匯入不檢查是否已開服；本地 dev 只有 server 1、2，其餘 id 只是沒玩家。正式環境需確認各 id 皆存在於 gateway.servers。',
        '- **匯入前 gameserver/data 必須含本檔所有功能ID**（`sync-data-from-csvdata.sh` 或 `redeploy-from-csvdata.sh`），否則活動 status=1 上線後 `player_limittask.go:25` 直接 panic。',
        '- 一般活動與抽卡活動同時段各有一筆 3001/4001/5001，靠 act_param[4]=41001 分組（直播配套為 42001）。',
        '- 匯入後一律 `/activityList?set_id=` 回查；ID 重複不覆蓋也不報錯（docs/backend-activity-api-guide.html 坑 2）。',
        '- func_id：7001、8001～8016（8009 除外）、8018～8020 伺服器不讀，一律 0（與後台手填一致）；**8009／8017 會查表，本檔填 0 只是占位，見上方 ⚠ 提醒人工填**（docs/activity-func-id-hidden-rule.html）。',
        '',
        '## 活動清單', '',
        '| 活動ID | 類別 | 開始 | 結束 | cross_server | 內容（名稱 / type / func / 獎勵組 / 榜單 / param） |',
        '|---|---|---|---|---|---|']
    for a in acts:
        items = []
        for f, n in zip(a['act_func'], a['_names']):
            extra = []
            if f['award_group']:
                extra.append(f'獎{f["award_group"]}')
            if f['rank_type']:
                extra.append('榜' + ','.join(f'{x[0]}_{x[1]}' for x in f['rank_type']))
            if f['act_param'] != DEFAULT_PARAM:
                extra.append('param' + json.dumps(f['act_param']))
            items.append(f'{n} `{f["type"]}/{f["func_id"]}`' + (' ' + ' '.join(extra) if extra else ''))
        cs = json.dumps(a['act_func'][0]['cross_server'])
        if len(cs) > 24:
            cs = cs[:21] + '…'
        L.append(f'| {a["_id"]} | {a["_kind"]} | {a["_st"]} | {a["_en"]} | `{cs}` | ' + '<br>'.join(items) + ' |')
    path.write_text('\n'.join(L) + '\n', encoding='utf-8')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', default=str(HERE / 'temp'), help='輸出目錄（預設本目錄 temp/，已 gitignore）')
    ap.add_argument('--schedule', help='本地「共服活動排程」CSV（不給則線上抓）')
    ap.add_argument('--map', help='本地「共服活動(24D後)」CSV（不給則線上抓）')
    ap.add_argument('--no-gateway', action='store_true', help='不打本地 gateway 取 type 字典，用內建快照')
    ap.add_argument('--clean', action='store_true', help='自訂 --out 時也先清空該目錄內容（預設 temp/ 一律自動清）')
    args = ap.parse_args()

    default_out = HERE / 'temp'
    out = Path(args.out)
    # 先把來源讀進記憶體（本地檔可能就放在 temp/ 裡），再清理，最後把本次來源副本寫回 temp/ 供比對
    (sched, sched_text) = load_csv(args.schedule, SCHEDULE_GID, '共服活動排程')
    (mp, map_text) = load_csv(args.map, MAP_GID, '共服活動(24D後)')
    clean_workdir(out, default_out, args.clean)
    (out / 'src_schedule.csv').write_text(sched_text, encoding='utf-8')
    (out / 'src_map.csv').write_text(map_text, encoding='utf-8')
    act_dict = load_act_dict(not args.no_gateway)

    acts, skipped, issues = parse_schedule(sched, build_type_map(mp), act_dict)
    src_note = '' if not args.schedule else f'，本地檔 {args.schedule}'
    dump_json(acts, out / 'act_import.json')
    dump_summary(acts, skipped, issues, out / 'act_import_summary.md', src_note)

    print(f'[結果] acts={len(acts)} funcs={sum(len(a["act_func"]) for a in acts)} skipped={len(skipped)} issues={len(issues)}')
    for s in skipped:
        print('  略過:', s)
    for s in issues:
        print('  ⚠ 問題:', s)
    print(f'[輸出] {out / "act_import.json"}\n[輸出] {out / "act_import_summary.md"}')
    return 1 if issues else 0


if __name__ == '__main__':
    sys.exit(main())
