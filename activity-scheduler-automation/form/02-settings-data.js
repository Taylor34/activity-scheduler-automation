// ---------- 設定：配套矩陣、跨服分組表（內建快照來自試算表；企劃可在「設定」頁改，存在本機）----------
const clone = v => JSON.parse(JSON.stringify(v));
const defaultSettings = () => ({ bundlesRaw: clone(DATA.bundlesRaw || {}), serverGroups: clone(DATA.serverGroups || {}), funcNotes: {}, edited: null });
// 功能ID 備註：跟著 (type, 功能ID) 走，存在設定裡，所有活動的下拉都會顯示
const noteKey = (t, f) => `${Number(t) || 0}:${Number(f) || 0}`;
const noteOf = (t, f) => ((settings().funcNotes || {})[noteKey(t, f)] || '');
function setNote(t, f, text) {
  const s = settings(); s.funcNotes = s.funcNotes || {};
  const k = noteKey(t, f); text = (text || '').trim();
  if (text) s.funcNotes[k] = text; else delete s.funcNotes[k];
  touchSettings();
}
function normBundles(raw) {
  const out = {};
  const norm = sets => (sets || []).map(s => ({ name: s.name, rows: (s.rows || []).map(r => ({ type: Number(r.type), func: Number(r.func) || 0, group: Number(r.group) || 0 })) }));
  Object.entries(raw.general || {}).forEach(([t, v]) => { (out[t] = out[t] || {})['*'] = norm(v.sets); });
  Object.entries(raw.gacha || {}).forEach(([f, v]) => { (out['41001'] = out['41001'] || {})[f] = norm(v.sets); });
  Object.entries(raw.stream || {}).forEach(([f, v]) => { (out['42001'] = out['42001'] || {})[f] = norm(v.sets); });
  return out;
}
let BUNDLES = {};
const settings = () => state.settings;
function rebuildBundles() { BUNDLES = normBundles(settings().bundlesRaw || {}); }
// 日期 → 跨服分組：一般／直播用 general，抽卡用 gacha
const sgDates = () => Object.keys(settings().serverGroups || {}).sort();
const sgLast = () => { const d = sgDates(); return d[d.length - 1] || ''; };
const crossGroupsFor = (kind, start) => { const e = (settings().serverGroups || {})[(start || '').slice(0, 10)]; if (!e) return null; return e[kind === '抽卡' ? 'gacha' : 'general'] || null; };
const crossFor = (kind, start) => { const g = crossGroupsFor(kind, start); return g ? formatCross(g) : ''; };
const actCross = a => a.crossAuto ? crossFor(a.kind, a.start) : a.cross;
// 一期長度：一般／直播 3 天（結束 = 開始 + 2 天 23:50），抽卡 7 天（+ 6 天 23:50）。與排程表 C1／O1 的 2.993／6.993 天一致
const periodDays = k => k === '抽卡' ? 7 : 3;
const shiftLocal = (s, days, hh, mm) => { if (!s) return s; const d = new Date((toUnix(s) + 8 * 3600) * 1000); d.setUTCDate(d.getUTCDate() + days); if (hh != null) d.setUTCHours(hh, mm, 0, 0); return d.toISOString().slice(0, 16); };
const defaultEnd = (kind, start) => shiftLocal(start, periodDays(kind) - 1, 23, 50);
