// ---------- 後台同步（多人協作；由 activity-form-server.py 提供 /api）----------
// 一個活動一筆、各自版本號。改了 0.5 秒後自動送；每 3 秒拿別人的改動。同一筆被兩人同時改，晚的那個拿到 409，換成對方版本並提示。
const USER_KEY = 'activity-form-user';
const remote = { on: false, seq: 0, versions: {}, synced: {}, user: '', timer: null, busy: false, again: false, status: 'local' };
const actDoc = a => ({ key: a.key, kind: a.kind, start: a.start || '', end: a.end || '', idAuto: !!a.idAuto, id: a.id || '', crossAuto: !!a.crossAuto, cross: a.cross || '', scope: a.scope || 3, remarkAuto: !!a.remarkAuto, remark: a.remark || '',
  // 還沒選類型的列（type 0）不算內容：不送後台、不記一步。所以按「新增內容」或刪掉空列都不會出現在記錄裡
  funcs: a.funcs.filter(f => f.type).map(f => ({ type: f.type || 0, func: Number(f.func) || 0, award: f.award || 0, group: groupOf(a, f), off: (f.off || [0, 0, 0, 0]).map(Number), rankOverride: f.rankOverride || null })) });
function docToAct(d) {
  const a = newAct(d.kind || '一般');
  Object.assign(a, { key: d.key || a.key, start: d.start || '', end: d.end || '', idAuto: !!d.idAuto, id: d.id || '', crossAuto: !!d.crossAuto, cross: d.cross || '', scope: d.scope || 3, remarkAuto: !!d.remarkAuto, remark: d.remark || '' });
  a.funcs = (d.funcs || []).map(f => {
    const x = newFunc(a.kind, f.type); x.func = Number(f.func) || 0; x.award = f.award || 0; x.off = (f.off || [0, 0, 0, 0]).map(Number); x.rankOverride = f.rankOverride || null;
    const g = Number(f.group) || 0; x.groupOverride = g === defaultGroup(a.kind, x.type) ? null : g;
    return x;
  });
  return a;
}
const settingsDoc = () => ({ bundlesRaw: settings().bundlesRaw, serverGroups: settings().serverGroups, funcNotes: settings().funcNotes || {}, edited: settings().edited || null });
function settingsFromDoc(d) {
  // 後台那份如果是空的（例如第一次或被清掉），改用內建快照，不然配套和跨服分組會整個消失
  const def = defaultSettings();
  const br = (d.bundlesRaw && (d.bundlesRaw.general || d.bundlesRaw.gacha)) ? d.bundlesRaw : def.bundlesRaw;
  const sg = (d.serverGroups && Object.keys(d.serverGroups).length) ? d.serverGroups : def.serverGroups;
  state.settings = Object.assign(def, { bundlesRaw: br, serverGroups: sg, funcNotes: d.funcNotes || {}, edited: d.edited || null }); rebuildBundles();
}
function setSync(status, extra) {
  remote.status = status; const el = $('#sync'); if (!el) return;
  const t = new Date(Date.now() + 8 * 3600 * 1000).toISOString().slice(11, 16);
  const who = remote.user ? ' · ' + esc(remote.user) : '';
  const text = { ok: `已同步 ${t}${who}`, saving: '儲存中…', offline: '連不到後台，改動先留在瀏覽器，會一直重試', local: '單機模式：只存在這台電腦的瀏覽器' }[status] || status;
  el.className = 'sync ' + status; el.innerHTML = extra ? text + ' · ' + esc(extra) : text;
}
let toastTimer = null;
function toast(msg, ms) { const el = $('#toast'); el.textContent = msg; el.hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => { el.hidden = true; }, ms || 6000); }

