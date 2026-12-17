// ---------- 事件 ----------
document.addEventListener('click', e => {
  const m = $('#menuList'); if (!e.target.closest('.menu')) { m.hidden = true; $('#btnMore').setAttribute('aria-expanded', 'false'); }
});
$('#btnMore').addEventListener('click', () => { const m = $('#menuList'); m.hidden = !m.hidden; $('#btnMore').setAttribute('aria-expanded', String(!m.hidden)); });
$('#menuList').addEventListener('click', e => {
  const b = e.target.closest('[data-menu]'); if (!b) return; $('#menuList').hidden = true;
  if (b.dataset.menu === 'help') openHelp();
  if (b.dataset.menu === 'add') addBlankAct();
  if (b.dataset.menu === 'user') ensureUser(true).then(() => { setSync(remote.status); render(); });
});
$('#viewSeg').addEventListener('click', e => { const b = e.target.closest('[data-view]'); if (!b) return; view = b.dataset.view; if (view === 'history') histCache = null; if (view === 'dispatch') loadJobs(true); render(); });
$('#btnExport').addEventListener('click', openExport);
$('#btnImport').addEventListener('click', () => openImport(false));
$('#btnSheet').addEventListener('click', () => openImport(true));
$('#btnPeriod').addEventListener('click', openNewPeriod);
$('#issues').addEventListener('click', e => {
  if (e.target.id === 'toggleIssues') { showIssues = !showIssues; renderIssues(); return; }
  const g = e.target.closest('[data-goto]'); if (g) { sel = Number(g.dataset.goto); view = 'edit'; render(); }
});
$('#list').addEventListener('click', e => { const li = e.target.closest('[data-sel]'); if (!li) return; sel = Number(li.dataset.sel); view = 'edit'; render(); });
const panel = $('#panel');
panel.addEventListener('click', e => {
  const hb = e.target.closest('[data-hist]');
  if (hb) {
    if (hb.dataset.hist === 'refresh') { histCache = null; renderHistory(); return; }
    if (hb.dataset.hist === 'goto') { const a = state.acts.find(x => x.key === hb.dataset.key); if (!a) { toast('這個活動現在不在（已刪除）'); return; } sel = a.uid; view = 'edit'; render(); return; }
    const en = (histCache || []).find(x => String(x.id) === hb.dataset.id); if (!en) return;
    const label = `${histTarget(en)}：${histAction(en)}`;
    const isCreate = !en.deleted && (en.version === 1 || !en.prev);
    if (hb.dataset.hist === 'undo') ask(`撤銷這一步？${isCreate ? '這是新增，撤銷會把這筆整個拿掉，包含後來的改動。' : '只會改回這一步動到的欄位。'}<br><span class="hint">${esc(label)}</span>`, () => undoEntry(en));
    else ask(`還原到這一版？這筆之後的改動全部會被蓋掉。<br><span class="hint">${esc(label)}</span>`, () => restoreEntry(en));
    return;
  }
  const dp = e.target.closest('[data-dp]');
  if (dp) {
    if (dp.dataset.dp === 'refresh') { loadJobs(); return; }
    if (dp.dataset.dp === 'open') { dispatch.open = dispatch.open === dp.dataset.id ? '' : dp.dataset.id; renderDispatch(true); return; }
    if (dp.dataset.dp === 'cancel') { ask('不再等這一筆了？<br><span class="hint">n8n 那邊停不掉，它要是後來跑完還是會把結果寫回來。中斷之後你就可以重新送。</span>', () => cancelJob(dp.dataset.id)); return; }
  }
  const sb = e.target.closest('[data-s]'); if (sb && sb.tagName === 'BUTTON') { handleSettings(sb, true); return; }
  const eb = e.target.closest('[data-edit]'); if (eb) { sel = Number(eb.dataset.edit); view = 'edit'; render(); return; }
  const ob = e.target.closest('[data-ov]'); if (ob) { ovMode = ob.dataset.ov; render(); return; }
  const gz = e.target.closest('[data-gz]'); if (gz) { ganttZoom(gz.dataset.gz); render(); return; }
  const gs = e.target.closest('[data-gsel]'); if (gs) { const u = Number(gs.dataset.gsel); ganttSel = ganttSel === u ? null : u; render(); return; }
  const kb = e.target.closest('[data-kind]'); const a = actBy(sel);
  if (kb && a) {
    const old = a.kind; a.kind = kb.dataset.kind;
    if (a.start && a.end === defaultEnd(old, a.start)) a.end = defaultEnd(a.kind, a.start);
    commit(); return;
  }
  const b = e.target.closest('[data-act-btn]'); if (!b || !a) return;
  const act = b.dataset.actBtn; const frow = b.closest('[data-func]'); const f = frow ? a.funcs.find(x => x.uid === Number(frow.dataset.func)) : null;
  if (act === 'idAuto') { if (a.idAuto) { a.id = autoId(a); a.idAuto = false; } else a.idAuto = true; commit(); }
  else if (act === 'crossAuto') { if (a.crossAuto) { a.cross = crossFor(a.kind, a.start) || a.cross; a.crossAuto = false; } else a.crossAuto = true; commit(); }
  else if (act === 'remarkAuto') { if (a.remarkAuto) { a.remark = remarkFor(a); a.remarkAuto = false; } else a.remarkAuto = true; commit(); }
  else if (act === 'addFunc') { a.funcs.push(newFunc(a.kind, 0)); commit(); }
  else if (act === 'delFunc' && f) { a.funcs = a.funcs.filter(x => x !== f); commit(); }
  else if (act === 'adv' && f) { f.adv = !f.adv; commit(); }
  else if (act === 'rankAuto' && f) { f.rankOverride = null; commit(); }
  else if (act === 'groupAuto' && f) { f.groupOverride = null; commit(); }
  else if (act === 'bundleTable') { view = 'settings'; render(); }
  else if (act === 'bundle') {
    const src = a.funcs.find(x => x.uid === Number(b.dataset.row)); const set = src && bundlesFor(src.type, src.func)[Number(b.dataset.set)];
    if (!set) return;
    addBundleRows(a, set, src); commit();
  }
  else if (act === 'delAct') ask(`刪除活動 ${esc(actId(a) || '')}？`, () => { state.acts = state.acts.filter(x => x !== a); sel = sortedActs()[0]?.uid || null; commit(); });
  else if (act === 'dup') {
    const c = JSON.parse(JSON.stringify(a)); c.uid = uid(); c.funcs.forEach(x => { x.uid = uid(); });
    const days = periodDays(a.kind);
    c.start = shiftLocal(a.start, days); c.end = shiftLocal(a.end, days); c.idAuto = true; c.remarkAuto = true;
    if (c.crossAuto && !crossGroupsFor(c.kind, c.start)) { c.crossAuto = false; c.cross = actCross(a); }
    state.acts.push(c); sel = c.uid; commit();
  }
});
// 甘特圖：按住拖曳就能移動（左右捲圖、上下捲面板）。拖過的那一下放開不算點擊
let gDrag = null, gDragged = false;
panel.addEventListener('pointerdown', e => {
  const sc = e.target.closest('.g-scroll'); if (!sc || e.button !== 0) return;
  gDrag = { sc, x: e.clientX, y: e.clientY, left: sc.scrollLeft, top: panel.scrollTop, moved: false, id: e.pointerId };
});
panel.addEventListener('pointermove', e => {
  if (!gDrag) return;
  const dx = e.clientX - gDrag.x, dy = e.clientY - gDrag.y;
  if (!gDrag.moved) { if (Math.hypot(dx, dy) < 4) return; gDrag.moved = true; gDrag.sc.classList.add('dragging'); try { gDrag.sc.setPointerCapture(gDrag.id); } catch (err) { /* 不支援就算了 */ } }
  gDrag.sc.scrollLeft = gDrag.left - dx; panel.scrollTop = gDrag.top - dy; e.preventDefault();
});
const endDrag = () => { if (!gDrag) return; const d = gDrag; gDrag = null; d.sc.classList.remove('dragging'); if (d.moved) { gDragged = true; setTimeout(() => { gDragged = false; }, 0); } };
window.addEventListener('pointerup', endDrag); window.addEventListener('pointercancel', endDrag);
panel.addEventListener('click', e => { if (gDragged && e.target.closest('.g-scroll')) { e.stopImmediatePropagation(); e.preventDefault(); } }, true);
panel.addEventListener('input', e => {
  const el = e.target; const a = actBy(sel); if (!a || !el.dataset.field) return;
  const frow = el.closest('tr[data-func]'); const f = frow ? a.funcs.find(x => x.uid === Number(frow.dataset.func)) : null;
  const fld = el.dataset.field;
  if (fld === 'cross') { a.cross = el.value; const cs = crossSummary(a.cross); const h = $('#crossHint'); if (h) { h.textContent = cs ? `${cs.groups} 組 · 共 ${cs.servers} 台${cs.dup.length ? ' · 重複：' + cs.dup.join('、') : ''}` : '格式不對'; h.className = 'hint' + (cs && !cs.dup.length ? '' : ' bad'); } save(); }
  else if (fld === 'remark') { a.remark = el.value; save(); }
  else if (fld === 'id') { a.id = el.value.replace(/\D/g, ''); save(); }
  else if (fld === 'func' && f && el.tagName === 'INPUT') { f.func = Number(el.value) || 0; save(); }
  else if (/^off[0-3]$/.test(fld) && f) { f.off[Number(fld[3])] = Number(el.value) || 0; save(); }
});
panel.addEventListener('change', e => {
  const el = e.target;
  if (el.dataset.s) { handleSettings(el, false); return; }
  const a = actBy(sel); if (!a || !el.dataset.field) return;
  const frow = el.closest('tr[data-func]'); const f = frow ? a.funcs.find(x => x.uid === Number(frow.dataset.func)) : null;
  const fld = el.dataset.field; const v = el.value;
  if (fld === 'start') a.start = v;
  else if (fld === 'end') a.end = v;
  else if (fld === 'scope') a.scope = Number(v) || 3;
  else if (fld === 'type' && f) {
    const nt = Number(v) || 0;
    if (nt && a.funcs.some(x => x !== f && x.type === nt)) { toast(`不能新增 2 筆同活動 type 的資料：${typeZh(nt)} 已經有一筆`, 6000); render(); return; }
    if (nt && isMainGame(nt)) {
      const m = a.funcs.find(x => x !== f && isMainGame(x.type));
      if (m) { toast(`一個活動只能有一個主遊戲：這個活動已經有 ${typeZh(m.type)}。要換主遊戲，請直接改那一列的類型`, 7000); render(); return; }
    }
    const ot = f.type, of = f.func; f.type = nt; f.func = 0; f.award = defaultAward(f.type); f.groupOverride = null; f.rankOverride = null; syncBundle(a, f, ot, of);
  }
  else if (fld === 'func' && f) { const of = f.func; f.func = Number(v) || 0; const ab = awardByFunc(f.type, f.func); if (ab) { f.award = ab; f.rankOverride = null; } syncBundle(a, f, f.type, of); }
  else if (fld === 'award' && f) { f.award = Number(v) || 0; f.rankOverride = null; }
  else if (fld === 'note' && f) setNote(f.type, f.func, v);
  commit();
});
document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('#menuList').hidden) $('#menuList').hidden = true; });

// ---------- 啟動 ----------
async function boot() {
  try { remote.user = localStorage.getItem(USER_KEY) || ''; } catch (e) { remote.user = ''; }
  state = { acts: [], settings: defaultSettings() };
  rebuildBundles();
  const on = await remoteLoad();     // 有 /api 就是多人模式；沒有（file:// 或單純靜態）就單機模式
  if (!on) {
    const saved = load();
    if (saved) { state = saved; rebuildBundles(); } else state.acts = fromJson(DATA.sample);
    loadLocalHist(); localBaseline(); remote.localReady = true;   // 單機模式也記錄，存在瀏覽器
    setSync('local');
  } else if (!remote.user) await ensureUser();
  sel = sortedActs()[0] ? sortedActs()[0].uid : null;
  commit();
  if (on) { setSync('ok'); setInterval(poll, 3000); }
}
boot();
