// ---------- 設定頁：配套矩陣、跨服分組表 ----------
function funcSelect(type, cur, attrs) {
  const list = funcList(type); cur = Number(cur) || 0; const ok = !cur || inList(type, cur);
  let h = `<select ${attrs} class="${ok ? '' : 'bad'}"><option value="0"${cur ? '' : ' selected'}>（無）</option>`;
  if (cur && !ok) h += `<option value="${cur}" selected>⚠ ${cur}（不在表裡）</option>`;
  h += list.map(o => `<option value="${o.id}"${o.id === cur ? ' selected' : ''}>${o.id}${o.label ? ' · ' + esc(o.label) : ''}${o.u ? ' ✓現行' : ''}</option>`).join('');
  return h + '</select>';
}
const setRow = (sets, si, type) => { const s = (sets || [])[si]; return s ? s.rows.find(r => Number(r.type) === type) : null; };
function renderSettings() {
  const s = settings(); const raw = s.bundlesRaw; const bs = DATA.bundlesSource || {}, ss = DATA.serverGroupsSource || {};
  const gen = Object.entries(raw.general || {}).sort((a, b) => a[0] - b[0]);
  const gacha = Object.entries(raw.gacha || {}).sort((a, b) => a[0] - b[0]);
  const GEN_COLS = [[2001, '限時任務 2001'], [3001, '累儲任務 3001'], [4001, '現金禮包 4001'], [5001, '金條禮包 5001']];
  const genTable = si => `<div class="tablewrap"><table class="funcs set"><colgroup><col style="width:64px"><col style="width:110px"><col><col><col><col></colgroup>
    <thead><tr><th>type</th><th>主遊戲</th>${GEN_COLS.map(c => `<th>${c[1]}</th>`).join('')}</tr></thead><tbody>`
    + gen.map(([t, v]) => `<tr><td class="mono">${t}</td><td>${esc(v.name || typeZh(Number(t)))}</td>${GEN_COLS.map(([ty]) => { const r = setRow(v.sets, si, ty); return `<td>${funcSelect(ty, r ? r.func : 0, `data-s="gen" data-t="${t}" data-set="${si}" data-type="${ty}"`)}</td>`; }).join('')}</tr>`).join('')
    + '</tbody></table></div>';
  const GACHA_COLS = [[3001, '充值任務 3001'], [4001, '現金禮包商城 4001（分組 41001）'], [5001, '元寶商城 5001（分組 41001）']];
  const usedG = new Set(gacha.map(([f]) => Number(f)));
  const gachaTable = `<div class="tablewrap"><table class="funcs set"><colgroup><col style="width:96px"><col style="width:22%"><col><col><col><col style="width:44px"></colgroup>
    <thead><tr><th>套組功能ID</th><th>名稱</th>${GACHA_COLS.map(c => `<th>${c[1]}</th>`).join('')}<th></th></tr></thead><tbody>`
    + gacha.map(([f, v]) => `<tr><td class="mono">${f}</td><td><input data-s="gachaName" data-f="${f}" value="${esc(v.name || '')}"></td>${GACHA_COLS.map(([ty]) => { const r = setRow(v.sets, 0, ty); return `<td>${funcSelect(ty, r ? r.func : 0, `data-s="gacha" data-f="${f}" data-type="${ty}"`)}</td>`; }).join('')}<td class="rowtools"><button type="button" class="btn icon" data-s="gachaDel" data-f="${f}" title="刪除套組">✕</button></td></tr>`).join('')
    + `<tr><td colspan="6"><select data-s="gachaAdd"><option value="0">＋ 新增套組…（從 ActivityGachaSetDB 選）</option>${funcList(41001).filter(o => !usedG.has(o.id)).map(o => `<option value="${o.id}">${o.id}${o.label ? ' · ' + esc(o.label) : ''}</option>`).join('')}</select></td></tr></tbody></table></div>`;
  const st = setRow(((raw.stream || {})['*'] || {}).sets, 0, 4001);
  const sg = s.serverGroups || {}; const dates = Object.keys(sg).sort();
  const sgTable = `<div class="tablewrap"><table class="funcs set"><colgroup><col style="width:120px"><col><col><col style="width:44px"></colgroup>
    <thead><tr><th>開始日</th><th>一般／直播用（一般活動分服）</th><th>抽卡用（抽卡活動分服）</th><th></th></tr></thead><tbody>`
    + dates.map(d => `<tr><td class="mono">${d}</td><td><input class="mono" data-s="sg" data-d="${d}" data-k="general" value="${esc(sg[d].general ? formatCross(sg[d].general) : '')}" placeholder="例：1-33, 34-36"></td><td><input class="mono" data-s="sg" data-d="${d}" data-k="gacha" value="${esc(sg[d].gacha ? formatCross(sg[d].gacha) : '')}" placeholder="沒有就留空"></td><td class="rowtools"><button type="button" class="btn icon" data-s="sgDel" data-d="${d}" title="刪除這天">✕</button></td></tr>`).join('')
    + `<tr><td colspan="4"><input type="date" id="sgNewDate"> <button type="button" class="btn sm" data-s="sgAdd">＋ 新增日期</button> <span class="hint">只填有活動開始的日期。一般／直播每 3 天一期、抽卡每 7 天。</span></td></tr></tbody></table></div>`;
  $('#panel').innerHTML = `<div class="act-card">
    <div class="act-head">
      <div class="field grow"><span>設定</span><span class="hint">「匯出設定」把目前內容存成 json，給程式更新專案裡的內建預設值（只在後台是空的時候當起點）。<br>${s.edited ? '<b>最後修改 ' + esc(s.edited) + '</b>' : '尚未修改'}</span></div>
      <div class="act-tools"><button type="button" class="btn" data-s="export">匯出設定</button><button type="button" class="btn" data-s="import">匯入設定</button><button type="button" class="btn danger" data-s="reset">重設為內建</button></div>
    </div>
    <div class="set-sec"><h3>一般活動主遊戲 → 老服配套（現行用法）</h3><p class="hint">選了主遊戲，這四筆自動加進活動；換主遊戲會跟著換。</p>${genTable(0)}
      <details><summary class="hint">對應檔期配套（目前沒在用，展開才看得到）</summary>${genTable(1)}</details></div>
    <div class="set-sec"><h3>限時招募 41001 套組 → 抽卡配套</h3><p class="hint">選了套組功能ID，這三筆自動加進活動。新增套組時會依編號規律先填好（4160000＋序號、4165000＋序號），請確認。</p>${gachaTable}</div>
    <div class="set-sec"><h3>直播 42001 → 直播配套</h3><p class="hint">任何直播套組都配這一筆，帶分組 42001。</p><div style="max-width:420px">${funcSelect(4001, st ? st.func : 0, 'data-s="stream" data-type="4001"')}</div></div>
    <div class="set-sec"><h3>跨服分組表（開始日 → 跨服分組）</h3><p class="hint">活動依開始日在這裡查。寫法：每組用逗號隔開，連號用 -。這就是試算表「活動排程老服分組」第 2、3、5 列。</p>${sgTable}</div>
  </div>`;
}
function settingsAsJson(which) {
  const s = settings(); const src = k => Object.assign({}, k === 'bundles' ? (DATA.bundlesSource || {}) : (DATA.serverGroupsSource || {}), s.edited ? { edited_in_form: s.edited } : {});
  if (which === 'bundles') return formatJson(Object.assign({ _comment: (DATA.bundlesRaw || {})._comment || [], _source: src('bundles') }, { general: s.bundlesRaw.general || {}, gacha: s.bundlesRaw.gacha || {}, stream: s.bundlesRaw.stream || {} }));
  return formatJson({ _comment: ['日期 → 跨服分組。表單依活動開始日自動帶入 cross_server；一般／直播用 general，抽卡用 gacha。', '本檔由表單「設定 › 匯出設定」產生。'], _source: src('sg'), groups: s.serverGroups });
}
function openExportSettings() {
  openDlg('匯出設定', `<p class="hint">選一個檔，複製內容覆蓋專案裡同名的檔，再重跑 gen-activity-form.py。</p>
    <select id="setWhich"><option value="bundles">activity-bundles.json（配套矩陣）</option><option value="sg">activity-server-groups.json（跨服分組表）</option></select>
    <textarea class="code" id="setText" readonly>${esc(settingsAsJson('bundles'))}</textarea>`,
    `<span class="msg" id="setMsg"></span><button type="button" class="btn primary" id="setCopy">複製</button>`);
  $('#setWhich').onchange = () => { $('#setText').value = settingsAsJson($('#setWhich').value); $('#setMsg').textContent = ''; };
  $('#setCopy').onclick = () => copyText($('#setText').value, $('#setMsg'));
}
function openImportSettings() {
  openDlg('匯入設定', `<p class="hint">貼上 activity-bundles.json 或 activity-server-groups.json 的內容，會自動判斷是哪一種。</p><textarea class="code" id="setImp"></textarea>`,
    `<span class="msg" id="setImpMsg"></span><button type="button" class="btn" data-close>取消</button><button type="button" class="btn primary" id="setImpOk">匯入</button>`);
  $('#setImpOk').onclick = () => {
    let v; try { v = JSON.parse($('#setImp').value); } catch (e) { $('#setImpMsg').textContent = 'JSON 格式錯誤：' + e.message; return; }
    const s = settings(); let what = '';
    if (v && (v.general || v.gacha || v.stream)) { s.bundlesRaw = Object.assign({}, s.bundlesRaw, { general: v.general || {}, gacha: v.gacha || {}, stream: v.stream || s.bundlesRaw.stream }); what = '配套矩陣'; }
    else if (v && v.groups) { s.serverGroups = v.groups; what = '跨服分組表'; }
    else { $('#setImpMsg').textContent = '看不出是哪一種：要有 general／gacha 或 groups'; return; }
    touchSettings(); dlg.close(); view = 'settings'; commit();
  };
}
function handleSettings(el, isClick) {
  const s = settings(); const raw = s.bundlesRaw = s.bundlesRaw || {}; const k = el.dataset.s; if (!k) return false;
  raw.general = raw.general || {}; raw.gacha = raw.gacha || {}; raw.stream = raw.stream || {}; s.serverGroups = s.serverGroups || {};
  const ensureSet = (obj, si, name, types) => { obj.sets = obj.sets || []; while (obj.sets.length <= si) obj.sets.push({ name: obj.sets.length === 0 ? name : '對應檔期配套', rows: [] }); const st = obj.sets[si]; types.forEach(t => { if (!st.rows.some(r => Number(r.type) === t)) st.rows.push({ type: t, func: 0 }); }); return st; };
  if (isClick) {
    if (k === 'export') { openExportSettings(); return true; }
    if (k === 'import') { openImportSettings(); return true; }
    if (k === 'reset') { ask('把配套矩陣和跨服分組表重設為程式內建的預設值？這裡改過的都會不見。', () => { state.settings = defaultSettings(); rebuildBundles(); commit(); }); return true; }
    if (k === 'gachaDel') { delete raw.gacha[el.dataset.f]; touchSettings(); commit(); return true; }
    if (k === 'sgDel') { delete s.serverGroups[el.dataset.d]; touchSettings(); commit(); return true; }
    if (k === 'sgAdd') { const d = ($('#sgNewDate') || {}).value; if (!/^\d{4}-\d{2}-\d{2}$/.test(d || '')) return true; if (!s.serverGroups[d]) s.serverGroups[d] = {}; touchSettings(); commit(); return true; }
    return false;
  }
  if (k === 'gen') { const t = el.dataset.t, si = Number(el.dataset.set), ty = Number(el.dataset.type); const obj = raw.general[t] || (raw.general[t] = { name: typeZh(Number(t)), sets: [] }); const st = ensureSet(obj, si, '老服配套', [2001, 3001, 4001, 5001]); st.rows.find(r => Number(r.type) === ty).func = Number(el.value) || 0; }
  else if (k === 'gacha') { const f = el.dataset.f, ty = Number(el.dataset.type); const obj = raw.gacha[f]; if (!obj) return true; const st = ensureSet(obj, 0, '抽卡配套', [3001, 4001, 5001]); const r = st.rows.find(x => Number(x.type) === ty); r.func = Number(el.value) || 0; if (ty !== 3001) r.group = 41001; }
  else if (k === 'gachaName') { const obj = raw.gacha[el.dataset.f]; if (obj) obj.name = el.value.trim(); }
  else if (k === 'gachaAdd') { const f = Number(el.value); if (!f) return true; const n = f - 4290000; const pick = (ty, id) => inList(ty, id) ? id : 0; raw.gacha = raw.gacha || {}; raw.gacha[String(f)] = { name: funcLabel(41001, f), sets: [{ name: '抽卡配套', rows: [{ type: 3001, func: pick(3001, 4120201) }, { type: 4001, func: pick(4001, 4160000 + n), group: 41001 }, { type: 5001, func: pick(5001, 4165000 + n), group: 41001 }] }] }; }
  else if (k === 'stream') { raw.stream = raw.stream || {}; const obj = raw.stream['*'] || (raw.stream['*'] = { name: '直播活動', sets: [] }); const st = ensureSet(obj, 0, '直播配套', [4001]); const r = st.rows.find(x => Number(x.type) === 4001); r.func = Number(el.value) || 0; r.group = 42001; }
  else if (k === 'sg') {
    const d = el.dataset.d, kk = el.dataset.k; const txt = el.value.trim(); const entry = s.serverGroups[d] || (s.serverGroups[d] = {});
    if (!txt) delete entry[kk];
    else { const g = parseCross(txt); if (!g || crossDup(g).length) { el.classList.add('bad'); el.title = '格式不對或有重複的伺服器'; return true; } entry[kk] = g; }
  }
  else return false;
  touchSettings(); commit(); return true;
}
