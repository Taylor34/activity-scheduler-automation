// +---------------------------------------------------------------------+
// | 後台清單（要送去哪些後台、帳密是什麼）。三個來源，依序找到就用：      |
// |                                                                     |
// | 1. 環境變數 ACT_TARGETS —— 有些 n8n 擋 Code 節點讀環境變數，擋了就跳過|
// | 2. 上一個節點傳進來的 —— 建議做法：在 Webhook 後面接一個            |
// |    Data Table 節點（Get rows）讀「後台清單」那張表。                  |
// |    好處是兩個 workflow 共用同一張表，不會改一邊忘另一邊。            |
// | 3. 下面的 TARGETS_INLINE —— 沒有上面兩者時的最後手段。               |
// +---------------------------------------------------------------------+
const TARGETS_INLINE = [
  // { code: 'local', name: '開發機 8088',
  //   base_url: 'https://xxxx.ngrok-free.dev',
  //   account: 'admin', password: 'admin',
  //   tunnel_token: '隧道門票',
  //   allow_verify: false, is_prod: false },
];

// Data Table 存布林值可能存成 true / "true" / 1 / "1"，統一轉一次
const truthy = v => v === true || v === 1 || v === '1' || String(v).toLowerCase() === 'true';
const normTarget = t => ({
  code: String(t.code || ''), name: String(t.name || t.code || ''),
  base_url: String(t.base_url || ''), account: String(t.account || ''), password: String(t.password || ''),
  tunnel_token: String(t.tunnel_token || ''), gateway_url: String(t.gateway_url || ''),
  allow_verify: truthy(t.allow_verify), is_prod: truthy(t.is_prod),
  game: t.game || (t.game_server ? { server: t.game_server, account: t.game_account, password: t.game_password } : {}),
});

function loadTargets() {
  let raw = '';
  try { raw = $env.ACT_TARGETS || ''; } catch (e) { raw = ''; }
  if (raw) {
    try { return { list: JSON.parse(raw).map(normTarget), from: '環境變數 ACT_TARGETS' }; }
    catch (e) { return { list: null, from: 'env', error: 'ACT_TARGETS 不是合法的 JSON：' + e.message }; }
  }
  try {                                   // 上一個節點餵進來的（Data Table 就是走這條）
    const rows = $input.all().map(i => i.json).filter(x => x && x.code && x.base_url);
    if (rows.length) return { list: rows.map(normTarget), from: 'Data Table' };
  } catch (e) { /* 沒有輸入就算了 */ }
  return { list: TARGETS_INLINE.map(normTarget), from: '節點裡的 TARGETS_INLINE' };
}

// Code 節點「匯入與上線」：登入 → 逐筆回查 → 匯入 → 再回查 → 上線 → 回寫進度給表單。
// 每一步的對策都對應 docs/backend-activity-api-guide.html 的坑清單，改之前先看那份。
const http = this.helpers.httpRequest.bind(this);
// 中間插了 Data Table 之類的節點之後，$json 就不是 webhook 的資料了，所以指名去拿
let IN0 = null;
try { IN0 = $('收到表單送出').first().json; } catch (e) { IN0 = $json; }
const IN = IN0.body || IN0;
const jobId = IN.job_id;
const callback = IN.callback;
const token = IN.callback_token;
const acts = Array.isArray(IN.acts) ? IN.acts : [];
const options = IN.options || {};

// 回寫表單。壞掉不影響主流程（表單頁面自己會顯示「還在跑」）
const report = async (patch) => {
  if (!callback) return;
  try {
    await http({ method: 'POST', url: callback, body: patch, json: true,
                 headers: { 'X-Job-Token': token, 'ngrok-skip-browser-warning': 'true' } });
  } catch (e) { /* ignore */ }
};
const bail = async (msg) => {
  await report({ status: 'failed', event: { stage: 'flow', ok: false, msg } });
  return [{ json: { ok: false, job_id: jobId, error: msg, need_verify: false } }];
};
// 後台 session 過期會回 302 + HTML，不是 JSON（坑 6）。回 null 代表「這不是 JSON」
const asJson = (res) => {
  const d = res && res.body !== undefined ? res.body : res;
  if (typeof d !== 'string') return d || null;
  const s = d.trim();
  if (!s || s[0] === '<') return null;
  try { return JSON.parse(s); } catch (e) { return null; }
};
const fmt = ts => new Date((Number(ts) + 8 * 3600) * 1000).toISOString().slice(0, 19).replace('T', ' ');

