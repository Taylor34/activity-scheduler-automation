const DATA = JSON.parse(document.getElementById('data').textContent);
const TYPE_BY = {}; DATA.types.forEach(t => { TYPE_BY[t.id] = t; });
const GROUPS = ['小遊戲', '任務與商城', '衝榜', '專題活動'];
const KINDS = ['一般', '直播', '抽卡'];
const KIND_NUM = { '一般': 1, '直播': 2, '抽卡': 3 };
const KIND_CLS = { '一般': 'k1', '直播': 'k2', '抽卡': 'k3' };
const isMainGame = t => t >= 1001 && t <= 1012;   // 一般活動主遊戲。一個活動只能有一個，老服配套的功能ID 尾數跟著它走
const GROUP_OPTS = [[0, '無'], [41001, '41001 限時招募'], [42001, '42001 直播活動']];
const STORE = 'activity-form-v1';
let _uid = 1; const uid = () => _uid++;
const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

// ---------- 時間（一律 +0800）----------
const toLocal = ts => new Date((Number(ts) + 8 * 3600) * 1000).toISOString().slice(0, 16);
const toUnix = s => {
  if (!s) return 0;
  const [dt, tm] = s.split('T'); const [y, m, d] = dt.split('-').map(Number); const [h, mi] = (tm || '0:0').split(':').map(Number);
  return Math.floor(Date.UTC(y, m - 1, d, h, mi) / 1000) - 8 * 3600;
};
const fmtDT = s => s ? s.replace('T', ' ') : '—';
const shortDate = s => s ? s.slice(5, 10).replace('-', '/') : '';

// ---------- 推導 ----------
const autoId = a => (a.start && a.end)
  ? a.start.slice(2, 4) + a.start.slice(5, 7) + a.start.slice(8, 10) + a.end.slice(5, 7) + a.end.slice(8, 10) + KIND_NUM[a.kind]
  : '';
const actId = a => a.idAuto ? autoId(a) : a.id;
const typeZh = t => { const x = TYPE_BY[t]; return x ? (x.zh || x.name) : ''; };
const typeLabel = t => { const x = TYPE_BY[t]; return x ? `${x.id} ${x.zh || x.name}` : String(t); };
const remarkFor = a => { const f = a.funcs.find(f => f.type); return `共服${a.kind}活動 ${(a.start || '').slice(0, 10)}~${(a.end || '').slice(0, 10)} ${f ? typeZh(f.type) : ''}`.trim(); };
const actRemark = a => a.remarkAuto ? remarkFor(a) : a.remark;
const rankFor = (t, g) => { const l = DATA.awards[t]; const x = l && l.find(o => o.id === g); return x ? x.rank.map(r => r.slice()) : []; };
const rankOf = f => f.rankOverride ? f.rankOverride : rankFor(f.type, f.award);
const defaultGroup = (kind, t) => (t === 4001 || t === 5001) ? (kind === '抽卡' ? 41001 : kind === '直播' ? 42001 : 0) : 0;
const defaultAward = t => { const l = DATA.awards[t]; if (!l || !l.length) return 0; const d = l.find(x => x.d); return d ? d.id : (l.length === 1 ? l[0].id : 0); };
const funcMode = t => (TYPE_BY[t] || {}).mode || 'free';
const funcList = t => DATA.funcs[t] || [];
const inList = (t, f) => funcList(t).some(o => o.id === Number(f));
const rankName = id => DATA.rank[id] || `榜單 ${id}`;

// ---------- 跨服分組 ----------
function okGroups(v) { return Array.isArray(v) && v.length > 0 && v.every(g => Array.isArray(g) && g.length > 0 && g.every(n => Number.isInteger(n) && n > 0)); }
function parseCross(str) {
  const s = (str || '').trim(); if (!s) return null;
  if (s[0] === '[') { try { const v = JSON.parse(s); return okGroups(v) ? v : null; } catch (e) { return null; } }
  const groups = [];
  for (const tok of s.split(/[,，;；\n]+/)) {
    const t = tok.trim(); if (!t) continue;
    const m = t.match(/^(\d+)\s*[-~－～]\s*(\d+)$/);
    if (m) { const a = +m[1], b = +m[2]; if (a < 1 || b < a) return null; const g = []; for (let i = a; i <= b; i++) g.push(i); groups.push(g); continue; }
    const parts = t.split(/[\s+＋]+/); if (!parts.every(p => /^\d+$/.test(p))) return null;
    groups.push(parts.map(Number));
  }
  return okGroups(groups) ? groups : null;
}
function formatCross(groups) {
  return (groups || []).map(g => { const c = g.every((n, i) => i === 0 || n === g[i - 1] + 1); return (g.length > 1 && c) ? `${g[0]}-${g[g.length - 1]}` : g.join('+'); }).join(', ');
}
function crossDup(groups) { const seen = new Set(), dup = new Set(); groups.forEach(g => g.forEach(n => { if (seen.has(n)) dup.add(n); seen.add(n); })); return [...dup]; }
function crossSummary(str) {
  const g = parseCross(str); if (!g) return null;
  const n = g.reduce((s, x) => s + x.length, 0); const dup = crossDup(g);
  return { groups: g.length, servers: n, dup };
}
