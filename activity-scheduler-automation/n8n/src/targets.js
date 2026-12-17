// Code 節點「整理清單」：把後台清單濾掉網址帳密後回給表單。
// 表單只需要知道有哪些環境、叫什麼名字、能不能做調時間驗證。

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

const loaded = loadTargets();
if (loaded.error) return [{ json: { targets: [], error: loaded.error } }];
const list = loaded.list;
if (!Array.isArray(list)) return [{ json: { targets: [], error: '後台清單要是一個陣列' } }];
if (!list.length) return [{ json: { targets: [], error: '還沒設定任何後台：接一個 Data Table 節點讀後台清單，或改這個節點裡的 TARGETS_INLINE' } }];
const targets = list
  .filter(t => t && t.code)
  .map(t => ({
    code: String(t.code),
    name: String(t.name || t.code),
    allow_verify: !!t.allow_verify && !t.is_prod,   // 正式機一律不准（第一道守門）
    is_prod: !!t.is_prod,
  }));
return [{ json: { targets } }];