if (!acts.length) return await bail('沒有要送的活動');

const loaded = loadTargets();
if (loaded.error) return await bail(loaded.error);
const targets = loaded.list;
const t = (Array.isArray(targets) ? targets : []).find(x => x && x.code === IN.target);
if (!t) return await bail(`n8n 沒有這個後台設定：${IN.target}（清單讀自${loaded.from}，共 ${(targets || []).length} 筆）`);
if (options.verify && (!t.allow_verify || t.is_prod)) return await bail(`「${t.name || t.code}」不能做調時間驗證`);
const base = String(t.base_url || '').replace(/\/+$/, '');
if (!base) return await bail(`後台設定「${t.code}」少了 base_url`);
// 走 ngrok 隧道時要的兩個 header：門票（tunnel-proxy.py 驗）＋ 略過 ngrok 的瀏覽器警告插頁。
// 沒走隧道的話 tunnel_token 不填即可，多帶一個 header 對後台無害。
const EXTRA = Object.assign({ 'ngrok-skip-browser-warning': 'true' },
                            t.tunnel_token ? { 'X-Tunnel-Token': t.tunnel_token } : {});

// ---- 登入：只認 code === "0"（坑 12：失敗也會發 session）----
const WFV = (typeof WF_VERSION !== 'undefined') ? WF_VERSION : '不明';
await report({ status: 'running', event: { stage: 'login', ok: true, msg: `登入 ${t.name || t.code}（workflow 版本 ${WFV}）` } });
let cookie = '';
try {
  const res = await http({
    method: 'POST', url: base + '/loginJson',
    body: `account=${encodeURIComponent(t.account || '')}&password=${encodeURIComponent(t.password || '')}`,
    headers: Object.assign({ 'Content-Type': 'application/x-www-form-urlencoded' }, EXTRA),
    returnFullResponse: true, json: false,
  });
  const j = asJson(res);
  if (!j) return await bail('登入回的不是 JSON，八成不是後台的網址：' + base);
  if (String(j.code) !== '0') return await bail(`登入失敗（code ${j.code}）：${j.error_msg || ''}`);
  const sc = (res.headers || {})['set-cookie'] || [];
  cookie = (Array.isArray(sc) ? sc : [sc]).map(c => String(c).split(';')[0]).join('; ');
  if (!cookie) return await bail('登入成功但沒拿到 cookie');
} catch (e) { return await bail('連不到後台 ' + base + '：' + e.message); }

const H = Object.assign({ Cookie: cookie }, EXTRA);
// page 和 limit 要一起帶，不然靜默回空（坑 5）
const listOne = async (id) => {
  const res = await http({
    method: 'GET', url: `${base}/activityList?page=1&limit=1&set_id=${encodeURIComponent(id)}`,
    headers: H, returnFullResponse: true, json: false,
  });
  const j = asJson(res);
  if (!j) throw new Error('後台回的不是 JSON（session 可能過期）');
  return (j.data || []).find(x => String(x._id) === String(id)) || null;
};

// 後台實際有哪些 server_id。活動的跨服分組常常是照正式環境排的（1~48），
// 本地／測試機通常只開幾個——對不上的那幾個會讓 /actContentSet 整筆回 831，
// 所以先問清楚，寫入時只留後台真的有的，並在結果裡警告哪些被拿掉了。
let serverIds = null;          // null = 問不到，那就照原樣送、讓後台自己報錯
try {
  const res = await http({ method: 'GET', url: base + '/serverList?page=1&limit=500',
                           headers: H, returnFullResponse: true, json: false });
  const j = asJson(res);
  if (j && Array.isArray(j.data)) serverIds = new Set(j.data.map(x => Number(x.server_id)));
} catch (e) { /* 問不到就算了 */ }

// 只留後台有的區服。回 { list, dropped }
const trimCross = (cross) => {
  if (!serverIds) return { list: cross || [], dropped: [] };
  const list = [], dropped = [];
  (cross || []).forEach(g => {
    const arr = Array.isArray(g) ? g : [g];
    const kept = arr.filter(id => serverIds.has(Number(id)));
    arr.forEach(id => { if (!serverIds.has(Number(id))) dropped.push(Number(id)); });
    if (kept.length) list.push(kept);
  });
  return { list, dropped };
};
const rangeText = (ids) => {          // [2,3,4,9] → "2-4、9"，訊息才不會爆長
  const a = [...new Set(ids)].sort((x, y) => x - y); const out = [];
  for (let i = 0; i < a.length;) {
    let j = i; while (j + 1 < a.length && a[j + 1] === a[j] + 1) j++;
    out.push(j > i ? `${a[i]}-${a[j]}` : `${a[i]}`); i = j + 1;
  }
  return out.join('、');
};

