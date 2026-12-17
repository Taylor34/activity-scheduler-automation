// ---------- 資料模型 ----------
function newFunc(kind, type) {
  type = Number(type) || 0;
  return { uid: uid(), type, func: 0, award: defaultAward(type), groupOverride: null, off: [0, 0, 0, 0], rankOverride: null, adv: false };
}
// 活動分組 act_param[4]：依類別＋type 自動（抽卡裡的 4001／5001 是 41001，直播裡的是 42001），匯入的資料不一樣才留手動值
const groupOf = (a, f) => (f.groupOverride != null ? f.groupOverride : defaultGroup(a.kind, f.type));
const newKey = () => (window.crypto && crypto.randomUUID) ? crypto.randomUUID() : 'k' + Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
function newAct(kind) {
  return { uid: uid(), key: newKey(), kind: kind || '一般', start: '', end: '', idAuto: true, id: '', crossAuto: true, cross: '', scope: 3, remarkAuto: true, remark: '', funcs: [] };
}
function fromJson(arr) {
  return arr.map(o => {
    const a = newAct();
    const rm = String(o.remark || '');
    const km = rm.match(/^共服(一般|直播|抽卡)活動/);
    a.kind = km ? km[1] : ({ 1: '一般', 2: '直播', 3: '抽卡' }[String(o._id).slice(-1)] || '一般');
    a.start = toLocal(o.start_at); a.end = toLocal(o.end_at);
    a.id = String(o._id); a.idAuto = a.id === autoId(a);
    const f0 = (o.act_func || [])[0];
    a.cross = f0 ? formatCross(f0.cross_server) : '';
    a.crossAuto = !!(f0 && same(crossGroupsFor(a.kind, a.start), f0.cross_server));
    a.scope = f0 ? (Number(f0.cross_scope) || 3) : 3;
    a.funcs = (o.act_func || []).map(f => {
      const x = newFunc(a.kind, f.type);
      x.func = Number(f.func_id) || 0; x.award = Number(f.award_group) || 0;
      const p = f.act_param || []; x.off = [0, 1, 2, 3].map(i => Number(p[i]) || 0);
      const gv = Number(p[4]) || 0; x.groupOverride = gv === defaultGroup(a.kind, x.type) ? null : gv;
      const derived = rankFor(x.type, x.award); const given = f.rank_type || [];
      x.rankOverride = same(derived, given) ? null : given;
      return x;
    });
    a.remark = rm; a.remarkAuto = rm === remarkFor(a);
    return a;
  });
}
function toJson(acts) {
  return acts.map(a => {
    const cross = parseCross(actCross(a)) || [];
    return {
      _id: Number(actId(a)) || 0, start_at: toUnix(a.start), end_at: toUnix(a.end), reward_at: 0,
      act_func: a.funcs.map(f => ({
        type: f.type,
        func_id: funcMode(f.type) === 'zero' ? 0 : (Number(f.func) || 0),
        act_param: groupOf(a, f) ? [...f.off, groupOf(a, f)] : [...f.off],
        act_banner: ['0', '0', '0', '0'],
        rank_type: rankOf(f),
        cross_server: cross,
        cross_scope: a.scope || 3,
        award_group: f.award || 0,
      })),
      remark: actRemark(a), status: 0, long: 0,
    };
  });
}
function formatJson(arr) {
  let txt = JSON.stringify(arr, null, 2);
  txt = txt.replace(/\[\s+((?:-?\d+|"[^"]*")(?:,\s+(?:-?\d+|"[^"]*"))*)\s+\]/g, (m, g) => '[' + g.replace(/,\s+/g, ', ') + ']');
  txt = txt.replace(/\[\s+(\[[^\[\]]*\](?:,\s+\[[^\[\]]*\])*)\s+\]/g, (m, g) => '[' + g.replace(/\],\s+\[/g, '], [') + ']');
  return txt + '\n';
}