// ---- 單機模式的記錄：存在瀏覽器，格式和後台 /api/history/recent 一樣，記錄頁和撤銷共用同一套 ----
const HIST_KEY = 'activity-form-hist';
const localHist = { entries: [], nextId: 1 };
function loadLocalHist() {
  try {
    const v = JSON.parse(localStorage.getItem(HIST_KEY) || 'null');
    if (v && Array.isArray(v.entries)) { localHist.entries = v.entries; localHist.nextId = v.nextId || (v.entries.length + 1); Object.assign(remote.versions, v.versions || {}); Object.assign(remote.synced, v.synced || {}); return true; }
  } catch (e) { /* 忽略 */ }
  return false;
}
function saveLocalHist() {
  try { localStorage.setItem(HIST_KEY, JSON.stringify({ entries: localHist.entries.slice(0, 300), nextId: localHist.nextId, versions: remote.versions, synced: remote.synced })); } catch (e) { /* 忽略 */ }
}
// 第一次或還沒記過的筆，先把現況當基準（第 1 版），之後的改動才會產生記錄
function localBaseline() {
  state.acts.forEach(a => { if (!a.key) a.key = newKey(); if (!remote.synced[a.key]) { remote.synced[a.key] = JSON.stringify(actDoc(a)); remote.versions[a.key] = remote.versions[a.key] || 1; } });
  if (!remote.synced['@settings']) { remote.synced['@settings'] = JSON.stringify(settingsDoc()); remote.versions['@settings'] = remote.versions['@settings'] || 1; }
  saveLocalHist();
}
function recordLocal() {
  const push = (kind, key, mk, j, deleted) => {
    const version = (remote.versions[mk] || 0) + 1;
    localHist.entries.unshift({ id: localHist.nextId++, kind, key, version, deleted, updated_at: nowStr().slice(0, 16), updated_by: remote.user || '我',
      data: deleted ? JSON.parse(remote.synced[mk]) : JSON.parse(j), prev: remote.synced[mk] ? JSON.parse(remote.synced[mk]) : null });
    if (deleted) { delete remote.versions[mk]; delete remote.synced[mk]; } else { remote.versions[mk] = version; remote.synced[mk] = j; }
  };
  const seen = new Set();
  state.acts.forEach(a => { if (!a.key) a.key = newKey(); seen.add(a.key); const j = JSON.stringify(actDoc(a)); if (remote.synced[a.key] !== j) push('act', a.key, a.key, j, false); });
  Object.keys(remote.synced).forEach(k => { if (k !== '@settings' && !seen.has(k)) push('act', k, k, null, true); });
  const sj = JSON.stringify(settingsDoc());
  if (remote.synced['@settings'] !== sj) {
    const prev = remote.synced['@settings'] ? JSON.parse(remote.synced['@settings']) : null;
    if (prev && !diffSettings(prev, settingsDoc()).length) remote.synced['@settings'] = sj;   // 內容沒變就不記
    else push('settings', 'main', '@settings', sj, false);
  }
  if (localHist.entries.length > 300) localHist.entries.length = 300;
  saveLocalHist();
  if (view === 'history') loadHistory();
}
async function remoteLoad() {
  if (!/^https?:$/.test(location.protocol)) return false;
  let j;
  try { const r = await fetch('/api/all', { cache: 'no-store' }); if (!r.ok) return false; j = await r.json(); if (!j || !Array.isArray(j.docs)) return false; } catch (e) { return false; }
  remote.on = true; remote.seq = j.seq || 0; loadSheetSources();
  const acts = [];
  j.docs.forEach(d => {
    if (d.kind === 'act' && d.data) { const a = docToAct(d.data); a.key = d.key; acts.push(a); remote.versions[d.key] = d.version; remote.synced[d.key] = JSON.stringify(actDoc(a)); }
    else if (d.kind === 'settings' && d.data) { settingsFromDoc(d.data); remote.versions['@settings'] = d.version; remote.synced['@settings'] = JSON.stringify(settingsDoc()); }
  });
  state.acts = acts;
  if (!j.seq) { state.acts = fromJson(DATA.sample); toast(`後台還是空的，先放進目前 csvdata 的 ${state.acts.length} 個活動當起點`, 8000); }
  return true;
}
function isDirty(mk) {
  if (mk === '@settings') return JSON.stringify(settingsDoc()) !== remote.synced[mk];
  const a = state.acts.find(x => x.key === mk);
  if (!a) return mk in remote.synced;
  return JSON.stringify(actDoc(a)) !== remote.synced[mk];
}
function scheduleSync() { if (!remote.on) return; clearTimeout(remote.timer); remote.timer = setTimeout(syncDirty, 500); }
async function syncDirty() {
  if (!remote.on) return;
  if (remote.busy) { remote.again = true; return; }
  remote.busy = true; setSync('saving');
  try {
    const seen = new Set();
    for (const a of state.acts.slice()) { if (!a.key) a.key = newKey(); seen.add(a.key); const j = JSON.stringify(actDoc(a)); if (remote.synced[a.key] !== j) await putDoc('act', a.key, a.key, j); }
    for (const k of Object.keys(remote.synced)) { if (k !== '@settings' && !seen.has(k)) await delDoc('act', k); }
    const sj = JSON.stringify(settingsDoc());
    if (remote.synced['@settings'] !== sj) {
      // 只有時間戳或欄位格式變、內容沒變（例如改版多了一個空欄位）就不送，免得記一步「內容沒變」
      const prev = remote.synced['@settings'] ? JSON.parse(remote.synced['@settings']) : null;
      if (prev && !diffSettings(prev, settingsDoc()).length) remote.synced['@settings'] = sj;
      else await putDoc('settings', 'main', '@settings', sj);
    }
    setSync('ok');
  } catch (e) { setSync('offline'); }
  remote.busy = false;
  if (remote.again) { remote.again = false; scheduleSync(); }
  else if (view === 'history') loadHistory();
}
async function putDoc(kind, key, mk, j) {
  const r = await fetch(`/api/doc/${kind}/${encodeURIComponent(key)}`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ base: remote.versions[mk] || 0, data: JSON.parse(j), by: remote.user }) });
  if (r.status === 409) { const c = await r.json(); if (c.doc) applyServerDoc(c.doc, true); return; }
  if (!r.ok) throw new Error('put ' + r.status);
  const res = await r.json(); remote.versions[mk] = res.version; remote.synced[mk] = j;
}
async function delDoc(kind, key) {
  const r = await fetch(`/api/doc/${kind}/${encodeURIComponent(key)}`, { method: 'DELETE', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ base: remote.versions[key] || 0, by: remote.user }) });
  if (r.status === 409) { const c = await r.json(); if (c.doc) applyServerDoc(c.doc, true); return; }
  if (!r.ok) throw new Error('del ' + r.status);
  delete remote.versions[key]; delete remote.synced[key];
}
function applyServerDoc(d, conflict, quiet) {
  const mk = d.kind === 'settings' ? '@settings' : d.key;
  const when = (d.updated_at || '').slice(11, 16);
  if (d.kind === 'act') {
    const idx = state.acts.findIndex(a => a.key === d.key);
    if (d.deleted) {
      if (idx >= 0) { if (state.acts[idx].uid === sel) sel = null; state.acts.splice(idx, 1); }
      delete remote.versions[mk]; delete remote.synced[mk];
      if (conflict) toast(`${d.updated_by} 在 ${when} 刪掉了這個活動，已從你的畫面移除`);
    } else if (d.data) {
      const a = docToAct(d.data); a.key = d.key;
      if (idx >= 0) { a.uid = state.acts[idx].uid; state.acts[idx] = a; } else state.acts.push(a);
      remote.versions[mk] = d.version; remote.synced[mk] = JSON.stringify(actDoc(a));
      if (conflict) toast(`${d.updated_by} 在 ${when} 也改了活動 ${actId(a) || ''}，已換成他的版本，你這個活動最後的改動沒存到`);
    }
  } else if (d.kind === 'settings' && !d.deleted && d.data) {
    settingsFromDoc(d.data); remote.versions[mk] = d.version; remote.synced[mk] = JSON.stringify(settingsDoc());
    if (conflict) toast(`${d.updated_by} 在 ${when} 也改了設定頁，已換成他的版本`);
  }
  if (!quiet) { issues = validate(state.acts); save(); render(); }
}
async function poll() {
  if (!remote.on || remote.busy) return;
  try {
    const r = await fetch(`/api/changes?since=${remote.seq}`, { cache: 'no-store' }); if (!r.ok) throw new Error(r.status);
    const j = await r.json(); const changed = new Set();
    for (const d of j.docs) {
      const mk = d.kind === 'settings' ? '@settings' : d.key;
      if (remote.versions[mk] === d.version) continue;
      if (isDirty(mk)) continue;   // 我這邊還沒送出去的改動，等送出時由 409 處理
      applyServerDoc(d, false, true); changed.add(mk);
    }
    const seqMoved = j.seq !== remote.seq;   // 後台有新的一步（可能是別人，也可能是我自己另一個分頁）
    remote.seq = j.seq;
    if (remote.status !== 'saving') setSync('ok');
    if (!changed.size && seqMoved && view === 'history') loadHistory();   // 記錄頁要看到最新的步，不用手動刷新
    if (changed.size) {
      issues = validate(state.acts); save();
      const cur = actBy(sel);
      if (view === 'edit' && cur && !changed.has(cur.key) && !changed.has('@settings')) { renderIssues(); renderRail(); }
      else if (view === 'history') { renderIssues(); renderRail(); loadHistory(); }
      else render();
      toast('有人更新了排程，畫面已更新', 2500);
    }
  } catch (e) { setSync('offline'); }
}
function ensureUser(force) {
  return new Promise(resolve => {
    if (remote.user && !force) return resolve();
    openDlg('你是誰？', `<p class="hint">多人一起改，要記下是誰改的。名字只存在這台電腦的瀏覽器。</p><input id="userName" value="${esc(remote.user)}" style="padding:8px;border:1px solid var(--line-strong);border-radius:6px;width:100%">`,
      `<button type="button" class="btn primary" id="userOk">好</button>`);
    const done = () => { const v = $('#userName').value.trim(); if (!v) return; remote.user = v; try { localStorage.setItem(USER_KEY, v); } catch (e) { /* 忽略 */ } dlg.close(); resolve(); };
    $('#userOk').onclick = done; $('#userName').onkeydown = e => { if (e.key === 'Enter') done(); };
    $('#userName').focus();
    dlg.addEventListener('close', () => resolve(), { once: true });
  });
}