const out = acts.map(a => ({ _id: a._id, state: '', msg: '', warn: '', orig: { start_at: a.start_at, end_at: a.end_at }, act: null }));
const byId = new Map(out.map(r => [String(r._id), r]));

// ---- 先回查：重複 ID 匯入不覆蓋也不報錯（坑 2），所以已存在的一律跳過 ----
// 一次抓一大頁回來自己比對，比一筆一支 API 省掉幾十個來回（走公網隧道時差很多）
const listMany = async () => {
  const res = await http({ method: 'GET', url: `${base}/activityList?page=1&limit=500`,
                           headers: H, returnFullResponse: true, json: false });
  const j = asJson(res);
  if (!j) throw new Error('後台回的不是 JSON（session 可能過期）');
  const m = new Map();
  (j.data || []).forEach(x => m.set(String(x._id), x));
  return m;
};

const toImport = [];
try {
  const have = await listMany();
  for (const a of acts) {
    const r = byId.get(String(a._id));
    const found = have.get(String(a._id));
    if (found) { r.state = 'skipped'; r.msg = '後台已經有這個 ID，沒有動它'; r.act = found; }
    else toImport.push(a);
  }
} catch (e) {
  for (const a of acts) {                 // 整批查不到就一筆一筆退回去查
    const r = byId.get(String(a._id));
    try {
      const found = await listOne(a._id);
      if (found) { r.state = 'skipped'; r.msg = '後台已經有這個 ID，沒有動它'; r.act = found; }
      else toImport.push(a);
    } catch (e2) { r.state = 'failed'; r.msg = '回查失敗：' + e2.message; }
  }
}
await report({ event: { stage: 'check', ok: true, msg: `回查完成：要匯入 ${toImport.length} 筆、已存在 ${out.filter(r => r.state === 'skipped').length} 筆` } });

// 只測連線：登入通了、回查也讀得到資料，就到此為止，什麼都不寫
if (options.dry_run) {
  toImport.forEach(a => {
    const r = byId.get(String(a._id));
    r.state = 'ready'; r.msg = '後台沒有這個 ID，可以匯入（這次沒有真的匯入）';
  });
  const dryResult = {
    acts: out.map(r => ({ _id: r._id, state: r.state, msg: r.msg, warn: r.warn || '' })),
    summary: { total: out.length, ready: toImport.length, skipped: out.filter(r => r.state === 'skipped').length,
               failed: out.filter(r => r.state === 'failed').length, dry_run: true },
  };
  await report({ status: 'done', result: dryResult,
                 event: { stage: 'done', ok: true, msg: '只測連線：登入成功、回查正常，沒有寫入任何東西' } });
  return [{ json: { ok: true, job_id: jobId, callback, callback_token: token, result: dryResult, need_verify: false } }];
}

// ---- 匯入 ----
// 後台的「導入」(/activityProp) 走 multipart 上傳檔案，但 n8n 的 httpRequest 不支援 multipart
// （手工組 Buffer 會被它處理掉，後台收不到 file 欄位、照坑 7 panic 完還回 200，看起來像成功其實什麼都沒寫）。
// 所以改走兩支純 form 的 API：/activityAdd 建框架 → /actContentSet 逐筆寫內容。
// 附帶好處：/actContentSet 會檢查 cross_server 的 server_id 存不存在（匯入那條路不檢查，坑 8），
// 區服沒開好會當場報錯，不會留下玩家看不到的活動。
const to2D = a => (a || []).map(g => (Array.isArray(g) ? g : [g]).join(',')).join('|');
const to1D = a => (a || []).join(',');
// n8n 的 Code 節點沙箱沒有 URLSearchParams（也沒有 fetch 那一類的 Web API），自己編。
// x-www-form-urlencoded 的空格慣例是 +，encodeURIComponent 會編成 %20，換回來比較保險。
const formEncode = obj => Object.keys(obj)
  .map(k => encodeURIComponent(k) + '=' + encodeURIComponent(obj[k] == null ? '' : String(obj[k])).replace(/%20/g, '+'))
  .join('&');

const postForm = async (path, fields) => {
  const res = await http({
    method: 'POST', url: base + path,
    body: formEncode(fields),
    headers: Object.assign({}, H, { 'Content-Type': 'application/x-www-form-urlencoded' }),
    returnFullResponse: true, json: false,
  });
  const j = asJson(res);
  if (!j) throw new Error('後台回的不是 JSON（session 可能過期）');
  return j;
};