// ---------- 檢查 ----------
function validate(acts) {
  const issues = []; const ids = {};
  // field：這條問題對到編輯頁的哪一格（id／time／cross／funcs），畫面拿來標紅或標黃
  const push = (level, a, msg, f, field) => issues.push({ level, act: a.uid, func: f ? f.uid : null, msg, field: field || (f ? 'row' : '') });
  acts.forEach(a => {
    const id = actId(a);
    if (!/^\d{11}$/.test(id)) push('error', a, '活動 ID 必須是 11 位數字', null, 'id'); else (ids[id] = ids[id] || []).push(a);
    if (!a.start || !a.end) push('error', a, '開始或結束時間沒填', null, 'time');
    else if (toUnix(a.start) >= toUnix(a.end)) push('error', a, '開始時間必須早於結束時間', null, 'time');
    const cross = parseCross(actCross(a));
    if (a.crossAuto && !crossGroupsFor(a.kind, a.start)) push('error', a, `開始日 ${(a.start || '').slice(0, 10) || '（未填）'} 在跨服分組表沒有${a.kind === '抽卡' ? '抽卡' : '一般'}分組資料（表到 ${sgLast() || '—'}）。到「設定」頁補這一天，或改成手動填`, null, 'cross');
    else if (!cross) push('error', a, '跨服分組格式不對。例：1-33, 34-36, 37', null, 'cross');
    else { const d = crossDup(cross); if (d.length) push('error', a, `跨服分組有重複的伺服器：${d.join('、')}`, null, 'cross'); }
    if (!a.funcs.length) push('error', a, '沒有活動內容。產檔工具會整個略過這個活動', null, 'funcs');
    const seenT = {}; let mainT = 0;
    a.funcs.forEach((f, i) => {
      const n = `第 ${i + 1} 列`;
      if (!f.type || !TYPE_BY[f.type]) { push('error', a, `${n}：沒選活動類型`, f); return; }
      const t = TYPE_BY[f.type];
      if (seenT[f.type]) push('error', a, `${n}：不能新增 2 筆同活動 type 的資料，${typeZh(f.type)} 已經有一筆`, f);
      seenT[f.type] = 1;
      if (isMainGame(f.type)) {
        if (mainT) push('error', a, `${n}：一個活動只能有一個主遊戲，已經有 ${typeZh(mainT)}。要換主遊戲請直接改那一列的類型`, f);
        else mainT = f.type;
      }
      if (t.mode === 'list') {
        if (!inList(f.type, f.func)) push('error', a, `${n}：功能ID ${f.func || '（空）'} 不在 ${t.table} 裡`, f);
      } else if (t.mode === 'must') {
        if (!Number(f.func)) push('error', a, `${n}：${typeZh(f.type)} 的功能ID 不能是 0，伺服器會拿它查 ${t.table}`, f);
        else if (!inList(f.type, f.func)) push('error', a, `${n}：功能ID ${f.func} 不在 ${t.table} 裡`, f);
      } else if (t.mode === 'free') {
        if (!Number(f.func)) push('warn', a, `${n}：${typeZh(f.type)} 沒有對照表，功能ID 請自行確認`, f);
      }
      const aw = DATA.awards[f.type] || [];
      if (aw.length && !f.award) push('warn', a, `${n}：${typeZh(f.type)} 有獎勵群組可選，目前是 0，排名類型會是空的`, f);
      if (f.award && !aw.some(x => x.id === f.award)) push('warn', a, `${n}：獎勵群組 ${f.award} 不屬於 ${typeZh(f.type)}`, f);
      if (f.rankOverride) push('warn', a, `${n}：排名類型是手動值，和獎勵群組推出的不同`, f);
    });
  });
  Object.entries(ids).forEach(([id, l]) => { if (l.length > 1) l.forEach(a => push('error', a, `活動 ID ${id} 重複，共 ${l.length} 個`, null, 'id')); });
  return issues;
}

