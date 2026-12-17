#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gen-activity-form.py — 產出「共服活動排程表單」activity-form.html（單一檔案，可離線用瀏覽器打開）。

表單讓企劃用下拉選單填活動，直接匯出後台可匯入的 act_import.json。
它取代「Google 試算表 → gen-activity-import.py 反推 type」這段流程：type 是第一個選的，
功能ID 只能從該 type 對應的 csvdata 表裡選，所以不用反推、也不會填錯。

所有選項都來自 server 程式碼與 csvdata，不讀 Google 試算表：
  - 活動 type、榜單類型、跨服範圍：gameserver/common/actty/const.go（ReturnActMap 有列的才算）
  - 功能ID 清單：依 type 對應的 csvdata 表（見 TYPE_TABLE；對應關係是從 gameserver/logic/player/*.go
    哪個檔用 GdCsvXxxDBM[cnf.FuncID] 查出來的）。名稱用 localization/LanguageWordDB.csv 的 zh-Hant 翻譯。
  - 獎勵群組與排名類型：csvdata/common/GeneralActivityRewardDB.csv。
    group 編號規則 = 2 + type 五位 + 序號，所以能依 type 過濾；
    rank_type 由該 group 各榜單類型（INT_type）的最大名次（INT[]_ranking）推出，
    與 csvdata/Backend/act_import.json 現有 47 個群組全部相符。
  - 配套矩陣：同目錄 activity-bundles.json（主遊戲 → 老服配套四筆、抽卡套組 → 三筆、直播 → 一筆）。
    這就是以前試算表「活動排名群組整理」分頁 INDEX／MATCH 公式查的那張表，改成 json 進 git。
  - 範例資料：csvdata/Backend/act_import.json（表單初次開啟載入；「更多 › 載入範例」可重載）。
    範例用過的功能ID 在下拉裡標「✓現行」。

兩張企劃維護的表（配套矩陣、跨服分組表）：
  - 真正在用的版本在表單的「設定」頁，存在後台 data.db。企劃在那裡改，不看試算表。
  - 本目錄的 activity-bundles.json、activity-server-groups.json 是「內建快照」，塞進網頁，只在後台是空的時候當起點。
  - 要更新快照：表單「設定 › 匯出設定」複製過來；或跑 --sync-sheet 從試算表重抓（只有第一次搬家用得到）。
  - 預設不連試算表。

原始碼怎麼拆：
  activity-form.template.html   骨架（title、字型、HTML），放 __CSS__、__JS__、__DATA__ 占位
  activity-form.css             樣式
  form/01-base.js … 09-events.js  JS，依檔名順序串起來、包成一個 IIFE。共用同一個作用域，不是 ES module。
  產出的 activity-form.html 是單一檔，方便放 server 或離線開。

本工具住在 遊戲 repo 的 devenv/scripts/gen-activity-import/，因為它要讀 gameserver/common/actty/const.go 與 csvdata/。
遊戲 repo 位置預設往上三層找；搬到別處才需要 --repo 或環境變數 GAME_REPO。

用法（在 WSL，遊戲 repo 根目錄）：
    python3 -X utf8 devenv/scripts/gen-activity-import/gen-activity-form.py                 # 產出 /tmp/activity-form/index.html（暫存區，不進 repo）
    python3 -X utf8 devenv/scripts/gen-activity-import/gen-activity-form.py --out X.html    # 指定輸出檔
    python3 -X utf8 devenv/scripts/gen-activity-import/gen-activity-form.py --body-only --out X.html   # 不含 <html><head><body> 外殼（給 Artifact 用）
    uv run --with openpyxl python3 -X utf8 devenv/scripts/gen-activity-import/gen-activity-form.py --sync-sheet   # 從試算表重抓兩個 json（第一次搬家用）

-X utf8 是讓中文在終端不亂碼。csvdata、const.go 或範例更新後重跑一次即可。
跑完會列出範例裡「功能ID 不在對照表」的筆數，理想是 0。產出放系統暫存區（WSL 是 /tmp/activity-form/），不進 repo；要放別處用 --out。
"""
import argparse
import csv
import io
import json
import os
import re
import sys
import tempfile
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
# 遊戲 repo 的位置（要讀 gameserver/common/actty/const.go 與 csvdata/）。用 --repo 或環境變數 GAME_REPO 指定；
# 都沒給就依序試這幾個地方，第一個存在的算數。
REPO_CANDIDATES = [
    HERE / 'demo-repo',                                          # 範例用的虛構 demo 資料（見 demo-repo/README.md）
    HERE.parents[2] if len(HERE.parents) > 2 else None,          # 原本放在遊戲 repo 的 devenv/scripts/gen-activity-import 時
    Path(r'\\wsl.localhost\Ubuntu-22.04\home\<you>\game-repo'),  # Windows 端看 WSL
    Path.home() / 'game-repo',                                  # WSL 端
]
REPO = CSV = CONST_GO = LOC_CSV = AWARD_CSV = SAMPLE_JSON = None


def set_repo(path):
    """設定 遊戲 repo 位置，並算出各檔路徑。"""
    global REPO, CSV, CONST_GO, LOC_CSV, AWARD_CSV, SAMPLE_JSON
    REPO = Path(path)
    CSV = REPO / 'csvdata'
    CONST_GO = REPO / 'gameserver/common/actty/const.go'
    LOC_CSV = CSV / 'localization/LanguageWordDB.csv'
    AWARD_CSV = CSV / 'common/GeneralActivityRewardDB.csv'
    SAMPLE_JSON = CSV / 'Backend/act_import.json'


def find_repo(explicit):
    if explicit:
        return Path(explicit)
    for c in REPO_CANDIDATES:
        if c and (c / 'gameserver' / 'common' / 'actty' / 'const.go').exists():
            return c
    sys.exit('找不到 遊戲 repo（要有 gameserver/ 與 csvdata/）。用 --repo 指定，例如 --repo /path/to/game-repo')


BUNDLES_JSON = HERE / 'activity-bundles.json'   # 配套矩陣內建快照（主活動 → 配套內容），見該檔 _comment
TEMPLATE = HERE / 'activity-form.template.html'
CSS_FILE = HERE / 'activity-form.css'
JS_DIR = HERE / 'form'
TZ = timezone(timedelta(hours=8))

# 配套矩陣來源：與 gen-activity-import.py 同一份試算表的「活動排名群組整理」分頁（用分頁名抓，不用 gid）
SHEET_ID = 'YOUR_GOOGLE_SHEET_ID'
BUNDLE_SHEET = '活動排名群組整理'
# 日期 → 跨服分組：「活動排程老服分組」分頁。排程表 F3/L3/Q3 就是 XLOOKUP 這一頁：第 5 列日期、第 3 列一般活動分服、第 2 列抽卡活動分服
SERVER_SHEET = '活動排程老服分組'
SERVER_JSON = HERE / 'activity-server-groups.json'
# 直播配套不在試算表上，只有現行匯入檔可循：現金禮包商城固定 4170001、帶活動分組 42001
STREAM_BUNDLE = {'*': {'name': '直播活動', 'sets': [{'name': '直播配套', 'rows': [{'type': 4001, 'func': 4170001, 'group': 42001}]}]}}

# type 的繁中顯示名（const.go 是簡中）；沒列到的就用 const.go 原名
TYPE_ZH = {
    1001: '海底冒險', 1002: '品茶', 1003: '賽馬', 1004: '服裝秀／維密秀', 1005: '柏青哥', 1006: '跳傘',
    1007: '新春初詣', 1008: '新年歌會', 1009: '蕎麥麵', 1010: '足球', 1011: '保齡球', 1012: '魔術',
    2001: '限時任務', 3001: '充值任務', 4001: '現金禮包商城', 4002: '0.01折禮包', 5001: '元寶商城',
    6001: '瑜伽', 6002: '摩托艇', 6003: '飛鏢', 7001: '商會儲值',
    8001: '商戰積分衝榜', 8002: '賺速衝榜', 8003: '元寶消耗衝榜', 8004: '門客賺錢衝榜', 8005: '門客資質衝榜',
    8006: '美人親密衝榜', 8007: '關卡衝榜', 8008: '子嗣賺錢衝榜', 8009: '宴會積分衝榜', 8010: '美人魅力衝榜',
    8011: '醫館積分衝榜', 8012: '商會美人親密衝榜', 8013: '商會經驗衝榜', 8014: '商會門客賺錢衝榜',
    8015: '商會商戰積分衝榜（常駐）', 8016: '商會賺錢衝榜', 8017: '宴會爭霸', 8018: '跨服商會商戰',
    8019: '押鏢衝榜', 8020: '釀酒衝榜',
    12001: '回歸活動', 13001: '皮膚運營（滑雪）', 13002: '皮膚運營（煙花）', 14001: '選美2048', 15001: '鬼市活動',
    16001: '音樂祭', 18001: '跑男活動', 19001: '大西瓜活動', 20001: '大南瓜活動', 21001: '服裝特惠禮包',
    22001: '煙火大會', 23001: '月球探險', 23002: '地底探險', 24001: '石油大亨', 25001: '飛盤掠影',
    26001: '新七日活動', 27001: '愛禮小屋', 28001: '月初簽到登錄', 29001: '月初簽到拼圖', 30001: '月初簽到轉盤',
    31001: '水滸集卡', 32001: '黑貓', 33001: '小吃街', 34001: '爬塔', 35001: '首充重置', 36001: '商會據點站',
    37001: '弓道大會', 38001: '大航海', 39001: '異形生物', 40001: '挖彩蛋', 41001: '限時招募', 42001: '直播活動',
}
RANK_ZH = {
    1: '本服個人榜', 2: '跨服個人榜', 3: '區服榜', 4: '本服商會榜', 5: '跨服商會榜', 6: '總分榜（2048）', 7: '單場榜（2048）',
    8: '據點戰個人榜', 9: '據點戰商會榜', 10: '野外戰個人榜', 11: '野外戰商會榜',
    12: '本服個人榜（new）', 13: '跨服個人榜（new）', 14: '區服榜（new）', 15: '本服商會榜（new）', 16: '跨服商會榜（new）',
    17: '總分榜（2048）（new）', 18: '單場榜（2048）（new）',
}
SCOPE_ZH = {1: '單服', 2: '雙服', 3: '多服'}


def type_group(t):
    if 1001 <= t <= 1012 or 6001 <= t <= 6003:
        return '小遊戲'
    if t in (2001, 3001, 4001, 4002, 5001, 7001):
        return '任務與商城'
    if 8001 <= t <= 8020:
        return '衝榜'
    return '專題活動'


# type → 功能ID 來源表（相對 csvdata/）與過濾欄（該欄值須等於 type）
_GEN = ('common/GeneralActivityDB.csv', 'INT_shopType')
TYPE_TABLE = {
    **{t: _GEN for t in range(1001, 1013)},
    2001: ('server/TaskLimitTimeGroupDB.csv', None),
    3001: ('server/RechargeRewardDB.csv', None),
    4001: ('server/ShopCashGroupDB.csv', None),
    4002: ('server/ShopPurchaseGroupDB.csv', None),
    5001: ('server/ShopCashGroupDB.csv', None),
    6001: ('common/PaperCutDB.csv', None), 6002: ('common/PaperCutDB.csv', None), 6003: ('common/PaperCutDB.csv', None),
    8009: ('server/ShopCashGroupDB.csv', None),
    8017: ('server/BanquetRankDB.csv', None),
    12001: ('common/ComeBackDB.csv', None),
    13001: ('common/SkinActivityDB.csv', None), 13002: ('common/SkinActivityDB.csv', None),
    14001: ('common/MG2048SetDB.csv', None),
    15001: ('server/GhostDB.csv', None),
    16001: ('common/MusicBingoSetDB.csv', None),
    18001: ('common/RunManDB.csv', None),
    19001: ('common/WatermelonSetDB.csv', None),
    20001: ('common/PumpkinSetDB.csv', None),
    22001: ('common/FireSetDB.csv', None),
    23001: ('common/MoonExplorationSetDB.csv', None), 23002: ('common/MoonExplorationSetDB.csv', None),
    24001: ('common/OilTycoonSetDB.csv', None),
    25001: ('common/FlyingDiscSet.csv', None),
    27001: ('common/GiftRoomSetDB.csv', None),
    28001: ('server/BeginMonthLogOnMasterDB.csv', None),
    29001: ('server/BeginMonthPicturePuzzleMasterDB.csv', None),
    31001: ('common/KoiKoiSetDB.csv', None),
    32001: ('common/KiteSeasonSetDB.csv', None),
    33001: ('common/FestivalSnackSetDB.csv', None),
    34001: ('common/WalkOfFameSet.csv', None),
    36001: ('server/StrongHoldMasterDB.csv', None),
    37001: ('common/ArcherySetDB.csv', None),
    38001: ('common/VoyageFunction.csv', None),
    39001: ('common/AlienCreatureSetDB.csv', None),
    41001: ('common/ActivityGachaSetDB.csv', None),
    42001: ('common/StreamingActivitySetDB.csv', None),
}
# 伺服器不讀 func_id 的 type → 鎖 0（docs/activity-func-id-hidden-rule.html）
ZERO_TYPES = {7001} | {t for t in range(8001, 8017) if t != 8009} | {8018, 8019, 8020}
# 會拿 func_id 查表、不能填 0 的衝榜 type
MUST_TYPES = {8009, 8017}
# 沒有對照表的 type 給的提示
FREE_HINT = {
    21001: '無對照表（player_shopcash.go 直接用），請自行確認',
    26001: '無對照表，請自行確認',
    30001: '無對照表，請自行確認',
    35001: '無對照表，請自行確認',
    40001: '無對照表（player_mammon.go），請自行確認',
}
# 名稱補充：某欄的 id 去別張表翻名字
REFS = {
    'common/StreamingActivitySetDB.csv': [('INT_PatronsId', 'common/PatronsDB.csv')],
    'common/ActivityGachaSetDB.csv': [('INT_PartonUp', 'common/PatronsDB.csv'), ('INT_BeautyUp', 'common/BeautyDB.csv')],
    'common/SkinActivityDB.csv': [('INT_skinId', 'common/SkinDB.csv'), ('INT_belongRole', 'common/BeautyDB.csv')],
    'common/KiteSeasonSetDB.csv': [('INT_BeautyId', 'common/BeautyDB.csv')],
    'common/KoiKoiSetDB.csv': [('INT_PatronId', 'common/PatronsDB.csv')],
}
# 獎勵群組編號規則在月球／地底這一對是反的：現行匯入檔（csvdata/Backend/act_import.json，企劃 2026-08-27 確認）
# 地底 23002 用 2230011、月球 23001 用 2230021，但依「2 + type 五位」2230011 應屬 23001。
# 這裡讓兩個 type 都列出兩個群組，並依現行資料標預設值；下拉會註明，請企劃確認。
AWARD_SHARE = {23001: (23002, 2230021), 23002: (23001, 2230011)}  # type: (也列出這個 type 的群組, 預設群組)
# ShopCashGroupDB 沒名稱，依企劃慣用的前綴標註（長的先比）
SHOPCASH_PREFIX = [('4165', '元寶商城，抽卡配套'), ('413', '老服現金禮包'), ('414', '老服金條禮包'),
                   ('416', '現金禮包商城，抽卡配套'), ('417', '現金禮包商城，直播配套')]


# ---------- 讀檔 ----------
def read_csv(rel):
    p = CSV / rel
    if not p.exists():
        return None, None
    with p.open(encoding='utf-8-sig', newline='') as f:
        rows = [r for r in csv.reader(f)]
    if not rows:
        return None, None
    return rows[0], [r for r in rows[1:] if r and r[0].strip()]


def parse_const_go():
    """回傳 (types: {id: 簡中名}, rank: {id: 簡中名}, scope: {id: 名})。types 只收 ReturnActMap 有列的。"""
    text = CONST_GO.read_text(encoding='utf-8')
    val = {}
    comment = {}
    for m in re.finditer(r'^\s*([A-Za-z0-9_]+)\s*=\s*(\d+)\s*(?://\s*(.*))?$', text, re.M):
        val[m.group(1)] = int(m.group(2))
        comment[m.group(1)] = (m.group(3) or '').strip()
    types, rank = {}, {}
    for m in re.finditer(r'act\[(\w+)\]\s*=\s*"([^"]*)"', text):
        if m.group(1) in val:
            types[val[m.group(1)]] = m.group(2)
    for m in re.finditer(r'rank\[(\w+)\]\s*=\s*"([^"]*)"', text):
        if m.group(1) in val:
            rank[val[m.group(1)]] = m.group(2)
    scope = {val[k]: comment.get(k, '') for k in ('SingleServer', 'DoubleServer', 'MultiServer') if k in val}
    return dict(sorted(types.items())), dict(sorted(rank.items())), dict(sorted(scope.items()))


def load_loc():
    hdr, rows = read_csv('localization/LanguageWordDB.csv')
    if not hdr:
        return {}
    zi = hdr.index('zh-Hant') if 'zh-Hant' in hdr else 2
    return {r[0]: r[zi].strip() for r in rows if len(r) > zi and r[zi].strip()}


_ref_cache = {}


def ref_name(rel, rid, loc):
    """去 rel 表找 id=rid 那列的 STRING_name，翻成中文。"""
    if rel not in _ref_cache:
        hdr, rows = read_csv(rel)
        m = {}
        if hdr:
            ni = next((i for i, h in enumerate(hdr) if h.startswith('STRING_') and 'name' in h.lower()), None)
            if ni is not None:
                for r in rows:
                    if len(r) > ni:
                        m[r[0].strip()] = loc.get(r[ni].strip(), '')
        _ref_cache[rel] = m
    return _ref_cache[rel].get(str(rid).strip(), '')


def func_list(rel, filter_col, type_id, loc):
    hdr, rows = read_csv(rel)
    if not hdr:
        return None
    name_i = next((i for i, h in enumerate(hdr) if h.startswith('STRING_') and ('name' in h.lower() or 'title' in h.lower())), None)
    fi = hdr.index(filter_col) if filter_col and filter_col in hdr else None
    refs = [(hdr.index(c), t) for c, t in REFS.get(rel, []) if c in hdr]
    out = []
    for r in rows:
        if not r[0].strip().lstrip('-').isdigit():
            continue
        if fi is not None and (len(r) <= fi or r[fi].strip() != str(type_id)):
            continue
        fid = int(r[0])
        parts = []
        if name_i is not None and len(r) > name_i:
            z = loc.get(r[name_i].strip(), '')
            if z:
                parts.append(z)
        for ci, rt in refs:
            if len(r) > ci and r[ci].strip() not in ('', '0'):
                z = ref_name(rt, r[ci], loc)
                if z:
                    parts.append(z)
        if rel.endswith('ShopCashGroupDB.csv'):
            s = str(fid)
            for pre, hint in SHOPCASH_PREFIX:
                if s.startswith(pre):
                    parts.append(hint)
                    break
        out.append({'id': fid, 'label': ' '.join(dict.fromkeys(parts))})
    out.sort(key=lambda x: x['id'])
    return out


def load_awards(types):
    """{type: [{'id': group, 'rank': [[榜單類型, 最大名次], ...]}]}，group 規則 2 + type 五位 + 序號。"""
    hdr, rows = read_csv('common/GeneralActivityRewardDB.csv')
    gi, ti, ri = hdr.index('INT_group'), hdr.index('INT_type'), hdr.index('INT[]_ranking')
    grp = defaultdict(lambda: defaultdict(int))
    for r in rows:
        if len(r) <= ri or not r[gi].strip().isdigit():
            continue
        g, t = int(r[gi]), int(r[ti])
        nums = [int(x) for x in re.findall(r'-?\d+', r[ri])]
        if nums:
            grp[g][t] = max(grp[g][t], max(nums))
    by_type = defaultdict(list)
    for g in sorted(grp):
        s = str(g)
        if len(s) == 7 and s[0] == '2' and int(s[1:6]) in types:
            rank = [[t, m] for t, m in sorted(grp[g].items(), key=lambda x: (-x[1], x[0]))]
            by_type[int(s[1:6])].append({'id': g, 'rank': rank})
    for t, (sib, dflt) in AWARD_SHARE.items():
        merged = [dict(x) for x in by_type.get(t, [])]
        ids = {x['id'] for x in merged}
        merged += [dict(x) for x in by_type.get(sib, []) if x['id'] not in ids]
        for x in merged:
            if x['id'] == dflt:
                x['d'] = 1
                x['note'] = '現行匯入檔用這個'
            else:
                x['note'] = f'編號規則屬於 {sib}'
        by_type[t] = merged
    return dict(by_type)


# ---------- 組資料 ----------
def build():
    types_cn, rank_cn, scope_cn = parse_const_go()
    loc = load_loc()
    tables_used = set()
    types, funcs, missing_tables = [], {}, []
    for t, name in types_cn.items():
        entry = {'id': t, 'name': name, 'zh': TYPE_ZH.get(t, ''), 'group': type_group(t), 'mode': 'free', 'table': '', 'hint': ''}
        if t in ZERO_TYPES:
            entry['mode'] = 'zero'
        elif t in TYPE_TABLE:
            rel, fcol = TYPE_TABLE[t]
            lst = func_list(rel, fcol, t, loc)
            if lst is None:
                missing_tables.append((t, rel))
                entry['hint'] = f'找不到 {rel}'
            else:
                entry['mode'] = 'must' if t in MUST_TYPES else 'list'
                entry['table'] = rel.split('/')[-1].replace('.csv', '')
                funcs[str(t)] = lst
                tables_used.add(rel)
        else:
            entry['hint'] = FREE_HINT.get(t, '無對照表，請自行確認')
        types.append(entry)
    awards = {str(k): v for k, v in load_awards(types_cn).items()}
    tables_used.add('common/GeneralActivityRewardDB.csv')
    sample = json.loads(SAMPLE_JSON.read_text(encoding='utf-8')) if SAMPLE_JSON.exists() else []

    # 範例用過的 (type, func) 標「現行」，下拉裡比較好找
    used = {(f['type'], f['func_id']) for a in sample for f in a.get('act_func', [])}
    for t, lst in funcs.items():
        for o in lst:
            if (int(t), o['id']) in used:
                o['u'] = 1

    # 直播 42001：獎勵群組 = 2420010 + 套組序號（4200105 → 2420015），只收 GeneralActivityRewardDB 真的有的
    award_by_func = {}
    stream_awards = {x['id'] for x in awards.get('42001', [])}
    for o in funcs.get('42001', []):
        g = 2420010 + (o['id'] - 4200100)
        if 4200100 < o['id'] < 4200200 and g in stream_awards:
            award_by_func.setdefault('42001', {})[str(o['id'])] = g

    bundles, bundle_warn = load_bundles(funcs)
    data = {
        'generated': datetime.now(TZ).strftime('%Y-%m-%d %H:%M'),
        'csvVer': git_ver(CSV),          # 網頁標題下方顯示：這份網頁是用哪一版 csvdata 產的
        'goVer': git_ver(CONST_GO),
        'types': types,
        'funcs': funcs,
        'awards': awards,
        'awardByFunc': award_by_func,
        'bundles': bundles,
        'bundlesSource': bundles_source(),
        'bundlesRaw': json.loads(BUNDLES_JSON.read_text(encoding='utf-8')) if BUNDLES_JSON.exists() else {},
        'serverGroups': load_server_groups()[0],
        'serverGroupsSource': load_server_groups()[1],
        'rank': {str(k): RANK_ZH.get(k, v) for k, v in rank_cn.items()},
        'scope': {str(k): SCOPE_ZH.get(k, v) for k, v in scope_cn.items()},
        'sample': sample,
    }
    return data, len(tables_used), missing_tables + bundle_warn


# ---------- 配套矩陣：試算表 ↔ json ----------
def fetch_sheet_bundles(timeout=15):
    """抓試算表「活動排名群組整理」分頁，轉成與 activity-bundles.json 相同結構的 general／gacha。"""
    url = (f'https://docs.google.com/spreadsheets/d/{SHEET_ID}/gviz/tq?tqx=out:csv&sheet='
           + urllib.parse.quote(BUNDLE_SHEET))
    with urllib.request.urlopen(url, timeout=timeout) as r:
        text = r.read().decode('utf-8-sig')
    rows = list(csv.reader(io.StringIO(text)))
    return bundles_from_sheet_rows(rows)


def bundles_from_sheet_rows(rows):
    """分頁 S:AC（欄 18～28）是主遊戲矩陣：type｜名稱｜對應檔期限時活動｜現金禮包｜金條禮包｜累儲任務｜｜老服限時任務｜老服現金禮包｜老服金條禮包｜老服累儲任務。
    AE:AI（欄 30～34）是抽卡：功能ID｜活動類型｜名稱｜现金礼包商城｜元宝商城。"""
    hdr = [c.strip() for c in rows[0]]
    col = {hdr[i]: i for i in range(18, min(29, len(hdr))) if hdr[i]}
    need = ['老服限時任務', '老服累儲任務', '老服現金禮包', '老服金條禮包', '對應檔期限時活動', '累儲任務', '現金禮包', '金條禮包']
    lack = [n for n in need if n not in col]
    if lack:
        raise ValueError(f'分頁 S:AC 表頭缺 {lack}，欄位可能被移動了')
    general = {}
    for r in rows[1:]:
        if len(r) <= 28 or not r[18].strip().isdigit():
            continue
        t = int(r[18])
        if not 1001 <= t <= 1012:
            continue
        cells = {n: r[col[n]].strip() for n in need}
        if not all(v.isdigit() for v in cells.values()):
            continue
        general[str(t)] = {'name': r[19].strip(), 'sets': [
            {'name': '老服配套', 'rows': [
                {'type': 2001, 'func': int(cells['老服限時任務'])}, {'type': 3001, 'func': int(cells['老服累儲任務'])},
                {'type': 4001, 'func': int(cells['老服現金禮包'])}, {'type': 5001, 'func': int(cells['老服金條禮包'])}]},
            {'name': '對應檔期配套', 'rows': [
                {'type': 2001, 'func': int(cells['對應檔期限時活動'])}, {'type': 3001, 'func': int(cells['累儲任務'])},
                {'type': 4001, 'func': int(cells['現金禮包'])}, {'type': 5001, 'func': int(cells['金條禮包'])}]},
        ]}
    gacha = {}
    for r in rows[1:]:
        if len(r) > 34 and r[30].strip().isdigit() and r[31].strip() == '41001' and r[33].strip().isdigit() and r[34].strip().isdigit():
            gacha[r[30].strip()] = {'name': r[32].strip(), 'sets': [{'name': '抽卡配套', 'rows': [
                {'type': 3001, 'func': 4120201},
                {'type': 4001, 'func': int(r[33]), 'group': 41001},
                {'type': 5001, 'func': int(r[34]), 'group': 41001}]}]}
    if not general or not gacha:
        raise ValueError(f'分頁解析結果不完整：主遊戲 {len(general)}、抽卡 {len(gacha)}')
    return {'general': general, 'gacha': gacha}


def diff_bundles(old, new):
    """比對 general／gacha 兩區，回傳差異描述清單。"""
    out = []
    for sec in ('general', 'gacha'):
        a, b = old.get(sec, {}), new.get(sec, {})
        for k in sorted(set(a) | set(b), key=lambda x: int(x)):
            if k not in a:
                out.append(f'{sec} {k} {b[k].get("name", "")}：試算表新增')
            elif k not in b:
                out.append(f'{sec} {k} {a[k].get("name", "")}：試算表已移除')
            else:
                ra = {(s['name'], r['type']): (r['func'], r.get('group', 0)) for s in a[k]['sets'] for r in s['rows']}
                rb = {(s['name'], r['type']): (r['func'], r.get('group', 0)) for s in b[k]['sets'] for r in s['rows']}
                for key in sorted(set(ra) | set(rb)):
                    if ra.get(key) != rb.get(key):
                        out.append(f'{sec} {k} {b[k].get("name", "")} {key[0]} type {key[1]}：json {ra.get(key)} → 試算表 {rb.get(key)}')
                if a[k].get('name') != b[k].get('name'):
                    out.append(f'{sec} {k} 名稱：{a[k].get("name")} → {b[k].get("name")}')
    return out


def sync_bundles(sync: bool):
    """預設只比對並警告；sync=True 才把試算表內容寫進 json。回傳 (警告清單, 是否有寫入)。"""
    local = json.loads(BUNDLES_JSON.read_text(encoding='utf-8')) if BUNDLES_JSON.exists() else {}
    try:
        remote = fetch_sheet_bundles()
    except Exception as e:  # noqa: BLE001
        return [f'連不到試算表「{BUNDLE_SHEET}」分頁（{e}），這次照用 json'], False
    diffs = diff_bundles(local, remote)
    if not sync:
        if not diffs:
            return [], False
        return [f'配套矩陣：json 與試算表有 {len(diffs)} 處不同（沒有更新，要更新加 --sync-bundles）'] + ['    ' + d for d in diffs], False
    now = datetime.now(TZ).strftime('%Y-%m-%d %H:%M +0800')
    payload = {
        '_comment': [
            '配套矩陣的「內建快照」：主活動 → 配套功能ID。gen-activity-form.py 把它塞進 activity-form.html。',
            '真正在用的版本在表單的「設定」頁，存在後台的 data.db。企劃在那裡改，不在這裡、也不在試算表。',
            '這個檔只在後台是空的時候（第一次開）當起點。要更新它：表單「設定 › 匯出設定」複製過來，或跑 --sync-sheet 從試算表重抓。',
            'stream（直播配套）當初不在試算表上，依現行匯入檔固定 4170001 帶分組 42001。',
        ],
        '_source': {'sheet_id': SHEET_ID, 'tab': BUNDLE_SHEET, 'synced_at': now},
        'general': remote['general'],
        'gacha': remote['gacha'],
        'stream': STREAM_BUNDLE,
    }
    BUNDLES_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return [f'配套矩陣：已依試算表更新 json，{len(diffs)} 處變更'] + ['    ' + d for d in diffs], True


# ---------- 日期 → 跨服分組：試算表 ↔ json ----------
def fetch_sheet_rows_xlsx(sheet_name, timeout=60):
    """下載整本試算表的 xlsx（CSV／gviz 會把日期欄輸出成 '8/24' 沒年份，xlsx 才是真日期）。
    需要 openpyxl：`uv run --with openpyxl gen-activity-form.py --sync-sheet`。回傳 list[list[值]]，日期轉 'YYYY-MM-DD'。"""
    import datetime as _dt
    try:
        import openpyxl
    except ImportError:
        raise RuntimeError('缺 openpyxl，請用 `uv run --with openpyxl` 跑本工具')
    url = f'https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=xlsx'
    with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as tmp:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            tmp.write(r.read())
        path = tmp.name
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    if sheet_name not in wb.sheetnames:
        raise ValueError(f'試算表沒有「{sheet_name}」分頁')
    rows = []
    for row in wb[sheet_name].iter_rows(max_row=8, values_only=True):
        rows.append([v.strftime('%Y-%m-%d') if isinstance(v, (_dt.date, _dt.datetime)) else v for v in row])
    wb.close()
    return rows


def server_groups_from_rows(rows):
    """找出「抽卡活動分服」列、「一般活動分服」列、日期列，組成 {date: {'general': [[...]], 'gacha': [[...]]}}。"""
    def find_row(label):
        for r in rows:
            if any(isinstance(c, str) and c.strip() == label for c in r):
                return r
        raise ValueError(f'「{SERVER_SHEET}」找不到標籤 {label}')
    gacha_row = find_row('抽卡活動分服')
    general_row = find_row('一般活動分服')
    date_row = max(rows, key=lambda r: sum(1 for c in r if isinstance(c, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', c)))
    out = {}
    for i, d in enumerate(date_row):
        if not (isinstance(d, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', d)):
            continue
        entry = {}
        for key, row in (('general', general_row), ('gacha', gacha_row)):
            v = row[i] if i < len(row) else None
            if isinstance(v, str) and v.strip().startswith('['):
                try:
                    g = json.loads(v)
                    if g and all(isinstance(x, list) and x for x in g):
                        entry[key] = g
                except ValueError:
                    pass
        if entry:
            out[d] = entry
    if len(out) < 5:
        raise ValueError(f'「{SERVER_SHEET}」只解析到 {len(out)} 天，格式可能變了')
    return out


def sync_server_groups(sync: bool):
    local = json.loads(SERVER_JSON.read_text(encoding='utf-8')) if SERVER_JSON.exists() else {}
    try:
        remote = server_groups_from_rows(fetch_sheet_rows_xlsx(SERVER_SHEET))
    except Exception as e:  # noqa: BLE001
        return [f'抓不到試算表「{SERVER_SHEET}」分頁（{e}），這次照用 json'], False
    old = local.get('groups', {})
    diffs = []
    for d in sorted(set(old) | set(remote)):
        if old.get(d) != remote.get(d):
            diffs.append(f'{d}：json {json.dumps(old.get(d), ensure_ascii=False)} → 試算表 {json.dumps(remote.get(d), ensure_ascii=False)}')
    if not sync:
        if not diffs:
            return [], False
        return [f'跨服分組表：json 與試算表有 {len(diffs)} 天不同（沒有更新，要更新加 --sync-sheet）'] + ['    ' + d for d in diffs[:20]], False
    now = datetime.now(TZ).strftime('%Y-%m-%d %H:%M +0800')
    payload = {
        '_comment': [
            '跨服分組表的「內建快照」：開始日 → 跨服分組。一般／直播用 general，抽卡用 gacha。',
            '真正在用的版本在表單的「設定」頁，存在後台的 data.db。企劃在那裡改，不在這裡、也不在試算表。',
            '這個檔只在後台是空的時候（第一次開）當起點。要更新它：表單「設定 › 匯出設定」複製過來，或跑 --sync-sheet 從試算表重抓。',
        ],
        '_source': {'sheet_id': SHEET_ID, 'tab': SERVER_SHEET, 'synced_at': now},
        'groups': remote,
    }
    SERVER_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return [f'跨服分組表：已依試算表更新 json，{len(diffs)} 天變更，共 {len(remote)} 天'] + ['    ' + d for d in diffs[:20]], True


def load_server_groups():
    if not SERVER_JSON.exists():
        return {}, {}
    raw = json.loads(SERVER_JSON.read_text(encoding='utf-8'))
    return raw.get('groups', {}), raw.get('_source', {})


def load_bundles(funcs):
    """activity-bundles.json → {type: {'*' 或 func: [{'name', 'rows': [{'type','func','group'}]}]}}。
    順便檢查配套的功能ID 真的在對應表裡。"""
    if not BUNDLES_JSON.exists():
        return {}, []
    raw = json.loads(BUNDLES_JSON.read_text(encoding='utf-8'))
    out, warn = {}, []

    def norm(sets, label):
        res = []
        for s in sets:
            rows = []
            for r in s['rows']:
                ids = {o['id'] for o in funcs.get(str(r['type']), [])}
                if ids and r['func'] not in ids:
                    warn.append((f'配套 {label} {s["name"]}', f'type {r["type"]} func {r["func"]} 不在對照表'))
                rows.append({'type': r['type'], 'func': r['func'], 'group': r.get('group', 0)})
            res.append({'name': s['name'], 'rows': rows})
        return res

    for t, v in raw.get('general', {}).items():
        out.setdefault(str(t), {})['*'] = norm(v['sets'], f'{t} {v.get("name", "")}')
    for f, v in raw.get('gacha', {}).items():
        out.setdefault('41001', {})[str(f)] = norm(v['sets'], f'41001 {f}')
    for f, v in (raw.get('stream') or STREAM_BUNDLE).items():
        out.setdefault('42001', {})[str(f)] = norm(v['sets'], f'42001 {f}')
    return out, warn


def bundles_source():
    if not BUNDLES_JSON.exists():
        return {}
    raw = json.loads(BUNDLES_JSON.read_text(encoding='utf-8'))
    return raw.get('_source', {})


def check_sample(data):
    """範例裡功能ID 不在對照表的筆數（理想 0）。"""
    tb = {t['id']: t for t in data['types']}
    bad = []
    for a in data['sample']:
        for f in a.get('act_func', []):
            t = tb.get(f['type'])
            if not t:
                bad.append(f'{a["_id"]}: type {f["type"]} 不在 const.go ReturnActMap')
                continue
            if t['mode'] in ('list', 'must'):
                ids = {x['id'] for x in data['funcs'].get(str(f['type']), [])}
                if f['func_id'] not in ids:
                    bad.append(f'{a["_id"]}: type {f["type"]} func {f["func_id"]} 不在 {t["table"]}')
            aw = data['awards'].get(str(f['type']), [])
            g = f.get('award_group', 0)
            if g and not any(x['id'] == g for x in aw):
                bad.append(f'{a["_id"]}: type {f["type"]} award {g} 不在 GeneralActivityRewardDB 的 2+type 規則內')
            elif g:
                rk = next(x['rank'] for x in aw if x['id'] == g)
                if rk != f.get('rank_type', []):
                    bad.append(f'{a["_id"]}: type {f["type"]} award {g} rank_type {f.get("rank_type")} 與推出的 {rk} 不同')
            abf = data['awardByFunc'].get(str(f['type']), {}).get(str(f['func_id']))
            if abf is not None and g and abf != g:
                bad.append(f'{a["_id"]}: type {f["type"]} func {f["func_id"]} award {g} 與規則推出的 {abf} 不同')
        # 跨服分組：依開始日查表，應與匯入檔一致
        sg = data['serverGroups']
        if sg and a.get('act_func'):
            d = datetime.fromtimestamp(a['start_at'], TZ).strftime('%Y-%m-%d')
            kind = 'gacha' if str(a['_id']).endswith('3') else 'general'
            exp = sg.get(d, {}).get(kind)
            if exp is None:
                bad.append(f'{a["_id"]}: 開始日 {d} 在跨服分組表沒有 {kind} 資料')
            elif exp != a['act_func'][0]['cross_server']:
                bad.append(f'{a["_id"]}: 開始日 {d} 跨服分組 匯入檔 {a["act_func"][0]["cross_server"]} ≠ 表 {exp}')
    return bad


def git_ver(path):
    """回傳 path 在 git 裡最後一次改動的「短 hash 日期」，例如 a1b2c3d 2026-09-08；不在 git 或沒裝 git 就回「未知版本」。"""
    import subprocess
    try:
        out = subprocess.run(['git', '-C', str(REPO), 'log', '-1', '--format=%h %cs', '--', str(path)],
                             capture_output=True, text=True, timeout=20)
        s = out.stdout.strip()
        return s if out.returncode == 0 and s else '未知版本'
    except Exception:
        return '未知版本'


def render(data, table_count, body_only):
    tpl = TEMPLATE.read_text(encoding='utf-8')
    css = CSS_FILE.read_text(encoding='utf-8')
    js_files = sorted(JS_DIR.glob('*.js'))
    js = "(() => {\n'use strict';\n" + '\n'.join(f"// ===== {p.name} =====\n" + p.read_text(encoding='utf-8').rstrip('\n') for p in js_files) + '\n})();\n'
    payload = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')   # 防 </script> 提早結束
    html = tpl.replace('__CSS__', css).replace('__JS__', js)
    html = (html.replace('__DATA__', payload).replace('__GENERATED__', data['generated']).replace('__TABLE_COUNT__', str(table_count))
            .replace('__CSV_VER__', data['csvVer']).replace('__GO_VER__', data['goVer']))
    if body_only:
        return html
    cut = html.index('<div class="app">')
    head, body = html[:cut], html[cut:]
    return ('<!DOCTYPE html>\n<html lang="zh-Hant">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f'{head}</head>\n<body>\n{body}</body>\n</html>\n')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--repo', default=os.environ.get('GAME_REPO'), help=r'遊戲 repo 位置（要有 gameserver/ 與 csvdata/）。預設自動找；也可設環境變數 GAME_REPO')
    out_default = Path(tempfile.gettempdir()) / 'activity-form' / 'index.html'
    ap.add_argument('--out', default=str(out_default), help=f'輸出檔（預設 {out_default}，暫存區、不進 repo，直接 scp 上機器）')
    ap.add_argument('--body-only', action='store_true', help='不含 <html><head><body> 外殼（給 Artifact 用）')
    ap.add_argument('--sync-sheet', action='store_true',
                    help='從試算表重抓 activity-bundles.json（活動排名群組整理）與 activity-server-groups.json（活動排程老服分組）。只有第一次搬家用得到，需要 openpyxl')
    args = ap.parse_args()

    set_repo(find_repo(args.repo))
    print(f'[repo] {REPO}')
    for p in (CONST_GO, LOC_CSV, AWARD_CSV, TEMPLATE, CSS_FILE):
        if not p.exists():
            sys.exit(f'找不到 {p}')
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    if not any(JS_DIR.glob('*.js')):
        sys.exit(f'找不到 {JS_DIR}/*.js')
    bundle_msgs = (sync_bundles(True)[0] + sync_server_groups(True)[0]) if args.sync_sheet else []
    for m in bundle_msgs:
        print('  ⚠ ' + m if not m.startswith('    ') else m)
    data, table_count, missing = build()
    out = Path(args.out)
    out.write_text(render(data, table_count, args.body_only), encoding='utf-8')

    n_list = sum(1 for t in data['types'] if t['mode'] in ('list', 'must'))
    n_zero = sum(1 for t in data['types'] if t['mode'] == 'zero')
    n_free = sum(1 for t in data['types'] if t['mode'] == 'free')
    print(f'[type] {len(data["types"])} 個：有對照表 {n_list}、鎖 0 {n_zero}、自由填 {n_free}')
    print(f'[func] {sum(len(v) for v in data["funcs"].values())} 筆功能ID，來自 {table_count} 張表')
    print(f'[award] {sum(len(v) for v in data["awards"].values())} 個獎勵群組，涵蓋 {len(data["awards"])} 個 type')
    print(f'[bundle] 一般 {len([k for k, v in data["bundles"].items() if "*" in v and k not in ("42001",)])} 個主遊戲、'
          f'抽卡 {len(data["bundles"].get("41001", {}))} 套、直播 {len(data["bundles"].get("42001", {}))} 套；'
          f'直播獎勵群組規則 {len(data["awardByFunc"].get("42001", {}))} 筆')
    print(f'[sample] {len(data["sample"])} 個活動')
    for t, rel in missing:
        print(f'  ⚠ {t}：{rel}')
    bad = check_sample(data)
    for b in bad:
        print('  ⚠ 範例:', b)
    print(f'[版本] csvdata {data["csvVer"]}；const.go {data["goVer"]}；產出 {data["generated"]}')
    print(f'[設定] 內建配套矩陣 {sum(len(v) for v in data["bundles"].values())} 組、跨服分組表 {len(data["serverGroups"])} 天（後台有資料時以「設定」頁為準）')
    print(f'[輸出] {out}（{out.stat().st_size // 1024} KB）；範例對不上 {len(bad)} 筆')
    return 1 if (missing or bad) else 0


if __name__ == '__main__':
    sys.exit(main())