if (toImport.length) {
 let done = 0;
 const total = toImport.length;
 try {
  for (const a of toImport) {
    const r = byId.get(String(a._id));
    try {
      // 1) 先建活動框架（status 先給 0，內容都寫好、回查過了才上線）
      const j = await postForm('/activityAdd', {
        _id: String(a._id), format_start: fmt(a.start_at), format_end: fmt(a.end_at),
        status: '0', long: String(a.long || 0), remark: String(a.remark || ''),
      });
      if (Number(j.code) !== 0) { r.state = 'failed'; r.msg = '建立活動失敗：' + (j.msg || JSON.stringify(j)); continue; }

      // 2) 一筆一筆寫內容。op=edit 是「同 type 先刪再寫」，重跑不會撞「重复添加同一个活动类型」
      let bad = '';
      const droppedAll = [];
      for (const f of (a.act_func || [])) {
        const cut = trimCross(f.cross_server);
        cut.dropped.forEach(id => droppedAll.push(id));
        if (!cut.list.length) {
          bad = `type ${f.type} 的跨服分組（${to2D(f.cross_server)}）在後台一個區服都沒有，這筆內容寫了也沒有人看得到`;
          break;
        }
        const jc = await postForm('/actContentSet', {
          union_id: String(a._id), type: String(f.type || 0), func_id: String(f.func_id || 0),
          act_param: to1D(f.act_param), act_banner: to1D(f.act_banner),
          rank_type: to2D(f.rank_type), cross_server: to2D(cut.list),
          cross_scope: String(f.cross_scope || 0), award_group: String(f.award_group || 0),
          op: 'edit',
        });
        if (Number(jc.code) !== 0) {
          const msg = String(jc.msg || JSON.stringify(jc));
          bad = `type ${f.type} 的內容沒寫進去：${msg}`;
          // 這個錯最常見：活動的跨服分組寫了後台不存在的 server_id
          if (/服务器|服務器/.test(msg)) {
            bad += `（跨服分組 ${to2D(f.cross_server)} 裡有後台沒有的區服。本地／測試機通常只開 1 個區服，`
                 + `要嘛把活動的跨服分組改成現有區服，要嘛先到後台把區服建起來）`;
          }
          break;
        }
      }
      if (bad) { r.state = 'failed'; r.msg = bad; continue; }

      // 3) 回查：後台說成功不算數，讀得到、筆數也對才算
      const found = await listOne(a._id);
      if (!found) { r.state = 'failed'; r.msg = '建完回查不到這筆'; continue; }
      const want = (a.act_func || []).length, got = (found.act_func || []).length;
      if (want !== got) { r.state = 'failed'; r.msg = `內容筆數對不上：送了 ${want} 筆、後台是 ${got} 筆`; continue; }
      r.state = 'imported'; r.msg = `匯入成功，內容 ${got} 筆`; r.act = found;
      if (droppedAll.length) {
        r.warn = `跨服分組裡的區服 ${rangeText(droppedAll)} 後台沒有，已經略過，只設定了後台有的那些。`
               + `要讓這些區服也吃到活動，先去後台把區服建起來再送一次。`;
      }
    } catch (e) {
      r.state = 'failed'; r.msg = '匯入失敗：' + e.message;
    }
    // 每 5 筆回報一次：進度條會動，中途掛掉也知道跑到第幾筆
    if (++done % 5 === 0 || done === total) {
      await report({ event: { stage: 'import', ok: true, pct: 40 + Math.round(25 * done / total),
                              msg: `匯入中 ${done}/${total} 筆（成功 ${out.filter(r => r.state === 'imported').length}、失敗 ${out.filter(r => r.state === 'failed').length}）` } });
    }
  }
 } catch (e) {
  // 迴圈外層炸了（沙箱限制、逾時被砍…）。先把已知結果寫回去，不要讓送出頁停在半路
  const partial = { acts: out.map(r => ({ _id: r._id, state: r.state || 'failed', msg: r.msg || '還沒輪到就中斷了', warn: r.warn || '' })),
                    summary: { total: out.length, imported: out.filter(r => r.state === 'imported').length,
                               failed: out.filter(r => r.state !== 'imported' && r.state !== 'skipped').length } };
  await report({ status: 'failed', result: partial,
                 event: { stage: 'import', ok: false, msg: `匯入到第 ${done}/${total} 筆時中斷：${e.message}` } });
  return [{ json: { ok: false, job_id: jobId, error: e.message, need_verify: false, result: partial } }];
 }
 await report({ event: { stage: 'import', ok: true, msg: `匯入完成：成功 ${out.filter(r => r.state === 'imported').length} 筆、失敗 ${out.filter(r => r.state === 'failed').length} 筆` } });
}