// ---------- 狀態與儲存 ----------
let state = { acts: [], settings: null };
let sel = null, view = 'edit', showIssues = false, issues = [];
function save() { try { localStorage.setItem(STORE, JSON.stringify({ acts: state.acts, settings: state.settings })); } catch (e) { /* 無法儲存時忽略 */ } }
function load() {
  try {
    const raw = localStorage.getItem(STORE); if (!raw) return null;
    const v = JSON.parse(raw); if (!v || !Array.isArray(v.acts)) return null;
    v.acts.forEach(a => { a.uid = uid(); if (!a.key) a.key = newKey(); (a.funcs || []).forEach(f => { f.uid = uid(); }); });
    if (!v.settings || !v.settings.bundlesRaw || !v.settings.serverGroups) v.settings = defaultSettings();
    return v;
  } catch (e) { return null; }
}
const nowStr = () => { const d = new Date(Date.now() + 8 * 3600 * 1000); return d.toISOString().slice(0, 16).replace('T', ' '); };
function touchSettings() { settings().edited = nowStr(); rebuildBundles(); }
function sortedActs() { return state.acts.slice().sort((x, y) => (x.start || '').localeCompare(y.start || '') || KIND_NUM[x.kind] - KIND_NUM[y.kind]); }
const actBy = u => state.acts.find(a => a.uid === u);
function commit(rerender = true) { issues = validate(state.acts); save(); if (rerender) render(); if (remote.on) scheduleSync(); else if (remote.localReady) recordLocal(); }

// ---------- 配套：選主活動自動加、換主活動跟著換 ----------
const bundlesFor = (t, f) => { const b = BUNDLES[t]; if (!b) return []; return b['*'] || b[String(f)] || []; };
const awardByFunc = (t, f) => { const m = DATA.awardByFunc[t]; return m ? (m[String(f)] || 0) : 0; };
const hasRow = (a, r, except) => a.funcs.some(x => x !== except && x.type === r.type && Number(x.func) === r.func);
function addBundleRows(a, set, main) {
  const done = [];   // 這次補上或換掉的列，給提示用
  set.rows.forEach(r => {
    if (hasRow(a, r)) return;
    done.push(`${typeZh(r.type) || r.type} ${r.func}`);
    const exist = a.funcs.find(x => x.type === r.type);
    if (exist) {   // 同 type 只能一筆：已經有就把那列的功能ID 換成配套的值，位置不動
      exist.func = r.func; exist.groupOverride = (r.group && r.group !== defaultGroup(a.kind, r.type)) ? r.group : null;
      const ab = awardByFunc(r.type, r.func); if (ab) exist.award = ab;
      return;
    }
    const nf = newFunc(a.kind, r.type); nf.func = r.func;
    if (r.group && r.group !== defaultGroup(a.kind, r.type)) nf.groupOverride = r.group;
    const ab = awardByFunc(r.type, r.func); if (ab) nf.award = ab;
    a.funcs.push(nf);
  });
  if (done.length) toast(`${set.name || '配套'}跟著主活動「${main ? typeZh(main.type) : ''}」：${done.join('、')}`, 8000);
  return done;
}
// 主活動換了，配套跟著換（等於試算表公式重算）：舊套組的列全在就拿掉，新套組的第一組沒在就加上
function syncBundle(a, f, oldType, oldFunc) {
  const oldSet = bundlesFor(oldType, oldFunc)[0];
  const set = bundlesFor(f.type, f.func)[0];
  if (oldSet && oldSet.rows.length && oldSet.rows.every(r => hasRow(a, r, f))) {
    // 舊配套原封不動還在：新配套裡也有的 type 留著讓下面換功能ID（位置不動），沒有的才拿掉（例如主遊戲改成不是主遊戲的類型）
    const keep = new Set(set ? set.rows.map(r => r.type) : []);
    a.funcs = a.funcs.filter(x => x === f || keep.has(x.type) || !oldSet.rows.some(r => x.type === r.type && Number(x.func) === r.func));
  }
  if (!set || !set.rows.length) return;
  const sameSet = !!oldSet && JSON.stringify(oldSet.rows) === JSON.stringify(set.rows);
  // 配套內容換了（例如主遊戲換 type、抽卡換套組）→ 缺的補上、同 type 已經有的把功能ID 換掉
  // 配套沒換（只是同一個主遊戲換功能ID）→ 不動企劃自己刪掉或改過的列，除非配套一筆都不在了
  if (!sameSet || !set.rows.some(r => hasRow(a, r, f))) addBundleRows(a, set, f);
}
