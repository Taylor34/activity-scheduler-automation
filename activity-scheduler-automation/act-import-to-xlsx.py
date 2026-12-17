#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""act_import.json → 後台活動控制表.xlsx 轉檔＋發布工具。

流程（接在 gen-activity-import.py 之後跑）：
  1. 讀 temp/act_import.json（gen-activity-import.py 的產出）。
  2. 轉成 temp/後台活動控制表.xlsx——格式參照
     <act_import_dir>/sample/後台活動控制表_sample.xlsx：
       - 工作表「總表(event_all)」：每個活動一列（_id／start_at／end_at／
         format_start／format_end／status／long／remark），format_* 為
         +0800 的日期儲存格（顯示格式 yyyy/m/d hh:mm:ss）。
       - 工作表「活動細項("act_func")」：每個 act_func 一列，list 欄位
         （act_param／act_banner／rank_type／cross_server）以緊湊 JSON 字串呈現。
       - 儲存格樣式同 sample：表頭新細明體 11 粗體＋黃底（總表 start_at／
         end_at 兩欄紅底）＋細框線＋置中；資料列一律水平垂直置中、無框線。
  3. 轉檔成功後，把 temp/act_import.json 與 temp/後台活動控制表.xlsx
     搬到 config.json 的 act_import_dir（相對本腳本目錄；預設
     ../../../csvdata/Backend），同名檔直接覆蓋。

gen-activity-import.py 不讀 config.json、也不做搬移；搬移只由本工具負責。
需要 openpyxl（python-mcp 環境已內建；裸 python3 可用
`uv run --with openpyxl act-import-to-xlsx.py`）。
"""

import json
import os
import sys
from datetime import datetime, timedelta, timezone

try:
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
except ImportError:
    sys.exit('缺少 openpyxl 套件：請透過 python-mcp 執行本工具，'
             '或改用 `uv run --with openpyxl act-import-to-xlsx.py`。')

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(SCRIPT_DIR, 'config.json')
TEMP_DIR = os.path.join(SCRIPT_DIR, 'temp')
JSON_NAME = 'act_import.json'
XLSX_NAME = '後台活動控制表.xlsx'

TZ_CST = timezone(timedelta(hours=8))          # 活動時間一律 +0800
DATE_NUMFMT = 'yyyy/m/d\\ hh:mm:ss'            # 與 sample 相同的顯示格式

SHEET1_NAME = '總表(event_all)'
SHEET1_HEADERS = ['活動ID("_id")', '開始日期("start_at")', '結束日期("end_at")',
                  '"format_start"', '"format_end"', '活動狀態("status")',
                  '時間類型("long")', '備註("remark")']
SHEET1_WIDTHS = [16.4, 23.9, 22.6, 18.5, 18.5, 21.9, 20.1, 40.0]

SHEET2_NAME = '活動細項("act_func")'
SHEET2_HEADERS = ['活動ID("_id")', '活動Type ("type")', '功能ID("func_id")',
                  '活動參數("act_param")', '活動banner("act_banner")',
                  '排行榜類型("rank_type")', '跨服範圍("cross_server")',
                  '跨服類型("cross_scope")', '排名獎勵群組("award_group")']
SHEET2_WIDTHS = [16.4, 18.8, 18.9, 24.5, 27.0, 26.5, 27.0, 29.0, 32.3]

# 儲存格樣式（比照 sample/後台活動控制表_sample.xlsx）
HEADER_FONT = Font(name='新細明體', size=11, bold=True)
FILL_YELLOW = PatternFill('solid', fgColor='FFFFFF00')
FILL_RED = PatternFill('solid', fgColor='FFFF0000')
THIN_BORDER = Border(*(Side(style='thin'),) * 4)
CENTER = Alignment(horizontal='center', vertical='center')
SHEET1_RED_COLS = {2, 3}      # 總表 start_at／end_at 表頭紅底，其餘黃底


def style_sheet(ws, red_cols=()):
    for cell in ws[1]:
        cell.font = HEADER_FONT
        cell.fill = FILL_RED if cell.column in red_cols else FILL_YELLOW
        cell.border = THIN_BORDER
        cell.alignment = CENTER
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = CENTER


def compact_json(value):
    """list 欄位輸出成無空白的 JSON 字串（同 sample：[0,0,0,0]）。"""
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def unix_to_cst(ts):
    return datetime.fromtimestamp(ts, tz=TZ_CST).replace(tzinfo=None)


def build_xlsx(acts, out_path):
    wb = openpyxl.Workbook()

    ws1 = wb.active
    ws1.title = SHEET1_NAME
    ws1.append(SHEET1_HEADERS)
    for act in acts:
        ws1.append([act['_id'], act['start_at'], act['end_at'],
                    unix_to_cst(act['start_at']), unix_to_cst(act['end_at']),
                    act.get('status', 0), act.get('long', 0), act.get('remark', '')])
    for row in ws1.iter_rows(min_row=2, min_col=4, max_col=5):
        for cell in row:
            cell.number_format = DATE_NUMFMT
    for i, w in enumerate(SHEET1_WIDTHS, 1):
        ws1.column_dimensions[get_column_letter(i)].width = w
    style_sheet(ws1, SHEET1_RED_COLS)

    ws2 = wb.create_sheet(SHEET2_NAME)
    ws2.append(SHEET2_HEADERS)
    func_rows = 0
    for act in acts:
        for f in act.get('act_func', []):
            ws2.append([act['_id'], f['type'], f['func_id'],
                        compact_json(f['act_param']), compact_json(f['act_banner']),
                        compact_json(f['rank_type']), compact_json(f['cross_server']),
                        f['cross_scope'], f['award_group']])
            func_rows += 1
    for i, w in enumerate(SHEET2_WIDTHS, 1):
        ws2.column_dimensions[get_column_letter(i)].width = w
    style_sheet(ws2)

    wb.save(out_path)
    return func_rows


def main():
    src_json = os.path.join(TEMP_DIR, JSON_NAME)
    if not os.path.isfile(src_json):
        sys.exit(f'找不到 {src_json}——請先跑 gen-activity-import.py 產出。')

    with open(CONFIG_PATH, encoding='utf-8') as f:
        cfg = json.load(f)
    out_dir = os.path.normpath(os.path.join(SCRIPT_DIR, cfg['act_import_dir']))
    if not os.path.isdir(out_dir):
        sys.exit(f'act_import_dir 不存在：{out_dir}（csvdata submodule 尚未拉取？）')

    with open(src_json, encoding='utf-8') as f:
        acts = json.load(f)

    tmp_xlsx = os.path.join(TEMP_DIR, XLSX_NAME)
    func_rows = build_xlsx(acts, tmp_xlsx)
    print(f'已產出 {tmp_xlsx}：總表 {len(acts)} 活動、細項 {func_rows} 列')

    # 轉檔成功才搬移（os.replace：同檔名直接覆蓋）
    for name in (JSON_NAME, XLSX_NAME):
        src = os.path.join(TEMP_DIR, name)
        dst = os.path.join(out_dir, name)
        os.replace(src, dst)
        print(f'已搬移並覆蓋：{dst}')


if __name__ == '__main__':
    main()