// ---- 上線：五欄一起帶，少帶會被清掉（坑 3）。只動這次自己匯入的，跳過的不碰 ----
if (options.online !== false) {
  for (const r of out) {
    if (r.state !== 'imported') continue;
    const cur = r.act || {};
    const form = formEncode({
      _id: String(r._id), format_start: fmt(cur.start_at), format_end: fmt(cur.end_at),
      status: '1', long: String(cur.long || 0), remark: String(cur.remark || ''),
    });
    try {
      const res = await http({
        method: 'POST', url: base + '/activityEdit', body: form,
        headers: Object.assign({}, H, { 'Content-Type': 'application/x-www-form-urlencoded' }),
        returnFullResponse: true, json: false,
      });
      const j = asJson(res);
      if (!j || Number(j.code) !== 0) { r.state = 'failed'; r.msg = '上線失敗：' + (j ? (j.msg || JSON.stringify(j)) : '回的不是 JSON'); continue; }
      r.state = 'online'; r.msg = '已上線';
    } catch (e) { r.state = 'failed'; r.msg = '上線失敗：' + e.message; }
  }
  await report({ event: { stage: 'online', ok: true, msg: `上線 ${out.filter(r => r.state === 'online').length} 筆` } });
}

// ---- 要不要驗證 ----
const online = out.filter(r => r.state === 'online');
// 有些 n8n 擋 Code 節點讀環境變數（N8N_BLOCK_ENV_ACCESS_IN_NODE=true），
// 這裡沒包 try/catch 的話會在這行直接拋錯，後面的回報全部發不出去、送出頁就永遠停在 65%。
let script = '';
try { script = $env.ACT_VERIFY_SCRIPT || ''; } catch (e) { script = ''; }
let need = !!options.verify && t.allow_verify && !t.is_prod && online.length > 0;
// 「不含驗證」版的 workflow（n8n 停用 Execute Command 節點時用）會在最前面定義 FORCE_NO_VERIFY
if (need && typeof FORCE_NO_VERIFY !== 'undefined' && FORCE_NO_VERIFY) {
  need = false;
  await report({ event: { stage: 'verify', ok: false, msg: '這個 workflow 不含驗證步驟（n8n 沒有 Execute Command 節點），跳過' } });
}
if (need && !script) {
  need = false;
  await report({ event: { stage: 'verify', ok: false, msg: '這台 n8n 沒設 ACT_VERIFY_SCRIPT，跳過驗證' } });
}
const summary = {
  total: out.length,
  imported: out.filter(r => r.state === 'imported').length,
  online: online.length,
  skipped: out.filter(r => r.state === 'skipped').length,
  failed: out.filter(r => r.state === 'failed').length,
};
const result = { acts: out.map(r => ({ _id: r._id, state: r.state, msg: r.msg, warn: r.warn || '' })), summary };
await report({ status: need ? 'running' : 'done', result, event: { stage: need ? 'verify' : 'done', ok: true, msg: need ? `交給 Claude 驗證 ${online.length} 筆` : '跑完了' } });

// 帳密也一起給：驗證中途 cookie 過期的話，還原時間這步不能因為登不進去而失敗。
// 這份 job 會被 run-activity-verify.sh 寫成 600 權限的檔，只在 n8n 這台上。
const verifyJob = need ? {
  job_id: jobId, base_url: base, cookie, account: t.account || '', password: t.password || '',
  tunnel_token: t.tunnel_token || '', gateway_url: t.gateway_url || '',
  game: t.game || {}, callback, callback_token: token,
  acts: online.map(r => ({
    _id: r._id, start_at: r.orig.start_at, end_at: r.orig.end_at,
    format_start: fmt(r.orig.start_at), format_end: fmt(r.orig.end_at),
    types: ((r.act || {}).act_func || []).map(f => f.type),
    long: (r.act || {}).long || 0, remark: (r.act || {}).remark || '',
  })),
} : null;

return [{
  json: {
    ok: true, job_id: jobId, callback, callback_token: token, result,
    need_verify: need, verify_script: script,
    verify_b64: need ? Buffer.from(JSON.stringify(verifyJob), 'utf8').toString('base64') : '',
  },
}];
