// ---------- 記錄：異動記錄與撤銷（多人模式才有；資料來自後台 /api/history/recent）----------
let histCache = null;
let histLoading = false;
const FIELD_ZH = { kind: '類別', start: '開始', end: '結束', scope: '跨服範圍' };
const SEC_ZH = { general: '主遊戲配套', gacha: '抽卡套組', stream: '直播配套' };

function histTarget(e) {
  if (e.kind === 'settings') return '設定頁';
  const d = e.data || e.prev || {};
  const idv = d.idAuto ? autoId(d) : (d.id || '');
  return `${d.kind || ''}活動 ${idv || '（無 ID）'}`;
}
function funcLabelShort(f) {
  if (!f.type) return '未選類型的列';
  const fid = funcMode(f.type) === 'zero' ? '' : (f.func ? ' ' + f.func : '（沒選功能ID）');
  return `${typeZh(f.type) || f.type}${fid}`;
}
function diffAct(p, d) {
  // 先補齊預設值再比，舊版或手工塞的資料缺欄位時才不會出現「— → —」
  p = actDoc(docToAct(p || {})); d = actDoc(docToAct(d || {}));
  const out = [];
  for (const k of ['kind', 'start', 'end', 'scope']) if (p[k] !== d[k]) out.push(`${FIELD_ZH[k]} ${p[k] || '—'} → ${d[k] || '—'}`);
  if (p.idAuto !== d.idAuto || (!d.idAuto && p.id !== d.id)) out.push(`活動 ID ${d.idAuto ? '改自動' : (p.id || '—') + ' → ' + (d.id || '—')}`);
  if (p.crossAuto !== d.crossAuto || (!d.crossAuto && p.cross !== d.cross)) out.push(`跨服分組 ${d.crossAuto ? '改自動' : (p.cross || '—') + ' → ' + (d.cross || '—')}`);
  if (p.remarkAuto !== d.remarkAuto || (!d.remarkAuto && p.remark !== d.remark)) out.push(`備註${d.remarkAuto ? '改自動' : '改了'}`);
  // 內容列用「類型」當身分比，不用第幾列。換主遊戲時配套整批換掉，用列號會亂
  const pm = byType(p.funcs), dm = byType(d.funcs);
  for (const t of new Set([...pm.keys(), ...dm.keys()])) {
    const a = pm.get(t), b = dm.get(t); const name = typeZh(t) || String(t);
    if (!a) { out.push(`加了 ${funcLabelShort(b)}`); continue; }
    if (!b) { out.push(`刪了 ${funcLabelShort(a)}`); continue; }
    const ch = [];
    if ((a.func || 0) !== (b.func || 0)) ch.push(`功能ID ${a.func || 0} → ${b.func || 0}`);
    if ((a.award || 0) !== (b.award || 0)) ch.push(`獎勵群組 ${a.award || 0} → ${b.award || 0}`);
    if ((a.group || 0) !== (b.group || 0)) ch.push(`活動分組 ${a.group || 0} → ${b.group || 0}`);
    if (!same(a.off || [0, 0, 0, 0], b.off || [0, 0, 0, 0])) ch.push('時間偏移');
    if (!same(a.rankOverride || null, b.rankOverride || null)) ch.push('排名類型手動值');
    if (ch.length) out.push(`${name} ${ch.join('、')}`);
  }
  return out;
}
function diffSettings(p, d) {
  const out = [];
  const pb = p.bundlesRaw || {}, db = d.bundlesRaw || {};
  for (const sec of ['general', 'gacha', 'stream']) {
    const A = pb[sec] || {}, B = db[sec] || {};
    for (const k of new Set([...Object.keys(A), ...Object.keys(B)])) if (!same(A[k], B[k])) out.push(`${SEC_ZH[sec]} ${k === '*' ? '' : k}`.trim());
  }
  const ps = p.serverGroups || {}, ds = d.serverGroups || {};
  for (const k of new Set([...Object.keys(ps), ...Object.keys(ds)])) if (!same(ps[k], ds[k])) out.push(`跨服分組表 ${k}`);
  const pn = p.funcNotes || {}, dn = d.funcNotes || {};
  for (const k of new Set([...Object.keys(pn), ...Object.keys(dn)])) if (pn[k] !== dn[k]) out.push(`功能ID ${k.split(':')[1] || k} 備註「${dn[k] || '（清掉）'}」`);
  return out;
}
function histAction(e) {
  if (e.deleted) return '刪除';
  if (!e.prev) return '新增';
  const items = e.kind === 'settings' ? diffSettings(e.prev, e.data || {}) : diffAct(e.prev, e.data || {});
  if (!items.length) return '內容沒變（只有時間或格式更新）';
  const s = items.join('、');
  return s.length > 180 ? s.slice(0, 180) + '…' : s;
}
async function loadHistory() {
  if (!remote.on) {
    // 單機模式：從瀏覽器裡的記錄組出和後台一樣的格式
    const latestVer = {};
    localHist.entries.forEach(e => { const mk = e.kind === 'settings' ? '@settings' : e.key; if (!(mk in latestVer)) latestVer[mk] = e.version; });
    histCache = localHist.entries.map(e => { const mk = e.kind === 'settings' ? '@settings' : e.key; const deleted = !(mk in remote.versions); return Object.assign({}, e, { current_version: deleted ? latestVer[mk] : remote.versions[mk], current_deleted: deleted }); });
    if (view === 'history') renderHistory(true);
    return;
  }
  if (histLoading) return;
  histLoading = true;
  try {
    const r = await fetch('/api/history/recent?limit=100', { cache: 'no-store' });
    if (!r.ok) throw new Error(r.status);
    histCache = (await r.json()).entries || [];
  } catch (e) { histCache = []; toast('抓不到異動記錄：' + e.message); }
  histLoading = false;
  if (view === 'history') renderHistory(true);
}
function renderHistory(fromLoad) {
  const panel = $('#panel');
  if (!histCache && !fromLoad) { panel.innerHTML = '<div class="empty">載入中…</div>'; loadHistory(); return; }
  const rows = (histCache || []).map(e => {
    const latest = e.version === e.current_version;
    let btn = '';
    if (latest && e.current_deleted) btn = `<button type="button" class="btn sm" data-hist="undo" data-id="${e.id}">復原（撤銷刪除）</button>`;
    else if (latest) btn = `<button type="button" class="btn sm" data-hist="undo" data-id="${e.id}">撤銷這步</button>`;
    else if (!e.deleted) btn = `<button type="button" class="btn sm" data-hist="undo" data-id="${e.id}">撤銷這步</button> <button type="button" class="btn sm" data-hist="restore" data-id="${e.id}" title="整筆換回這一版，之後的改動全部蓋掉">還原到這版</button>`;
    const target = e.kind === 'settings' ? esc(histTarget(e)) : `<button type="button" class="linkbtn" data-hist="goto" data-key="${esc(e.key)}" title="跳到這個活動的編輯頁">${esc(histTarget(e))}</button>`;
    return `<tr><td class="mono">${esc((e.updated_at || '').slice(5, 16))}</td><td>${esc(e.updated_by)}</td><td>${target}</td><td>${esc(histAction(e))}</td><td class="mono">v${e.version}</td><td>${btn}</td></tr>`;
  }).join('');
  panel.innerHTML = `<div class="ov">
    <div class="ov-head"><h2 style="font-size:15px">異動記錄</h2><span class="stat">最近 <b>${(histCache || []).length}</b> 步<span class="hint">（最多顯示 100 步）</span></span>${remote.on ? '' : '<span class="tag opt">單機模式：記錄只存在這台電腦的瀏覽器</span>'}
      <span class="hint">「撤銷這步」只反做那一步改的東西，後來又被改過的欄位會跳過並說明。<br>「還原到這版」是整筆換回那一版，之後的改動全部蓋掉。撤銷本身也會記一步。</span>
      <button type="button" class="btn sm" data-hist="refresh" style="margin-left:auto">重新整理</button></div>
    <div class="tablewrap"><table class="ovt"><thead><tr><th>時間</th><th>誰</th><th>對象</th><th>做了什麼</th><th>版本</th><th></th></tr></thead>
    <tbody>${rows || '<tr><td colspan="6" class="empty">還沒有記錄</td></tr>'}</tbody></table></div></div>`;
}
// mode 'delete'：撤銷新增，把那筆拿掉；mode 'put'：把那筆換成 targetData。都走一般的存檔流程，所以後台會再記一步
function applyUndo(e, targetData, mode) {
  const mk = e.kind === 'settings' ? '@settings' : e.key;
  const resurrect = e.current_deleted && mode === 'put';
  if (!resurrect && remote.versions[mk] !== e.current_version) { toast('這筆在你看記錄的時候又被改過了，先重新整理'); loadHistory(); return; }
  if (e.kind === 'settings') { settingsFromDoc(targetData || {}); settings().edited = nowStr(); }
  else {
    const idx = state.acts.findIndex(a => a.key === e.key);
    if (mode === 'delete') { if (idx >= 0) { if (state.acts[idx].uid === sel) sel = null; state.acts.splice(idx, 1); } }
    else {
      const a = docToAct(targetData || {}); a.key = e.key;
      if (idx >= 0) { a.uid = state.acts[idx].uid; state.acts[idx] = a; }
      else { state.acts.push(a); remote.versions[e.key] = e.current_version; delete remote.synced[e.key]; }
      sel = a.uid;
    }
  }
  commit();
  toast(mode === 'delete' ? '已撤銷新增' : (remote.on ? '已還原，存到後台後記錄會多一步' : '已還原，記錄多了一步'));
  setTimeout(loadHistory, remote.on ? 1500 : 50);
}
// ---- 單獨反做一步：把「這一步改的東西」從現在的內容上改回去，後來又被改過的欄位跳過 ----
const ACT_FIELD_ZH = { kind: '類別', start: '開始', end: '結束', scope: '跨服範圍', idAuto: '活動 ID', id: '活動 ID', crossAuto: '跨服分組', cross: '跨服分組', remarkAuto: '備註', remark: '備註' };
function actFields(d) { return { kind: d.kind, start: d.start, end: d.end, scope: d.scope, idAuto: d.idAuto, id: d.id, crossAuto: d.crossAuto, cross: d.cross, remarkAuto: d.remarkAuto, remark: d.remark }; }
function rowSame(a, b) { return same([a.func, a.award, a.group, a.off, a.rankOverride], [b.func, b.award, b.group, b.off, b.rankOverride]); }
function byType(list) { const m = new Map(); (list || []).forEach(f => { if (!m.has(f.type)) m.set(f.type, f); }); return m; }
function invertActStep(prev, step, cur) {
  prev = actDoc(docToAct(prev || {})); step = actDoc(docToAct(step || {}));
  const out = actDoc(docToAct(cur || {})); const skipped = new Set();
  const P = actFields(prev), S = actFields(step), C = actFields(out);
  for (const k of Object.keys(S)) {
    if (same(P[k], S[k])) continue;
    if (same(C[k], S[k])) out[k] = P[k]; else skipped.add(ACT_FIELD_ZH[k]);
  }
  const pm = byType(prev.funcs), sm = byType(step.funcs), om = byType(out.funcs);
  for (const t of new Set([...pm.keys(), ...sm.keys()])) {
    const p = pm.get(t), s = sm.get(t), o = om.get(t); const name = typeZh(t) || String(t);
    if (!p && s) { if (o && rowSame(o, s)) out.funcs = out.funcs.filter(f => f !== o); else if (o) skipped.add(`${name} 那列`); }
    else if (p && !s) { if (!o) out.funcs.push(JSON.parse(JSON.stringify(p))); }
    else if (p && s && !rowSame(p, s)) { if (o && rowSame(o, s)) Object.assign(o, { func: p.func, award: p.award, group: p.group, off: p.off, rankOverride: p.rankOverride }); else skipped.add(`${name} 那列`); }
  }
  return { data: out, skipped: [...skipped] };
}
function invertSettingsStep(prev, step, cur) {
  const out = JSON.parse(JSON.stringify(cur || {})); const skipped = [];
  out.bundlesRaw = out.bundlesRaw || {}; out.serverGroups = out.serverGroups || {};
  const pb = (prev || {}).bundlesRaw || {}, sb = (step || {}).bundlesRaw || {};
  for (const sec of ['general', 'gacha', 'stream']) {
    const A = pb[sec] || {}, B = sb[sec] || {}; out.bundlesRaw[sec] = out.bundlesRaw[sec] || {};
    for (const k of new Set([...Object.keys(A), ...Object.keys(B)])) {
      if (same(A[k], B[k])) continue;
      if (same(out.bundlesRaw[sec][k], B[k])) { if (A[k] === undefined) delete out.bundlesRaw[sec][k]; else out.bundlesRaw[sec][k] = JSON.parse(JSON.stringify(A[k])); }
      else skipped.push(`${SEC_ZH[sec]} ${k}`);
    }
  }
  const ps = (prev || {}).serverGroups || {}, ss = (step || {}).serverGroups || {};
  for (const k of new Set([...Object.keys(ps), ...Object.keys(ss)])) {
    if (same(ps[k], ss[k])) continue;
    if (same(out.serverGroups[k], ss[k])) { if (ps[k] === undefined) delete out.serverGroups[k]; else out.serverGroups[k] = JSON.parse(JSON.stringify(ps[k])); }
    else skipped.push(`跨服分組表 ${k}`);
  }
  return { data: out, skipped };
}
function undoEntry(e) {
  const latest = e.version === e.current_version;
  if (e.deleted) { if (latest) return applyUndo(e, e.data, 'put'); toast('這筆後來已經被放回來了，不用撤銷'); return; }
  if (e.version === 1 || !e.prev) return applyUndo(e, null, 'delete');
  if (latest) return applyUndo(e, e.prev, 'put');
  let curData = null;
  if (e.kind === 'settings') curData = settingsDoc();
  else { const a = state.acts.find(x => x.key === e.key); curData = a ? actDoc(a) : null; }
  if (!curData) { toast('這筆現在已被刪除，先用「復原」放回來再撤銷中間的步'); return; }
  const r = e.kind === 'settings' ? invertSettingsStep(e.prev, e.data, curData) : invertActStep(e.prev, e.data, curData);
  applyUndo(e, r.data, 'put');
  if (r.skipped.length) toast('這些後來又被改過，沒有動：' + r.skipped.join('、'), 9000);
}
function restoreEntry(e) { applyUndo(e, e.data, 'put'); }
